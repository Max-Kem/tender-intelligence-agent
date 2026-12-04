"""Controlled TED expert-query construction for the discovery interface.

The service-area mappings use CPV codes, not semantic classification. The
mobile-app option deliberately uses the broader application-software code.
"""

from __future__ import annotations

from datetime import date


SERVICE_AREA_CPVS: dict[str, tuple[str, ...]] = {
    "All IT services": ("72*",),
    "Custom software development": ("72230000*", "72262000*"),
    # CPV has no dedicated mobile-app code; this is the broader application
    # software category and can return non-mobile work.
    "Mobile applications": ("72212000*",),
    "Software maintenance": ("72267000*",),
    "System integration": ("72227000*",),
}

DEFAULT_TED_QUERY = (
    "notice-type=cn-standard AND buyer-country=DEU AND classification-cpv=72* "
    "SORT BY publication-date DESC"
)


def build_ted_query(
    service_area: str = "All IT services",
    *,
    publication_start: date | None = None,
    publication_end: date | None = None,
) -> str:
    """Build an expert query only from known CPV mappings and date values."""
    if service_area not in SERVICE_AREA_CPVS:
        raise ValueError("unsupported TED service area")
    for value in (publication_start, publication_end):
        if value is not None and not isinstance(value, date):
            raise TypeError("publication bounds must be dates")
    if publication_start and publication_end and publication_start > publication_end:
        raise ValueError("publication start date must not be after end date")

    cpvs = SERVICE_AREA_CPVS[service_area]
    cpv_expression = cpvs[0] if len(cpvs) == 1 else "(" + " OR ".join(cpvs) + ")"
    clauses = [
        "notice-type=cn-standard",
        "buyer-country=DEU",
        f"classification-cpv={cpv_expression}",
    ]
    if publication_start and publication_end:
        clauses.append(
            f"publication-date=({publication_start:%Y%m%d} <> {publication_end:%Y%m%d})"
        )
    elif publication_start:
        clauses.append(f"publication-date>={publication_start:%Y%m%d}")
    elif publication_end:
        clauses.append(f"publication-date<={publication_end:%Y%m%d}")
    return " AND ".join(clauses) + " SORT BY publication-date DESC"
