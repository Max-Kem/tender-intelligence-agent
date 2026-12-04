"""Bounded client for the official TED Search API v3."""

from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol


TED_SEARCH_ENDPOINT = "https://api.ted.europa.eu/v3/notices/search"
DEFAULT_QUERY = (
    "notice-type=cn-standard AND buyer-country=DEU AND classification-cpv=72* "
    "SORT BY publication-date DESC"
)
OVERVIEW_FIELDS = (
    "publication-number",
    "publication-date",
    "notice-title",
    "notice-type",
    "classification-cpv",
    "deadline-receipt-tender-date-lot",
)
DETAIL_FIELDS = (
    "publication-number",
    "publication-date",
    "notice-title",
    "notice-type",
    "classification-cpv",
    "title-proc",
    "description-proc",
    "description-lot",
    "title-lot",
    "selection-criterion-description-lot",
    "selection-criterion-lot",
    "deadline-receipt-tender-date-lot",
    "deadline-receipt-tender-time-lot",
)
PUBLICATION_NUMBER_RE = re.compile(r"^\d{6,7}-\d{4}$")


class JSONTransport(Protocol):
    def post_json(self, url: str, body: dict[str, Any], timeout_seconds: float) -> Any: ...


class _UrllibTransport:
    def post_json(self, url: str, body: dict[str, Any], timeout_seconds: float) -> Any:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))


class TEDAPIError(RuntimeError):
    """Structured API error that never stores raw response content."""

    def __init__(self, code: str, stage: str, error_type: str, status_code: int | None = None):
        super().__init__(code)
        self.code = code
        self.stage = stage
        self.error_type = error_type
        self.status_code = status_code

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "stage": self.stage,
            "error_type": self.error_type,
            "status_code": self.status_code,
        }


@dataclass(frozen=True)
class TEDSearchPage:
    query: str
    fields: tuple[str, ...]
    total_count: int
    notices: tuple[dict[str, Any], ...]
    retrieved_at: datetime
    scope: str


class TEDSearchClient:
    """Search only allowlisted fields; callers explicitly select notice details."""

    def __init__(
        self,
        transport: JSONTransport | None = None,
        *,
        endpoint: str = TED_SEARCH_ENDPOINT,
        timeout_seconds: float = 15.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.transport = transport or _UrllibTransport()
        self.endpoint = endpoint
        self.timeout_seconds = timeout_seconds

    def search_overview(self, limit: int = 10, query: str = DEFAULT_QUERY) -> TEDSearchPage:
        if not 1 <= limit <= 20:
            raise ValueError("overview limit must be between 1 and 20")
        return self._search(query, OVERVIEW_FIELDS, limit, scope="ACTIVE", stage="overview_search")

    def retrieve_notice(self, publication_number: str) -> TEDSearchPage:
        if not PUBLICATION_NUMBER_RE.fullmatch(publication_number):
            raise ValueError("publication_number must use the TED publication-number format")
        query = f"publication-number={publication_number}"
        return self._search(query, DETAIL_FIELDS, 1, scope="ACTIVE", stage="selected_notice")

    def _search(
        self,
        query: str,
        fields: tuple[str, ...],
        limit: int,
        *,
        scope: str,
        stage: str,
    ) -> TEDSearchPage:
        body = {
            "query": query,
            "fields": list(fields),
            "page": 1,
            "limit": limit,
            "scope": scope,
            "checkQuerySyntax": False,
            "paginationMode": "PAGE_NUMBER",
            "onlyLatestVersions": True,
        }
        try:
            raw = self.transport.post_json(self.endpoint, body, self.timeout_seconds)
        except (TimeoutError, socket.timeout) as exc:
            raise TEDAPIError("timeout", stage, type(exc).__name__) from None
        except urllib.error.HTTPError as exc:
            raise TEDAPIError("http_error", stage, "HTTPError", exc.code) from None
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            code = "timeout" if isinstance(reason, TimeoutError) else "transport_error"
            raise TEDAPIError(code, stage, type(reason).__name__ if reason is not None else "URLError") from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise TEDAPIError("invalid_json", stage, "DecodeError") from None
        except Exception as exc:
            # The type is useful in local diagnostics; exception text may contain payloads.
            raise TEDAPIError("transport_error", stage, type(exc).__name__) from None

        if not isinstance(raw, dict):
            raise TEDAPIError("invalid_response", stage, "ExpectedObject")
        notices = raw.get("notices")
        total = raw.get("totalNoticeCount")
        if not isinstance(notices, list) or isinstance(total, bool) or not isinstance(total, int) or total < 0:
            raise TEDAPIError("invalid_response", stage, "MalformedSearchEnvelope")
        if any(not isinstance(item, dict) for item in notices):
            raise TEDAPIError("invalid_response", stage, "MalformedNoticeRecord")

        # Retain only the fields actually requested, even if an upstream proxy
        # or future response includes additional properties.
        allowlist = set(fields)
        selected = tuple(
            {key: value for key, value in item.items() if key in allowlist}
            for item in notices
        )
        return TEDSearchPage(
            query=query,
            fields=fields,
            total_count=total,
            notices=selected,
            retrieved_at=datetime.now(timezone.utc),
            scope=scope,
        )
