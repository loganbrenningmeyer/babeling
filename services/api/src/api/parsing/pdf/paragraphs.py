"""Recover paragraphs from adjacent lines of horizontal PDF text."""

import itertools
from collections import Counter
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from statistics import median
from typing import Any

from .document import PdfBlock

_LIST_ITEM = re.compile(r"^(?:[•◦▪‣*–-]|\(?\d{1,3}[.)]|[a-zA-Z][.)])\s")
_DOT_LEADERS = re.compile(r"(?:\.\s*){4,}")
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")


BBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class Line:
    text: str
    bbox: BBox
    baseline: float
    size: float
    font: str
    prose: bool
    bold: bool


def _bounds(first: BBox, second: BBox) -> BBox:
    return (
        min(first[0], second[0]),
        min(first[1], second[1]),
        max(first[2], second[2]),
        max(first[3], second[3]),
    )


def _visual_lines(raw_block: dict[str, Any]) -> Iterator[Line]:
    pending = None
    trailing_space = False
    for raw in raw_block.get("lines", []):
        spans = raw.get("spans", [])
        text = "".join(s["text"] for s in spans).strip()
        if not text:
            continue
        # Use the dominant span so an inline emphasis or footnote need not end a paragraph.
        counts = Counter()
        for span in spans:
            counts[span["font"]] += len(span["text"].strip())
        style = max(spans, key=lambda s: (counts[s["font"]], len(s["text"].strip())))
        # For a run-in heading, take the same-size regular prose after the
        # bold lead-in as the paragraph's style. The original spans still
        # supply the bolding in both panes.
        runs = [
            part
            for span in spans
            for part in span.get("style_spans", [span])
            if any(char.isalpha() for char in part["text"])
        ]
        if runs and runs[0]["flags"] & 16:
            heading = runs[0]
            style = next(
                (
                    run for run in runs[1:]
                    if not run["flags"] & 16
                    and abs(run["size"] - heading["size"]) < 0.1 * heading["size"]
                    and abs(run["origin"][1] - heading["origin"][1]) < 0.2 * heading["size"]
                ),
                style,
            )
        line = Line(
            text,
            tuple(raw["bbox"]),
            style["origin"][1],
            style["size"],
            style["font"],
            tuple(raw["dir"]) == (1, 0) and not (style["flags"] & 8),  # monospaced
            bool(style["flags"] & 16),
        )
        # Justified scans can separate word groups with both a trailing
        # space and a larger gap. Keep these eligible for paragraph joins.
        justified = (
            pending is not None and trailing_space and pending.font == line.font
            and len(raw_block["lines"]) >= 4 and len(pending.text) >= 10
            and line.bbox[0] - pending.bbox[2] <= 2 * line.size
        )
        # TeX can emit a new PyMuPDF line after a wide inter-sentence space.
        if (
            pending
            and abs(line.baseline - pending.baseline) < 0.2 * line.size
            and -0.1 * line.size <= line.bbox[0] - pending.bbox[2]
            and (
                line.bbox[0] - pending.bbox[2] <= 1.5 * line.size
                or justified
                or _DOT_LEADERS.search(pending.text)
            )
        ):
            gap = line.bbox[0] - pending.bbox[2]
            # Some PDFs emit the bold lead-in and the same-line prose as
            # separate fragments. The regular fragment sets continuation.
            continuation = line if (
                pending.bold and not line.bold
                and abs(line.size - pending.size) < 0.1 * pending.size
                and any(char.isalpha() for char in line.text)
            ) else pending
            pending = replace(
                continuation,
                text=pending.text + " " + line.text,
                bbox=_bounds(pending.bbox, line.bbox),
                prose=pending.prose and line.prose and (justified or gap < 1.5 * line.size),
            )
        else:
            if pending:
                yield pending
            pending = line
        trailing_space = spans[-1]["text"].endswith(" ")
    if pending:
        yield pending


def _continues(
    previous: Line, line: Line, right_edge: float, usual_spacing: float
) -> bool:
    em = previous.size
    if not (
        previous.prose
        and line.prose
        and em > 0
        and line.font == previous.font
        and abs(line.size - em) < 0.1 * em
    ):
        return False
    # An inward indent starts a paragraph. Allow an indented first line to
    # return to the margin, while keeping separate columns and centered lines apart.
    indent = (line.bbox[0] - previous.bbox[0]) / em
    pitch = (line.baseline - previous.baseline) / em
    if not (-3 <= indent <= 0.4 and 0.65 <= pitch <= min(2.3, 1.3 * usual_spacing)):
        return False
    # Centered display lines and dot leaders (e.g. contents entries) have
    # intentional line endings, even when their font matches the body text.
    center_shift = (
        line.bbox[0] + line.bbox[2] - previous.bbox[0] - previous.bbox[2]
    ) / 2
    if abs(indent) > 0.4 and abs(center_shift) < 0.3 * em:
        return False
    if (
        _LIST_ITEM.match(line.text)
        or _DOT_LEADERS.search(previous.text)
        or _DOT_LEADERS.search(line.text)
    ):
        return False
    # A short last line is evidence of a break even when there is no extra leading.
    width = previous.bbox[2] - previous.bbox[0]
    return width >= 7 * em and max(right_edge, line.bbox[2]) - previous.bbox[2] <= max(
        2 * em, width * 0.13
    )


def _join_lines(lines: list[Line]) -> str:
    parts = [lines[0].text]
    for line in lines[1:]:
        prior = parts[-1]
        if prior.endswith("\u00ad"):
            parts[-1] = prior[:-1]
        elif not (
            prior.endswith(("-", "‐"))
            or (_CJK.match(prior[-1]) and _CJK.match(line.text[0]))
        ):
            parts.append(" ")
        parts.append(line.text)
    return "".join(parts)


def paragraph_blocks(
    raw_blocks: Iterable[dict[str, Any]], start_index: int
) -> Iterator[PdfBlock]:
    """Process one uninterrupted run of text blocks on one physical page."""
    lines = [line for block in raw_blocks for line in _visual_lines(block)]
    if not lines:
        return
    # Measure leading in units of font size. This admits double-spaced prose
    # while detecting a blank line in an otherwise single-spaced passage.
    pitches = []
    for prev, line in itertools.pairwise(lines):
        if (
            prev.size > 0
            and prev.font == line.font
            and abs(line.bbox[0] - prev.bbox[0]) <= 3 * prev.size
        ):
            pitch = (line.baseline - prev.baseline) / prev.size
            if 0.65 <= pitch <= 2.3:
                pitches.append(pitch)
    usual_spacing = median(pitches) if pitches else 1.2

    start = 0
    bbox = lines[0].bbox
    for index in range(1, len(lines) + 1):
        if index < len(lines) and _continues(
            lines[index - 1], lines[index], bbox[2], usual_spacing
        ):
            bbox = _bounds(bbox, lines[index].bbox)
            continue
        yield PdfBlock(
            type="text",
            block_index=start_index,
            tag="p",
            bbox=tuple(round(v, 2) for v in bbox),
            text=_join_lines(lines[start:index]),
        )
        if index < len(lines):
            start_index += 1
            start = index
            bbox = lines[index].bbox
