"""Keep ruled tables intact when rendering a translated PDF page."""

from itertools import groupby
import logging

import pymupdf

logger = logging.getLogger(__name__)


def preserve_ruled_tables(page, blocks):
    """Replace confirmed table text with one artwork region before joining lines."""
    if not any(block["type"] == 0 for block in blocks):
        return blocks

    try:
        tables = page.find_tables(strategy="lines_strict").tables
    except (RuntimeError, ValueError) as exc:
        logger.warning("Could not inspect tables on PDF page %s: %s", page.number + 1, exc)
        return blocks

    bounds = page.rect * page.derotation_matrix
    text_lines = [
        pymupdf.Rect(line["bbox"])
        for block in blocks if block["type"] == 0
        for line in block["lines"]
        if any(span["text"].strip() for span in line["spans"])
    ]
    regions = []
    for table in tables:
        if table.row_count < 2 or table.col_count < 2:
            continue
        # Include the stroke at the table's outer edge. Reject ambiguous
        # boundaries that would cut through a caption or neighboring column.
        rect = (pymupdf.Rect(table.bbox) + (-0.5, -0.5, 0.5, 0.5)) & bounds
        if rect.is_empty or any(rect.intersects(other) for other in regions):
            continue
        intersecting = [line for line in text_lines if rect.intersects(line)]
        if len(intersecting) < 2 or any(line not in rect for line in intersecting):
            continue
        # A grid drawn around prose or empty placeholders is insufficient.
        cells = table.extract()
        populated_columns = {
            i for row in cells for i, value in enumerate(row) if value and value.strip()
        }
        if len(populated_columns) >= 2:
            regions.append(rect)

    if not regions:
        return blocks

    result = [{"type": 1, "bbox": tuple(rect), "table": True} for rect in regions]
    for block in blocks:
        if block["type"] != 0:
            if not any(pymupdf.Rect(block["bbox"]) in rect for rect in regions):
                result.append(block)
            continue
        # A single extraction block can contain table rows and its caption.
        # Keep each uninterrupted run of outside text with its original bounds.
        for in_table, group in groupby(
            block["lines"],
            key=lambda line: any(pymupdf.Rect(line["bbox"]) in rect for rect in regions),
        ):
            if in_table:
                continue
            lines = list(group)
            bbox = pymupdf.Rect(lines[0]["bbox"])
            for line in lines[1:]:
                bbox |= pymupdf.Rect(line["bbox"])
            result.append(dict(block, lines=lines, bbox=tuple(bbox)))
    return sorted(result, key=lambda block: (block["bbox"][3], block["bbox"][0]))
