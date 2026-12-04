"""Small structural parser for source clauses, headings, and quote association."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


# Numbered list markers are recognized only at the beginning of a line. A
# number such as German ordinal "5. Sächsische Landesausstellung" is ordinary
# prose and must not be split into a fictitious list item. Typographic bullets
# may still appear inline in flattened source fields.
_BULLET = re.compile(r"(?:^|\n)\s*(?:[-*•‣▪◦]|\d+[.)])\s+|(?<=\s)[-*•‣▪◦]\s+")
_ABBREVIATIONS = re.compile(r"\b(?:z\s*\.\s*b|e\s*\.\s*g|i\s*\.\s*e|mind|min|ca)\.", re.IGNORECASE)


@dataclass(frozen=True)
class SourceUnit:
    text: str
    headings: tuple[str, ...] = ()
    bullet_item: bool = False


def source_unit_identifier(excerpt_id: str, index: int, unit: SourceUnit) -> str:
    """Return a stable ID bound to one excerpt, unit position, and exact text."""
    material = f"{excerpt_id}\0{index}\0{unit.text}".encode("utf-8")
    return "UNIT-" + hashlib.sha256(material).hexdigest()[:24]


def normalize_source_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).casefold().strip()


def split_source_units(text: str) -> list[SourceUnit]:
    """Split flattened bullets and sentences while retaining nearby heading context."""
    protected = _ABBREVIATIONS.sub(lambda match: match.group(0).replace(".", "\u2024"), text)
    chunks = _BULLET.split(protected)
    units: list[SourceUnit] = []
    unit_chunks: list[int] = []
    persistent_headings: list[str] = []
    for chunk_index, chunk in enumerate(chunks):
        lines = [line.replace("\u2024", ".").strip(" \t\r\u2022") for line in re.split(r"\s*\n\s*", chunk)]
        lines = [line for line in lines if line]
        for line_index, line in enumerate(lines):
            local_headings: list[str] = []
            protected_line = _ABBREVIATIONS.sub(
                lambda match: match.group(0).replace(".", "\u2024"), line
            )
            # An inline German ordinal such as "5. Saechsische" is prose,
            # not a sentence boundary. Line-start numbered list markers were
            # already split by _BULLET above.
            protected_line = re.sub(
                r"(?<=\d)\.(?=\s+[A-Z\u00c0-\u024f])", "\uE000", protected_line
            )
            sentences = re.split(
                r"(?<=[.!?])\s+(?=[A-Z\u00c0-\u024f0-9])", protected_line
            )
            for sentence in sentences:
                value = sentence.replace("\u2024", ".").replace("\uE000", ".").strip()
                if not value:
                    continue
                if value.endswith(":") and len(value) <= 240:
                    heading = value[:-1].strip()
                    if heading:
                        persistent_headings.append(heading)
                    continue
                if ":" in value:
                    prefix, remainder = value.split(":", 1)
                    if 3 <= len(prefix.strip()) <= 120 and re.search(r"[.!?]", remainder):
                        local_headings.append(prefix.strip())
                        value = remainder.strip()
                if (
                    chunk_index > 0 and line_index + 1 < len(lines)
                    and not re.search(r"[.!?:]", value) and len(value) <= 160
                ):
                    local_headings.append(value)
                    continue
                if value:
                    incomplete_previous = bool(units) and unit_chunks[-1] == chunk_index and bool(
                        re.search(r"(?:\(|\b(?:mind|min|e\.g|z\.b))\.?$", units[-1].text.casefold())
                    )
                    if incomplete_previous:
                        previous = units[-1]
                        units[-1] = SourceUnit(
                            f"{previous.text} {value}",
                            tuple(dict.fromkeys([*previous.headings, *persistent_headings, *local_headings])),
                            previous.bullet_item,
                        )
                        continue
                    units.append(SourceUnit(
                        value,
                        tuple([*persistent_headings, *local_headings]),
                        bullet_item=chunk_index > 0,
                    ))
                    unit_chunks.append(chunk_index)
    return units


def matching_source_unit_indexes(text: str, units: list[SourceUnit]) -> set[int]:
    normalized_text = normalize_source_text(text)
    return {
        index for index, unit in enumerate(units)
        if (normalized_unit := normalize_source_text(unit.text))
        and (
            normalized_text == normalized_unit
            or (len(normalized_unit) >= 8 and normalized_unit in normalized_text)
            or (len(normalized_text) >= 8 and len(normalized_text) / len(normalized_unit) >= 0.82 and normalized_text in normalized_unit)
            or (unit.bullet_item and _list_heading_prefix(unit.text, text) is not None)
        )
    }


def _list_heading_prefix(unit_text: str, quote: str) -> str | None:
    """Recognize a short, non-obligating bullet label preceding a full quoted sentence."""
    raw_unit = unit_text.strip()
    raw_quote = quote.strip()
    if not raw_unit.casefold().endswith(raw_quote.casefold()) or len(normalize_source_text(raw_quote)) < 20:
        return None
    raw_prefix = raw_unit[:-len(raw_quote)].strip(" :.-\t")
    prefix = normalize_source_text(raw_prefix)
    words = re.findall(r"[^\W\d_]+", prefix, flags=re.UNICODE)
    if not 2 <= len(words) <= 8 or any(char.isdigit() for char in prefix):
        return None
    if re.search(r"[.!?;:]", prefix):
        return None
    # A label containing an explicit obligation, negation, or threshold is not
    # discarded as context; it must remain part of an assessed source unit.
    if re.search(
        r"\b(?:must|shall|required|mandatory|at least|minimum|maximum|not|muss|muessen|"
        r"verpflichtet|verpflichtend|erforderlich|mindestens|maximal|hoechstens|nicht|kein|keine)\b",
        prefix,
        re.IGNORECASE,
    ):
        return None
    if len(prefix) > 90:
        return None
    return raw_prefix


def matching_source_phrase_unit_indexes(text: str, units: list[SourceUnit]) -> set[int]:
    """Associate a validated source phrase with containing units, without proving coverage.

    This is for locating a constraint quote inside a structural clause during
    normalization. Coverage still uses ``matching_source_unit_indexes`` so a
    short phrase cannot stand in for assessment of the entire source clause.
    """
    phrase = normalize_source_text(text)
    if len(phrase) < 5:
        return set()
    phrase_pattern = re.escape(phrase).replace(r"\ ", r"\s+")
    matcher = re.compile(rf"(?<!\w){phrase_pattern}(?!\w)", re.IGNORECASE)
    return {
        index for index, unit in enumerate(units)
        if matcher.search(normalize_source_text(unit.text))
    }


def heading_context_for_quote(text: str, quote: str) -> list[str]:
    units = split_source_units(text)
    context: list[str] = []
    for index in matching_source_unit_indexes(quote, units):
        unit = units[index]
        context.extend(unit.headings)
        prefix = _list_heading_prefix(unit.text, quote) if unit.bullet_item else None
        if prefix:
            context.append(prefix)
    return list(dict.fromkeys(context))
