"""Shared CSV / .xlsx parsing for the bulk import endpoints.

This module turns an uploaded file into a list of `{column: value}` dicts and
nothing more. It makes no business decisions: validation of what the values
*mean* belongs to the importing service, which reuses the same Pydantic request
schema a single-record create uses, so a bulk row can never be accepted on
looser rules than a single POST.

Both formats normalise to the same shape:

  * header names are lower-cased and trimmed, so "Name" and "name" both work;
  * every cell arrives as a trimmed string (or None when blank), so the
    downstream Pydantic model does the type coercion exactly once, the same way
    it does for a JSON body;
  * a row where every cell is blank is skipped, because trailing blank lines are
    what spreadsheet exports produce, not something the user meant.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from app.core.exceptions import ValidationException

# The header is row 1 in every spreadsheet UI, so data starts at row 2. Errors
# quote this number so the user can jump straight to the offending line.
FIRST_DATA_ROW = 2

# A guard against a file that would exhaust memory or the request timeout. The
# per-request body cap (MAX_REQUEST_BODY_BYTES) is the outer limit; this is the
# row-count limit once the file is parsed.
MAX_ROWS = 5000

CSV_EXTENSIONS = (".csv",)
XLSX_EXTENSIONS = (".xlsx",)

_CSV_CONTENT_TYPES = frozenset(
    {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"}
)
_XLSX_CONTENT_TYPES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/xlsx",
    }
)


def parse_tabular_upload(
    *,
    filename: str | None,
    content_type: str | None,
    payload: bytes,
    required_columns: frozenset[str],
) -> list[dict[str, Any]]:
    """Parse an uploaded .csv/.xlsx into normalised row dicts.

    Raises `ValidationException` (a 422 in the standard envelope) when the file
    is unreadable, empty, of an unsupported type, or missing a required column
    — all of which are user-fixable problems with the upload itself, before any
    row-level validation runs.
    """
    if not payload:
        raise ValidationException(
            "The uploaded file is empty", error_code="EMPTY_IMPORT_FILE"
        )

    kind = _detect_format(filename, content_type)
    if kind == "csv":
        rows = _read_csv(payload)
    else:
        rows = _read_xlsx(payload)

    if not rows:
        raise ValidationException(
            "The file has a header row but no data rows",
            error_code="EMPTY_IMPORT_FILE",
        )
    if len(rows) > MAX_ROWS:
        raise ValidationException(
            f"The file has {len(rows)} rows; the maximum per import is {MAX_ROWS}",
            error_code="IMPORT_FILE_TOO_LARGE",
            details={"rows": len(rows), "max_rows": MAX_ROWS},
        )

    present = {key for key in rows[0]}
    missing = sorted(required_columns - present)
    if missing:
        raise ValidationException(
            "The file is missing required column(s): " + ", ".join(missing),
            error_code="MISSING_IMPORT_COLUMNS",
            details={
                "missing_columns": missing,
                "found_columns": sorted(present),
            },
        )
    return rows


def _detect_format(filename: str | None, content_type: str | None) -> str:
    """Decide csv vs xlsx from the extension first, then the content type.

    The extension wins because browsers and mobile clients report wildly
    inconsistent content types for spreadsheets (Excel files routinely arrive as
    application/octet-stream).
    """
    name = (filename or "").strip().lower()
    if name.endswith(XLSX_EXTENSIONS):
        return "xlsx"
    if name.endswith(CSV_EXTENSIONS):
        return "csv"

    media_type = (content_type or "").split(";")[0].strip().lower()
    if media_type in _XLSX_CONTENT_TYPES:
        return "xlsx"
    if media_type in _CSV_CONTENT_TYPES:
        return "csv"

    raise ValidationException(
        "Upload a .csv or .xlsx file",
        error_code="UNSUPPORTED_IMPORT_FORMAT",
        details={"filename": filename, "content_type": content_type},
    )


def _read_csv(payload: bytes) -> list[dict[str, Any]]:
    text = _decode(payload)
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValidationException(
            "The file has no header row", error_code="MISSING_IMPORT_HEADER"
        )

    headers = [_normalise_header(h) for h in reader.fieldnames]
    _reject_duplicate_headers(headers)

    rows: list[dict[str, Any]] = []
    for raw in reader:
        row = {
            header: _clean(raw.get(original))
            for header, original in zip(headers, reader.fieldnames)
        }
        if _is_blank(row):
            continue
        rows.append(row)
    return rows


def _read_xlsx(payload: bytes) -> list[dict[str, Any]]:
    # Imported lazily so the app still starts if openpyxl is missing; only the
    # import endpoints depend on it.
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise ValidationException(
            "Excel import is unavailable on this server; upload a .csv instead",
            error_code="XLSX_SUPPORT_UNAVAILABLE",
        ) from exc

    try:
        # read_only keeps memory flat on large sheets; data_only reads the
        # cached result of a formula rather than the formula text.
        workbook = load_workbook(
            io.BytesIO(payload), read_only=True, data_only=True
        )
    except Exception as exc:
        raise ValidationException(
            "The file could not be read as an Excel workbook",
            error_code="UNREADABLE_IMPORT_FILE",
        ) from exc

    try:
        sheet = workbook[workbook.sheetnames[0]]
        row_iter = sheet.iter_rows(values_only=True)
        try:
            header_row = next(row_iter)
        except StopIteration:
            raise ValidationException(
                "The file has no header row", error_code="MISSING_IMPORT_HEADER"
            ) from None

        headers = [_normalise_header(cell) for cell in header_row]
        _reject_duplicate_headers([h for h in headers if h])

        rows: list[dict[str, Any]] = []
        for values in row_iter:
            row = {
                header: _clean(value)
                for header, value in zip(headers, values)
                if header
            }
            if _is_blank(row):
                continue
            rows.append(row)
        return rows
    finally:
        workbook.close()


def _decode(payload: bytes) -> str:
    """Decode a CSV, tolerating the BOM Excel writes on "Save as CSV UTF-8"."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValidationException(
        "The file is not valid UTF-8 text; re-save it as CSV UTF-8 or .xlsx",
        error_code="UNREADABLE_IMPORT_FILE",
    )


def _normalise_header(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()


def _reject_duplicate_headers(headers: list[str]) -> None:
    seen: set[str] = set()
    for header in headers:
        if header and header in seen:
            raise ValidationException(
                f"The column '{header}' appears more than once",
                error_code="DUPLICATE_IMPORT_COLUMN",
                details={"column": header},
            )
        seen.add(header)


def _clean(value: Any) -> Any:
    """Trim strings; treat blanks as absent so a Pydantic default can apply."""
    if value is None:
        return None
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed or None
    return value


def _is_blank(row: dict[str, Any]) -> bool:
    return all(value is None or value == "" for value in row.values())
