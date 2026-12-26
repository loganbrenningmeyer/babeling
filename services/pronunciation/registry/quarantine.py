"""Build a review worklist. Never grant coverage or change a receipt."""
import csv
import sqlite3
from collections import defaultdict
from pathlib import Path

from align_words import pattern

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIGNATURE = '800d405d24ed3aa1655b9fa124005653432cb505f9809fb9b0c4747d9b659c31'


def worklist(db):
    if db.execute("SELECT value FROM meta WHERE key='signature'").fetchone() != (SIGNATURE,):
        raise ValueError("Quarantine plan belongs to a different Audio First run")
    with (HERE / "quarantine.csv").open() as f:
        plan = {tuple(row[:6]): row[6:] for row in list(csv.reader(f))[1:]}
    words, passages = defaultdict(list), defaultdict(list)
    pending = {}
    for job, unit, lang, voice, kind, text in db.execute("""
        SELECT j.id,u.id,u.lang,j.voice,u.kind,u.text FROM jobs j
        JOIN units u ON j.unit=u.id WHERE j.state='quarantine' ORDER BY j.id
    """):
        key = (str(job), str(unit), lang, voice, kind, text)
        action, reading = plan.get(key, ('unclassified', ''))
        pending[job] = (*key, action, reading)
        if kind == 'word':
            words[lang, text].append(job)
        elif kind == 'passage':
            passages[unit].append(job)
    seen = set()
    for book, page, lang, lo, hi, unit, text in db.execute("""
        SELECT book,page,s.lang,lo,hi,unit,text FROM spans s
        JOIN units u ON u.id=s.unit ORDER BY book,page,s.lang,lo
    """):
        for job in passages.get(unit, ()):
            seen.add(job)
            yield (*pending[job], book, page, lo, hi, 0, len(text), text)
        for match in pattern.finditer(text):
            for job in words.get((lang, match[0]), ()):
                seen.add(job)
                yield (*pending[job], book, page, lo, hi, *match.span(),
                       text[max(0, match.start()-55):match.end()+55])
    for job in sorted(pending.keys() - seen):
        yield (*pending[job], '', '', '', '', '', '', 'UNMAPPED')


if __name__ == '__main__':
    source = ROOT / 'outputs/audio-first/queue.db'
    dest = ROOT / 'outputs/audio-registry/quarantine-review.csv'
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix('.tmp')
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as db, tmp.open('w') as f:
        db.execute("BEGIN")
        writer = csv.writer(f)
        writer.writerow("job unit lang voice kind text action reading book page lo hi start end context".split())
        writer.writerows(worklist(db))
    tmp.replace(dest)
    print(dest)
