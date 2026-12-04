"""Rebuild the authored synthetic V2 knowledge fixture from immutable V1."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1_PATH = ROOT / "mvp" / "fixtures" / "synthetic_company_knowledge.json"
V2_PATH = ROOT / "mvp" / "fixtures" / "synthetic_company_knowledge_v2.json"


def _evidence(identifier: str, label: str, kind: str, level: str, summary: str) -> dict:
    return {
        "evidence_id": identifier,
        "label": label,
        "kind": kind,
        "evidence_level": level,
        "provenance": {
            "source_kind": "synthetic_fixture",
            "source_id": f"SYNTH-V2-{identifier.removeprefix('EVID-')}",
            "locator": "authored synthetic V2 enrichment",
        },
        "summary": summary,
        "synthetic": True,
        "artifact_ref": f"fixture://teuto/v2/{identifier.casefold()}",
    }


def _assertion(
    identifier: str,
    subject: str,
    statement: str,
    value: object,
    level: str,
    evidence_ids: list[str],
    *,
    source_kind: str = "company_document",
) -> dict:
    return {
        "assertion_id": identifier,
        "subject_key": subject,
        "statement": statement,
        "fact": {"state": "present", "value": value},
        "evidence_level": level,
        "provenance": {
            "source_kind": source_kind,
            "source_id": f"SYNTH-V2-{identifier.removeprefix('ASSERT-')}",
            "locator": "authored synthetic V2 enrichment",
        },
        "evidence_ids": evidence_ids,
    }


def main() -> None:
    original_bytes = V1_PATH.read_bytes()
    data = json.loads(original_bytes.decode("utf-8-sig"))
    v1 = deepcopy(data)
    data["dataset_label"] = "Teuto synthetic company knowledge V2 — authored enrichment"

    profile_evidence = "EVID-COMPANY-PROFILE"
    detail_by_project = {
        "REF-SYNTH-001": (
            "B2B ordering portal with product catalogue, customer accounts, ordering workflows, relational database and API integration; maintenance, bug fixing, database changes, dependency updates and regression testing. Technologies: Java, Spring Boot, PostgreSQL, Angular and REST.",
            "documented",
        ),
        "REF-SYNTH-002": (
            "Municipal service portal with digital forms, role-based access, relational database and integration with specialist applications; maintenance, incident analysis, updates and release support. Technologies: C#, ASP.NET Core, Microsoft SQL Server, Angular and REST. This V2 detail is documented synthetic enrichment, not covered by the preserved V1 verification record.",
            "documented",
        ),
        "REF-SYNTH-003": (
            "Mobile inspection application with digital checklists, local buffering, synchronization to a central business database, backend integration and functional testing. Technologies: Android/Kotlin and REST. Details remain self-reported; project value remains unknown.",
            "self_reported",
        ),
        "REF-SYNTH-004": (
            "ERP, warehouse and reporting interfaces; data mapping, XML/JSON transformation, interface validation, error handling and integration testing. Technologies: REST, SOAP, XML, JSON and SQL.",
            "documented",
        ),
        "REF-SYNTH-005": (
            "Relational application data migration, mapping, transformation, data-quality validation and target-system consistency checks. Technologies: SQL and ETL scripts. Project completion and value remain unknown or missing as in V1.",
            "documented",
        ),
        "REF-SYNTH-006": (
            "Support and maintenance of a database-backed case-management application, incident analysis, application fixes and assistance with database changes. Technologies, dates and value remain unknown; details remain self-reported.",
            "self_reported",
        ),
        "REF-SYNTH-007": (
            "Migration of a web service and database to a managed cloud environment, deployment preparation, data transfer, functional testing and go-live assistance. Start date remains missing and provider unknown.",
            "documented",
        ),
    }
    evidence = data["evidence_records"]
    assertions = data["assertions"]
    evidence_ids: dict[str, str] = {}
    project_by_id = {item["project_id"]: item for item in data["reference_inventory"]["projects"]}
    for project_id, (description, level) in detail_by_project.items():
        ev_id = f"EVID-{project_id.removeprefix('REF-')}-V2-DETAIL"
        evidence_ids[project_id] = ev_id
        evidence.append(_evidence(
            ev_id,
            f"Synthetic V2 scoped project detail {project_id}",
            "reference_record",
            level,
            f"Authored synthetic scope and technology enrichment for {project_id}; not an independently collected client record.",
        ))
        project = project_by_id[project_id]
        project["description"] = description
        project["evidence_ids"] = list(dict.fromkeys([*project["evidence_ids"], ev_id]))
        project["evidence_level"] = "documented" if level == "documented" else "self_reported"
        if project_id == "REF-SYNTH-002":
            # Keep the original verified record and its scope; the aggregate
            # enriched project is only documented at the new level.
            project["evidence_level"] = "documented"

    workforce = [
        ("software_engineering", "Software Engineering", 48),
        ("application_maintenance_support", "Application Maintenance & Support", 12),
        ("quality_assurance_testing", "Quality Assurance & Testing", 8),
        ("project_management_business_analysis", "Project Management & Business Analysis", 7),
        ("it_infrastructure_security", "IT Infrastructure & Security", 4),
        ("management_finance_administration", "Management, Finance & Administration", 6),
    ]
    for slug, label, count in workforce:
        assertions.append(_assertion(
            f"ASSERT-WORKFORCE-{slug.upper()}",
            f"company.workforce.function.{slug}_employees",
            f"Synthetic self-reported workforce assumption: {count} employees in {label}.",
            count,
            "self_reported",
            [profile_evidence],
            source_kind="company_profile",
        ))

    service_details = {
        "SERVICE-CUSTOM-SOFTWARE": "Custom business applications: requirements analysis, backend and frontend development, relational data models, business workflows, testing and deployment.",
        "SERVICE-WEB-MAINTENANCE": "Corrective, adaptive and preventive maintenance of database-backed applications, incident analysis, bug fixing, dependency updates, database changes, regression testing and technical support.",
        "SERVICE-SYSTEM-INTEGRATION": "Enterprise interfaces, ERP integration, API connectivity, data mapping, transformation, migration and integration testing.",
        "SERVICE-MOBILE-APPLICATIONS": "Business web portals and mobile applications, responsive interfaces, backend connectivity, authentication and synchronization with central business databases.",
    }
    services = {item["service_id"]: item for item in data["company"]["services"]}
    for service_id, description in service_details.items():
        services[service_id]["description"] = description

    # Service-specific, atomic technology assertions. Documentary level is
    # used only where the V2 project detail explicitly records the activity;
    # other proposed skills remain synthetic self-reports.
    skill_facts = [
        ("CUSTOM-SOFTWARE", "java", "Java", "documented", ["REF-SYNTH-001", "REF-SYNTH-002"]),
        ("CUSTOM-SOFTWARE", "spring_boot", "Spring Boot", "documented", ["REF-SYNTH-001"]),
        ("CUSTOM-SOFTWARE", "csharp_dotnet", "C# and .NET", "documented", ["REF-SYNTH-002"]),
        ("CUSTOM-SOFTWARE", "sql", "SQL", "documented", ["REF-SYNTH-001", "REF-SYNTH-002"]),
        ("CUSTOM-SOFTWARE", "rest_apis", "REST APIs", "documented", ["REF-SYNTH-001", "REF-SYNTH-002"]),
        ("CUSTOM-SOFTWARE", "git_testing", "Git and software testing", "self_reported", []),
        ("WEB-MAINTENANCE", "postgresql", "PostgreSQL", "documented", ["REF-SYNTH-001"]),
        ("WEB-MAINTENANCE", "microsoft_sql_server", "Microsoft SQL Server", "documented", ["REF-SYNTH-002"]),
        ("WEB-MAINTENANCE", "incident_management", "Incident analysis and management", "documented", ["REF-SYNTH-002"]),
        ("WEB-MAINTENANCE", "release_management", "Release support and management", "documented", ["REF-SYNTH-002"]),
        ("WEB-MAINTENANCE", "application_testing", "Application and regression testing", "documented", ["REF-SYNTH-001", "REF-SYNTH-002"]),
        ("SYSTEM-INTEGRATION", "rest_soap", "REST and SOAP integration", "documented", ["REF-SYNTH-004"]),
        ("SYSTEM-INTEGRATION", "json_xml", "JSON and XML transformation", "documented", ["REF-SYNTH-004"]),
        ("SYSTEM-INTEGRATION", "data_migration_validation", "Data migration and validation", "documented", ["REF-SYNTH-004", "REF-SYNTH-005"]),
        ("SYSTEM-INTEGRATION", "etl_scripts", "ETL scripts", "documented", ["REF-SYNTH-005"]),
        ("MOBILE-APPLICATIONS", "android_kotlin", "Android and Kotlin", "self_reported", ["REF-SYNTH-003"]),
        ("MOBILE-APPLICATIONS", "angular_typescript_html_css", "Angular, TypeScript and HTML/CSS", "self_reported", []),
        ("MOBILE-APPLICATIONS", "mobile_rest", "Mobile REST connectivity", "self_reported", ["REF-SYNTH-003"]),
    ]
    for service, slug, label, level, project_ids in skill_facts:
        refs = [evidence_ids[item] for item in project_ids]
        if level == "self_reported" and not refs:
            refs = [profile_evidence]
        assertion_id = f"ASSERT-SKILL-{service}-{slug.upper()}"
        assertions.append(_assertion(
            assertion_id,
            f"service.{service.casefold().replace('-', '_')}.technology.{slug}",
            f"Synthetic {level.replace('_', ' ')} capability assertion: {label}.",
            True,
            level,
            refs,
            source_kind="company_document" if level == "documented" else "company_profile",
        ))
        service_id = {
            "CUSTOM-SOFTWARE": "SERVICE-CUSTOM-SOFTWARE",
            "WEB-MAINTENANCE": "SERVICE-WEB-MAINTENANCE",
            "SYSTEM-INTEGRATION": "SERVICE-SYSTEM-INTEGRATION",
            "MOBILE-APPLICATIONS": "SERVICE-MOBILE-APPLICATIONS",
        }[service]
        services[service_id]["assertion_ids"].append(assertion_id)

    # Delivery/support facts remain distinct from current availability.
    support_evidence = "EVID-V2-SUPPORT-DETAIL"
    evidence.append(_evidence(
        support_evidence, "Synthetic V2 support and operating-hours detail", "company_document", "documented",
        "Authored synthetic operating-hours assumption; does not establish on-call staffing or future response commitments.",
    ))
    assertions.extend([
        _assertion("ASSERT-MAINTENANCE-SUPPORT-HEADCOUNT", "delivery.maintenance_support_headcount", "Synthetic self-reported assumption: 12 employees are assigned to application maintenance and support functions.", 12, "self_reported", [profile_evidence], source_kind="company_profile"),
        _assertion("ASSERT-STANDARD-SUPPORT-HOURS", "delivery.standard_support_hours", "Synthetic documented operating-hours assumption: Monday to Friday, 09:00–17:00 Europe/Berlin.", "Monday–Friday 09:00–17:00 Europe/Berlin", "documented", [support_evidence]),
    ])
    for identifier, subject, statement, state in [
        ("ASSERT-MAINTENANCE-AVAILABLE-FTE", "service.maintenance.available_fte", "Available maintenance FTE is unknown.", "unknown"),
        ("ASSERT-QUANTIFIED-DELIVERY-CAPACITY", "service.tender_specific.delivery_capacity", "Tender-specific quantified delivery capacity is missing.", "missing"),
        ("ASSERT-AVAILABLE-ONCALL-TEAMS", "delivery.available_oncall_teams", "The number of available on-call teams is unknown.", "unknown"),
        ("ASSERT-NEW-CONTRACT-RESPONSE-COMMITMENT", "delivery.new_contract_response_time_commitment", "Binding response-time commitments for new contracts are unknown.", "unknown"),
        ("ASSERT-TENDER-RESOURCE-ALLOCATION", "delivery.tender_specific_resource_allocation", "Tender-specific resource allocation is missing.", "missing"),
    ]:
        assertions.append({
            "assertion_id": identifier,
            "subject_key": subject,
            "statement": statement,
            "fact": {"state": state},
            "evidence_level": "not_provided",
            "provenance": {"source_kind": "company_profile", "source_id": "SYNTH-TEUTO-PROFILE"},
            "evidence_ids": [],
        })

    # Formal, finance, and insurance details are atomic and separately scoped.
    finance_evidence = "EVID-V2-FINANCIAL-PERIOD"
    legal_evidence = "EVID-V2-LEGAL-FORM"
    insurance_evidence = "EVID-V2-INSURANCE-SCOPE-PERIOD"
    evidence.extend([
        _evidence(finance_evidence, "Synthetic V2 financial reporting period", "financial_record", "documented", "Authored synthetic statement that the EUR 9.2m annual revenue assumption refers to 2025; no multi-year series is provided."),
        _evidence(legal_evidence, "Synthetic V2 legal form record", "formal_record", "documented", "Authored synthetic legal-form assumption; not an external register record."),
        _evidence(insurance_evidence, "Synthetic V2 insurance scope and period", "insurance_record", "documented", "Authored synthetic policy details scoped to professional liability; renewal and annual aggregate remain unknown."),
    ])
    assertions.extend([
        _assertion("ASSERT-ANNUAL-REVENUE-REFERENCE-YEAR", "company.annual_revenue_reference_year", "The synthetic EUR 9.2m annual revenue assumption refers to reporting year 2025.", 2025, "documented", [finance_evidence]),
        {"assertion_id": "ASSERT-MULTIYEAR-REVENUE-EVIDENCE", "subject_key": "company.multiyear_revenue_evidence", "statement": "Multi-year revenue evidence is incomplete.", "fact": {"state": "missing"}, "evidence_level": "not_provided", "provenance": {"source_kind": "company_profile", "source_id": "SYNTH-TEUTO-PROFILE"}, "evidence_ids": []},
        {"assertion_id": "ASSERT-HISTORICAL-WORKFORCE-BY-OCCUPATION", "subject_key": "company.historical_workforce_by_occupation", "statement": "Historical average workforce figures by occupational group for the requested calendar years are missing.", "fact": {"state": "missing"}, "evidence_level": "not_provided", "provenance": {"source_kind": "company_profile", "source_id": "SYNTH-TEUTO-PROFILE"}, "evidence_ids": []},
        {"assertion_id": "ASSERT-PROPOSED-SUBCONTRACTING-PLAN", "subject_key": "company.proposed_subcontracting_plan", "statement": "The proposed offer composition and any subcontracting plan are not provided.", "fact": {"state": "missing"}, "evidence_level": "not_provided", "provenance": {"source_kind": "company_profile", "source_id": "SYNTH-TEUTO-PROFILE"}, "evidence_ids": []},
        _assertion("ASSERT-LEGAL-FORM", "formal.legal_form", "The synthetic company legal form is GmbH.", "GmbH", "documented", [legal_evidence]),
        _assertion("ASSERT-PROFESSIONAL-LIABILITY-HELD", "formal.professional_liability_held", "The synthetic company profile states that professional liability insurance is held.", True, "documented", [insurance_evidence]),
        _assertion("ASSERT-PROFESSIONAL-LIABILITY-BASIS", "formal.professional_liability_coverage_basis", "The synthetic policy amount is EUR 1.5m per insured event.", "per_insured_event", "documented", [insurance_evidence]),
        _assertion("ASSERT-PROFESSIONAL-LIABILITY-VALID-FROM", "formal.professional_liability_valid_from", "The synthetic policy period starts on 2026-07-01.", "2026-07-01", "documented", [insurance_evidence]),
        _assertion("ASSERT-PROFESSIONAL-LIABILITY-VALID-TO", "formal.professional_liability_valid_to", "The synthetic policy period ends on 2027-06-30.", "2027-06-30", "documented", [insurance_evidence]),
        _assertion("ASSERT-PROFESSIONAL-LIABILITY-ACTIVITIES", "formal.professional_liability_covered_activities", "The synthetic policy lists custom software development, application maintenance and system integration as covered activities.", ["custom software development", "application maintenance", "system integration"], "documented", [insurance_evidence]),
    ])
    for identifier, subject, statement, state in [
        ("ASSERT-ANNUAL-AGGREGATE-COVERAGE", "formal.professional_liability_annual_aggregate_eur", "Annual aggregate policy coverage is unknown.", "unknown"),
        ("ASSERT-INSURANCE-RENEWAL", "formal.professional_liability_renewal_confirmed", "Policy renewal is unconfirmed.", "unknown"),
        ("ASSERT-TAX-CLEARANCE", "formal.tax_clearance_documentation", "Tax clearance documentation is missing.", "missing"),
        ("ASSERT-TENDER-DECLARATIONS", "formal.tender_specific_declarations", "Tender-specific declarations have not been prepared or reviewed.", "missing"),
    ]:
        assertions.append({
            "assertion_id": identifier,
            "subject_key": subject,
            "statement": statement,
            "fact": {"state": state},
            "evidence_level": "not_provided",
            "provenance": {"source_kind": "company_profile", "source_id": "SYNTH-TEUTO-PROFILE"},
            "evidence_ids": [],
        })

    new_assertion_ids = [item["assertion_id"] for item in assertions if item["assertion_id"] not in {entry["assertion_id"] for entry in v1["assertions"]}]
    data["company"]["assertion_ids"] = list(dict.fromkeys([*data["company"]["assertion_ids"], *new_assertion_ids]))
    for service in data["company"]["services"]:
        service["assertion_ids"] = list(dict.fromkeys(service["assertion_ids"]))

    V2_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if V1_PATH.read_bytes() != original_bytes:
        raise RuntimeError("V1 fixture changed while generating V2")
    print(f"Wrote {V2_PATH.relative_to(ROOT)}; V1 bytes preserved ({len(original_bytes)} bytes).")


if __name__ == "__main__":
    main()
