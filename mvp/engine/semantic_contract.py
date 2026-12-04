"""Canonical requirement identities shared by semantic prompting and validation."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models import MVPWorkspace, Requirement


def canonical_semantic_requirements(workspace: "MVPWorkspace") -> tuple["Requirement", ...]:
    """Return every normalized obligation in its stable materialization order.

    Service-scope findings and formal requirements share the same exact-once
    assessment contract. Procedure context remains contextual and is not added
    here unless normalization has explicitly materialized it as a requirement.
    """
    return tuple(workspace.requirements)


def canonical_semantic_requirement_ids(workspace: "MVPWorkspace") -> tuple[str, ...]:
    """Return the stable IDs that both semantic prompting and validation use."""
    return tuple(item.requirement_id for item in canonical_semantic_requirements(workspace))
