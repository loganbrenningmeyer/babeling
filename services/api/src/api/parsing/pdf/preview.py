"""Extract PDF reader geometry and render page artwork on demand."""

import base64
import math
from itertools import groupby

import numpy as np
import pymupdf

from .captions import add_caption_space
from .figures import render_labelled_figures
from .math_layout import preserve_math
from .paragraphs import paragraph_blocks
from .reading_order import reading_order
from .tables import preserve_ruled_tables


def _page_pixmap(page):
    scale = min(2, 1600 / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)


def _snapshot(pixmap):
    return "data:image/png;base64," + base64.b64encode(pixmap.tobytes("png")).decode()


def _content_box(pixmap, layout):
    # Measure the original page so even artwork outside the extracted text
    # regions (such as vector rules, stamps and footers) keeps its space.
    pixels = np.frombuffer(pixmap.samples_mv, dtype=np.uint8)
    ink = (pixels.reshape(pixmap.height, pixmap.width, pixmap.n) != 255).any(axis=2)
    rows = ink.any(axis=1).nonzero()[0]
    if not rows.size:
        return None
    cols = ink.any(axis=0).nonzero()[0]
    width, height = layout["width"], layout["height"]
    pt_x, pt_y = width / pixmap.width, height / pixmap.height
    bounds = pymupdf.Rect(cols[0] * pt_x, rows[0] * pt_y,
                          (cols[-1] + 1) * pt_x, (rows[-1] + 1) * pt_y)
    # Keep room for the full text boxes and the translated caption positions.
    for region in layout["regions"]:
        bounds |= pymupdf.Rect(region.get("captionBox", region["box"]))
    bounds = (bounds + (-12, -12, 12, 12)) & pymupdf.Rect(0, 0, width, height)
    # A sparse title page should not blow a short line up to the pane width.
    min_width = width * 2 / 3
    if bounds.width < min_width:
        center = (bounds.x0 + bounds.x1) / 2
        bounds.x0 = max(0, min(center - min_width / 2, width - min_width))
        bounds.x1 = bounds.x0 + min_width
    return list(bounds)


def _layout_blocks(blocks):
    for block in blocks:
        if block["type"] != 0:
            yield "art", block
            continue
        for direction, lines in groupby(block["lines"], key=lambda line: tuple(line["dir"])):
            if direction == (1, 0):
                yield "horizontal", dict(block, lines=list(lines))
            else:
                for line in lines:
                    yield "rotated", line


def _inline_runs(text, spans):
    # Paragraph recovery can insert spaces and remove discretionary hyphens.
    # Match printed characters before assigning any style to the joined text.
    glyphs = []
    for span in spans:
        flags = span["flags"]
        mark = (bool(flags & 16), bool(flags & 2), span["color"])
        glyphs.extend((ch, mark) for ch in span["text"] if not ch.isspace() and ch != "\u00ad")
    compact = "".join(ch for ch in text if not ch.isspace() and ch != "\u00ad")
    if not glyphs or "".join(ch for ch, _ in glyphs) != compact:
        return []
    marks = iter(mark for _, mark in glyphs)
    current = glyphs[0][1]
    styled = []
    for ch in text:
        if not ch.isspace() and ch != "\u00ad":
            current = next(marks)
        styled.append((current, ch))
    return [
        {"text": "".join(ch for _, ch in group), "bold": bold, "italic": italic,
         "color": "#%06x" % color}
        for (bold, italic, color), group in groupby(styled, key=lambda item: item[0])
    ]


def _text_region(text, box, spans):
    style = max(spans, key=lambda s: len(s["text"]), default={})
    runs = _inline_runs(text, [part for span in spans for part in span.get("style_spans", [span])])
    flags = style.get("flags", 0)
    return {
        "kind": "text", "text": text, "box": list(box),
        "size": style.get("size", 12), "color": "#%06x" % style.get("color", 0),
        "serif": bool(flags & 4),
        "bold": all(run["bold"] for run in runs) if runs else bool(flags & 16),
        "italic": all(run["italic"] for run in runs) if runs else bool(flags & 2),
        "runs": runs,
    }


def _display_formula_boxes(blocks):
    # A radical or bracket can arrive in its own text block. Merge touching
    # parts of the same printed row so reflow shows the equation as one crop.
    boxes = []
    for block in blocks:
        box = pymupdf.Rect(block["bbox"])
        for previous in boxes[:]:
            overlap = min(previous.y1, box.y1) - max(previous.y0, box.y0)
            gap = max(previous.x0 - box.x1, box.x0 - previous.x1, 0)
            # Limits above/below a large operator often have a small
            # vertical gap. Require a narrow, horizontally nested script.
            small, large = sorted((box, previous), key=lambda r: r.width)
            limit = (
                -3 <= overlap <= 0 and small.width <= 18 and small.height <= 12
                and large.x0 <= small.x0 and small.x1 <= large.x1
            )
            if limit or (overlap > 0 and gap <= 4):
                box |= previous
                boxes.remove(previous)
        boxes.append(box)
    return boxes


def page_geometry(doc, number):
    page = doc[number - 1]
    width, height = page.rect.width, page.rect.height
    blocks = preserve_ruled_tables(page, page.get_text("dict", sort=True, flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_LIGATURES)["blocks"])
    blocks = render_labelled_figures(page, blocks)
    if not page.rotation:
        blocks = reading_order(blocks, width)
    regions = []
    redactions = []
    can_overlay = page.rotation == 0
    formulas = {}
    def prepared_blocks():
        for kind, group in groupby(_layout_blocks(blocks), key=lambda item: item[0]):
            run = [block for _, block in group]
            if kind == "horizontal":
                for block in preserve_math(run, formulas, page.rotation_matrix):
                    yield ("art" if block["type"] == 1 else kind), block
            else:
                for block in run:
                    yield kind, block

    for kind, group in groupby(prepared_blocks(), key=lambda item: item[0]):
        run = [block for _, block in group]
        if kind == "rotated":
            for line in run:
                spans = line["spans"]
                text = "".join(span["text"] for span in spans).strip()
                if not text:
                    continue
                quad = pymupdf.recover_line_quad(line)
                dx, dy = line["dir"]
                region = _text_region(text, quad.rect * page.rotation_matrix,
                                      spans)
                # Rotate a horizontal HTML text box around its upper-left corner.
                region["frame"] = [quad.ul.x, quad.ul.y, abs(quad.ur - quad.ul),
                                   abs(quad.ll - quad.ul), math.degrees(math.atan2(dy, dx))]
                regions.append(region)
                redactions.extend(pymupdf.recover_quad(line["dir"], span) for span in spans)
            continue
        if kind == "art":
            for is_formula, group in groupby(run, key=lambda block: bool(block.get("formula"))):
                if is_formula:
                    regions.extend({"kind": "formula", "box": list(box * page.rotation_matrix)}
                                   for box in _display_formula_boxes(group))
                else:
                    for block in group:
                        if block["type"] == 1:
                            rect = pymupdf.Rect(block["bbox"]) * page.rotation_matrix
                            regions.append({"kind": "table" if block.get("table") else "image", "box": list(rect)})
            continue

        spans = []
        for block in run:
            for line in block["lines"]:
                for span in line["spans"]:
                    if span["text"].strip():
                        rect = pymupdf.Rect(span["bbox"])
                        center = (rect.tl + rect.br) * 0.5
                        spans.append((center, span))
                        redactions.append(rect)
        for paragraph in paragraph_blocks(run, 0):
            rect = pymupdf.Rect(paragraph.bbox)
            members = [span for center, span in spans if center in rect]
            regions.append(_text_region(paragraph.text, rect * page.rotation_matrix, members))

    if can_overlay:
        add_caption_space(regions, page.rect)

    return {
        "version": 1, "page": number, "count": len(doc), "width": width, "height": height,
        "regions": regions, "formulas": formulas,
        "redactions": [
            [list(point) for point in shape] if isinstance(shape, pymupdf.Quad) else list(shape)
            for shape in redactions
        ] if can_overlay else [],
    }


def _fit_ruled_title(page, regions):
    """Recover the space allocated to a centered title between header rules."""
    if page.number != 0 or page.rotation:
        return
    rules = []
    for path in page.get_cdrawings():
        rect = pymupdf.Rect(path["rect"])
        if (len(path["items"]) == 1 and path["items"][0][0] in ("l", "re")
                and rect.y0 < page.rect.height * 0.25
                and rect.width >= page.rect.width * 0.45 and rect.height <= 6):
            stroke = (path.get("width") or 0) / 2
            rules.append(pymupdf.Rect(rect.x0, rect.y0 - stroke, rect.x1, rect.y1 + stroke))
    rules.sort(key=lambda rect: rect.y0)
    for upper, lower in zip(rules, rules[1:]):
        if abs(upper.x0 - lower.x0) > 3 or abs(upper.x1 - lower.x1) > 3:
            continue
        left, right = max(upper.x0, lower.x0), min(upper.x1, lower.x1)
        title = [r for r in regions if r["kind"] == "text"
                 and upper.y1 <= r["box"][1] < r["box"][3] <= lower.y0
                 and left <= r["box"][0] < r["box"][2] <= right]
        if not title or any(
            not r["bold"] or r["size"] < 13
            or abs(r["box"][0] + r["box"][2] - left - right) > 1.5 * r["size"]
            for r in title
        ):
            continue
        title.sort(key=lambda r: r["box"][1])
        # Split the available space between the original lines. This preserves
        # the saved paragraphs and alignments while allowing longer translations.
        edges = [max(upper.y1 + 3, title[0]["box"][1] - 3)]
        edges.extend((a["box"][3] + b["box"][1]) / 2 for a, b in zip(title, title[1:]))
        edges.append(min(lower.y0 - 3, title[-1]["box"][3] + 3))
        for region, top, bottom in zip(title, edges, edges[1:]):
            region["titleBox"] = [left + 3, top, right - 3, bottom]
        break


def _separate_math_rows(regions):
    """Reserve disjoint fitting areas without changing saved paragraph IDs."""
    rows = sorted(
        (r for r in regions if r["kind"] == "text" and not (
            r.get("frame") or r.get("titleBox") or r.get("captionBox") or r.get("panelLabel")
        )),
        key=lambda r: r["box"][1],
    )
    for i, upper in enumerate(rows):
        x, top, right, bottom = upper["box"]
        for j in range(i + 1, len(rows)):
            lower = rows[j]
            left, y, end, base = lower["box"]
            if y >= bottom:
                break
            if base <= bottom or "BBLMATH" not in lower["text"] + upper["text"]:
                continue
            em = min(upper["size"], lower["size"])
            if min(right, end) - max(x, left) < em or y - top < em:
                continue
            # Oversized math metrics can extend into the next line. Older
            # imports can even have a whole trailing script in its own row.
            # Keep at least one line for that fragment.
            split = min((bottom + y) / 2, base - 1.1 * em)
            if split < y:
                continue
            bottom = split
            upper["box"] = [x, top, right, split]
            lower["box"] = [left, split, end, base]


def _has_scan_under_text(page, regions):
    # A scan may be one page image or a stack of horizontal strips.
    # Only inspect glyph painting modes when wide images cover most of
    # the page. Ordinary papers can have a few invisible search labels.
    bounds = page.rect
    strips = []
    for region in regions:
        if region["kind"] != "image":
            continue
        box = pymupdf.Rect(region["box"]) & bounds
        if box.width >= 0.8 * bounds.width:
            strips.append((box.y0, box.y1))
    end = covered = 0
    for top, bottom in sorted(strips):
        covered += max(0, bottom - max(top, end))
        end = max(end, bottom)
    if covered < 0.75 * bounds.height:
        return False
    traces = page.get_texttrace()
    total = sum(len(span["chars"]) for span in traces)
    invisible = sum(len(span["chars"]) for span in traces if span["type"] == 3)
    return total > 0 and invisible >= 0.8 * total


def render_geometry(doc, geometry):
    layout = dict(geometry)
    page = doc[layout.pop("page") - 1]
    redactions = layout.pop("redactions")
    layout["regions"] = [dict(region) for region in layout["regions"]]
    _fit_ruled_title(page, layout["regions"])
    if layout["formulas"]:
        _separate_math_rows(layout["regions"])
    original = _page_pixmap(page)
    layout["contentBox"] = _content_box(original, layout)
    layout["original"] = _snapshot(original)
    layout["background"] = None
    if redactions and _has_scan_under_text(page, layout["regions"]):
        # Erasing hidden OCR glyphs cannot remove ink baked into an image.
        # Reflow the saved passages and offer the intact scan once, including
        # any diagrams, instead of interleaving strips with duplicated text.
        layout["regions"] = [r for r in layout["regions"] if r["kind"] == "text"]
        layout["regions"].append({"kind": "image", "box": list(page.rect)})
        return layout
    if redactions:
        if layout["formulas"]:
            for formula in layout["formulas"].values():
                # Include the stroke, not just the mathematical glyph bounds.
                box = pymupdf.Rect(formula["box"]) + (-0.5, -0.5, 0.5, 0.5)
                page.add_redact_annot(box, fill=False, cross_out=False)
            page.apply_redactions(images=0, graphics=1, text=1)
        for coords in redactions:
            shape = pymupdf.Quad(coords) if isinstance(coords[0], list) else pymupdf.Rect(coords)
            page.add_redact_annot(shape, fill=False, cross_out=False)
        page.apply_redactions(images=0, graphics=0)
        layout["background"] = _snapshot(_page_pixmap(page))
    return layout


def preview_page(doc, number):
    return render_geometry(doc, page_geometry(doc, number))
