"""Which recording plays for each word, sentence and paragraph the reader shows.

A unit is a dict: page, kind (w, s or p), lo, hi (page word positions), voice and
parts. A part is [store, file sha, start, end, pause_ms, cues]: a stretch of a
lossless recording in samples, with the pause after it. A cue is [lo, hi, start,
end]: page words and the seconds they sound, counted from the start of the part.
A paragraph without parts plays its sentences in order. Published page text is
the authority: a recording of any other text is left out, and the reader falls
back to live speech.
"""

import gzip
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import groupby, pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))

from pipeline_v2.time_words import map_tokens, spoken  # noqa: E402

RATE = 24000
GAP_MS = 160
FIRST = ("en", "es", "fr", "de", "it")
ADDED = ("ar", "ja", "ko", "pt")
WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|&|\d+")  # repair_first.WORD
AMP = {"en": "and", "de": "und", "es": "y", "it": "e", "fr": "et"}
MIGRATION = ROOT / "outputs/audio-registry/consolidated/migration21"
SPLIT = ROOT / "outputs/audio-split-24"
TIMING = ROOT / "outputs/pronunciation-v2/timing"
V2 = ROOT / "outputs/pronunciation-v2/cloud/065fe21a"
PANES = "outputs/pronunciation-v2/stage4i/{}*/reader-panes/panes.jsonl"
STORES = {
    "original": Path.home() / "Library/Application Support/Babeling/Audio First",
    "sentence-v1": ROOT / "outputs/audio-sentence-24/masters",
    "split": SPLIT / "masters",
    "split-local": SPLIT / "local/takes",
    **{lang: V2 / lang / "full/masters" for lang in ADDED},
}


def recording(store, sha):
    if store == "split-local":
        return STORES[store] / (sha + ".wav")
    return STORES[store] / sha[:2] / sha[2:4] / (sha + ".flac")


def read_only(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def prompt(raw, lang):
    """What the first five languages were asked to say. Same as repair_first.prompt."""
    return raw.strip().replace("&", AMP[lang])


def text_of(chunks, lo, hi):
    return "".join(chunks[lo:hi]).strip()


# ---- published pages ---------------------------------------------------------


def outline(pane):
    """[(lo, hi, [(lo, hi), ...])]: paragraphs of a page and their sentences."""
    out = []
    keyed = list(zip(pane["parIds"], pane["sentIds"]))
    for _, group in groupby(range(len(keyed)), lambda i: keyed[i][0]):
        ids = list(group)
        sentences = []
        for _, found in groupby(ids, lambda i: keyed[i][1]):
            span = list(found)
            sentences.append((span[0], span[-1] + 1))
        out.append((ids[0], ids[-1] + 1, sentences))
    return out


# ---- timings -------------------------------------------------------------------


def to_marks(said, units):
    """[start, end] for each WORD of the prompt, or None. Aligner words may span several."""
    out = []
    for m in WORD.finditer(said):
        a, b = m.span()
        start = end = None
        for lo, hi, x, y in units:
            if hi <= a or lo >= b:
                continue

            def at(c, lo=lo, hi=hi, x=x, y=y):
                return x + (y - x) * (min(max(c, lo), hi) - lo) / (hi - lo)

            start = at(a) if start is None else start
            end = at(b)
        if start is None:
            return None
        out.append([start, end])
    return out


class Marks:
    """Word times of the first five languages: MFA where it ran, Qwen for the rest."""

    def __init__(self, folder=TIMING / "first-five"):
        self.old = read_only(MIGRATION / "revision2/alignments.db")
        self.new = {}
        for kind in ("pend", "direct", "split"):
            for lang in FIRST:
                path = folder / f"{kind}-{lang}.db"
                if path.exists():
                    self.new[kind, lang] = read_only(path)
        # Cuts whose words speech recognition did not hear, as [recording, start, end].
        heard = folder / "rejected-cuts.json"
        self.rejected = set(map(tuple, json.loads(heard.read_text()))) if heard.exists() else set()

    def get(self, campaign, job, said, lang):
        row = self.old.execute("select marks from marks where c=? and j=?", (campaign, int(job))).fetchone()
        if row:
            return "old", [m[:2] for m in json.loads(row[0])]
        return self.qwen(("pend", "direct"), f"{campaign}:{job}", said, lang)

    def qwen(self, kinds, job, said, lang):
        for kind in kinds:
            db = self.new.get((kind, lang))
            row = db and db.execute("select units from timings where job=? and status='ok'", (job,)).fetchone()
            if row:
                return "qwen", to_marks(said, json.loads(row[0]))
        return None, None


def owners(chunks, lo, hi, said, lang):
    """[token lo, token hi] of each spoken WORD of a passage, or None if the words differ."""
    raw = "".join(chunks[lo:hi])
    words = list(WORD.finditer(raw))
    if prompt(raw, lang) != said or [prompt(w[0], lang) for w in words] != WORD.findall(said):
        return None
    owner = [i for i in range(lo, hi) for _ in chunks[i]]
    return [(owner[w.start()], owner[w.end() - 1] + 1) for w in words]


def sound(marks, count, seconds):
    return (
        marks is not None and len(marks) == count
        and all(0 <= a <= b <= seconds + 0.1 for a, b in marks)
        and all(x[0] <= y[0] + 0.001 for x, y in pairwise(marks))
    )


def cues(tokens, marks, offset=0.0, lo=0, hi=None):
    """Join words that share a reader token. Positions stay page positions."""
    out = []
    for (a, b), (start, end) in list(zip(tokens, marks))[lo:hi]:
        start, end = max(0.0, start - offset), max(0.0, end - offset)
        if out and a < out[-1][1]:
            out[-1][1], out[-1][3] = max(b, out[-1][1]), max(end, out[-1][3])
        else:
            out.append([a, b, start, end])
    return [[a, b, round(s, 3), round(e, 3)] for a, b, s, e in out]


# ---- cutting a sentence out of a longer recording --------------------------------


def cut_point(quiet, before, after):
    """Middle of the longest measured silence between two neighbouring words, or None.

    The aligner can be a few tenths of a second off, so search from the middle of
    the word before to the middle of the word after.
    """
    left = (before[0] + before[1]) / 2 * RATE
    right = (after[0] + after[1]) / 2 * RATE
    found = [(max(a, left), min(b, right)) for a, b in quiet]
    found = [(b - a, a, b) for a, b in found if b - a >= 0.08 * RATE]
    if not found:
        return None
    found.sort()
    # Two similar pauses: no way to know which one ends the sentence.
    if len(found) > 1 and found[-2][0] > 0.6 * found[-1][0]:
        return None
    return round((found[-1][1] + found[-1][2]) / 2)


# ---- the first five languages -----------------------------------------------------


def rows(path):
    with gzip.open(path, "rt") as stream:
        for line in stream:
            yield [None if x == "~" else x for x in line.rstrip("\n").split("\t")]


@lru_cache(1)
def receipts():
    out = {}
    with (MIGRATION / "receipts.jsonl").open() as stream:
        for c, j, sha, lang, voice, kind, said, unit, _, _, frames, _ in map(json.loads, stream):
            out[c, j] = (sha, lang, voice, kind, said, unit, frames)
    return out


@lru_cache(1)
def silences():
    out = {}
    with (MIGRATION / "media.jsonl").open() as stream:
        for _, _, sha, _, quiet, _ in map(json.loads, stream):
            if quiet:
                out[sha] = quiet
    return out


@lru_cache(1)
def split_takes():
    """{(book, page, lang): [(lo, hi, text, voice, store, sha, id)]} of rejoined sentences."""
    out = defaultdict(list)
    with read_only(SPLIT / "queue.db") as db:
        found = [(json.loads(r), "split", sha) for r, sha in db.execute(
            "select s.record,j.sha from sentences s join jobs j on j.id=s.job where j.state='accepted'")]
    done = {r["id"] for r, _, _ in found}
    local = {p.stem for p in STORES["split-local"].glob("*.wav")}
    source = SPLIT / "plan/local.jsonl"
    if not source.exists():
        source = SPLIT / "local.jsonl"
    with source.open() as stream:
        found += [(r, "split-local", r["id"]) for r in map(json.loads, stream)
                  if r["id"] in local and r["id"] not in done]
    for r, store, sha in found:
        for at in r["occurrences"]:
            book, page, lang, _ = at["location"]
            out[book, page, lang].append((*at["tokens"], r["text"], r["voice"], store, sha, r["id"]))
    return out


def moved(old, new):
    """{old position: new position} of the words an edit left alone."""
    out = {}
    for tag, a, a_end, b, _ in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            out.update((a + k, b + k) for k in range(a_end - a))
    return out


def first_five(book, panes, marks, tally):
    """Units for one book, at the positions its words have on the published pages."""
    chunks = {}
    for folder in (MIGRATION, MIGRATION / "revision2"):
        path = folder / f"{book}.pane.gz"
        if not path.exists():
            continue
        with gzip.open(path) as stream:
            for _, page, lang, _, _, _, units, text, _ in map(json.loads, stream):
                here, base = chunks.setdefault((lang, page), []), units[0][3]
                here += [None] * (base + len(text) - len(here))
                here[base:base + len(text)] = text
    moves = {}
    for key, text in chunks.items():
        now = [w + s for w, s in zip(panes[key]["words"], panes[key]["spaces"])] if key in panes else []
        if text != now:
            moves[key] = moved(text, now)
            tally["pages edited since"] += 1
    for unit in frozen_units(book, chunks, marks, tally):
        move = moves.get((unit["lang"], unit["page"]))
        if move is None:
            yield unit
            continue
        spots = [move.get(i) for i in range(unit["lo"], unit["hi"])]
        if None in spots or spots[-1] - spots[0] != len(spots) - 1:
            tally["text changed"] += 1
            continue
        shift = spots[0] - unit["lo"]
        yield dict(unit, lo=unit["lo"] + shift, hi=unit["hi"] + shift, parts=[
            [*part[:5], [[a + shift, b + shift, *t] for a, b, *t in part[5]]] for part in unit["parts"]])


def frozen_units(book, chunks, marks, tally):
    """Units at the word positions the recordings were prepared from."""
    index = json.loads((MIGRATION / "revision2/index.json").read_text())["books"]
    if book not in index:
        return
    revised = {tuple(x) for x in index[book]["paragraphs"]}
    jobs, quiet = receipts(), silences()
    passages = defaultdict(list)  # recorded passages by page
    with (MIGRATION / "spans.jsonl").open() as stream:
        needle = json.dumps(book)
        for line in stream:
            if line.startswith("[" + needle):
                _, page, lang, lo, hi, _, unit = json.loads(line)
                passages[lang, page].append((lo, hi, unit))
    made = set()

    def add(lang, page, kind, lo, hi, voice, parts):
        made.add((lang, page, kind, lo, hi, voice))
        return dict(lang=lang, page=page, kind=kind, lo=lo, hi=hi, voice=voice, parts=parts)

    def spoken_cues(campaign, job, said, lang, lo, hi, text_chunks, seconds):
        tokens = owners(text_chunks, lo, hi, said, lang)
        if not tokens:
            return []
        _, found = marks.get(campaign, job, said, lang)
        return cues(tokens, found) if sound(found, len(tokens), seconds) else []

    waiting = []
    for folder, is_revision in ((MIGRATION, False), (MIGRATION / "revision2", True)):
        if not (folder / f"{book}.units.gz").exists():
            continue
        units = {}
        for u in rows(folder / f"{book}.units.gz"):
            units[u[0]] = (u[4], int(u[5]), int(u[7]), u[9][0], int(u[10]), int(u[11]))
        for r in rows(folder / f"{book}.plans.gz"):
            lang, page, par, kind, lo, hi = units[r[0]]
            if not is_revision and (page, lang, par) in revised:
                continue
            voice, mode, why = r[1:4]
            text = chunks.get((lang, page))
            if text is None or hi > len(text):
                tally["page changed"] += 1
                continue
            if mode == "sequence":
                add(lang, page, kind, lo, hi, voice, [])
                yield dict(lang=lang, page=page, kind=kind, lo=lo, hi=hi, voice=voice, parts=[])
                continue
            if why == "ok":
                campaign, job, sha = r[4], int(r[5]), r[6]
                said, unit, frames = jobs[campaign, job][4:]
                start, end = int(r[8]), int(r[9])
                raw = prompt("".join(text[lo:hi]), lang)
                if kind == "w":
                    found = []
                elif mode == "direct":
                    if raw != said:
                        tally["text changed"] += 1
                        continue
                    found = spoken_cues(campaign, job, said, lang, lo, hi, text, frames / RATE)
                else:
                    _, m = marks.get(campaign, job, said, lang)
                    a, b, offset = int(r[12]), int(r[13]), start / RATE
                    found = [
                        [x, y, round(max(0, m[u][0] - offset), 3), round(max(0, m[v - 1][1] - offset), 3)]
                        for x, y, u, v in json.loads(r[14])
                    ]
                    whole = [(x, y) for x, y, z in passages[lang, page] if z == unit and x <= lo < hi <= y]
                    if len(whole) != 1 or prompt("".join(text[slice(*whole[0])]), lang) != said:
                        tally["text changed"] += 1
                        continue
                yield add(lang, page, kind, lo, hi, voice, [[campaign, sha, start, end, 0, found]])
            elif why in ("alignment_pending", "needs_whole_take") and kind == "s":
                waiting.append((lang, page, lo, hi, voice, why, r[4], r[5] and int(r[5]), r[6]))
    for (b, page, lang), takes in split_takes().items():
        if b != book or (lang, page) not in chunks:
            continue
        text = chunks[lang, page]
        for lo, hi, said, voice, store, sha, name in takes:
            if (lang, page, "s", lo, hi, voice) in made or hi > len(text) or text_of(text, lo, hi) != said.strip():
                continue
            tokens = owners(text, lo, hi, said, lang)
            _, m = marks.qwen(("split",), name, said, lang)
            good = tokens and sound(m, len(tokens), 1e9)
            tally["rejoined sentence"] += 1
            yield add(lang, page, "s", lo, hi, voice, [[store, sha, 0, None, 0, cues(tokens, m) if good else []]])
    for lang, page, lo, hi, voice, why, campaign, job, sha in waiting:
        if (lang, page, "s", lo, hi, voice) in made:
            continue
        if why != "alignment_pending":
            tally["no recording: " + why] += 1
            continue
        said, unit, frames = jobs[campaign, job][4:]
        text = chunks[lang, page]
        whole = [(x, y) for x, y, z in passages[lang, page] if z == unit and x <= lo < hi <= y]
        tokens = owners(text, *whole[0], said, lang) if len(whole) == 1 else None
        if not tokens:
            tally["cut: text differs"] += 1
            continue
        inside = [i for i, (x, y) in enumerate(tokens) if x < hi and y > lo]
        if not inside or tokens[inside[0]][0] < lo or tokens[inside[-1]][1] > hi:
            tally["cut: no whole words"] += 1
            continue
        _, m = marks.get(campaign, job, said, lang)
        if not sound(m, len(tokens), frames / RATE):
            tally["cut: no timing"] += 1
            continue
        i, j = inside[0], inside[-1] + 1
        start = 0 if i == 0 else cut_point(quiet.get(sha, []), m[i - 1], m[i])
        end = frames if j == len(m) else cut_point(quiet.get(sha, []), m[j - 1], m[j])
        if start is None or end is None or end - start < 0.1 * RATE:
            tally["cut: no clear pause"] += 1
            continue
        if (sha, start, end) in marks.rejected:
            tally["cut: heard wrong"] += 1
            continue
        tally["cut: new"] += 1
        made_cut = add(lang, page, "s", lo, hi, voice,
                       [[campaign, sha, start, end, 0, cues(tokens, m, start / RATE, i, j)]])
        made_cut["check"] = True
        yield made_cut


# ---- the four added languages --------------------------------------------------------


def word_index(queue):
    """The queue's words with their page positions, indexed by book. Built once."""
    path = ROOT / f"outputs/catalog-audio/words-{queue.parent.name[:8]}.db"
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    building = path.with_suffix(".tmp")
    building.unlink(missing_ok=True)
    db = sqlite3.connect(building, uri=True)
    db.execute(f"attach '{queue.resolve().as_uri()}?mode=ro' as q")
    db.executescript("pragma journal_mode=off; pragma synchronous=off; pragma cache_size=-2000000;")
    db.executescript("""
        create temp table o as select location,lo,hi,request from q.occurrence;
        create index temp.by_place on o(location,lo,hi);
        create table words as select w.lang,substr(w.location,1,instr(w.location,':')-1) book,
          cast(substr(w.location,instr(w.location,':')+1) as integer) page,
          json_extract(w.binding,'$.lo') lo,json_extract(w.binding,'$.hi') hi,r.voice,r.lookup
         from q.word w cross join o on o.location=w.location and o.lo=w.lo and o.hi=w.hi
         join q.request r on r.id=o.request and r.kind='word' and r.lang=w.lang where w.binding is not null;
        create index at on words(lang,book);""")
    db.close()
    building.rename(path)
    return path


class Added:
    """One added language's bound requests, accepted takes and timings."""

    def __init__(self, lang):
        self.lang = lang
        self.queue = next((ROOT / "outputs/pronunciation-v2/stage4i").glob("065fe21a*/queue.db"))
        with read_only(V2 / lang / "full/queue.db") as db:
            self.takes = {
                look: (job, sha, frames, said) for look, job, sha, frames, said in db.execute(
                    """select s.lookup,j.id,j.sha,t.frames,t.prompt from jobs j join source s on s.job=j.id
                    join takes t on t.job=j.id and t.sha=j.sha where j.state='accepted' and (j.kind='word'
                    or exists(select 1 from checks c where c.job=j.id and c.sha=j.sha and c.verdict='passed'))""")
            }
        with read_only(TIMING / f"full/{lang}.db") as db:
            self.times = {(j, s): u for j, s, u in db.execute("select job,sha,units from timings where status='ok'")}

    def units(self, book, panes, tally):
        prefix = book + ":"
        db = read_only(self.queue)
        lang = self.lang
        pages = {page: p for (l, page), p in panes.items() if l == lang}
        chunks = {page: [w + s for w, s in zip(p["words"], p["spaces"])] for page, p in pages.items()}
        window = (lang, prefix, book + ";")
        members = defaultdict(list)
        for location, ordinal, pause, voice, lookup in db.execute(
            """select m.location,m.ordinal,m.pause_ms,r.voice,r.lookup from member m join request r on r.id=m.request
            where m.lang=? and m.location>=? and m.location<? order by m.location,r.voice,m.ordinal""", window):
            members[location, voice].append((pause, lookup))
        bound = {}
        for location, raw in db.execute(
            "select location,binding from sentence where lang=? and location>=? and location<? and binding is not null",
            window):
            bound[location] = json.loads(raw)
        for (location, voice), parts in members.items():
            if location not in bound:
                continue
            page = int(location.split(":")[1])
            lo, hi = bound[location]["lo"], bound[location]["hi"]
            if page not in pages or not self.same(book, page, lo, hi, pages[page]):
                tally["page changed"] += 1
                continue
            found = [self.takes.get(look) for _, look in parts]
            if not all(found):
                tally["no recording"] += 1
                continue
            yield dict(lang=lang, page=page, kind="s", lo=lo, hi=hi, voice=voice,
                       parts=self.parts(pages[page], lo, hi, [p for p, _ in parts], found, tally))
        words = read_only(word_index(self.queue))
        for page, lo, hi, voice, lookup in words.execute(
            "select page,lo,hi,voice,lookup from words where lang=? and book=?", (lang, book)):
            take = self.takes.get(lookup)
            if page not in pages or not self.same(book, page, lo, hi, pages[page]):
                tally["page changed"] += 1
            elif not take:
                tally["no recording: word"] += 1
            else:
                yield dict(lang=lang, page=page, kind="w", lo=lo, hi=hi, voice=voice,
                           parts=[[lang, take[1], 0, take[2], 0, []]])
        voices = sorted({v for _, v in members})
        for page, pane in pages.items():
            for lo, hi, _ in outline(pane):
                if any(spoken(c) for c in "".join(chunks[page][lo:hi])):
                    for voice in voices:
                        yield dict(lang=lang, page=page, kind="p", lo=lo, hi=hi, voice=voice, parts=[])
        db.close()

    def same(self, book, page, lo, hi, pane):
        """The page the recordings were bound to must read the same here."""
        seen = bound_pages(book)[self.lang, page]
        return seen["words"][lo:hi] == pane["words"][lo:hi] and seen["spaces"][lo:hi] == pane["spaces"][lo:hi]

    def parts(self, pane, lo, hi, pauses, takes, tally):
        """Match the whole sentence at once, then hand each part its own cues."""
        text, units, spans, clock = "", [], [], 0.0
        for job, sha, _, said in takes:
            raw = self.times.get((job, sha))
            if raw is None:
                units = None
                break
            text += " " if text else ""
            own = json.loads(raw)
            units += [[a + len(text), b + len(text), s + clock, e + clock] for a, b, s, e in own]
            text += said
            last = max(e for *_, e in own)
            spans.append((clock, clock + last))
            clock += last + 1
        times = [] if units is None else map_tokens(pane["words"][lo:hi], pane["spaces"][lo:hi], text, units)
        if units is None:
            tally["no word times"] += 1
        out = []
        for n, ((job, sha, frames, _), pause) in enumerate(zip(takes, pauses)):
            found = []
            if units is not None:
                a, b = spans[n]
                for i, t in enumerate(times):
                    if t and a <= t[0] <= b:
                        s, e = round(t[0] - a, 3), round(min(t[1], b) - a, 3)
                        if found and found[-1][2:] == [s, e]:
                            found[-1][1] = lo + i + 1  # words sharing one time light up together
                        else:
                            found.append([lo + i, lo + i + 1, s, e])
            out.append([self.lang, sha, 0, frames, pause if n < len(takes) - 1 else 0, found])
        return out


@lru_cache(1)
def bound_pages(book):
    path = next(ROOT.glob(PANES.format("e08cb")))
    out = {}
    with path.open() as stream:
        for line in stream:
            if f'"{book}"' in line[:400]:
                p = json.loads(line)
                if p["book"] == book:
                    out[p["lang"], p["page"]] = p
    return out


# ---- pages of units -------------------------------------------------------------------


def page_units(found, panes):
    """Keep paragraphs that can play in full. Returns {(lang, page): [unit]}."""
    pages = defaultdict(list)
    for unit in found:
        pages[unit["lang"], unit["page"]].append(unit)
    counts = Counter()
    for key, units in pages.items():
        pane = panes[key]
        chunks = [w + s for w, s in zip(pane["words"], pane["spaces"])]
        have = {(u["lo"], u["hi"], u["voice"]) for u in units if u["kind"] == "s"}
        sentences = {(lo, hi): inner for lo, hi, inner in outline(pane)}
        kept = []
        for u in units:
            if u["kind"] == "p" and not u["parts"]:
                inner = [x for x in sentences.get((u["lo"], u["hi"]), [])
                         if any(spoken(c) for c in "".join(chunks[slice(*x)]))]
                if not inner or not all((*x, u["voice"]) in have for x in inner):
                    counts[key[0], "paragraph missing a sentence"] += 1
                    continue
                u = dict(u, inner=inner)
            u["text"] = text_of(chunks, u["lo"], u["hi"])
            counts[key[0], u["kind"]] += 1
            kept.append(u)
        pages[key] = kept
    return pages, counts
