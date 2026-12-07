"""Build reader navigation over saved EPUB pages without repaginating them."""
from collections import defaultdict
from pathlib import PurePosixPath
import re

from sqlalchemy import func, select

from api.database.models import DocumentPage, DocumentPageBlock
from api.schemas.documents import DocumentSectionOut


def split_file(section):
    path, _, fragment = section.section_key.partition("#")
    path = PurePosixPath(path)
    match = re.fullmatch(r"(.*?split[_-]?)(\d+)", path.stem, re.I)
    if not match:
        return None
    fallback = not fragment and section.title == path.stem.replace("_", " ").replace("-", " ").strip()
    return (path.parent, match[1], path.suffix), int(match[2]), fallback


def words(value):
    return re.findall(r"[^\W_]+", (value or "").casefold())


def reader_sections(db, doc, sections):
    """Return display sections and the owning display section for each stored section."""
    rows = {s.id: DocumentSectionOut.model_validate(s, from_attributes=True) for s in sections}
    files = {s.id: split_file(s) for s in sections} if doc.source_kind == "epub" else {}
    families = {f[0] for f in files.values() if f and f[2]}
    if not families:
        return list(rows.values()), rows

    # A single-page reader request needs the same contents as a full-document request.
    starts = {s.first_page_number for s in sections if files[s.id] and files[s.id][0] in families}
    opening = select(
        DocumentPage.page_number.label("page"), DocumentPageBlock.tag.label("tag"),
        func.substr(DocumentPageBlock.text, 1, 256).label("text"),
        func.row_number().over(partition_by=DocumentPage.id,
                               order_by=DocumentPageBlock.block_index).label("position"),
    ).join_from(DocumentPage, DocumentPageBlock).where(
        DocumentPage.document_id == doc.id, DocumentPage.page_number.in_(starts),
        DocumentPageBlock.block_type == "text",
    ).subquery()
    samples = defaultdict(list)
    for page, tag, value in db.execute(select(opening.c.page, opening.c.tag, opening.c.text)
                                      .where(opening.c.position <= 3).order_by(opening.c.page, opening.c.position)):
        samples[page].append((tag, value))

    headings = {}
    for s in sections:
        file = files[s.id]
        if not file or not file[2]:
            continue
        parts = []
        for tag, value in samples[s.first_page_number]:
            if tag not in {"h1", "h2", "h3", "h4", "h5", "h6"} or len(value) >= 256:
                break
            parts.append(value)
        if parts:
            headings[s.id] = parts
        elif samples[s.first_page_number]:
            first = samples[s.first_page_number][0][1]
            if first.casefold() in {"contents", "table of contents"}:
                headings[s.id] = [first]

    # Some converted books point an introduction fragment at the title page. Recover
    # its publisher label only with title-page evidence and a unique matching heading.
    book_title = doc.source_file_title or doc.title
    title_words = set(words(book_title) + words(doc.source_file_author))
    parent_ids = {s.parent_section_id for s in sections}
    for s in sections:
        file = files[s.id]
        if not file or file[2] or not s.section_key.partition("#")[2] or s.id in parent_ids:
            continue
        first = samples[s.first_page_number][:2]
        if len(first) != 2 or not all(words(t) and set(words(t)) <= title_words for _, t in first):
            continue
        label = words(s.title)
        matches = [key for key, parts in headings.items()
                   if files[key][0] == file[0] and files[key][1] > file[1]
                   and label in (words(" ".join(parts)), words(" by ".join(parts)))]
        if len(matches) == 1:
            headings[matches[0]] = [s.title]
            rows[s.id].title = book_title

    visible = []
    owners = {}
    previous = None
    has_owner = False
    for s in sections:
        row, file = rows[s.id], files[s.id]
        if s.id in headings:
            row.title = " — ".join(headings[s.id])
        elif (file and file[2] and has_owner and previous and previous[0] == file[0]
              and previous[1] + 1 == file[1] and s.id not in parent_ids
              and visible[-1].last_page_number + 1 == row.first_page_number):
            owner = visible[-1]
            owner.last_page_number = row.last_page_number
            owners[s.id] = owner
            previous = file
            continue
        has_owner = not (file and file[2]) or s.id in headings
        if not has_owner:
            # A gap may represent omitted front/back matter. Keep its page reachable.
            row.title = f"Page {row.first_page_number}"
        visible.append(row)
        owners[s.id] = row
        previous = file
    return visible, owners
