"""
Reads an uploaded contacts file (CSV or Excel) into validated Contact
objects. This is the only module that knows about pandas.
"""

import io
import logging
import re

import pandas as pd

from app.core.config import settings
from app.core.errors import InvalidInputError
from app.models.schemas import Contact
from app.utils.validators import (
    is_supported_region,
    normalize_field_name,
    parse_phone,
    validate_columns,
)

logger = logging.getLogger(__name__)

# Columns beyond Name and Number that become merge fields.
MAX_EXTRA_COLUMNS = 50
# Field names the Name and Number columns provide.
_BUILT_IN_FIELDS = frozenset({"name", "phone"})
# How pandas names a column whose header cell is blank.
_BLANK_HEADER = re.compile(r"Unnamed: \d+")


def parse_contacts_file(
    filename: str, file_bytes: bytes, default_region: str | None = None
) -> list[Contact]:
    """
    Parse an uploaded .csv/.xlsx file into a list of Contact objects,
    each already validated (valid=True/False + error message).

    Raises `InvalidInputError` for structural problems (wrong columns,
    too many rows, unreadable or unsupported file), which the API
    returns as a 400.
    """
    if default_region is not None and not is_supported_region(default_region):
        raise InvalidInputError(
            "Unknown default country. Use a two-letter country code such as GH.",
            code="invalid_region",
        )
    max_contacts = settings.max_contacts
    # Read one row past the limit: enough to detect "too many" without
    # parsing an arbitrarily large file.
    df = _read_dataframe(filename, file_bytes, max_rows=max_contacts + 1)
    if len(df) > max_contacts:
        raise InvalidInputError(
            f"The file has more than {max_contacts:,} contacts. "
            f"Split it into files of up to {max_contacts:,} contacts.",
            code="too_many_contacts",
        )

    error = validate_columns(list(df.columns))
    if error:
        raise InvalidInputError(error, code="missing_columns")

    # Normalize column lookup (case-insensitive) without mutating the
    # original column names used elsewhere.
    column_map = {c.strip().lower(): c for c in df.columns}
    name_col = column_map["name"]
    number_col = column_map["number"]
    extra_columns = _extra_columns(list(df.columns), {name_col, number_col})

    contacts: list[Contact] = []
    seen_numbers: set[str] = set()

    for _, row in df.iterrows():
        raw_name = str(row.get(name_col, "")).strip()
        raw_number = row.get(number_col, "")

        e164, err = parse_phone(raw_number, default_region)
        is_valid = e164 is not None
        normalized = e164 if e164 is not None else str(raw_number).strip()
        if not raw_name and not normalized:
            err = "No name or number"  # e.g. only a stray value in another column
        elif is_valid and normalized in seen_numbers:
            is_valid, err = False, "Duplicate phone number"
        elif is_valid and not raw_name:
            is_valid, err = False, "Missing name"

        # Only a fully valid row reserves its number; an invalid row must
        # not cause a later valid row with the same number to be rejected.
        if is_valid:
            seen_numbers.add(normalized)

        contacts.append(
            Contact(
                name=raw_name or "(unknown)",
                phone=normalized,
                valid=is_valid,
                error=err,
                fields={field: str(row[col]).strip() for field, col in extra_columns.items()},
            )
        )

    return contacts


def _extra_columns(columns: list[str], used: set[str]) -> dict[str, str]:
    """Map each other column's field name to the column, in file order.

    Raises `InvalidInputError` if there are too many, or if two columns (or
    a column and the built-in name/phone fields) would share a field name.
    """
    extra: dict[str, str] = {}
    for column in columns:
        if column in used or _BLANK_HEADER.fullmatch(str(column)):
            continue  # a column with no header can't be named in a template
        field = normalize_field_name(column)
        if not field:
            continue  # a header with no usable characters can't be a placeholder
        if field in _BUILT_IN_FIELDS or field in extra:
            raise InvalidInputError(
                f'The column "{column}" would become {{{{{field}}}}}, which another column '
                "already provides. Rename one of them.",
                code="duplicate_columns",
            )
        extra[field] = column
    if len(extra) > MAX_EXTRA_COLUMNS:
        raise InvalidInputError(
            f"The file has more than {MAX_EXTRA_COLUMNS} extra columns. "
            "Remove the columns your message doesn't use.",
            code="too_many_columns",
        )
    return extra


def _read_dataframe(filename: str, file_bytes: bytes, max_rows: int) -> pd.DataFrame:
    lower = filename.lower()
    buffer = io.BytesIO(file_bytes)

    try:
        if lower.endswith(".csv"):
            return pd.read_csv(buffer, dtype=str, keep_default_na=False, nrows=max_rows)
        if lower.endswith(".xlsx"):
            return pd.read_excel(buffer, dtype=str, keep_default_na=False, nrows=max_rows)
    except Exception as exc:  # noqa: BLE001 - parser errors vary; reported generically
        # The parser's message can expose library internals; keep it in the log only.
        logger.warning("Could not parse uploaded file %r", filename, exc_info=True)
        raise InvalidInputError(
            "Could not read the file. Check that it is a valid .csv or .xlsx file "
            "and, for CSV, that it is saved as UTF-8.",
            code="unreadable_file",
        ) from exc

    if lower.endswith(".xls"):
        raise InvalidInputError(
            "Old Excel .xls files aren't supported. In Excel, choose File > Save As > "
            "Excel Workbook (.xlsx), then upload that file.",
            code="unsupported_file_type",
        )
    raise InvalidInputError(
        "Unsupported file type. Please upload a .csv or .xlsx file.", code="unsupported_file_type"
    )
