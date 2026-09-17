"""Report export to Excel and PDF (V1.0.0.7 round 2, Enhance.txt item 6).

One place that turns "headers + rows" into downloadable bytes, so every
report route gets Excel/PDF for free instead of a one-off implementation
per report. CSV export already existed per-service before this round and is
left as-is; this module adds the other two formats behind the same shape.

Row values are whatever `str()` renders sensibly — the callers already
stringify Decimal/UUID/datetime for the existing CSV writers, so the same
prepared rows feed all three formats.
"""

from __future__ import annotations

import io
from collections.abc import Sequence

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

# A PDF page is a fixed physical size — unlike CSV/XLSX, it cannot just grow
# sideways for a wide report. Landscape A4 buys room for ~10-12 columns
# before text starts to overlap; anything wider genuinely belongs in Excel.
_PDF_MAX_COLUMNS = 12


def rows_to_xlsx(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> bytes:
    """One-sheet workbook: bold header row, then the data as-is."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Report"

    for col_index, header in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=col_index, value=header)
        cell.font = Font(bold=True)

    for row_index, row in enumerate(rows, start=2):
        for col_index, value in enumerate(row, start=1):
            sheet.cell(row=row_index, column=col_index, value=value)

    for col_index, header in enumerate(headers, start=1):
        sheet.column_dimensions[get_column_letter(col_index)].width = max(
            12, len(str(header)) + 2
        )

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def rows_to_pdf(
    title: str, headers: Sequence[str], rows: Sequence[Sequence[object]]
) -> bytes:
    """A single table on landscape A4. Raises ValueError if the report has
    more columns than a printed page can hold — the caller should offer
    Excel instead for those reports (`too_wide_for_pdf` below)."""
    if len(headers) > _PDF_MAX_COLUMNS:
        raise ValueError(
            f"This report has {len(headers)} columns; PDF export supports up "
            f"to {_PDF_MAX_COLUMNS}. Use the Excel export instead."
        )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=title,
    )
    data = [list(headers)] + [[_pdf_cell(v) for v in row] for row in rows]
    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2933")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD2D9")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    doc.build([table])
    return buffer.getvalue()


def too_wide_for_pdf(headers: Sequence[str]) -> bool:
    return len(headers) > _PDF_MAX_COLUMNS


def _pdf_cell(value: object) -> str:
    return "" if value is None else str(value)
