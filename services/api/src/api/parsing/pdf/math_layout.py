"""Keep typeset math as page artwork while the surrounding prose is translated."""

import re
from itertools import groupby

import pymupdf


# TeX Gyre / TX papers can pair Libertine Math variables with separate
# symbol, extension and math-italic fonts for operators and brackets.
_MATH_FONT = re.compile(r"cmmi|cmsy|cmex|msbm|msam|symbol|math|^tx(?:sy|ex|mi)", re.I)


def _math_span(span):
    font = span["font"].split("+")[-1].lower()
    text = span["text"].strip()
    if _MATH_FONT.search(font):
        return True
    if re.match(r"cm(?:r|bx|ss|ti)\d", font):
        # Computer Modern Roman is also a common body font.
        return not re.search(r"[a-zA-Z]{3,}", text) or text in {
            "min", "max", "log", "exp", "sin", "cos", "lim"
        }
    return False


def _math_marks(spans):
    """Attach upright TeX subscripts such as c_text to their math glyphs."""
    marks = list(map(_math_span, spans))
    for i, (base, span) in enumerate(zip(spans, spans[1:]), 1):
        font = span["font"].split("+")[-1].lower()
        if (
            marks[i - 1] and re.match(r"cmr\d", font)
            and 0.55 * base["size"] <= span["size"] <= 0.85 * base["size"]
            and 0.05 * base["size"] < span["origin"][1] - base["origin"][1] < 0.5 * base["size"]
            and abs(span["bbox"][0] - base["bbox"][2]) < 0.35 * base["size"]
        ):
            marks[i] = True
    return marks


def _math_line(line):
    # A TeX row can break between the upper and lower scripts of a
    # variable. The first fragment may contain only Roman and bold glyphs,
    # with the first math-italic glyph in a later PDF block.
    spans = line["spans"]
    for base, script in zip(spans, spans[1:]):
        if (
            re.match(r"cm(?:r|bx)\d", base["font"].split("+")[-1], re.I)
            and re.match(r"cm(?:r|bx)\d", script["font"].split("+")[-1], re.I)
            and _math_span(base) and base["text"].strip() and script["text"].strip()
            and 0.5 * base["size"] <= script["size"] <= 0.85 * base["size"]
            and abs(script["origin"][1] - base["origin"][1]) > 0.1 * base["size"]
            and abs(script["bbox"][0] - base["bbox"][2]) < 0.35 * base["size"]
        ):
            return True
    for span in line["spans"]:
        if not _math_span(span):
            continue
        # A page number or a short word in Computer Modern body type is
        # insufficient evidence. Look for math fonts or an actual operator.
        if _MATH_FONT.search(span["font"].split("+")[-1]):
            if span["text"].strip():
                return True
        elif re.search(r"[∑∫∈∼=+−]", span["text"]):
            return True
    return False


def _bounds(items):
    rect = pymupdf.Rect(items[0]["bbox"])
    for item in items[1:]:
        rect |= pymupdf.Rect(item["bbox"])
    return rect


def preserve_math(blocks, formulas, rotation):
    """Join fragments sharing a printed math row before paragraph reconstruction."""
    lines = [line for block in blocks for line in block["lines"]]
    if not any(map(_math_line, lines)):
        yield from blocks
        return
    # Sorting blocks by their bottom edge can put a detached integral
    # or subscript before the paragraph that ends on its printed row.
    # Restore only those local inversions, never reorder entire columns.
    blocks = list(blocks)
    for i in range(1, len(blocks)):
        current = blocks[i]
        if not current["lines"] or not _math_line(current["lines"][-1]):
            continue
        j = i
        while j:
            prev = blocks[j - 1]
            if (prev.get("number", -1) <= current.get("number", -1)
                    or "bbox" not in current or "bbox" not in prev
                    or prev["bbox"][1] < current["bbox"][1]
                    or prev["bbox"][2] < current["bbox"][0] - 12
                    or prev["bbox"][0] > current["bbox"][2] + 12
                    or any(s["text"].strip() and not _math_span(s)
                           for line in prev["lines"] for s in line["spans"])):
                break
            blocks[j] = prev
            j -= 1
        blocks[j] = current
    lines = [line for block in blocks for line in block["lines"]]
    # Keep ordinary same-baseline sentence fragments in their original block.
    # Paragraph reconstruction uses those block boundaries to join them.
    owners = [i for i, block in enumerate(blocks) for _ in block["lines"]]
    for owner, items in groupby(_math_rows(lines, owners, formulas, rotation), key=lambda pair: pair[0]):
        rows = [item for _, item in items]
        if owner is None:
            yield from rows
        else:
            yield {"type": 0, "lines": rows}


def _math_rows(lines, owners, formulas, rotation):
    pending = set(range(len(lines)))
    for i, line in enumerate(lines):
        if i not in pending:
            continue
        pending.remove(i)
        row = [line]
        if _math_line(line):
            rect = pymupdf.Rect(line["bbox"])
            # TeX emits superscripts, subscripts, and equation numbers as
            # separate lines or blocks, sometimes out of horizontal order.
            changed = True
            while changed:
                changed = False
                for j in sorted(pending):
                    other = lines[j]
                    box = pymupdf.Rect(other["bbox"])
                    overlap = min(rect.y1, box.y1) - max(rect.y0, box.y0)
                    gap = max(box.x0 - rect.x1, rect.x0 - box.x1, 0)
                    other_text = "".join(s["text"] for s in other["spans"])
                    number = re.fullmatch(r"\s*\(\d+[a-z]?\)\s*", other_text)
                    if overlap < 0.55 * min(rect.height, box.height):
                        continue
                    # Tall symbol-font metrics can span two printed lines. Use
                    # the type size for horizontal distance, never the box height.
                    em = max(s["size"] for s in line["spans"])
                    math_fragment = all(_math_span(s) or not s["text"].strip() for s in other["spans"])
                    prose_baselines = [s["origin"][1] for s in line["spans"]
                                       if not _math_span(s) and s["text"].strip()]
                    # Detached operators on the next row can overlap a tall
                    # symbol box. A continuation belongs at a row edge.
                    if (prose_baselines and math_fragment and box.x0 > rect.x0 + em
                            and box.x1 < rect.x1 - em and box.y0 > max(prose_baselines)):
                        continue
                    if prose_baselines and not math_fragment and not number and not any(
                        abs(s["origin"][1] - base) < 0.35 * em
                        for s in other["spans"] if not _math_span(s) and s["text"].strip()
                        for base in prose_baselines
                    ):
                        continue
                    if not number and gap > (2 if math_fragment else 0.9) * em:
                        continue
                    if gap > (12 if number and not prose_baselines else 9) * em:
                        continue
                    row.append(other)
                    pending.remove(j)
                    changed = True
                    rect.x0 = min(rect.x0, box.x0)
                    rect.x1 = max(rect.x1, box.x1)
        spans = [s for part in sorted(row, key=lambda l: l["bbox"][0]) for s in part["spans"]]
        if not any(map(_math_line, row)):
            yield owners[i], line
            continue
        bounds = _bounds(row)
        marks = _math_marks(spans)
        prose_spans = [s for s, is_math in zip(spans, marks) if not is_math]
        prose = " ".join(s["text"] for s in prose_spans)
        words = re.findall(r"[^\W\d_]+", prose.lower())
        function_definition = re.fullmatch(r"\s*[A-Z]{1,8}\s*", prose) and any("=" in s["text"] for s in spans)
        # Some publishers use the body face for isolated variables and
        # functions inside display equations. Keep the row as artwork when
        # TX operators and an equation sign confirm the mathematical context.
        tx_equation = (
            any(s["font"].split("+")[-1].lower().startswith(("txmi", "txex", "txsy")) for s in spans)
            and any("=" in s["text"] or "∑" in s["text"] for s in spans)
            and all(len(w) == 1 or w in {"exp", "log", "sin", "cos", "with", "and"} for w in words)
        )
        if (function_definition or tx_equation or
                all(w in {"where", "and", "for", "if", "with", "otherwise"} for w in words)):
            yield None, {"type": 1, "bbox": tuple(bounds), "formula": True}
            continue
        body = max(prose_spans, key=lambda s: len(s["text"]))
        style_spans = []
        for math, group in groupby(zip(marks, spans), key=lambda pair: pair[0]):
            run = [span for _, span in group]
            raw = "".join(s["text"] for s in run)
            if not math or not raw.strip():
                style_spans.extend(run)
                continue
            box = _bounds(run)
            # Some symbol fonts report a descent almost a full em below
            # the baseline. Exclude neighboring prose from the artwork crop.
            baseline = body["origin"][1]
            for neighbor in lines:
                if any(neighbor is part for part in row):
                    continue
                for span in neighbor["spans"]:
                    if not span["text"].strip() or abs(span["origin"][1] - baseline) < 0.7 * body["size"]:
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    if x1 <= box.x0 or x0 >= box.x1:
                        continue
                    if baseline < y0 < box.y1:
                        box.y1 = y0
                    # A neighboring symbol can itself report an oversized
                    # descent; keep the current row's superscript ascenders.
                    previous_bottom = min(y1, span["origin"][1] + 0.24 * span["size"])
                    if box.y0 < previous_bottom < baseline:
                        box.y0 = previous_bottom
            key = f"BBLMATH{len(formulas) + 1}X"
            formulas[key] = {
                "box": list(box * rotation), "alt": raw.strip(),
                "em": body["size"], "descent": (box.y1 - body["origin"][1]) / body["size"],
            }
            style_spans.append(dict(body, text=" " + key + " "))
        synthetic = dict(body, text="".join(s["text"] for s in style_spans),
                         bbox=tuple(bounds), style_spans=style_spans)
        yield owners[i], dict(line, bbox=tuple(bounds), spans=[synthetic])
