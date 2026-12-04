"""Deterministic context boundaries for semantic assessment cases."""

from __future__ import annotations

import re
import unicodedata

from ..models import EvidenceLevel, InformationState, MVPWorkspace, Requirement, RequirementKind


_REFERENCE_TERMS = re.compile(
    r"\breferences?\b|\breferenz(?:en|projekt(?:e|en)?)?\b", re.IGNORECASE
)
_COMPARABLE_PROJECT_TERMS = re.compile(
    r"\b(?:comparable|vergleichbar(?:e|en|er|es)?)\b[^.!?]{0,100}\b(?:projects?|projekte?|vorhaben)\b|"
    r"\b(?:projects?|projekte?|vorhaben)\b[^.!?]{0,100}\b(?:comparable|vergleichbar(?:e|en|er|es)?)\b",
    re.IGNORECASE,
)
_OPERATIONAL_TERMS = re.compile(
    r"\b(?:staffing|team size|team count|on[- ]call|24\s*(?:[/x-]\s*7|[- ]hour)|"
    r"support hours|response time|service level|sla|rota|continuous coverage|"
    r"bereitschaft|rufbereitschaft|supportzeiten|reaktionszeit|leistungszeit|teamgroesse|teamumfang)\b",
    re.IGNORECASE,
)
_QUANTIFIED_SERVICE_SCOPE = re.compile(
    r"\b(?P<count>\d+|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"ein|eine|einen|einem|einer|zwei|drei|vier|fuenf|sechs|sieben|acht|neun|zehn)\s+"
    r"(?:[a-z-]+\s+){0,3}(?P<unit>web[- ]?anwendungen?|applications?|systems?|platforms?|users?|sites?|locations?|"
    r"databases?|workloads?|environments?|devices?|transactions?|anwendungen?|systeme?|plattformen?|"
    r"nutzer|benutzer|standorte?|datenbanken?|umgebungen?|geraete|transaktionen?)\b",
    re.IGNORECASE,
)

_FORMAL_TOPIC_ALIASES = {
    "insurance": {"insurance", "liability", "haftpflicht", "versicherung", "coverage", "deckung", "policy"},
    "certification": {"certification", "certificate", "zertifizierung", "zertifikat", "iso"},
    "registration": {"registration", "register", "registrierung", "handelsregister"},
    "financial": {"financial", "finance", "revenue", "turnover", "umsatz", "financials"},
    "tax": {"tax", "taxes", "steuer", "steuerlich"},
}
_FORMAL_STOP_WORDS = {
    "a", "an", "the", "of", "for", "to", "and", "or", "must", "shall", "have",
    "has", "hold", "provide", "submit", "valid", "current", "minimum", "required",
    "company", "supplier", "bidder", "formal", "evidence", "record", "proof",
    "ein", "eine", "einer", "eines", "der", "die", "das", "und", "oder", "muss",
    "soll", "haben", "hat", "gueltig", "aktuell", "mindestens", "erforderlich",
}


def _formal_topics(value: str) -> set[str]:
    folded = _fold_terms(value)
    tokens = set(re.findall(r"[a-z0-9]+", folded)) - _FORMAL_STOP_WORDS
    topics = set(tokens)
    for topic, aliases in _FORMAL_TOPIC_ALIASES.items():
        if any(alias == token or (len(alias) >= 6 and alias in token) for token in tokens for alias in aliases):
            topics.add(topic)
    return topics
def _fold_terms(value: str) -> str:
    value = value.casefold().translate(str.maketrans({
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
    }))
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _technical_assertions_for_requirement(
    workspace: MVPWorkspace,
    source_text: str,
) -> set[str]:
    """Select structured technical/service assertions by specific concept overlap."""
    stop = {
        "document", "documented", "experience", "prior", "previous", "evidence",
        "supplier", "provider", "company", "requirement", "required", "must",
        "shall", "years", "year", "demonstrate", "demonstrated", "provide",
    }
    source_tokens = set(re.findall(r"[a-z0-9]+", _fold_terms(source_text.replace("_", " ")))) - stop
    if "systemintegration" in source_tokens:
        source_tokens.update({"system", "integration"})
    if "systems integration" in _fold_terms(source_text):
        source_tokens.update({"system", "integration"})
    if not source_tokens:
        return set()

    matches: set[str] = set()
    for assertion in workspace.assertions:
        if not assertion.subject_key.casefold().startswith("service."):
            continue
        subject_tokens = set(re.findall(
            r"[a-z0-9]+",
            _fold_terms(f"{assertion.subject_key} {assertion.statement}".replace("_", " ")),
        )) - stop
        overlap = source_tokens & subject_tokens
        if any(len(token) >= 5 for token in overlap) or len(overlap) >= 2:
            matches.add(assertion.assertion_id)
    return matches


def _reference_terms_present(value: str) -> bool:
    folded = unicodedata.normalize("NFKC", value).casefold()
    return bool(_REFERENCE_TERMS.search(folded) or _COMPARABLE_PROJECT_TERMS.search(folded))


def reference_group_source_ids(workspace: MVPWorkspace) -> set[str]:
    """Find source excerpts containing an explicit reference selection criterion."""
    return {
        source_id
        for requirement in workspace.requirements
        if requirement.kind == RequirementKind.SELECTION_CRITERION
        and _reference_terms_present(" ".join([
            requirement.statement, *(quote.quote for quote in requirement.source_quotes)
        ]))
        for source_id in requirement.source_excerpt_ids
    }


def is_reference_record_requirement(
    requirement: Requirement,
    workspace: MVPWorkspace | None = None,
) -> bool:
    """Include independently extracted subconditions structurally tied to a reference criterion."""
    direct = requirement.kind in {
        RequirementKind.SELECTION_CRITERION,
        RequirementKind.SUBMISSION_CONDITION,
    } and _reference_terms_present(
        " ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)])
    )
    if direct:
        return True
    if workspace is None or requirement.kind != RequirementKind.SELECTION_CRITERION:
        return False
    overlap = set(requirement.source_excerpt_ids) & reference_group_source_ids(workspace)
    if not overlap:
        return False
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    # When the source supplies a reference-specific heading, only clauses under
    # that heading join the group. For flat export text, shared source provenance
    # is the available structural relationship and remains explicit.
    for quote in requirement.source_quotes:
        excerpt = excerpts.get(quote.source_excerpt_id)
        if excerpt is None or quote.source_excerpt_id not in overlap:
            continue
        from .source_units import heading_context_for_quote

        headings = heading_context_for_quote(excerpt.text, quote.quote)
        reference_headings = [heading for heading in headings if _reference_terms_present(heading)]
        has_reference_heading = any(
            _reference_terms_present(line.rstrip(": "))
            for line in excerpt.text.splitlines()
            if line.strip().endswith(":")
        )
        if reference_headings or not has_reference_heading:
            return True
    return False


def requires_explicit_capacity_evidence(requirement: Requirement) -> bool:
    """A quantified service scope needs company capacity information to support delivery capability."""
    # A procedure-wide estimate or an unmapped lot-level quantity is context,
    # not a tender-specific capacity demand for the selected work.
    return requirement.kind == RequirementKind.SERVICE_SCOPE and requirement.lot_applicability.status.value == "confirmed" and bool(
        _QUANTIFIED_SERVICE_SCOPE.search(
            _fold_terms(" ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)]))
        )
    )


def is_explicit_declaration_submission(requirement: Requirement) -> bool:
    """Identify source-grounded submission obligations for formal declarations or records."""
    if requirement.kind != RequirementKind.SUBMISSION_CONDITION:
        return False
    source = _fold_terms(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
    ]))
    declaration = bool(re.search(
        r"\b(?:eigenerklar\w*|declaration\w*|self[- ]declaration\w*|erklar\w*|nachweis\w*|proof)\b",
        source,
    ))
    personnel_qualification_record = bool(
        re.search(
            r"\b(?:personnel|personal|staff|employee|mitarbeiter)\w{0,24}qualif\w*\b",
            source,
        )
        or (
            re.search(r"\b(?:personnel|personal|staff|employee|mitarbeiter)\w*", source)
            and re.search(r"\b(?:qualif\w*|berufserfahrung|professional experience)\b", source)
        )
    )
    insurance_record = bool(
        re.search(r"\b(?:insurance|versicherung|liability|haftpflicht)\b", source)
    )
    submission = bool(re.search(
        r"\b(?:submit|provide|attach|with the tender|tender submission|"
        r"einzureichen|uebermitteln|vorzulegen|abzugeben|mit angebotsabgabe)\b",
        source,
    ))
    return (declaration or personnel_qualification_record or insurance_record) and submission


def service_readiness_assertion_ids(
    workspace: MVPWorkspace,
    requirement: Requirement,
) -> list[str]:
    """Select one existing tender-specific readiness assertion for a service scope."""
    if requirement.kind != RequirementKind.SERVICE_SCOPE:
        return []
    subject = (
        "service.tender_specific.delivery_capacity"
        if requires_explicit_capacity_evidence(requirement)
        else "delivery.tender_specific_resource_allocation"
    )
    matches = [
        item.assertion_id for item in workspace.assertions
        if item.subject_key.casefold() == subject
    ]
    # A scoped response may be a second assertion with the same subject key.
    # Include it alongside the original gap so reassessment can see the new
    # self-reported observation without replacing or verifying the old record.
    return matches


def has_documented_service_readiness(
    workspace: MVPWorkspace,
    requirement: Requirement,
) -> bool:
    """Require documented tender-specific readiness, not a general service catalogue entry."""
    assertion_ids = service_readiness_assertion_ids(workspace, requirement)
    if not assertion_ids:
        return False
    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    for assertion_id in assertion_ids:
        assertion = assertions[assertion_id]
        records = [evidence.get(item) for item in assertion.evidence_ids]
        if (
            assertion.fact.state == InformationState.PRESENT
            and assertion.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            and records
            and all(
                item is not None
                and item.kind.value == "company_document"
                and item.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
                for item in records
            )
        ):
            return True
    return False


def unresolved_service_readiness_assertion_ids(
    workspace: MVPWorkspace,
    requirement: Requirement,
) -> list[str]:
    """Return a missing or insufficiently documented tender-specific readiness fact."""
    if has_documented_service_readiness(workspace, requirement):
        return []
    return service_readiness_assertion_ids(workspace, requirement)


def declaration_gap_assertion_ids(
    workspace: MVPWorkspace,
    requirement: Requirement,
) -> list[str]:
    """Return only the generic or requirement-scoped declaration readiness gaps."""
    if not is_explicit_declaration_submission(requirement):
        return []
    scoped_subject = (
        "formal.tender_specific_declaration_response."
        + requirement.requirement_id.casefold()
    )
    return [
        item.assertion_id for item in workspace.assertions
        if (
            item.subject_key.casefold() == "formal.tender_specific_declarations"
            or item.subject_key.casefold() == scoped_subject
        )
        and (
            item.fact.state in {
                InformationState.MISSING,
                InformationState.UNKNOWN,
                InformationState.CONTRADICTORY,
            }
            or (
                item.fact.state == InformationState.PRESENT
                and item.evidence_level == EvidenceLevel.SELF_REPORTED
            )
        )
    ]


_SERVICE_SCOPE_TERMS = {
    "SERVICE-CUSTOM-SOFTWARE": ("custom software", "business application", "software development", "backend", "frontend"),
    "SERVICE-WEB-MAINTENANCE": ("maintenance", "wartung", "database-backed", "database maintenance", "incident"),
    "SERVICE-SYSTEM-INTEGRATION": ("integration", "schnittstelle", "interfaces", "erp", "data mapping"),
    "SERVICE-MOBILE-APPLICATIONS": (
        "mobile application", "mobile app", "android", "kotlin", "web portal",
        "mobile anwendung", "mobile applikation", "app-entwicklung", "appentwicklung",
        "entwicklung mobiler apps", "entwicklung von apps",
    ),
}
_SERVICE_REFERENCE_TAGS = {
    "SERVICE-CUSTOM-SOFTWARE": {
        "web_applications", "business_applications", "custom_software", "software_development",
    },
    "SERVICE-WEB-MAINTENANCE": {
        "database_maintenance", "application_support", "software_maintenance", "web_applications",
    },
    "SERVICE-SYSTEM-INTEGRATION": {
        "system_integration", "database_integration", "interfaces", "integration",
    },
    "SERVICE-MOBILE-APPLICATIONS": {"mobile_applications"},
}
_COUNT_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "ein": 1, "eine": 1, "einen": 1, "zwei": 2, "drei": 3,
    "vier": 4, "funf": 5, "sechs": 6, "sieben": 7, "acht": 8,
    "neun": 9, "zehn": 10,
}


def _capacity_unit_key(value: str) -> str:
    normalized = _fold_terms(value).replace("_", " ").strip()
    compact = normalized.replace("-", "").replace(" ", "")
    if compact in {"application", "applications", "anwendung", "anwendungen", "webanwendung", "webanwendungen"}:
        return "application"
    if compact in {"system", "systems", "systeme", "systemen"}:
        return "system"
    if compact in {"platform", "platforms", "plattform", "plattformen"}:
        return "platform"
    if compact in {"user", "users", "nutzer", "benutzer"}:
        return "user"
    if compact in {"site", "sites", "standort", "standorte"}:
        return "site"
    if compact in {"location", "locations", "ort", "orte"}:
        return "location"
    if compact in {"database", "databases", "datenbank", "datenbanken"}:
        return "database"
    if compact in {"workload", "workloads"}:
        return "workload"
    if compact in {"environment", "environments", "umgebung", "umgebungen"}:
        return "environment"
    if compact in {"device", "devices", "geraet", "geraete"}:
        return "device"
    if compact in {"transaction", "transactions", "transaktion", "transaktionen"}:
        return "transaction"
    return compact


def service_ids_for_requirement(workspace: MVPWorkspace, requirement: Requirement) -> set[str]:
    source = _fold_terms(" ".join([requirement.statement, *(q.quote for q in requirement.source_quotes)]))
    return {
        service.service_id
        for service in workspace.company.services
        if any(_fold_terms(term) in source for term in _SERVICE_SCOPE_TERMS.get(service.service_id, ()))
    }


def is_historical_turnover_reporting(requirement: Requirement) -> bool:
    """Recognize multi-year turnover reporting periods, not numeric thresholds."""
    source = _fold_terms(" ".join([requirement.statement, *(q.quote for q in requirement.source_quotes)]))
    return is_historical_turnover_reporting_text(source)


def is_historical_turnover_reporting_text(source: str) -> bool:
    source = _fold_terms(source)
    has_turnover = bool(re.search(r"\b(?:turnover|revenue|annual sales|umsatz)\b", source))
    has_period = bool(re.search(
        r"\b(?:last|past|previous|preceding|vergangenen|vorangegangenen|letzten)\b[^.!?]{0,100}"
        r"\b(?:financial|fiscal|accounting|calendar)?\s*(?:years?|jahre|jahren)\b|"
        r"\b(?:financial|fiscal|accounting|calendar)\s+years?\b[^.!?]{0,100}"
        r"\b(?:last|past|previous|preceding|vergangenen|vorangegangenen|letzten)\b",
        source,
    ))
    return has_turnover and has_period


def is_historical_workforce_reporting(requirement: Requirement) -> bool:
    """Recognize historical average/workforce reporting without inferring a threshold."""
    source = _fold_terms(" ".join([requirement.statement, *(q.quote for q in requirement.source_quotes)]))
    return is_historical_workforce_reporting_text(source)


def is_historical_workforce_reporting_text(source: str) -> bool:
    source = _fold_terms(source)
    has_workforce = bool(re.search(
        r"\b(?:employees?|workforce|staff|staff count|headcount|personnel|mitarbeiter\w*|beschaeftigte|personalbestand)\b",
        source,
    ))
    has_average_or_group = bool(re.search(
        r"\b(?:average|mean|durchschnitt\w*|occupational group|professional group|by occupation|nach berufsgruppen|berufsgruppe)\b",
        source,
    ))
    has_period = bool(re.search(
        r"\b(?:last|past|previous|preceding|vergangenen|vorangegangenen|letzten)\b[^.!?]{0,100}"
        r"\b(?:calendar|financial|fiscal)?\s*(?:years?|jahre|jahren)\b",
        source,
    ))
    return has_workforce and has_average_or_group and has_period


def is_historical_reporting_text(source: str) -> bool:
    return (
        is_historical_turnover_reporting_text(source)
        or is_historical_workforce_reporting_text(source)
    )


def is_subcontracting_information_requirement(requirement: Requirement) -> bool:
    source = _fold_terms(" ".join([requirement.statement, *(q.quote for q in requirement.source_quotes)]))
    return bool(re.search(r"\b(?:subcontract\w*|unterauftrag\w*)\b", source))


def historical_reporting_gap_assertion_ids(workspace: MVPWorkspace, requirement: Requirement) -> list[str]:
    """Return explicit V2 records for historical information not in current totals."""
    targets: dict[str, bool] = {}
    if is_historical_turnover_reporting(requirement):
        # The clause may ask for reported figures without expressly requiring
        # documentary proof. A response can inform assessment as self-reported;
        # it never becomes verified evidence.
        targets["company.multiyear_revenue_evidence"] = False
    if is_historical_workforce_reporting(requirement):
        targets["company.historical_workforce_by_occupation"] = False
    if is_subcontracting_information_requirement(requirement):
        targets["company.proposed_subcontracting_plan"] = False
    gap_ids: list[str] = []
    for subject, documentary_required in targets.items():
        matches = [
            item for item in workspace.assertions
            if item.subject_key.casefold() == subject
            or item.subject_key.casefold().startswith(subject + ".partial_response")
        ]
        base_matches = [item for item in matches if item.subject_key.casefold() == subject]
        contradictory = [item for item in base_matches if item.fact.state == InformationState.CONTRADICTORY]
        present_values = {
            repr(item.fact.value)
            for item in base_matches
            if item.fact.state == InformationState.PRESENT
        }
        if contradictory or len(present_values) > 1:
            gap_ids.extend(
                item.assertion_id for item in base_matches
                if item.fact.state in {
                    InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY,
                }
            )
            if not any(item.fact.state in {InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY} for item in base_matches):
                gap_ids.extend(item.assertion_id for item in base_matches if item.fact.state == InformationState.PRESENT)
            continue
        adequate_present = any(
            item.fact.state == InformationState.PRESENT
            and (not documentary_required or item.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED})
            for item in base_matches
        )
        if adequate_present:
            continue
        gap_ids.extend(
            item.assertion_id for item in base_matches
            if item.fact.state in {
                InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY,
            }
            or (documentary_required and item.fact.state == InformationState.PRESENT
                and item.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED})
        )
    return gap_ids


def service_reference_candidates(workspace: MVPWorkspace, requirement: Requirement) -> set[str]:
    """Select inventory candidates by structured service tags; no eligibility meaning."""
    relevant_services = service_ids_for_requirement(workspace, requirement)
    tags = set().union(*(_SERVICE_REFERENCE_TAGS.get(item, set()) for item in relevant_services)) if relevant_services else set()
    return {
        project.project_id for project in workspace.reference_inventory.projects
        if tags.intersection(tag.casefold() for tag in project.service_tags)
    }


def service_capacity_records_for_requirement(workspace: MVPWorkspace, requirement: Requirement) -> list[object]:
    """Return capacity records matching the requirement's service, unit and period."""
    relevant_services = service_ids_for_requirement(workspace, requirement)
    if len(relevant_services) != 1:
        return []
    source = _fold_terms(" ".join([requirement.statement, *(q.quote for q in requirement.source_quotes)]))
    match = _QUANTIFIED_SERVICE_SCOPE.search(source)
    if not match:
        return []
    span = match.group(0)
    number_match = re.search(r"\b\d+\b", span)
    requested = int(number_match.group(0)) if number_match else next(
        (_COUNT_WORDS[token] for token in re.findall(r"[a-z0-9]+", span) if token in _COUNT_WORDS),
        None,
    )
    if requested is None:
        return []
    unit = _capacity_unit_key(match.group("unit"))
    frequency = next((item for item in ("monthly", "per month", "monatlich", "annually", "per year", "jaehrlich") if item in source), None)
    compatible = []
    for record in workspace.capacity_records:
        if record.service_id not in relevant_services:
            continue
        record_unit_text = _fold_terms(record.unit).replace("_", " ")
        record_unit = _capacity_unit_key(record.unit.split(" per ", maxsplit=1)[0])
        if unit != record_unit:
            continue
        if frequency and not any(alias in record_unit_text for alias in {
            "monthly": ("monthly", "per month", "monatlich"),
            "per month": ("monthly", "per month", "monatlich"),
            "monatlich": ("monthly", "per month", "monatlich"),
            "annually": ("annually", "per year", "jaehrlich"),
            "per year": ("annually", "per year", "jaehrlich"),
            "jaehrlich": ("annually", "per year", "jaehrlich"),
        }[frequency]):
            continue
        reference_date = workspace.assessment_reference_date
        if reference_date is None or not (record.period_start <= reference_date <= record.period_end):
            continue
        compatible.append(record)
    return compatible


def has_documented_service_capacity(workspace: MVPWorkspace, requirement: Requirement) -> bool:
    """Require compatible service, volume, unit, period and documented evidence."""
    source = _fold_terms(" ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)]))
    match = _QUANTIFIED_SERVICE_SCOPE.search(source)
    if not match:
        return False
    span = match.group(0)
    number_match = re.search(r"\b\d+\b", span)
    requested = int(number_match.group(0)) if number_match else next(
        (_COUNT_WORDS[token] for token in re.findall(r"[a-z0-9]+", span) if token in _COUNT_WORDS),
        None,
    )
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    return requested is not None and any(
        record.available_quantity >= requested
        and record.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
        and all(
            item in evidence and evidence[item].evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            for item in record.evidence_ids
        )
        for record in service_capacity_records_for_requirement(workspace, requirement)
    )


def semantic_candidate_ids(
    workspace: MVPWorkspace,
    requirement: Requirement,
) -> tuple[set[str], set[str]]:
    """Return company/reference IDs allowed in this requirement's model context."""
    source_text = " ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)])
    if is_reference_record_requirement(requirement, workspace):
        return set(), {item.project_id for item in workspace.reference_inventory.projects}

    if requirement.kind == RequirementKind.SERVICE_SCOPE:
        relevant_services = service_ids_for_requirement(workspace, requirement)
        assertion_ids = {
            assertion_id for service in workspace.company.services
            if service.service_id in relevant_services for assertion_id in service.assertion_ids
        }
        assertion_ids.update(_technical_assertions_for_requirement(workspace, source_text))
        assertion_ids.update(service_readiness_assertion_ids(workspace, requirement))
        # This legacy V1 record is a general information gap, not a threshold.
        # It may inform delivery readiness even when lot applicability is not
        # established; downstream checks must not treat its value as a pass.
        assertion_ids.update(
            item.assertion_id for item in workspace.assertions
            if item.subject_key.casefold() == "service.quantified_scope_capacity"
        )
        if requires_explicit_capacity_evidence(requirement):
            if not has_documented_service_capacity(workspace, requirement):
                assertion_ids.update(
                    item.assertion_id for item in workspace.assertions
                    if "capacity" in item.subject_key.casefold()
                    and item.subject_key.casefold().startswith(("service.", "delivery."))
                )
        if re.search(r"\b(?:employees?|headcount|staff count|besch[a-z]*ftigte|personalbestand)\b", _fold_terms(source_text)):
            assertion_ids.update(
                item.assertion_id for item in workspace.assertions
                if item.subject_key.casefold() in {"company.employee_count", "company.workforce.function.application_maintenance_support_employees"}
            )
        if _OPERATIONAL_TERMS.search(_fold_terms(" ".join([requirement.statement, *(q.quote for q in requirement.source_quotes)]))):
            assertion_ids.update(
                item.assertion_id for item in workspace.assertions
                if item.subject_key.casefold().startswith("delivery.")
            )
        # Service-scope reference examples are provided through a separate
        # informational channel. They are never formal submitted references or
        # proof of the company's tender-specific delivery readiness.
        return assertion_ids, service_reference_candidates(workspace, requirement)

    if _OPERATIONAL_TERMS.search(_fold_terms(source_text)):
        return {
            item.assertion_id for item in workspace.assertions
            if item.subject_key.casefold().startswith("delivery.")
        }, set()

    if requirement.kind in {
        RequirementKind.ELIGIBILITY,
        RequirementKind.SELECTION_CRITERION,
        RequirementKind.SUBMISSION_CONDITION,
    }:
        # Keep formal records scoped by topic, while allowing specific technical
        # service assertions to evidence formal experience criteria.
        requirement_topics = _formal_topics(source_text)
        declaration_response_prefix = "formal.tender_specific_declaration_response."
        formal_assertions = {
            item.assertion_id for item in workspace.assertions
            if item.subject_key.casefold().startswith("formal.")
            and not item.subject_key.casefold().startswith(declaration_response_prefix)
            and bool(requirement_topics & _formal_topics(item.subject_key))
        }
        if is_explicit_declaration_submission(requirement):
            declaration_gap_ids = set(declaration_gap_assertion_ids(workspace, requirement))
            scoped_declaration_response = declaration_response_prefix + requirement.requirement_id.casefold()
            formal_assertions.update(
                item.assertion_id for item in workspace.assertions
                if item.subject_key.casefold() == "formal.tender_specific_declarations"
                or item.assertion_id in declaration_gap_ids
                or item.subject_key.casefold() == scoped_declaration_response
            )
        normalized = _fold_terms(source_text)
        company_subjects: set[str] = set()
        if re.search(r"\b(?:annual revenue|yearly revenue|turnover|jahresumsatz|umsatz pro jahr)\b", normalized):
            company_subjects.add("company.annual_revenue_eur")
            if re.search(r"\b20\d{2}\b", normalized):
                company_subjects.add("company.annual_revenue_reference_year")
        if re.search(r"\b(?:employee count|number of employees|headcount|total employees|employees?|mitarbeiterzahl|besch[a-z]*ftigte insgesamt)\b", normalized):
            company_subjects.add("company.employee_count")
        company_assertions = {
            item.assertion_id for item in workspace.assertions
            if item.subject_key in company_subjects
        }
        formal_assertions.update(historical_reporting_gap_assertion_ids(workspace, requirement))
        historical_subjects = set()
        if is_historical_turnover_reporting(requirement):
            historical_subjects.add("company.multiyear_revenue_evidence")
        if is_historical_workforce_reporting(requirement):
            historical_subjects.add("company.historical_workforce_by_occupation")
        if is_subcontracting_information_requirement(requirement):
            historical_subjects.add("company.proposed_subcontracting_plan")
        formal_assertions.update(
            item.assertion_id for item in workspace.assertions
            if any(
                item.subject_key.casefold() == subject
                or item.subject_key.casefold().startswith(subject + ".partial_response")
                for subject in historical_subjects
            )
        )
        return formal_assertions | company_assertions | _technical_assertions_for_requirement(workspace, source_text), set()

    return set(), set()


def reference_required_metadata(requirement: Requirement) -> set[str]:
    """Limited bilingual concepts explicitly required of each reference candidate."""
    source = _fold_terms(" ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)]))
    required: set[str] = set()
    period_numbers = (
        r"\d+|one|two|three|four|five|six|seven|eight|nine|ten|"
        r"ein(?:e[nrsm]?)?|zwei|drei|vier|funf|fuenf|sechs|sieben|acht|neun|zehn"
    )
    if re.search(
        r"\b(?:delivery period|project period|delivery dates?|completion dates?|start and end dates?|zeitraum|laufzeit|leistungszeitraum|ausfuehrungszeitraum|erbringungszeitpunkt(?:s|en)?)\b|"
        rf"\b(?:within|during|in|innerhalb)\b[^.!?]{{0,50}}\b(?:last|previous|past|letzten|vorherigen|vergangenen)\b[^.!?]{{0,30}}\b(?:(?:at most|no more than|hochstens|hoechstens)\s+)?(?:{period_numbers})\s+(?:years?|jahren?)\b|"
        r"\b(?:completed|delivered|abgeschlossen|erbracht)\b[^.!?]{0,80}\b(?:within|in|during|innerhalb|letzten|vorherigen)\b[^.!?]{0,40}\b(?:years?|jahren?)\b",
        source,
    ):
        required.add("delivery period")
    if re.search(
        r"\b(?:contract value|contract amount|project value|contract size|project volume|"
        r"vertragswert|auftragswert|projektwert|angabe\s+des\s+wert(?:s|es)?)\b",
        source,
    ):
        required.add("contract value")
    public_type = bool(re.search(r"\b(?:public(?:[- ]sector)?|offentlich\w*|oeffentlich\w*)\b", source))
    private_type = bool(re.search(r"\b(?:private(?:[- ]sector)?|privat\w*)\b", source))
    asks_type = bool(re.search(r"\b(?:recipient type|recipient|customer type|auftraggeber\w*|empfang\w*|empfaenger\w*)\b", source))
    public_private_alternatives = bool(re.search(
        r"\b(?:public(?:[- ]sector)?|offentlich\w*|oeffentlich\w*)\b[^.!?]{0,35}\b(?:or|oder)\b[^.!?]{0,35}\b(?:private(?:[- ]sector)?|privat\w*)\b|"
        r"\b(?:private(?:[- ]sector)?|privat\w*)\b[^.!?]{0,35}\b(?:or|oder)\b[^.!?]{0,35}\b(?:public(?:[- ]sector)?|offentlich\w*|oeffentlich\w*)\b",
        source,
    ))
    if public_private_alternatives:
        required.add("recipient type")
    elif (asks_type or public_type or private_type) and public_type and private_type:
        required.add("recipient type")
    elif public_type:
        required.add("public-sector recipient type")
    elif private_type:
        required.add("private-sector recipient type")
    elif asks_type:
        required.add("recipient type")
    return required
