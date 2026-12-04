"""Safe, offline normalization of allowlisted TED eForms notice XML fields.

This adapter preserves lot relationships from XML parent structure. It does not
retrieve notices or linked documents, approve model transmission, or perform
qualification assessment.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from typing import Literal
from xml.etree import ElementTree as ET

from pydantic import Field

from ..models import (
    CoverageStatus,
    DeadlineInfo,
    DeadlinePrecision,
    LotApplicability,
    LotApplicabilityStatus,
    Provenance,
    SourceCoverage,
    SourceKind,
    StableId,
    Tender,
    TenderRetrievalMetadata,
    TenderSourceIdentity,
    TenderSourceExcerpt,
)
from ..models.base import StrictModel
from .normalize import _screen_text


CONTRACT_NOTICE_NS = "urn:oasis:names:specification:ubl:schema:xsd:ContractNotice-2"
CBC_NS = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
CAC_NS = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
EXT_NS = "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2"
EFORMS_EXT_NS = "http://data.europa.eu/p27/eforms-ubl-extensions/1"
EFORMS_AGG_NS = "http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1"
EFORMS_BASIC_NS = "http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1"

NS = {
    "cn": CONTRACT_NOTICE_NS,
    "cbc": CBC_NS,
    "cac": CAC_NS,
    "ext": EXT_NS,
    "eext": EFORMS_EXT_NS,
    "eac": EFORMS_AGG_NS,
    "ebc": EFORMS_BASIC_NS,
}

EXPECTED_XML_SOURCE_URL = "https://ted.europa.eu/de/notice/{notice_id}/xml"
MAX_XML_BYTES = 2_000_000
CPV_RE = re.compile(r"^\d{8}(?:-\d)?$")
LOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,79}$")
NOTICE_ID_RE = re.compile(r"^0*(\d+)-(\d{4})$")
SAFE_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")
PUBLICATION_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,19}$")
DATE_ZONE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(Z|[+-]\d{2}:\d{2})$")
TIME_ZONE_RE = re.compile(r"^(\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)(Z|[+-]\d{2}:\d{2})$")
DTD_OR_ENTITY_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


class TEDXMLNormalizationError(ValueError):
    """Safe adapter error; messages never include XML content or secrets."""

    def __init__(self, code: str, field_path: str):
        super().__init__(f"{code}: {field_path}")
        self.code = code
        self.field_path = field_path


class TEDXMLSelectionCriterion(StrictModel):
    criterion_id: StableId
    code: str | None = None
    description: str | None = None
    language: str = "de"
    source_path: str
    screening_flags: list[str] = Field(default_factory=list)
    unresolved_fields: list[str] = Field(default_factory=list)


class TEDXMLDeadline(StrictModel):
    end_date_observations: list[str] = Field(default_factory=list)
    end_time_observations: list[str] = Field(default_factory=list)
    value: DeadlineInfo
    source_paths: list[str] = Field(default_factory=list)
    unresolved_fields: list[str] = Field(default_factory=list)


class TEDXMLLot(StrictModel):
    lot_id: StableId
    title: str | None = None
    title_screening_flags: list[str] = Field(default_factory=list)
    service_description: str | None = None
    service_description_screening_flags: list[str] = Field(default_factory=list)
    cpv_codes: list[str] = Field(default_factory=list)
    selection_criteria: list[TEDXMLSelectionCriterion] = Field(default_factory=list)
    submission_deadline: TEDXMLDeadline
    source_paths: dict[str, list[str]] = Field(default_factory=dict)
    unresolved_fields: list[str] = Field(default_factory=list)


class TEDXMLNotice(StrictModel):
    notice_id: str
    original_publication_id: str
    publication_version: str
    publication_date_observation: str | None = None
    procedure_title: str | None = None
    procedure_title_screening_flags: list[str] = Field(default_factory=list)
    procedure_description: str | None = None
    procedure_description_screening_flags: list[str] = Field(default_factory=list)
    language: str = "de"
    lots: list[TEDXMLLot] = Field(min_length=1)
    source_url: str
    source_id: StableId
    source_fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_paths: dict[str, list[str]] = Field(default_factory=dict)
    unresolved_fields: list[str] = Field(default_factory=list)


class TEDXMLLotProjection(StrictModel):
    """One selected lot projected into the current Tender input contract."""

    notice_id: str
    publication_version: str
    procedure_context: dict[str, str | None]
    procedure_context_screening_flags: list[str] = Field(default_factory=list)
    selected_lot: TEDXMLLot
    source_url: str
    source_id: StableId
    source_fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_coverage: SourceCoverage
    transmission_review_status: Literal["pending_separate_review"] = "pending_separate_review"
    tender: Tender


def _qname(namespace: str, local_name: str) -> str:
    return f"{{{namespace}}}{local_name}"


def _values(parent: ET.Element, path: str) -> list[str]:
    return [node.text.strip() for node in parent.findall(path, NS) if node.text and node.text.strip()]


def _resolve_values(
    values: list[str],
    *,
    field_path: str,
    unresolved: list[str],
    required: bool = False,
) -> str | None:
    distinct = list(dict.fromkeys(values))
    if len(distinct) > 1:
        unresolved.append(f"{field_path}:conflicting_values")
        return None
    if not distinct:
        if required:
            raise TEDXMLNormalizationError("required_metadata_missing", field_path)
        unresolved.append(f"{field_path}:missing")
        return None
    return distinct[0]


def _single_value(
    parent: ET.Element,
    path: str,
    *,
    field_path: str,
    unresolved: list[str],
    required: bool = False,
) -> str | None:
    return _resolve_values(
        _values(parent, path),
        field_path=field_path,
        unresolved=unresolved,
        required=required,
    )


def _normalize_notice_id(publication_id: str) -> str:
    match = NOTICE_ID_RE.fullmatch(publication_id)
    if not match:
        raise TEDXMLNormalizationError("invalid_publication_identity", "publication.NoticePublicationID")
    return f"{int(match.group(1))}-{match.group(2)}"


def _language(code: str | None) -> str:
    if not code:
        return "und"
    return {"DEU": "de", "ENG": "en", "FRA": "fr"}.get(code.upper(), code.lower())


def _source_path_for_lot(lot_id: str, suffix: str) -> str:
    if not LOT_ID_RE.fullmatch(lot_id):
        raise TEDXMLNormalizationError("invalid_lot_identifier", "ProcurementProjectLot.ID")
    return f"/cn:ContractNotice/cac:ProcurementProjectLot[cbc:ID='{lot_id}']/{suffix}"


def _criterion_path(lot_id: str, code: str | None, ordinal: int) -> str:
    prefix = _source_path_for_lot(
        lot_id,
        "cac:TenderingTerms/ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/"
        "eext:EformsExtension/eac:SelectionCriteria",
    )
    if code and SAFE_CODE_RE.fullmatch(code):
        return f"{prefix}[cbc:TendererRequirementTypeCode='{code}']/cbc:Description"
    # The ordinal identifies an otherwise unaddressable source node only. It is
    # never used to associate that node with a lot; the parent lot ID does so.
    return f"{prefix}[source-document-order={ordinal}]/cbc:Description"


def _deadline_observation(lot: ET.Element, lot_id: str) -> TEDXMLDeadline:
    parent_path = "cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod"
    periods = lot.findall(parent_path, NS)
    unresolved: list[str] = []
    date_path = _source_path_for_lot(lot_id, f"{parent_path}/cbc:EndDate")
    time_path = _source_path_for_lot(lot_id, f"{parent_path}/cbc:EndTime")
    date_values: list[str] = []
    time_values: list[str] = []
    if len(periods) > 1:
        unresolved.append("submission_deadline:multiple_periods")
    for period in periods:
        date_values.extend(_values(period, "cbc:EndDate"))
        time_values.extend(_values(period, "cbc:EndTime"))
    distinct_dates = list(dict.fromkeys(date_values))
    distinct_times = list(dict.fromkeys(time_values))

    parsed: datetime | None = None
    if not distinct_dates:
        unresolved.append("submission_deadline.end_date:missing")
    elif len(distinct_dates) > 1:
        unresolved.append("submission_deadline.end_date:conflicting_values")
    if not distinct_times:
        unresolved.append("submission_deadline.end_time:missing")
    elif len(distinct_times) > 1:
        unresolved.append("submission_deadline.end_time:conflicting_values")

    if len(distinct_dates) == 1 and len(distinct_times) == 1 and not unresolved:
        date_match = DATE_ZONE_RE.fullmatch(distinct_dates[0])
        time_match = TIME_ZONE_RE.fullmatch(distinct_times[0])
        if not date_match:
            unresolved.append("submission_deadline.end_date:timezone_or_format_unresolved")
        elif not time_match:
            unresolved.append("submission_deadline.end_time:timezone_or_format_unresolved")
        elif date_match.group(2) != time_match.group(2):
            unresolved.append("submission_deadline:timezone_conflict")
        else:
            normalized_time = time_match.group(1) + ("+00:00" if time_match.group(2) == "Z" else time_match.group(2))
            try:
                parsed = datetime.fromisoformat(f"{date_match.group(1)}T{normalized_time}")
            except ValueError:
                unresolved.append("submission_deadline:invalid_datetime")

    info = (
        DeadlineInfo(precision=DeadlinePrecision.DATE_TIME, datetime_value=parsed)
        if parsed is not None
        else DeadlineInfo(precision=DeadlinePrecision.UNKNOWN)
    )
    return TEDXMLDeadline(
        end_date_observations=date_values,
        end_time_observations=time_values,
        value=info,
        source_paths=[date_path, time_path],
        unresolved_fields=unresolved,
    )


def normalize_ted_xml(
    xml_data: bytes | str,
    *,
    expected_notice_id: str | None = None,
    expected_publication_version: str | None = None,
) -> TEDXMLNotice:
    """Parse one TED eForms ContractNotice using an explicit field allowlist.

    The parser rejects DTD/entity declarations before ElementTree parsing and
    never resolves external resources. Missing/conflicting non-identity fields
    remain explicit unresolved metadata; notice identity conflicts fail closed.
    """

    try:
        raw = xml_data.encode("utf-8") if isinstance(xml_data, str) else bytes(xml_data)
    except (UnicodeError, TypeError, ValueError) as exc:
        raise TEDXMLNormalizationError("invalid_xml_input", "document") from exc
    if len(raw) > MAX_XML_BYTES:
        raise TEDXMLNormalizationError("xml_size_limit_exceeded", "document")
    try:
        # TED eForms payloads are UTF-8. Accept UTF-16/32 only when their BOM
        # makes decoding unambiguous so declaration checks also cover them.
        if raw.startswith((b"\x00\x00\xfe\xff", b"\xff\xfe\x00\x00")):
            scan_text = raw.decode("utf-32")
        elif raw.startswith((b"\xfe\xff", b"\xff\xfe")):
            scan_text = raw.decode("utf-16")
        else:
            scan_text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise TEDXMLNormalizationError("unsupported_or_invalid_xml_encoding", "document") from exc
    if DTD_OR_ENTITY_RE.search(scan_text):
        raise TEDXMLNormalizationError("dtd_or_entity_declaration_blocked", "document")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise TEDXMLNormalizationError("malformed_xml", "document") from exc
    if root.tag != _qname(CONTRACT_NOTICE_NS, "ContractNotice"):
        raise TEDXMLNormalizationError("unexpected_xml_root", "document.root")

    identity_path = (
        "./ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/"
        "eext:EformsExtension/eac:Publication/ebc:NoticePublicationID"
    )
    publication_ids = _values(root, identity_path)
    if len(publication_ids) != 1:
        raise TEDXMLNormalizationError(
            "missing_or_conflicting_notice_identity", "publication.NoticePublicationID"
        )
    original_publication_id = publication_ids[0]
    notice_id = _normalize_notice_id(original_publication_id)
    if expected_notice_id is not None and notice_id != expected_notice_id:
        raise TEDXMLNormalizationError("notice_identity_mismatch", "publication.NoticePublicationID")

    version_values = _values(root, "./cbc:VersionID")
    if len(version_values) != 1:
        raise TEDXMLNormalizationError(
            "missing_or_conflicting_publication_version", "ContractNotice.VersionID"
        )
    publication_version = version_values[0]
    if not PUBLICATION_VERSION_RE.fullmatch(publication_version):
        raise TEDXMLNormalizationError("invalid_publication_version", "ContractNotice.VersionID")
    if expected_publication_version is not None and publication_version != expected_publication_version:
        raise TEDXMLNormalizationError("publication_version_mismatch", "ContractNotice.VersionID")

    unresolved: list[str] = []
    publication_date = _single_value(
        root,
        "./ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/"
        "eext:EformsExtension/eac:Publication/ebc:PublicationDate",
        field_path="publication.PublicationDate",
        unresolved=unresolved,
    )
    procedures = root.findall("./cac:ProcurementProject", NS)
    if not procedures:
        procedure_title = None
        procedure_title_flags: list[str] = []
        procedure_description = None
        procedure_description_flags: list[str] = []
        unresolved.append("procedure_context:missing")
    else:
        if len(procedures) > 1:
            unresolved.append("procedure_context:multiple_records")
        procedure_title_raw = _resolve_values(
            [value for procedure in procedures for value in _values(procedure, "cbc:Name")],
            field_path="procedure.Name",
            unresolved=unresolved,
        )
        procedure_description_raw = _resolve_values(
            [value for procedure in procedures for value in _values(procedure, "cbc:Description")],
            field_path="procedure.Description",
            unresolved=unresolved,
        )
        procedure_title, procedure_title_flags = _screen_text(procedure_title_raw) if procedure_title_raw else (None, [])
        procedure_description, procedure_description_flags = (
            _screen_text(procedure_description_raw) if procedure_description_raw else (None, [])
        )
    language_code = _single_value(
        root, "./cbc:NoticeLanguageCode", field_path="notice.language", unresolved=unresolved
    )

    source_paths: dict[str, list[str]] = {
        "notice_identity": ["/cn:ContractNotice/ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/eext:EformsExtension/eac:Publication/ebc:NoticePublicationID"],
        "publication_version": ["/cn:ContractNotice/cbc:VersionID"],
        "publication_date": ["/cn:ContractNotice/ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/eext:EformsExtension/eac:Publication/ebc:PublicationDate"],
        "procedure_title": ["/cn:ContractNotice/cac:ProcurementProject/cbc:Name"],
        "procedure_description": ["/cn:ContractNotice/cac:ProcurementProject/cbc:Description"],
    }
    lot_nodes = root.findall("./cac:ProcurementProjectLot", NS)
    if not lot_nodes:
        raise TEDXMLNormalizationError("no_lots_found", "ContractNotice.ProcurementProjectLot")

    lots: list[TEDXMLLot] = []
    seen_lot_ids: set[str] = set()
    for lot_node in lot_nodes:
        lot_id_values = _values(lot_node, "./cbc:ID")
        if len(lot_id_values) != 1:
            raise TEDXMLNormalizationError("missing_or_conflicting_lot_identity", "ProcurementProjectLot.ID")
        lot_id = lot_id_values[0]
        if not LOT_ID_RE.fullmatch(lot_id):
            raise TEDXMLNormalizationError("invalid_lot_identifier", "ProcurementProjectLot.ID")
        if lot_id in seen_lot_ids:
            raise TEDXMLNormalizationError("duplicate_lot_identifier", "ProcurementProjectLot.ID")
        seen_lot_ids.add(lot_id)

        lot_unresolved: list[str] = []
        project = lot_node.find("./cac:ProcurementProject", NS)
        if project is None:
            title = None
            title_flags: list[str] = []
            description = None
            description_flags: list[str] = []
            lot_unresolved.append("lot_project:missing")
        else:
            title_raw = _single_value(
                project, "./cbc:Name", field_path=f"{lot_id}.title", unresolved=lot_unresolved
            )
            description_raw = _single_value(
                project,
                "./cbc:Description",
                field_path=f"{lot_id}.service_description",
                unresolved=lot_unresolved,
            )
            title, title_flags = _screen_text(title_raw) if title_raw else (None, [])
            description, description_flags = _screen_text(description_raw) if description_raw else (None, [])

        cpv_nodes: list[tuple[ET.Element, str]] = []
        if project is not None:
            for relative_path, source_suffix in (
                (
                    "./cac:MainCommodityClassification/cbc:ItemClassificationCode",
                    "cac:ProcurementProject/cac:MainCommodityClassification/cbc:ItemClassificationCode",
                ),
                (
                    "./cac:AdditionalCommodityClassification/cbc:ItemClassificationCode",
                    "cac:ProcurementProject/cac:AdditionalCommodityClassification/cbc:ItemClassificationCode",
                ),
            ):
                cpv_nodes.extend(
                    (node, source_suffix)
                    for node in project.findall(relative_path, NS)
                )
        cpv_codes: list[str] = []
        cpv_paths: list[str] = []
        for cpv_node, cpv_suffix in cpv_nodes:
            cpv_paths.append(_source_path_for_lot(lot_id, cpv_suffix))
            if cpv_node.text and cpv_node.text.strip():
                candidate = cpv_node.text.strip()
                if CPV_RE.fullmatch(candidate):
                    if candidate not in cpv_codes:
                        cpv_codes.append(candidate)
                else:
                    lot_unresolved.append("cpv_code:invalid_format")
        if not cpv_codes:
            lot_unresolved.append("cpv_codes:missing")

        criteria: list[TEDXMLSelectionCriterion] = []
        criterion_nodes = lot_node.findall(
            "./cac:TenderingTerms/ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/"
            "eext:EformsExtension/eac:SelectionCriteria",
            NS,
        )
        criterion_codes: set[str] = set()
        for ordinal, criterion_node in enumerate(criterion_nodes, start=1):
            criterion_unresolved: list[str] = []
            code = _single_value(
                criterion_node,
                "./cbc:TendererRequirementTypeCode",
                field_path=f"{lot_id}.selection_criterion.code",
                unresolved=criterion_unresolved,
            )
            description_node = criterion_node.find("./cbc:Description", NS)
            description_raw = (
                _single_value(
                    criterion_node,
                    "./cbc:Description",
                    field_path=f"{lot_id}.selection_criterion.description",
                    unresolved=criterion_unresolved,
                )
            )
            criterion_description, criterion_screening_flags = (
                _screen_text(description_raw) if description_raw else (None, [])
            )
            if code and code in criterion_codes:
                raise TEDXMLNormalizationError(
                    "duplicate_selection_criterion_code_within_lot",
                    f"{lot_id}.selection_criteria",
                )
            if code:
                criterion_codes.add(code)
            seed = f"{lot_id}|{code or ''}|{criterion_description or ''}|{ordinal}".encode("utf-8")
            criterion_id = f"{lot_id}:{code}" if code else f"{lot_id}:unmapped:{hashlib.sha256(seed).hexdigest()[:12]}"
            criterion_language = (
                _language(description_node.attrib.get("languageID"))
                if description_node is not None
                else _language(language_code)
            )
            path = _criterion_path(lot_id, code, ordinal)
            criteria.append(
                TEDXMLSelectionCriterion(
                    criterion_id=criterion_id,
                    code=code,
                    description=criterion_description,
                    language=criterion_language,
                    source_path=path,
                    screening_flags=criterion_screening_flags,
                    unresolved_fields=criterion_unresolved,
                )
            )
            lot_unresolved.extend(f"selection_criteria.{item}" for item in criterion_unresolved)
        if not criterion_nodes:
            lot_unresolved.append("selection_criteria:missing")

        deadline = _deadline_observation(lot_node, lot_id)
        lot_unresolved.extend(deadline.unresolved_fields)
        lot_paths = {
            "lot_id": [_source_path_for_lot(lot_id, "cbc:ID")],
            "title": [_source_path_for_lot(lot_id, "cac:ProcurementProject/cbc:Name")],
            "service_description": [_source_path_for_lot(lot_id, "cac:ProcurementProject/cbc:Description")],
            "cpv_codes": cpv_paths,
            "selection_criteria": [item.source_path for item in criteria],
            "submission_deadline": deadline.source_paths,
        }
        lots.append(
            TEDXMLLot(
                lot_id=lot_id,
                title=title,
                title_screening_flags=title_flags,
                service_description=description,
                service_description_screening_flags=description_flags,
                cpv_codes=cpv_codes,
                selection_criteria=criteria,
                submission_deadline=deadline,
                source_paths=lot_paths,
                unresolved_fields=sorted(set(lot_unresolved)),
            )
        )

    source_id = f"TEDXML-{notice_id}-V{publication_version}"
    return TEDXMLNotice(
        notice_id=notice_id,
        original_publication_id=original_publication_id,
        publication_version=publication_version,
        publication_date_observation=publication_date,
        procedure_title=procedure_title,
        procedure_title_screening_flags=procedure_title_flags,
        procedure_description=procedure_description,
        procedure_description_screening_flags=procedure_description_flags,
        language=_language(language_code),
        lots=lots,
        source_url=EXPECTED_XML_SOURCE_URL.format(notice_id=notice_id),
        source_id=source_id,
        source_fingerprint_sha256=hashlib.sha256(raw).hexdigest(),
        source_paths=source_paths,
        unresolved_fields=sorted(set(unresolved)),
    )


def project_selected_lot(
    notice: TEDXMLNotice,
    lot_id: str,
    *,
    retrieved_at: datetime | None = None,
) -> TEDXMLLotProjection:
    """Project one explicit lot into Tender; no procedure-wide scope is added."""

    if retrieved_at is not None and (
        retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None
    ):
        raise TEDXMLNormalizationError("retrieval_timestamp_requires_timezone", "retrieved_at")

    matches = [item for item in notice.lots if item.lot_id == lot_id]
    if len(matches) != 1:
        raise TEDXMLNormalizationError("unknown_or_ambiguous_lot_id", "selected_lot_id")
    lot = matches[0]
    if not lot.title or not lot.title.strip():
        raise TEDXMLNormalizationError("selected_lot_title_unresolved", f"{lot_id}.title")

    confirmed = LotApplicability(
        status=LotApplicabilityStatus.CONFIRMED,
        lot_id=lot.lot_id,
        note="Source XML nests this excerpt or deadline under the selected ProcurementProjectLot ID.",
    )
    missing: list[str] = []
    available: list[str] = ["notice_id", "publication_version", "selected_lot_id", "lot_title"]
    excerpts: list[TenderSourceExcerpt] = []

    def excerpt(
        *,
        suffix: str,
        text: str,
        language: str,
        locator: str,
        available_field: str,
        screening_flags: list[str],
    ) -> None:
        coverage = SourceCoverage(
            status=CoverageStatus.PARTIAL,
            available_fields=[available_field],
            missing_fields=["referenced_procurement_document_details"],
            not_reviewed_sections=["referenced procurement documents"],
            note="Allowlisted XML text only; referenced procurement documents remain unreviewed.",
        )
        excerpts.append(
            TenderSourceExcerpt(
                excerpt_id=f"{notice.source_id}-{lot.lot_id}-{suffix}",
                text=text,
                language=language,
                provenance=Provenance(
                    source_kind=SourceKind.TENDER_SOURCE,
                    source_id=notice.source_id,
                    locator=locator,
                ),
                coverage=coverage,
                requirement_lot_applicability=confirmed,
                transmission_status="not_reviewed",
                screening_flags=screening_flags,
            )
        )

    if lot.service_description:
        available.append("lot_service_description")
        excerpt(
            suffix="SCOPE",
            text=lot.service_description,
            language=notice.language,
            locator=lot.source_paths["service_description"][0],
            available_field="lot_service_description",
                screening_flags=lot.service_description_screening_flags,
        )
    else:
        missing.append("lot_service_description")

    if lot.cpv_codes:
        available.append("lot_cpv_codes")
    else:
        missing.append("lot_cpv_codes")

    if lot.selection_criteria:
        available.append("lot_selection_criteria")
        for criterion in lot.selection_criteria:
            if not criterion.description:
                missing.append(f"selection_criterion:{criterion.criterion_id}:description")
                continue
            excerpt(
                suffix=f"CRIT-{criterion.code or criterion.criterion_id.rsplit(':', 1)[-1]}",
                text=criterion.description,
                language=criterion.language,
                locator=criterion.source_path,
                available_field=f"selection_criterion:{criterion.code or 'unmapped'}",
                screening_flags=criterion.screening_flags,
            )
    else:
        missing.append("lot_selection_criteria")

    deadline_info = lot.submission_deadline.value
    if deadline_info.precision == DeadlinePrecision.DATE_TIME:
        available.append("lot_submission_deadline")
    else:
        missing.append("lot_submission_deadline")

    available = sorted(set(available))
    missing = sorted(set(missing + ["referenced_procurement_document_details"]))
    coverage = SourceCoverage(
        status=CoverageStatus.PARTIAL,
        available_fields=available,
        missing_fields=missing,
        not_reviewed_sections=["referenced procurement documents"],
        note=(
            "Selected-lot XML fields are preserved. Procurement-document content, detailed personnel "
            "qualifications, and insurance thresholds are not present in this projection."
        ),
    )
    if not excerpts:
        raise TEDXMLNormalizationError("selected_lot_has_no_projectable_excerpts", lot_id)

    tender = Tender(
        tender_id=f"TENDER-{notice.notice_id}-{lot.lot_id}-V{notice.publication_version}",
        notice_id=notice.notice_id,
        title=lot.title,
        source_excerpts=excerpts,
        source_coverage=coverage,
        lot_applicability=confirmed,
        submission_deadline=deadline_info,
        retrieval=(
            TenderRetrievalMetadata(source_mode="live", retrieved_at=retrieved_at)
            if retrieved_at is not None else None
        ),
        source_identity=TenderSourceIdentity(
            source_id=notice.source_id,
            source_url=notice.source_url,
            publication_version=notice.publication_version,
            source_fingerprint_sha256=notice.source_fingerprint_sha256,
            selected_lot_id=lot.lot_id,
            retrieved_at=retrieved_at,
        ),
        submission_deadline_source_paths=list(lot.submission_deadline.source_paths),
    )
    return TEDXMLLotProjection(
        notice_id=notice.notice_id,
        publication_version=notice.publication_version,
        procedure_context={
            "title": notice.procedure_title,
            "description": notice.procedure_description,
        },
        procedure_context_screening_flags=sorted(
            set(notice.procedure_title_screening_flags + notice.procedure_description_screening_flags)
        ),
        selected_lot=lot,
        source_url=notice.source_url,
        source_id=notice.source_id,
        source_fingerprint_sha256=notice.source_fingerprint_sha256,
        source_coverage=coverage,
        transmission_review_status="pending_separate_review",
        tender=tender,
    )


def verify_selected_lot_projection_source(
    xml_data: bytes | str,
    projection: TEDXMLLotProjection,
) -> None:
    """Fail closed unless every projected source locator resolves in this XML.

    This checks the actual source tree and the adapter's own normalized
    projection. It never logs or returns raw XML text.
    """

    notice = normalize_ted_xml(
        xml_data,
        expected_notice_id=projection.notice_id,
        expected_publication_version=projection.publication_version,
    )
    if (
        notice.source_fingerprint_sha256 != projection.source_fingerprint_sha256
        or notice.source_id != projection.source_id
        or notice.source_url != projection.source_url
    ):
        raise TEDXMLNormalizationError("projection_source_identity_mismatch", "source_identity")
    if projection.tender.notice_id != notice.notice_id or projection.tender.title != projection.selected_lot.title:
        raise TEDXMLNormalizationError("projection_tender_identity_mismatch", "tender")
    if projection.tender.source_identity is None:
        raise TEDXMLNormalizationError("projection_source_identity_missing", "tender.source_identity")
    identity = projection.tender.source_identity
    if (
        identity.source_id != notice.source_id
        or identity.source_url != notice.source_url
        or identity.publication_version != notice.publication_version
        or identity.source_fingerprint_sha256 != notice.source_fingerprint_sha256
        or identity.selected_lot_id != projection.selected_lot.lot_id
    ):
        raise TEDXMLNormalizationError("projection_source_identity_mismatch", "tender.source_identity")

    lot_path = f"./cac:ProcurementProjectLot[cbc:ID='{projection.selected_lot.lot_id}']"
    try:
        root = ET.fromstring(xml_data.encode("utf-8") if isinstance(xml_data, str) else bytes(xml_data))
        lot_nodes = root.findall(lot_path, NS)
    except (ET.ParseError, TypeError, ValueError):
        raise TEDXMLNormalizationError("malformed_xml", "document") from None
    if len(lot_nodes) != 1:
        raise TEDXMLNormalizationError("selected_lot_source_not_unique", "selected_lot_id")

    expected = project_selected_lot(notice, projection.selected_lot.lot_id)
    if (
        projection.selected_lot.model_dump(mode="json") != expected.selected_lot.model_dump(mode="json")
        or projection.tender.source_excerpts != expected.tender.source_excerpts
        or projection.tender.source_coverage != expected.tender.source_coverage
        or projection.tender.submission_deadline != expected.tender.submission_deadline
        or projection.tender.submission_deadline_source_paths != expected.tender.submission_deadline_source_paths
        or projection.tender.lot_applicability != expected.tender.lot_applicability
        or projection.tender.title != expected.tender.title
    ):
        raise TEDXMLNormalizationError("projection_content_differs_from_xml", "tender")

    for excerpt in projection.tender.source_excerpts:
        locator = excerpt.provenance.locator
        prefix = "/cn:ContractNotice"
        if not locator or not locator.startswith(prefix + "/cac:ProcurementProjectLot["):
            raise TEDXMLNormalizationError("source_locator_not_lot_scoped", "tender.source_excerpts.provenance.locator")
        if f"[cbc:ID='{projection.selected_lot.lot_id}']" not in locator:
            raise TEDXMLNormalizationError("source_locator_lot_mismatch", "tender.source_excerpts.provenance.locator")
        query = "." + locator[len(prefix):]
        matches = root.findall(query, NS)
        source_text = re.sub(r"\s+", " ", (matches[0].text or "")).strip() if len(matches) == 1 else None
        excerpt_text = re.sub(r"\s+", " ", excerpt.text).strip()
        if len(matches) != 1 or source_text != excerpt_text:
            raise TEDXMLNormalizationError("source_locator_text_mismatch", "tender.source_excerpts.provenance.locator")
        if excerpt.screening_flags:
            raise TEDXMLNormalizationError("source_excerpt_requires_manual_screening", excerpt.excerpt_id)

    if projection.tender.submission_deadline_source_paths != projection.selected_lot.submission_deadline.source_paths:
        raise TEDXMLNormalizationError("deadline_source_paths_mismatch", "submission_deadline_source_paths")
    observed_by_path = {
        f"/cn:ContractNotice/cac:ProcurementProjectLot[cbc:ID='{projection.selected_lot.lot_id}']/cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/cbc:EndDate": projection.selected_lot.submission_deadline.end_date_observations,
        f"/cn:ContractNotice/cac:ProcurementProjectLot[cbc:ID='{projection.selected_lot.lot_id}']/cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/cbc:EndTime": projection.selected_lot.submission_deadline.end_time_observations,
    }
    for locator, expected_values in observed_by_path.items():
        query = "." + locator[len("/cn:ContractNotice"):]
        nodes = root.findall(query, NS)
        actual_values = [(node.text or "").strip() for node in nodes if node.text and node.text.strip()]
        if actual_values != expected_values:
            raise TEDXMLNormalizationError("deadline_source_observation_mismatch", "submission_deadline_source_paths")
