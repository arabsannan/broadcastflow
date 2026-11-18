"""
Reads an uploaded contacts file (CSV or Excel) into validated Contact
objects. This is the only module that knows about pandas.
"""

import io
import logging

import pandas as pd

from app.core.config import settings
from app.core.errors import InvalidInputError
from app.models.schemas import Contact
from app.utils.validators import normalize_phone, validate_phone, validate_columns

logger = logging.getLogger(__name__)


def parse_contacts_file(filename: str, file_bytes: bytes) -> list[Contact]:
    """
    Parse an uploaded .csv/.xlsx file into a list of Contact objects,
    each already validated (valid=True/False + error message).

    Raises `InvalidInputError` for structural problems (wrong columns,
    too many rows, unreadable or unsupported file), which the API
    returns as a 400.
    """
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

    contacts: list[Contact] = []
    seen_numbers: set[str] = set()

    for _, row in df.iterrows():
        raw_name = str(row.get(name_col, "")).strip()
        raw_number = row.get(number_col, "")
      
        is_valid, err = validate_phone(raw_number)
        
        normalized = (
        normalize_phone(raw_number)
        if is_valid
        else str(raw_number).strip()
    )
        if is_valid and normalized in seen_numbers:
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
            )
        )

    return contacts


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

    raise InvalidInputError(
        "Unsupported file type. Please upload a .csv or .xlsx file.", code="unsupported_file_type"
    )
