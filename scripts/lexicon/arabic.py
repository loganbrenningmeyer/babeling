"""Offline Arabic beta build. Run from the repo root. Never edit the pinned release."""

import argparse
import bz2
import gzip
import json
import re
import shutil
import sqlite3
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path

from . import evidence, project, publish, repair_glosses, resolve, screen_glosses, stage
from .stage import checksum

BASE = "553925fd5b56b070308f2470b0e0a2074d9ef24ff7fab85288cc84db7fcc1fd2"
DUMP = "3884f48c106a778105e78338755c4f2c4847f88af7772ee48a2982de87d48fbb"
LANGS = (*stage.LANGS, "ar")
LETTERS = re.compile("[ء-غف-ي]")
NAMES = {
    "إنجليزية": "en",
    "فرنسية": "fr",
    "إسبانية": "es",
    "ألمانية": "de",
    "إيطالية": "it",
    "عربية": "ar",
    "إنكليزية": "en",
}
POS = {
    "اسم": "noun",
    "فعل": "verb",
    "صفة": "adj",
    "اسم علم": "name",
    "ضمير": "pron",
    "حرف جر": "prep",
    "ظرف": "adv",
    "أداة تعريف": "article",
    "حرف عطف": "conj",
    "مصدر": "noun",
    "المعاني": "unknown",
    "المعنى": "unknown",
    "الكلمة": "unknown",
    "ضمير الفاعل": "pron",
    "ضمير المفعول": "pron",
    "ضمير شخصي": "pron",
    "معناها": "unknown",
    "المعاني والشرح": "unknown",
    "حرف تعريف": "article",
    "حرف": "particle",
}


def plain(s):
    return re.sub("[ـً-ْٰ]", "", s)


def extract_page(title, text):
    # Older entries have HTML comments immediately before the heading,
    # linked headings or a standalone language template.
    text = re.sub(r"(?s)<!--.*?-->", "", text)
    text = re.sub(
        r"(?m)^\{\{(إنكليزية|إنجليزية|فرنسية|ألمانية|إسبانية|إيطالية)\}\} *$",
        r"== {{اللغة|\1}} ==",
        text,
    )
    text = re.sub(r"(?m)^== *\[\[([^\]\n|]+)\]\] *== *$", r"== {{اللغة|\1}} ==", text)
    if (
        not re.search("(?m)^==(?!=)", text)
        and "[[إِنْجْلِيزِيَّة|إنجليزية]]" in text
        and "=== عربية ===" in text
    ):
        text = "== {{اللغة|إنجليزية}} ==\n" + text.split("=== عربية ===", 1)[1]
    for section in re.split("(?m)^==(?!=)", text)[1:]:
        head, _, body = section.partition("\n")
        match = re.match(r"\s*\{\{اللغة\|([^}|]+)", head)
        if not match or match[1] not in NAMES:
            continue
        lang = NAMES[match[1]]
        if bool(LETTERS.search(title)) != (lang == "ar"):
            continue
        body = re.sub(r"(?s)<!--.*?-->|<ref\b.*?(?:/>|</ref>)", "", body)
        pos = "unknown"
        for raw in body.splitlines():
            if raw.startswith("==="):
                pos = POS.get(plain(raw.strip("= ")))
                continue
            if not pos or not re.match(r"^[#*](?![:*#])", raw):
                continue
            gloss = raw[1:].strip()
            plural = re.fullmatch(
                r"\{\{جمع - مفردها\s*\|\s*(?:\[\[)?([a-zA-Z -]+?)(?:\]\])?\s*\}\}[.]?",
                gloss,
            )
            if plural and pos == "noun":
                sense = {
                    "form_of": [{"word": plural[1]}],
                    "tags": ["form-of", "plural"],
                }
            else:
                gloss = (
                    re.sub(r"\[\[([^\[\]|:]+\|)?([^\[\]|:]+)\]\]", r"\2", gloss)
                    .replace("''", "")
                    .replace("'", "")
                    .strip()
                )
                if (
                    re.search(
                        r"[{}\[\]|<>#=]|https?://|تصنيف:|بحاجة|أضف|مثال:|انظر |مرادفات:|\?\?",
                        gloss,
                    )
                    or not LETTERS.search(gloss)
                    or len(gloss) > 280
                    or plain(gloss.strip(" .")) == plain(title)
                ):
                    continue
                sense = {"glosses": [gloss]}
            yield {"lang_code": lang, "word": title, "pos": pos, "senses": [sense]}


def extract(pilot, root):
    dump = pilot / "ar.xml.bz2"
    if checksum(dump) != DUMP:
        raise ValueError("Wrong XML snapshot")
    root.mkdir(parents=True)
    for sub in ("input/ar", "evidence", "classified", "final-links", "screen"):
        (root / sub).mkdir(parents=True)
    part = root / "input/ar"
    counts = dict.fromkeys(LANGS, 0)
    with ExitStack() as stack:
        streams = {
            l: stack.enter_context(gzip.open(part / (l + ".gz"), "wt")) for l in LANGS
        }
        f = stack.enter_context(bz2.open(dump))
        for _, page in ET.iterparse(f):
            if not page.tag.endswith("}page"):
                continue
            if page.findtext("{*}ns") == "0" and page.find("{*}redirect") is None:
                title = page.findtext("{*}title")
                for record in extract_page(
                    title, page.findtext("{*}revision/{*}text") or ""
                ):
                    lang = record["lang_code"]
                    counts[lang] += 1
                    print(
                        page.findtext("{*}id"),
                        json.dumps(record, ensure_ascii=False),
                        sep="\t",
                        file=streams[lang],
                    )
            page.clear()
    meta = {
        "edition": "ar",
        "sha256": DUMP,
        "counts": counts,
        "parts": {l: checksum(part / (l + ".gz")) for l in LANGS},
    }
    (part / "manifest.json").write_text(json.dumps(meta))
    # Reuse verified Kaikki partitions. Keep their original line numbers.
    for ed in stage.LANGS:
        shutil.copytree(pilot / "input" / ed, root / "input" / ed)
    for l in LANGS:
        evidence.extract(
            (l, root / "input", root / "evidence"),
            editions=LANGS if l == "ar" else ("ar",),
        )
        for func, a, b in [
            (project.project, "evidence", "classified"),
            (resolve.resolve, "classified", "final-links"),
        ]:
            func((l, root / a, root / b))


def screen(root):
    path = root / "additions.sqlite"
    path.touch(exist_ok=False)
    db = sqlite3.connect(path)
    db.executescript(publish.SCHEMA)
    for lang in LANGS:
        db.execute("attach ? as src", (str(root / "classified" / f"{lang}.sqlite"),))
        db.execute("attach ? as maps", (str(root / "final-links" / f"{lang}.sqlite"),))
        db.execute(
            "insert into dict_entries select ?,lemma,pos,gloss_lang,id,spelling,ipa,senses_json from src.entries",
            (lang,),
        )
        db.execute(
            "insert into dict_form_entries select ?,form,lemma,pos,ipa from maps.links",
            (lang,),
        )
        db.commit()
        db.execute("detach src")
        db.execute("detach maps")
    publish.clean_examples(db)
    db.commit()
    db.close()
    screen_glosses.WORDS["ar"] = {
        "في",
        "من",
        "على",
        "هو",
        "التي",
        "الذي",
        "إلى",
        "هذا",
        "هي",
        "عن",
        "أو",
        "كان",
    }
    for lang in LANGS:
        screen_glosses.scan((lang, path.resolve(), root / "screen"))


def decisions(db, root):
    flagged = {}
    for path in (root / "screen").glob("*.jsonl"):
        for line in path.read_text().splitlines():
            *key, gloss, reasons = json.loads(line)
            flagged[tuple(key)] = (gloss, reasons)
    for lang, lemma, pos, ed, uid, spelling, raw in db.execute(
        "select lang,lemma,pos,gloss_lang,source_id,spelling,senses_json from dict_entries"
    ):
        for sense in json.loads(raw):
            g = sense["gloss"]
            ordinal = sense["ordinal"]
            original, reasons = flagged.pop(
                (lang, lemma, pos, ed, uid, ordinal), (g, [])
            )
            if g != original:
                raise ValueError("Stale screening")
            if ed == "ar" and (
                re.search("جمع *- *مفردها|^فهو |^مفردها |^الجمع:|^المثنى:", plain(g))
                or len(re.findall("[a-zA-Z]", g)) > len(LETTERS.findall(g))
            ):
                reasons.append("grammar or foreign text")
            if not reasons:
                continue
            replacement = g
            if ed == "ar" or g == ":" or lemma == "أَسْلَمَ":
                replacement = ""
            elif ed == "fr" and ("??" in g or "format" in reasons):
                replacement = (
                    re.split(r", (?:avec |\{ar-|ar-&)", g)[0].rstrip(". ") + "."
                )
                if re.search(r"[{}|]|\?\?", replacement):
                    replacement = ""
            elif lemma == "أثخن":
                replacement = g.replace("]]", "")
            elif lemma in ("مكثف", "مكثفة"):
                replacement = "capacitor, condenser"
            yield {
                "lang": lang,
                "lemma": lemma,
                "pos": pos,
                "gloss_lang": ed,
                "source_id": uid,
                "spelling": spelling,
                "ordinal": ordinal,
                "gloss": g,
                "reasons": reasons,
                "action": "suppress"
                if not replacement
                else "keep"
                if g == replacement
                else "replace",
                "replacement": replacement,
            }
    if flagged:
        raise ValueError("Missing source senses")


def build(base, root):
    if checksum(base) != BASE:
        raise ValueError("Expected pinned repaired V3 database")
    target = root / "definitions.sqlite"
    tmp = root / "definitions.partial"
    if target.exists():
        raise FileExistsError(target)
    additions = root / "additions.sqlite"
    with additions.open("rb") as src, (root / "reviewed.sqlite").open("xb") as dst:
        shutil.copyfileobj(src, dst)
    db = sqlite3.connect(root / "reviewed.sqlite")
    edits = list(decisions(db, root))
    (root / "repairs.json").write_text(
        json.dumps(
            {"sha256": checksum(additions), "edits": edits},
            ensure_ascii=False,
            indent=2,
        )
    )
    _, gaps = repair_glosses.apply(db, edits)
    lost = repair_glosses.prune_unreachable(db, gaps)
    (root / "removed-links.json").write_text(json.dumps(lost, ensure_ascii=False))
    db.create_function("plain", 1, plain)
    db.executescript("""
        CREATE TEMP TABLE aliases AS
          SELECT plain(form) AS key,lemma,pos FROM dict_form_entries
           WHERE lang='ar' AND plain(form)<>form
          UNION SELECT plain(lemma),lemma,pos FROM dict_entries WHERE lang='ar' AND plain(lemma)<>lemma;
        INSERT OR IGNORE INTO dict_form_entries SELECT 'ar',key,lemma,pos,NULL FROM aliases WHERE key<>'';
    """)
    db.close()
    with base.open("rb") as src, tmp.open("xb") as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)
    db = sqlite3.connect(tmp)
    db.execute("attach ? as additions", (str(root / "reviewed.sqlite"),))
    report = json.loads(db.execute("select data from manifest").fetchone()[0])
    for ed in LANGS:
        m = json.loads((root / "input" / ed / "manifest.json").read_text())
        if ed != "ar" and report["sources"][ed]["sha256"] != m["sha256"]:
            raise ValueError("Snapshot mismatch")
        report["sources"].setdefault(ed, m)
        for field in ("counts", "parts"):
            report["sources"][ed][field].update(m[field])
    db.execute("insert into dict_entries select * from additions.dict_entries")
    db.execute(
        "insert or ignore into dict_form_entries select * from additions.dict_form_entries"
    )
    report["arabic_beta"] = {
        "base": BASE,
        "repairs": checksum(root / "repairs.json"),
        "compiler": checksum(Path(__file__)),
    }
    for l in LANGS:
        meta = report["languages"].setdefault(l, {})
        for key, table in [
            ("entries", "dict_entries"),
            ("form_records", "dict_form_entries"),
        ]:
            meta[key] = db.execute(
                f"select count(*) from {table} where lang=?", (l,)
            ).fetchone()[0]
        meta["arabic_additions"] = json.loads(
            (root / "final-links" / f"{l}.json").read_text()
        )
        if l != "ar":
            for lang, ed in [(l, "ar"), ("ar", l)]:
                if not db.execute(
                    "select 1 from dict_entries where lang=? and gloss_lang=? limit 1",
                    (lang, ed),
                ).fetchone():
                    raise ValueError((lang, ed))
    db.execute("update manifest set data=?", (json.dumps(report),))
    db.commit()
    publish.fixtures(db)
    if db.execute("pragma integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Integrity check failed")
    db.close()
    report.update(sha256=checksum(tmp), bytes=tmp.stat().st_size)
    (root / "manifest.json").write_text(json.dumps(report, indent=2))
    target.hardlink_to(tmp)
    tmp.unlink()
    print("Verified", target, report["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    extract(args.pilot, args.root)
    screen(args.root)
    build(args.base, args.root)
