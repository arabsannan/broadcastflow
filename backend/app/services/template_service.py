"""
Renders `{{placeholder}}` templates against a contact's fields.

Deliberately dependency-free (no Jinja2) — the templates users write
are simple key substitutions, not full logic, so a small regex is
easier to reason about and safer than a full templating engine.
"""

import re
from collections.abc import Set as AbstractSet

from app.models.schemas import MAX_MESSAGE_LENGTH, Contact

PLACEHOLDER_PATTERN = re.compile(r"\{\{\s*(\w+)\s*\}\}")

# Fields every contact provides to templates, whatever else the file has.
CONTACT_FIELDS = frozenset({"name", "phone"})
BUILT_IN_FIELDS = ("name", "phone")  # in display order


def contact_values(contact: Contact) -> dict[str, str]:
    """Every value a template can use for this contact."""
    return {**contact.fields, "name": contact.name, "phone": contact.phone}


def available_fields(contacts: list[Contact]) -> list[str]:
    """name, phone, then the file's other columns in their original order."""
    extra = list(contacts[0].fields) if contacts else []
    return [*BUILT_IN_FIELDS, *extra]


def render_for(template: str, contact: Contact) -> str:
    return render(template, contact_values(contact))


def used_fields(template: str) -> list[str]:
    """Distinct placeholder names used, lowercased, in order of first use."""
    seen: dict[str, None] = {}
    for match in PLACEHOLDER_PATTERN.finditer(template):
        seen.setdefault(match.group(1).lower(), None)
    return list(seen)


def missing_value_counts(template: str, contacts: list[Contact]) -> dict[str, int]:
    """For each known field the template uses, how many contacts leave it empty."""
    values = [contact_values(c) for c in contacts]
    counts: dict[str, int] = {}
    for field in used_fields(template):
        empty = sum(1 for v in values if field in v and not v[field].strip())
        if empty:
            counts[field] = empty
    return counts


def render(template: str, contact_fields: dict[str, str]) -> str:
    """Replace every {{field}} in the template with the matching contact value."""
    lower_fields = {k.lower(): v for k, v in contact_fields.items()}

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1).lower()
        return str(lower_fields.get(key, match.group(0)))

    return PLACEHOLDER_PATTERN.sub(_replace, template)


def find_unknown_placeholders(template: str, known_fields: AbstractSet[str]) -> list[str]:
    """
    Return any {{placeholder}} names in the template that don't match a
    known contact field (e.g. {{order_id}} when contacts only have
    name/phone) — surfaced as a warning in the preview, not an error.
    """
    known_lower = {f.lower() for f in known_fields}
    found = {m.group(1) for m in PLACEHOLDER_PATTERN.finditer(template)}
    return sorted(f for f in found if f.lower() not in known_lower)


def count_too_long(template: str, contacts: list[Contact]) -> int:
    """How many contacts' filled-in messages exceed MAX_MESSAGE_LENGTH."""
    return sum(1 for c in contacts if len(render_for(template, c)) > MAX_MESSAGE_LENGTH)
