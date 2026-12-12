"""Reading order for papers with two body columns and spanning figures."""

from itertools import groupby

import pymupdf


def reading_order(blocks, width):
    # Require repeated long lines on both sides of a central gutter. Short
    # labels, bylines and lists alone aren't evidence of columns.
    mid = width / 2
    sides = [[], []]
    for block in blocks:
        for line in block.get("lines", []):
            x, y, right, bottom = line["bbox"]
            if (right - x < width * 0.28 or line["dir"] != (1, 0)
                    or sum(len(s["text"]) for s in line["spans"]) < 28):
                continue
            if mid - width * 0.09 <= right <= mid + 2:
                sides[0].append((y, bottom, right))
            elif mid - 2 <= x <= mid + width * 0.09:
                sides[1].append((y, bottom, x))

    if any(len(side) < 3 for side in sides):
        return blocks
    starts = [min(y for y, _, _ in side) for side in sides]
    ends = [max(b for _, b, _ in side) for side in sides]
    top, bottom = max(starts), min(ends)
    if bottom - top < 30:
        return blocks

    # Short paragraph endings and inset abstracts pull the median away
    # from the gutter. Use the repeated edges nearest the page center.
    left_edge = sorted(edge for _, _, edge in sides[0])[-1 - len(sides[0]) // 10]
    right_edge = sorted(edge for _, _, edge in sides[1])[len(sides[1]) // 10]
    if right_edge - left_edge < 5:
        return blocks
    mid = (left_edge + right_edge) / 2

    # Some producers put parallel lines in the same extraction block.
    # Split only if every line clears the gutter and both sides contain
    # body-length text. Short table cells and paired labels stay together.
    separated = []
    for block in blocks:
        lines = block.get("lines", [])
        if (not lines or not block["bbox"][0] < mid < block["bbox"][2]
                or any(line["bbox"][0] < mid < line["bbox"][2] for line in lines)):
            separated.append(block)
            continue
        columns = [[line for line in lines if (line["bbox"][0] >= mid) == right]
                   for right in (False, True)]
        if not all(any(line["bbox"][2] - line["bbox"][0] >= width * 0.28 for line in col)
                   for col in columns):
            separated.append(block)
            continue
        for col in columns:
            box = pymupdf.Rect(col[0]["bbox"])
            for line in col[1:]:
                box |= pymupdf.Rect(line["bbox"])
            separated.append(dict(block, lines=col, bbox=tuple(box)))

    # A full-width heading, equation or illustration ends the current
    # column pair. Keep extraction order within each column and leave
    # multi-line blocks intact, especially table rows and panel labels.
    def spans_gutter(block):
        x, y, right, base = block["bbox"]
        return x < mid < right or base < min(starts) - 12 or y > max(ends) + 12

    ordered = []
    for spanning, group in groupby(separated, spans_gutter):
        if spanning:
            ordered.extend(group)
        else:
            ordered.extend(sorted(group, key=lambda block: block["bbox"][0] >= mid))
    return ordered
