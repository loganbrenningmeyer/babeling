"""Render bounded, labelled PDF line art as reader illustrations."""

import logging

import pymupdf

logger = logging.getLogger(__name__)


def _drawing_regions(page):
    # Embedded figures can be nested inside transparency groups. Count
    # paths until each clip closes, including paths inside nested clips.
    clips = []
    paths = 0
    page_bounds = page.rect * page.derotation_matrix
    for item in page.get_cdrawings(extended=True):
        while clips and item["level"] <= clips[-1][0]:
            _, start, rect = clips.pop()
            if paths - start >= 4:
                yield rect
        if item["type"] == "clip":
            rect = pymupdf.Rect(item["scissor"]) & page_bounds
            if min(rect.width, rect.height) >= 30 and rect.get_area() < 0.75 * page_bounds.get_area():
                clips.append((item["level"], paths, (rect + (-1.5, -1.5, 1.5, 1.5)) & page_bounds))
        elif item["type"] in ("f", "s", "fs"):
            paths += 1
    for _, start, rect in clips:
        if paths - start >= 4:
            yield rect


def _labelled_region(rect, elements):
    short_labels = 0
    for bbox, text in elements:
        if not rect.intersects(bbox):
            continue
        # A partial overlap may be prose or an unrelated picture. Preserve it.
        if bbox not in rect:
            return False
        if text:
            words = len(text.split())
            if words > 12:
                return False
            short_labels += words <= 4
    return short_labels >= 2


def _join_panels(regions, elements):
    joined = []
    for rect in sorted(regions, key=lambda r: (round(r.y0 / 5), r.x0)):
        if joined:
            prev = joined[-1]
            gap = rect.x0 - prev.x1
            if (
                0 <= gap <= min(prev.width, rect.width) / 2
                and abs(prev.y0 - rect.y0) <= 3
                and abs(prev.y1 - rect.y1) <= 3
            ):
                union = prev | rect
                if all(
                    not union.intersects(box) or box in prev or box in rect
                    for box, _ in elements
                ):
                    joined[-1] = union
                    continue
        joined.append(rect)
    return joined


def render_labelled_figures(page, blocks):
    """Replace labels only after their entire figure has rendered successfully."""
    try:
        candidates = list(_drawing_regions(page))
    except (RuntimeError, ValueError) as exc:
        logger.warning(
            "Could not inspect drawings on PDF page %s: %s", page.number + 1, exc
        )
        return blocks
    if not candidates:
        return blocks

    elements = []
    for block in blocks:
        if block["type"] == 0:
            for line in block["lines"]:
                text = "".join(span["text"] for span in line["spans"])
                elements.append((pymupdf.Rect(line["bbox"]), text))
        elif block["type"] == 1:
            elements.append((pymupdf.Rect(block["bbox"]), None))

    regions = []
    for rect in sorted(candidates, key=lambda rect: -rect.get_area()):
        if not any(rect in outer for outer in regions) and _labelled_region(rect, elements):
            regions.append(rect)
    rendered = []
    result = []
    tables = [pymupdf.Rect(block["bbox"]) for block in blocks if block.get("table")]
    for rect in _join_panels(regions, elements):
        if any(rect.intersects(other) for other in (*rendered, *tables)):
            continue
        try:
            # Limit the long edge even for a PDF with oversized page coordinates.
            zoom = min(3.0, 2400 / max(rect.width, rect.height))
            pix = page.get_pixmap(
                clip=rect * page.rotation_matrix,
                matrix=pymupdf.Matrix(zoom, zoom),
                alpha=False,
            )
            data = pix.tobytes("png")
        except (RuntimeError, ValueError) as exc:
            logger.warning(
                "Could not render diagram on PDF page %s: %s", page.number + 1, exc
            )
            continue
        rendered.append(rect)
        result.append(
            {
                "type": 1,
                "bbox": tuple(rect),
                "image": data,
                "ext": "png",
                "vector_figure": True,
            }
        )

    if not rendered:
        return blocks
    for block in blocks:
        if any(pymupdf.Rect(block["bbox"]) in rect for rect in rendered):
            continue
        if block["type"] == 0:
            lines = [
                line
                for line in block["lines"]
                if not any(pymupdf.Rect(line["bbox"]) in rect for rect in rendered)
            ]
            if not lines:
                continue
            if len(lines) != len(block["lines"]):
                bbox = pymupdf.Rect(lines[0]["bbox"])
                for line in lines[1:]:
                    bbox |= pymupdf.Rect(line["bbox"])
                block = dict(block, lines=lines, bbox=tuple(bbox))
        result.append(block)
    # Match the block order used by PyMuPDF's sorted dictionary extraction.
    return sorted(result, key=lambda b: (b["bbox"][3], b["bbox"][0]))
