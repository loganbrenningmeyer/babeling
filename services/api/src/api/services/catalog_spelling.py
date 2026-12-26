"""Project a published alignment into reading coordinates, after all source repairs."""

import hashlib
import json
import os

from sqlalchemy import text

from api.services.catalog_storage import release_pin

# The published Spanish text has one transcription error, not a historical spelling.
# Both ILCE (p. 35) and Libro al Viento (p. 50) read "Íbase a mis pajas". The digest
# names the exact pane, so the correction holds in every release that carries it.
LAZARILLO = (
    "4b532547419655744880c69151942eea913f9a9c6af2f4a37b819be946dac6a3",
    [[311, 312, "êbase", "Íbase", 10, 3]],
)


def project(data, side, edits):
    """Return a new view. Never write this view back to the alignment store."""
    pane = data[side]
    words, spaces = pane["words"], pane["spaces"]
    starts = {}
    last = 0
    for start, end, old, new, sentence, paragraph in edits:
        if not (
            last <= start < end <= len(words)
            and "".join(words[start:end]) == old
            and not any(spaces[start : end - 1])
            and pane["sentIds"][start:end] == [sentence] * (end - start)
            and pane["parIds"][start:end] == [paragraph] * (end - start)
        ):
            return data  # A different tokenization must never get a partial patch.
        starts[start] = end, new
        last = end

    view = dict(pane)
    view["originalWords"] = {
        str(i): "".join(words[i:end]) for i, (end, _) in starts.items()
    }
    updated = words.copy()
    for start, (_, new) in starts.items():
        updated[start] = new
    if all(end == start + 1 for start, (end, _) in starts.items()):
        return {**data, side: {**view, "words": updated}}

    # One visible token owns the union of the links from all compound members.
    spans = []
    index = {}
    i = 0
    while i < len(words):
        end = starts[i][0] if i in starts else i + 1
        for member in range(i, end):
            index[member] = len(spans)
        spans.append((i, end))
        i = end
    view["originalWords"] = {
        str(index[int(i)]): w for i, w in view["originalWords"].items()
    }
    view["sourceWordIds"] = [i for i, _ in spans]
    view["words"] = [updated[i] for i, _ in spans]
    view["spaces"] = [spaces[end - 1] for _, end in spans]
    for key in ("sentIds", "parIds"):
        view[key] = [pane[key][i] for i, _ in spans]

    def remap(ids):
        return list(dict.fromkeys(index[int(i)] for i in ids))

    for key in ("sentToWordIds", "parToWordIds"):
        view[key] = {k: remap(ids) for k, ids in pane[key].items()}
    forward, reverse = (
        ("srcToTgt", "tgtToSrc") if side == "src" else ("tgtToSrc", "srcToTgt")
    )
    links = data["align"]
    merged = {}
    for k, ids in links[forward].items():
        merged.setdefault(str(index[int(k)]), []).extend(ids)
    maps = {
        forward: {k: sorted(set(ids)) for k, ids in merged.items()},
        reverse: {k: remap(ids) for k, ids in links[reverse].items()},
    }
    return {**data, side: view, "align": maps}


def reading_alignment(db, page_id, reading, reference, data):
    """Shared editions only. Hold, layout change or release rotation disables stale overlays."""
    if (
        not data
        or not os.getenv("CATALOG_BUCKET_RELEASES")
        or db.get_bind().dialect.name != "postgresql"
    ):
        return data
    row = db.execute(
        text("""
        SELECT b.book_id, b.original_lang, b.build_signature, b.catalog_release, s.release_sha, s.edits, s.pane_sha, op.id AS original_page
        FROM document_pages p
        JOIN catalog_editions e ON e.document_id=p.document_id AND e.lang=:reading
        JOIN catalog_books b ON b.book_id=e.book_id
        JOIN catalog_publication pub ON pub.book_id=b.book_id AND pub.hold_reason IS NULL
        JOIN catalog_language_pairs pair ON pair.book_id=b.book_id
            AND pair.reading_lang=e.lang AND pair.reference_lang=:reference
        JOIN catalog_editions orig ON orig.book_id=b.book_id AND orig.lang=b.original_lang
        JOIN document_pages op ON op.document_id=orig.document_id AND op.page_number=p.page_number
        LEFT JOIN catalog_spelling s ON s.page_id=op.id
        JOIN catalog_reading_view v ON v.document_id=orig.document_id
            AND v.build_signature=b.build_signature AND (s.page_id IS NULL OR v.layout=s.layout) AND v.revision='core-v1'
        WHERE p.id=:page AND b.original_lang IN (:reading,:reference)
            AND (s.page_id IS NOT NULL OR (b.book_id='lazarillo' AND op.id=235457))
    """),
        {"reading": reading, "reference": reference, "page": page_id},
    ).first()
    if not row:
        return data
    pin = release_pin(row) or {}
    # The pinned archive contains a transcription error, not a historical spelling.
    # Both ILCE (p. 35) and Libro al Viento (p. 50) read "Íbase a mis pajas".
    if (
        row.book_id == "lazarillo" and row.original_page == 235457
        and row.original_lang == "es" and row.release_sha is None
        and pin.get("sha256")
    ):
        side = "src" if reading == "es" else "tgt"
        if pane_digest(data[side]) == LAZARILLO[0]:
            fixed = project(data, side, LAZARILLO[1])
            if fixed is not data:
                # Don't send the corrupt form back to dictionary or pronunciation.
                fixed[side].pop("originalWords", None)
            return fixed
    if (pin.get("sha256"), pin.get("build"), pin.get("release")) != (
        row.release_sha,
        row.build_signature,
        row.catalog_release,
    ):
        return data
    side = "src" if row.original_lang == reading else "tgt"
    if pane_digest(data[side]) != row.pane_sha:
        return data
    return project(data, side, row.edits)


def pane_digest(pane):
    raw = [pane[key] for key in ("words", "spaces", "sentIds", "parIds")]
    return hashlib.sha256(
        json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
