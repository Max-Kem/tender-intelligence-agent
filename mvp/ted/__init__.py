"""TED search, normalization, and explicit snapshot fallback."""

from .client import (
    DEFAULT_QUERY,
    DETAIL_FIELDS,
    OVERVIEW_FIELDS,
    TED_SEARCH_ENDPOINT,
    TEDAPIError,
    TEDSearchClient,
    TEDSearchPage,
)
from .models import TEDDeadlineObservation, TEDNoticeSummary, TEDSourceRecord
from .normalize import TEDNormalizationError, normalize_ted_notice, summarize_notice
from .service import TEDDiscoveryResult, TEDDiscoveryService
from .search_filters import DEFAULT_TED_QUERY, SERVICE_AREA_CPVS, build_ted_query
from .workflow import (
    TEDXMLAuthorizationError,
    TEDXMLQualificationRun,
    prepare_reviewed_xml_workspace,
    run_reviewed_xml_qualification,
)
from .xml_normalize import (
    TEDXMLDeadline,
    TEDXMLLot,
    TEDXMLLotProjection,
    TEDXMLNormalizationError,
    TEDXMLNotice,
    TEDXMLSelectionCriterion,
    normalize_ted_xml,
    project_selected_lot,
    verify_selected_lot_projection_source,
)

__all__ = [
    "DEFAULT_QUERY",
    "DEFAULT_TED_QUERY",
    "SERVICE_AREA_CPVS",
    "build_ted_query",
    "DETAIL_FIELDS",
    "OVERVIEW_FIELDS",
    "TED_SEARCH_ENDPOINT",
    "TEDAPIError",
    "TEDDeadlineObservation",
    "TEDDiscoveryResult",
    "TEDDiscoveryService",
    "TEDNormalizationError",
    "TEDNoticeSummary",
    "TEDSearchClient",
    "TEDSearchPage",
    "TEDSourceRecord",
    "TEDXMLDeadline",
    "TEDXMLLot",
    "TEDXMLLotProjection",
    "TEDXMLNormalizationError",
    "TEDXMLNotice",
    "TEDXMLSelectionCriterion",
    "TEDXMLAuthorizationError",
    "TEDXMLQualificationRun",
    "normalize_ted_notice",
    "normalize_ted_xml",
    "project_selected_lot",
    "prepare_reviewed_xml_workspace",
    "run_reviewed_xml_qualification",
    "summarize_notice",
    "verify_selected_lot_projection_source",
]
