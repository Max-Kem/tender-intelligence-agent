"""Aggregate MVP records and enforce stable references between them."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from .assessment import (
    AssessmentFinding,
    AssessmentSession,
    CompanyQuestion,
    TenderClarificationQuestion,
)
from .base import (
    CompanyKnowledgeIdentity,
    EvidenceLevel,
    InformationState,
    StableId,
    StrictModel,
    require_known_refs,
    unique_ids,
)
from .company import (
    CompanyAssertion,
    CompanyProfile,
    EvidenceRecord,
    ReferenceInventory,
    ServiceCapacityRecord,
)
from .tender import ExplicitConstraint, Requirement, Tender


class MVPWorkspace(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    dataset_label: str = Field(min_length=3, max_length=200)
    data_classification: Literal["synthetic", "reviewed_public", "mixed"]
    tender: Tender
    assessment_reference_date: date | None = None
    requirements: list[Requirement] = Field(default_factory=list)
    constraints: list[ExplicitConstraint] = Field(default_factory=list)
    company: CompanyProfile
    company_knowledge_identity: CompanyKnowledgeIdentity | None = None
    evidence_records: list[EvidenceRecord] = Field(default_factory=list)
    assertions: list[CompanyAssertion] = Field(default_factory=list)
    reference_inventory: ReferenceInventory
    capacity_records: list[ServiceCapacityRecord] = Field(default_factory=list)
    sessions: list[AssessmentSession] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_workspace_relationships(self) -> "MVPWorkspace":
        unique_ids([item.requirement_id for item in self.requirements], "requirement")
        unique_ids([item.constraint_id for item in self.constraints], "constraint")
        unique_ids([item.assertion_id for item in self.assertions], "company assertion")
        unique_ids([item.evidence_id for item in self.evidence_records], "evidence")
        unique_ids([item.capacity_id for item in self.capacity_records], "service capacity")
        excerpt_ids = {item.excerpt_id for item in self.tender.source_excerpts}
        excerpts_by_id = {item.excerpt_id: item for item in self.tender.source_excerpts}
        requirements_by_id = {item.requirement_id: item for item in self.requirements}
        requirement_ids = set(requirements_by_id)
        assertion_ids = {item.assertion_id for item in self.assertions}
        evidence_by_id = {item.evidence_id: item for item in self.evidence_records}
        evidence_ids = set(evidence_by_id)
        reference_ids = {item.project_id for item in self.reference_inventory.projects}
        service_ids = {item.service_id for item in self.company.services}

        all_ids = [
            self.tender.tender_id,
            *excerpt_ids,
            *requirement_ids,
            *(item.constraint_id for item in self.constraints),
            self.company.company_id,
            *(item.service_id for item in self.company.services),
            *assertion_ids,
            *evidence_ids,
            self.reference_inventory.inventory_id,
            *reference_ids,
            *(item.capacity_id for item in self.capacity_records),
        ]
        for session in self.sessions:
            all_ids.append(session.session_id)
            all_ids.extend(item.question_id for item in session.questions)
            all_ids.extend(item.response_id for item in session.responses)
            all_ids.extend(item.revision_id for item in session.revisions)
            all_ids.extend(item.review_id for item in session.human_reviews)
            for revision in session.revisions:
                all_ids.extend(item.finding_id for item in revision.findings)
        unique_ids(all_ids, "workspace")

        require_known_refs(self.company.assertion_ids, assertion_ids, "company")
        for service in self.company.services:
            require_known_refs(service.assertion_ids, assertion_ids, service.service_id)
        for capacity in self.capacity_records:
            require_known_refs([capacity.service_id], service_ids, capacity.capacity_id)
            require_known_refs(capacity.evidence_ids, evidence_ids, capacity.capacity_id)
            for evidence_id in capacity.evidence_ids:
                evidence = evidence_by_id[evidence_id]
                if evidence.evidence_level != capacity.evidence_level:
                    raise ValueError("capacity and linked evidence levels must match")

        if self.tender.submission_deadline.source_excerpt_id is not None:
            require_known_refs(
                [self.tender.submission_deadline.source_excerpt_id],
                excerpt_ids,
                "deadline",
            )
        for requirement in self.requirements:
            require_known_refs(requirement.source_excerpt_ids, excerpt_ids, requirement.requirement_id)
            quote_excerpt_ids = [quote.source_excerpt_id for quote in requirement.source_quotes]
            if quote_excerpt_ids:
                require_known_refs(quote_excerpt_ids, set(requirement.source_excerpt_ids), requirement.requirement_id)
            for quote in requirement.source_quotes:
                source_text = excerpts_by_id[quote.source_excerpt_id].text
                if self._normalize_source_text(quote.quote) not in self._normalize_source_text(source_text):
                    raise ValueError(
                        f"requirement {requirement.requirement_id} source quote is not present in its excerpt"
                    )

        for constraint in self.constraints:
            require_known_refs([constraint.requirement_id], requirement_ids, constraint.constraint_id)
            require_known_refs([constraint.source_excerpt_id], excerpt_ids, constraint.constraint_id)
            if constraint.source_quote is not None:
                source_text = excerpts_by_id[constraint.source_excerpt_id].text
                if self._normalize_source_text(constraint.source_quote) not in self._normalize_source_text(source_text):
                    raise ValueError(
                        f"constraint {constraint.constraint_id} source quote is not present in its excerpt"
                    )

        for assertion in self.assertions:
            require_known_refs(assertion.evidence_ids, evidence_ids, assertion.assertion_id)
            if assertion.fact.state == InformationState.CONTRADICTORY:
                observation_ids = [item.evidence_id for item in assertion.fact.observations]
                require_known_refs(observation_ids, evidence_ids, assertion.assertion_id)
            if assertion.evidence_level != EvidenceLevel.NOT_PROVIDED:
                linked_levels = {evidence_by_id[item].evidence_level for item in assertion.evidence_ids}
                if assertion.evidence_level not in linked_levels:
                    raise ValueError(
                        f"assertion {assertion.assertion_id} has no linked evidence at its stated level"
                    )

        for project in self.reference_inventory.projects:
            require_known_refs(project.evidence_ids, evidence_ids, project.project_id)
            if project.evidence_level != EvidenceLevel.NOT_PROVIDED:
                linked_levels = {evidence_by_id[item].evidence_level for item in project.evidence_ids}
                if project.evidence_level not in linked_levels:
                    raise ValueError(
                        f"reference {project.project_id} has no linked evidence at its stated level"
                    )

        for session in self.sessions:
            if session.tender_id != self.tender.tender_id:
                raise ValueError(f"session {session.session_id} refers to a different tender")
            if session.company_id != self.company.company_id:
                raise ValueError(f"session {session.session_id} refers to a different company")
            if session.source_identity != self.tender.source_identity:
                raise ValueError(f"session {session.session_id} source identity differs from its tender")

            for question in session.questions:
                require_known_refs(question.requirement_ids, requirement_ids, question.question_id)
                require_known_refs(
                    question.evidence_gap_assertion_ids, assertion_ids, question.question_id
                )
                if isinstance(question, CompanyQuestion):
                    require_known_refs(question.company_assertion_ids, assertion_ids, question.question_id)
                elif isinstance(question, TenderClarificationQuestion):
                    require_known_refs(question.source_excerpt_ids, excerpt_ids, question.question_id)

            for response in session.responses:
                evidence = evidence_by_id.get(response.evidence_record_id)
                if evidence is None:
                    raise ValueError(f"response {response.response_id} has no evidence record")
                if (
                    evidence.evidence_level != EvidenceLevel.SELF_REPORTED
                    or evidence.provenance.source_id != response.response_id
                    or evidence.synthetic != response.synthetic
                ):
                    raise ValueError(
                        f"response {response.response_id} must remain linked self_reported evidence"
                    )

            for review in session.human_reviews:
                require_known_refs(
                    [review.reviewed_revision_id],
                    {item.revision_id for item in session.revisions},
                    review.review_id,
                )
                require_known_refs(
                    review.unresolved_question_ids,
                    {item.question_id for item in session.questions},
                    review.review_id,
                )

            for revision in session.revisions:
                for finding in revision.findings:
                    self._validate_finding(
                        finding,
                        requirement_ids,
                        assertion_ids,
                        evidence_ids,
                        excerpt_ids,
                    )
                    if finding.lot_applicability is not None and (
                        finding.lot_applicability != requirements_by_id[finding.requirement_id].lot_applicability
                    ):
                        raise ValueError(
                            f"finding {finding.finding_id} lot applicability differs from its requirement"
                        )

        return self

    @property
    def assessment_identity(self) -> str | None:
        if self.company_knowledge_identity is None:
            return None
        parts = [
            self.tender.tender_id,
            self.tender.notice_id,
            self.company.company_id,
            self.company_knowledge_identity.fingerprint_sha256,
        ]
        if self.tender.source_identity is not None:
            identity = self.tender.source_identity
            parts.extend((
                identity.source_id,
                identity.source_url,
                identity.publication_version,
                identity.source_fingerprint_sha256,
                identity.selected_lot_id,
                identity.retrieved_at.isoformat() if identity.retrieved_at else "",
            ))
        material = "\0".join(parts)
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    @staticmethod
    def _normalize_source_text(value: str) -> str:
        return re.sub(r"\s+", " ", value).casefold().strip()

    @staticmethod
    def _validate_finding(
        finding: AssessmentFinding,
        requirement_ids: set[str],
        assertion_ids: set[str],
        evidence_ids: set[str],
        excerpt_ids: set[str],
    ) -> None:
        require_known_refs([finding.requirement_id], requirement_ids, finding.finding_id)
        require_known_refs(finding.company_assertion_ids, assertion_ids, finding.finding_id)
        require_known_refs(finding.linked_evidence_ids, evidence_ids, finding.finding_id)
        require_known_refs(finding.supporting_evidence_ids, evidence_ids, finding.finding_id)
        require_known_refs(finding.evidence_ids, evidence_ids, finding.finding_id)
        require_known_refs(finding.source_excerpt_ids, excerpt_ids, finding.finding_id)
