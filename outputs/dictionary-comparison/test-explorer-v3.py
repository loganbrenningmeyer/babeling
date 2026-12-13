"""Smoke test against the live local Next and API services."""

import json
import urllib.parse
import urllib.request


def get(lang, word, **options):
    query = urllib.parse.urlencode(
        {"source": "improved", "lang": lang, "word": word, "prefix": word, **options}
    )
    with urllib.request.urlopen(
        "http://localhost:3000/api/dictionary?" + query, timeout=30
    ) as res:
        return json.load(res)["lookups"][0]


for lang, word, targets in [
    ("fr", "ai", {"avoir"}),
    ("fr", "je", set()),
    ("fr", "n’", {"ne"}),
    ("es", "casas", {"casa", "casar"}),
    ("de", "haben", set()),
    ("de", "computerisierenden", {"computerisieren"}),
    ("en", "go", set()),
]:
    item = get(lang, word)
    assert {f["lemma"] for f in item["forms"]} == targets, item["forms"]
    assert item["entries"] and all(entry["line"] for entry in item["entries"])
    if word == "computerisierenden":
        assert item["forms"][0]["via"] == "computerisierend"
    if word == "ai":
        assert item["entries"][0]["pos"] == "verb"
        assert any(x["otherPos"] and x["pos"] == "noun" for x in item["entries"])
assert {"Polish", "polish"} <= {x["spelling"] for x in get("en", "Polish")["entries"]}
assert {"en", "fr", "de"} <= {x["edition"] for x in get("fr", "conseil")["entries"]}
assert any(e["lemma"] == "creatura" for e in get("it", "creaturina")["related"])
assert any(
    "definizione mancante" in str(e["glosses"]) for e in get("it", "bussa")["unindexed"]
)
assert get("de", "haben", source="rebuilt")["omitted"]["entries"] > 0
for lang in ("en", "fr", "es", "de", "it"):
    assert get(lang, "", view="page", page=2)["entries"]
print("Passed live source, mapping, provenance, large result and paging checks")
avocat = [
    x
    for x in get("fr", "avocat")["entries"]
    if x["edition"] == "en" and x["pos"] == "noun"
]
assert len({x["sourceId"] for x in avocat}) >= 2
assert {"lawyer, attorney", "avocado"} <= {
    s["gloss"] for x in avocat for s in x["senses"]
}
assert {"suivre", "être"} <= {f["lemma"] for f in get("fr", "suis")["forms"]}
print("Passed homograph and ambiguity checks")
