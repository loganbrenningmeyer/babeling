"""Resolve print references in compact source coordinates, before translation."""
from bisect import bisect_left, bisect_right
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
import posixpath
import re
from urllib.parse import unquote
from zipfile import ZipFile

from bs4 import NavigableString
from lxml import etree
from api.parsing.epub import EpubPage

ID = re.compile(r"(?:page[_-]?|pb)([0-9]+)$", re.I)
LABEL = re.compile(r"(?:[0-9]+|[ivxlcdm]+)", re.I)


def compact(text):
    return "".join(text.split())


def normalize_label(value):
    value = value.strip(' []{}()')
    return re.sub(r'^(?:p(?:age|g)?|s)\.?\s+(?=[0-9ivxlcdm]+$)', '', value, flags=re.I)


def explicit_targets(data):
    """EPUB 3 page-list, NCX pageList, and legacy Adobe page-map."""
    result = {}
    with ZipFile(BytesIO(data)) as z:
        base = '.'
        if 'META-INF/container.xml' in z.namelist():
            container = etree.fromstring(z.read('META-INF/container.xml'), etree.XMLParser(
                resolve_entities=False, no_network=True))
            package = container.find('.//{*}rootfile')
            if package is not None:
                base = posixpath.dirname(package.get('full-path')) or '.'
        for name in z.namelist():
            if not name.lower().endswith((".ncx", ".xhtml", ".html", ".xml")):
                continue
            raw = z.read(name)
            if not any(key in raw for key in (b'page-list', b'pageTarget', b'page-map', b'doc-pagelist')):
                continue
            root = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True, recover=True))
            if root is None:
                continue

            def add(href, label):
                if not href or not label or ':' in href:
                    return
                path, _, frag = unquote(href).partition('#')
                path = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
                result[posixpath.relpath(path, base), frag] = normalize_label(label)

            for node in root.findall('.//{*}pageTarget'):
                target = node.find('{*}content')
                if target is not None:
                    add(target.get('src'), node.findtext('.//{*}text'))
            if etree.QName(root).localname == 'page-map':
                for node in root.findall('{*}page'):
                    add(node.get('href'), node.get('name'))
            for nav in root.iter('{*}nav'):
                if ('page-list' in nav.get('{http://www.idpf.org/2007/ops}type', '').split()
                        or nav.get('role') == 'doc-pagelist'):
                    for link in nav.iterfind('.//{*}a'):
                        add(link.get('href'), ''.join(link.itertext()).strip())
    return result


class References:
    def __init__(self, data, sidecar=None):
        self.targets = explicit_targets(data)
        self.scans = {}
        self.sections = {}
        self.removed = 0
        if sidecar and sidecar.exists():
            extra = json.loads(sidecar.read_text())
            if extra['epub_sha256'] != sha256(data).hexdigest():
                raise ValueError("Page references belong to another EPUB")
            for key, label in extra['maps'].items():
                self.targets[tuple(key.split('#', 1))] = label
            self.scans = extra['scans']

    def prepare(self, soup, path):
        """Remove only identified folios, never arbitrary bracketed prose or footnotes."""
        self.path = path
        self.marks = {}
        self.shift = {}
        for tag in soup.find_all(True):
            anchor = tag.get('id', '')
            match = ID.fullmatch(anchor)
            declared = ('pagebreak' in tag.get('epub:type', '').split()
                        or tag.get('role') == 'doc-pagebreak')
            classes = {c.lower() for c in tag.get('class', [])}
            # The EPUB text extractor separates adjacent nodes with a space.
            # Rejoin only an explicitly styled initial touching its continuation.
            if tag.name == 'span' and classes & {'dropcap', 'drop-cap', 'drop_cap'}:
                initial, following = tag.string, tag.next_sibling
                if (type(initial) is NavigableString and len(initial) == 1 and initial.isalpha()
                        and type(following) is NavigableString and following[:1].isalpha()):
                    following.replace_with(str(initial) + str(following))
                    tag.clear()
            # Editorial line references are neither prose nor page boundaries.
            if tag.name == 'span' and 'linenum' in classes and re.fullmatch(
                    r"\d+(?:\s*[-–]\s*\d+)?", tag.get_text(strip=True)):
                tag.clear()
                self.removed += 1
                continue
            folio = bool(classes & {'pagenum', 'pagenumber', 'x-ebookmaker-pageno', 'page-num'})
            label = self.targets.get((path, anchor)) if anchor else None
            if not (match or declared or folio or label):
                continue
            value = tag.get_text(strip=True).strip('[]{}() ')
            if folio and value == 'Inhalt' and not anchor:
                tag.clear()
                continue
            if not label and not declared and not folio and value and value != match[1]:
                continue
            number = label or (match[1] if match else tag.get('title') or tag.get('aria-label') or value)
            number = normalize_label(number)
            if not (label or declared or LABEL.fullmatch(number)) or not number:
                continue
            if number.isdigit():
                number = str(int(number))
            self.marks[id(tag)] = ('map' if label or declared else 'anchor', number)
            if value and (normalize_label(value) == number or (folio or declared) and
                          re.fullmatch(r"(?:p(?:age)?\.?\s*)?(?:[0-9]+|[ivxlcdm]+)", value, re.I)):
                tag.clear()
                self.removed += 1
            # get_text(" ") would insert a space into lende<a id="Page_29"/>main.
            # Move only the suffix of that word, keeping its original print offset.
            outer = tag
            while (outer.parent and id(outer.parent) in self.marks
                   and not outer.parent.get_text(strip=True)):
                outer = outer.parent
            left, right = outer.previous_sibling, outer.next_sibling
            if (not outer.get_text(strip=True) and type(left) is NavigableString
                    and type(right) is NavigableString and left[-1:].isalpha()
                    and right[:1].isalpha()):
                suffix = str(right).split()[0]
                left.replace_with(str(left) + suffix)
                right.replace_with(str(right)[len(suffix):])
                self.shift[id(outer)] = len(suffix)
                self.shift[id(tag)] = len(suffix)

    def collect(self, entry, iterator, blocks):
        """Track text nodes actually emitted by the parser, excluding skipped tables."""
        key = entry['path'] + '#' + (entry['fragment'] or '')
        self.sections[key] = marks = []
        offset = 0
        counted = set()
        if not entry.get('fragment') and (self.path, '') in self.targets:
            marks.append(dict(offset=0, label=self.targets[self.path, ''], kind='map'))
        for el in iterator:
            if id(el) in self.marks:
                kind, label = self.marks[id(el)]
                marks.append(dict(offset=max(0, offset-self.shift.get(id(el), 0)), label=label, kind=kind))
            if type(el) is NavigableString and id(el) in counted:
                offset += len(compact(str(el)))
            size = len(blocks)
            yield el
            if len(blocks) > size and blocks[-1]['type'] == 'text':
                counted.update(id(n) for n in el.descendants if type(n) is NavigableString)

    def resolve(self, doc):
        result = {}
        for section in doc.iter_content_sections():
            refs = self.sections.get(section.key, [])
            if section.path in self.scans and not refs:
                scan = self.scans[section.path]
                text = ''.join(compact(b.text or '') for b in section.blocks)
                if sha256(text.encode()).hexdigest() != scan['text_hash']:
                    raise ValueError(f"Scan text drift in {section.key}")
                refs = [dict(m, kind='scan') for m in scan['marks']]
            result[section.key] = refs
        # Suppress duplicate NCX/container and child anchors. A partial NCX can
        # still use inline markers for pages absent from the navigation list.
        previous = -1
        for key, refs in result.items():
            best = {}
            for m in sorted(refs, key=lambda m: m['kind'] != 'map'):
                best.setdefault((m['offset'], m['label']), m)
            accepted = []
            for m in sorted(best.values(), key=lambda m: m['offset']):
                if m['label'].isdigit():
                    n = int(m['label'])
                    if n <= previous:
                        continue
                    previous = n
                accepted.append(m)
            result[key] = accepted
        if sum(map(len, result.values())) < 2 and not any(
                m['kind'] == 'map' for refs in result.values() for m in refs):
            return {}
        return result


def fragment(block, start, stop):
    text = block.text
    a = start + len(text[start:stop]) - len(text[start:stop].lstrip())
    b = start + len(text[start:stop].rstrip())
    display = dict(block.display or {})
    if 'runs' in display:
        runs = []
        pos = 0
        for run in display['runs']:
            end = pos + len(run['text'])
            if end > a and pos < b:
                runs.append(dict(run, text=text[max(a,pos):min(b,end)]))
            pos = end + 1
        if ' '.join(r['text'] for r in runs) != text[a:b]:
            raise ValueError('Formatting drift at page split')
        display['runs'] = runs
    if start:
        display['paragraph'] = dict(display.get('paragraph', {}), indent='0')
    return replace(block, text=text[a:b], display=display or None)


def paginate(doc, refs, sentences, limit):
    """Keep exact offsets in the map. Assign a crossing sentence to its starting page."""
    if not any(refs.values()):
        return doc.build_pages(max_chars=limit)
    pages = []
    for section in doc.iter_content_sections():
        marks = refs.get(section.key, [])
        if not marks:
            pages.extend(replace(doc, sections=[section]).build_pages(max_chars=limit))
            continue
        blocks = []
        offset = 0
        for block in section.blocks:
            if not block.text:
                blocks.append((offset, block))
                continue
            text = block.text
            end = offset + len(compact(text))
            inside = [m for m in marks if offset < m['offset'] < end]
            cuts = {0, len(text)}
            if inside or len(text) > limit * 2:
                starts = []
                cursor = 0
                for sentence in sentences(text):
                    i = text.index(sentence, cursor)
                    # Some sentence splitters separate a quote from its
                    # lowercase speech attribution. Keep those on one page.
                    if not (i and sentence[0].islower() and
                            re.search(r'[.!?…][”»“"]\s*$', text[:i])):
                        starts.append((offset + len(compact(text[:i])), i))
                    cursor = i + len(sentence)
                for m in inside:
                    i = bisect_left(starts, (m['offset'], 0))
                    if i < len(starts):
                        cuts.add(starts[i][1])
                if len(text) > limit * 2:
                    cuts.update(i for _, i in starts)
            points = sorted(cuts)
            for a, b in zip(points, points[1:]):
                piece = fragment(block, a, b) if len(points)>2 else block
                blocks.append((offset + len(compact(text[:a])), piece))
            offset = end

        group, count, index, marker = [], 0, 0, 0
        for pos, block in blocks:
            boundary = False
            while marker < len(marks) and marks[marker]['offset'] <= pos:
                boundary = True
                marker += 1
            size = len(block.text or '') + 2
            if group and (boundary or count + size > limit * 2):
                pages.append(EpubPage(section.key, section.title, index, tuple(group)))
                index += 1
                group, count = [], 0
            group.append(block)
            count += size
        if group:
            pages.append(EpubPage(section.key, section.title, index, tuple(group)))
    return pages


def link_references(layout, requests):
    """Exact source offsets and shared sentence IDs, independent of target length."""
    pagination = layout['pagination']
    if not pagination['sections']:
        return
    slots = []
    section_start = {}
    position = 0
    for physical in layout['pages']:
        key = physical['section_key']
        section_start.setdefault(key, position)
        if section_start[key] + physical['section_offset'] != position:
            raise ValueError(f"Discontinuous source offsets in {key}")
        for page in physical['catalog_pages']:
            for par in requests[page-1].paragraphs:
                for sentence in par.sentences:
                    slots.append((position, page, par.par_id, sentence.sent_id))
                    position += len(compact(sentence.source))
    starts = [s[0] for s in slots]
    for key, marks in pagination['sections'].items():
        for mark in marks:
            point = section_start[key] + mark['offset']
            if not 0 <= point <= position:
                raise ValueError(f"Print reference outside source: {key}")
            start, page, par, sent = slots[bisect_right(starts, point)-1]
            mark.update(page=page, paragraph=par, sentence=sent, within=point-start)
