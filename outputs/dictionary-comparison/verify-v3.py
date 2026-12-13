from pathlib import Path
import sqlite3, csv, json, hashlib

root = Path("work/lexicon-v3-final")
db = sqlite3.connect(
    (root / "definitions.sqlite").resolve().as_uri() + "?immutable=1", uri=True
)
with (root / "definitions.sqlite").open("rb") as f:
    assert (
        hashlib.file_digest(f, "sha256").hexdigest()
        == json.loads((root / "manifest.json").read_text())["sha256"]
    )
for lang in "de fr en it es".split():
    heads = {
        r[0]
        for r in db.execute(
            "select distinct lemma from dict_entries where lang=?", (lang,)
        )
    }
    count = 0
    for form, lemma in db.execute(
        "select form,lemma from dict_forms where lang=?", (lang,)
    ):
        assert form != lemma and lemma in heads, (lang, form, lemma)
        count += 1
    print(lang, len(heads), count, flush=True)
for pattern in ("Définition manquante", "definizione mancante"):
    assert not db.execute(
        "select 1 from dict_entries where instr(senses_json,?) limit 1", (pattern,)
    ).fetchone()
print("No French or Italian missing definition notices")
for lang, pairs in {
    "fr": "chantez/chanter lirai/lire viendront/venir iront/aller écrites/écrire avons/avoir faisiez/faire",
    "es": "comieron/comer habláis/hablar luces/luz hice/hacer tendré/tener dientes/diente perros/perro",
    "de": "sahen/sehen gingst/gehen städte/stadt waren/sein gelaufen/laufen schöne/schön besseren/gut",
    "it": "bambini/bambino mangiamo/mangiare vanno/andare dissi/dire siamo/essere libri/libro scritto/scrivere",
    "en": "sang/sing flown/fly mice/mouse worse/bad wolves/wolf wrote/write bought/buy running/run",
}.items():
    for pair in pairs.split():
        form, lemma = pair.split("/")
        assert db.execute(
            "select 1 from dict_forms where lang=? and form=? and lemma=?",
            (lang, form, lemma),
        ).fetchone(), (lang, pair)
print("Additional conjugations and plurals retained")
