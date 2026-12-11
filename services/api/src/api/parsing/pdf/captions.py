"""Find usable space for translated figure labels using printed panel geometry."""

import re

import pymupdf


def _panel_rows(images, label, em):
    # Labels can appear above a figure or between rows. Consider either edge.
    for above in (True, False):
        nearby = []
        for image in images:
            gap = label.y0 - image.y1 if above else image.y0 - label.y1
            if -0.15 * em <= gap <= 1.5 * em and min(image.width, image.height) >= 2 * em:
                nearby.append(image)
        yield sorted(nearby, key=lambda b: b.x0)


def _panel_width(images, label, em):
    best = None
    for row in _panel_rows(images, label, em):
        for i, first in enumerate(row):
            if first.x0 > label.x0 + em / 3 or first.x1 < label.x0 - em:
                continue
            right = first.x1
            for last in row[i:]:
                if last.x0 - right > 2 * em or abs(first.y0 - last.y0) > em or abs(first.y1 - last.y1) > em:
                    break
                right = max(right, last.x1)
                if right < label.x1 - em / 3:
                    continue
                offset = abs(first.x0 + right - label.x0 - label.x1) / 2
                if offset <= max(em, (right - first.x0) * 0.08):
                    candidate = (offset, right - first.x0, first.x0, right)
                    if best is None or candidate < best:
                        best = candidate
                if first.x0 + right >= label.x0 + label.x1:
                    break
    return best[2:] if best else None


def add_caption_space(regions, page_bounds):
    boxes = [pymupdf.Rect(r["box"]) for r in regions]
    images = [box for region, box in zip(regions, boxes) if region["kind"] == "image"]
    if not images:
        return
    for i, region in enumerate(regions):
        if region["kind"] != "text" or "frame" in region:
            continue
        box = boxes[i]
        em = region["size"]
        numbered = re.match(r"^(?:fig(?:ure)?\.?|table)\s+\d+\s*[.:]", region["text"], re.I)
        panel = None
        if not numbered and box.height <= 1.6 * em:
            panel = _panel_width(images, box, em)
        if not numbered and not panel:
            continue
        area = pymupdf.Rect(box)
        if panel:
            area.x0, area.x1 = panel
        # Only reserve blank space. Other labels, body columns, formulas and
        # artwork all act as obstacles, including space allocated earlier.
        floor = min(page_bounds.y1, box.y1 + (1.4 if panel else 3) * em)
        collision = False
        for j, obstacle in enumerate(boxes):
            if i == j or obstacle.x1 <= area.x0 or obstacle.x0 >= area.x1:
                continue
            if obstacle.y0 >= box.y1 - 0.15 * em:
                floor = min(floor, obstacle.y0 - 0.15 * em)
            elif obstacle.y1 > box.y0 + 0.15 * em:
                collision = True
                break
        if collision:
            continue
        area.y1 = max(box.y1, floor)
        region["captionBox"] = list(area)
        region["panelLabel"] = bool(panel)
        boxes[i] = area
