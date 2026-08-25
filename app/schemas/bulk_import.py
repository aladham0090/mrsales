"""Bulk import API contracts.

Import is deliberately **all-or-nothing**. Every row is validated in a dry-run
pass first; if any row fails, nothing is written and the caller gets one
`VALIDATION_ERROR` response listing every bad row by its spreadsheet line
number. A half-imported catalogue is worse than a rejected file: the store
owner cannot tell which half landed, and re-uploading would duplicate the rows
that already succeeded.

Row numbers in errors are the numbers the user sees in Excel: the header is row
1, so the first data row is row 2.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class RowError(BaseModel):
    """One problem with one row of the uploaded file."""

    model_config = ConfigDict(from_attributes=True)

    row: int
    field: str | None = None
    issue: str


class ImportSummary(BaseModel):
    """What an accepted import did."""

    created: int
    rows_read: int
