"""Prepare or execute the editorial review of the corrected December catalog."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path

import build_catalog as build
from catalog_backfill_runtime import require, sha
from epub_section_catalog_run import book_lock
from repair_catalog import TranslationResponsePayload as Edition, source_request

ROOT = build.ROOT / "work/catalog-parser-backfill-v2"
OUT = ROOT / "held-review"

# Page numbers and paragraph numbers refer to the corrected source. Scope includes
# neighbors when the failed translation moved wording between keys.
NOTES = {
    ("arsene-lupin-gentleman-cambrioleur", 96): (
        "22",
        "End the first sentence after Raoul reads beside his mother. Keep the apartment and interrogation in the next sentence.",
    ),
    ("cyrano-de-bergerac", 28): (
        "3 4 6 8 10 16 19",
        "Reconcile the printed ellipses, parentheses and dialogue as a sequence. Keep standalone source punctuation keyed.",
    ),
    ("cyrano-de-bergerac", 126): (
        "14",
        "Two period slots precede the stage direction. Put the location only in the direction.",
    ),
    ("cyrano-de-bergerac", 135): (
        "3",
        "Restore the words of Vous dire ? in their own slot.",
    ),
    ("don-quijote", 127): (
        "1",
        "Track Pedro's continuing voice across both slots and the page edge, including the nested quote.",
    ),
    ("don-quijote", 184): (
        "2",
        "End the first slot at Don Quixote's reply. Keep the question and insult in the second slot.",
    ),
    ("effi-briest", 80): (
        "1",
        "Restore the connotation of Dame. Follow the displaced Eugenie passage through the end of the paragraph.",
    ),
    ("effi-briest", 81): (
        "3",
        "Compare the addressee in context. A neutral wording also preserves the question.",
    ),
    ("fuente-ovejuna", 16): (
        "",
        "Follow each verse, COMENDADOR label, musicians' cue and stage direction across consecutive paragraphs. Restore the shifted sequence.",
    ),
    ("fuente-ovejuna", 21): (
        "",
        "Track the broken verse about turning one's back on a villano through the address and laws of chivalry.",
    ),
    ("grimms-maerchen", 145): (
        "5",
        "Restore the Low German wish for a little hut before the instruction to return. Follow each speaker to paragraph end.",
    ),
    ("grimms-maerchen", 229): (
        "1",
        "Check the pronoun for the rescued boy, the split to Hus, and commands to collect objects. Preserve supported repetitions.",
    ),
    ("grimms-maerchen", 308): (
        "1",
        "Restore the grinder's claim about finding money in his pocket. Close the quotation after his question about the goose.",
    ),
    ("i-promessi-sposi", 184): (
        "7",
        "Restore the summons to the friar, pointing out the exit, and departure to three successive slots.",
    ),
    ("i-promessi-sposi", 239): (
        "2",
        "Compare the ends of sentences two and three and remove any duplicated continuation.",
    ),
    ("i-promessi-sposi", 418): (
        "1",
        "Make clear that the notary sends the prisoner and then the other companion after Renzo.",
    ),
    ("i-promessi-sposi", 434): (
        "5 6",
        "Restore the uncertainty before the estimate of ten or twelve miles. Trace the displaced lines and the missing rain remark.",
    ),
    ("i-promessi-sposi", 538): (
        "3",
        "Restore the sequence of encouragement, question, meal and closing request. Keep intentional repeated encouragement.",
    ),
    ("i-promessi-sposi", 613): (
        "5",
        "Keep the wish against suffering, conditional and following clauses in order, through the final assertion.",
    ),
    ("jane-eyre", 517): (
        "1",
        "Check the housekeeper's continuing quoted speech and dialect across the page boundary.",
    ),
    ("leyendas", 11): (
        "1",
        "The saved German names Alcalá and Medina Sidonia distinctly. Check both references in the draft before changing any wording.",
    ),
    ("madame-bovary", 214): (
        "1",
        "Restore the boundaries from gli gridava through the reforms, jury, prize speeches and family.",
    ),
    ("madame-bovary", 229): (
        "8 9 10",
        "Recover the request Donnez-moi encore and the quantities in the list through paragraph ten.",
    ),
    ("madame-bovary", 312): (
        "5",
        "Keep the entire utterance about tomorrow at six interrogative in Spanish.",
    ),
    ("niebla-nivola", 145): (
        "9",
        "Keep Nicht einmal sein Gesicht separate from the mirror and existence clauses.",
    ),
    ("platero-y-yo", 250): (
        "2",
        "Compare glossary headwords, English glosses and abbreviations entry by entry, especially librito dim. / of libro.",
    ),
    ("romeo-and-juliet", 24): (
        "9 10 11 12 13 14",
        "Restore stage directions to their own brackets and check the chain through By’r Lady, thirty years.",
    ),
    ("romeo-and-juliet", 41): (
        "13",
        "Recover the fencing terms and separate any duplicated dialogue in paragraph thirteen.",
    ),
    ("romeo-and-juliet", 48): (
        "8 9 10",
        "Juliet asks what Romeo says. Keep the Nurse label and subsequent answers aligned with their speakers.",
    ),
    ("sei-personaggi-in-cerca-d-autore", 71): (
        "12 15",
        "Keep the repeated finzione and realtà. Both repetitions are explicit in the source.",
    ),
    ("the-importance-of-being-earnest", 52): (
        "10 11",
        "Restore the sentence about unmixed delight, the brackets, and the remark about candour.",
    ),
    ("tour-du-monde", 113): (
        "7 8 9",
        "Restore the seasickness remark and each line through the reply about the young lady.",
    ),
    ("tour-du-monde", 133): (
        "13 14",
        "Restore the attribution and Parbleu! to their own slots.",
    ),
    ("treasure-island", 38): (
        "10 11",
        "Separate Pew's wish, attribution, bolted door, order to scatter and the lantern remark.",
    ),
    ("vecchie-storie-d-amore", 15): (
        "1 2",
        "Read chiocciola with its golden chicks and the folklore context before accepting a literal snail. Preserve the source's deliberate repetition of sommessamente.",
    ),
}
KEEP = {("sei-personaggi-in-cerca-d-autore", 71), ("leyendas", 11)}


# Proposed wording for individual slots, numbered as in the editorial findings.
EDITS = {
    ("arsene-lupin-gentleman-cambrioleur", 96, "es"): [
        (
            22,
            1,
            "La encontraron cosiendo, mientras su hijo Raoul, un niño de seis o siete años, leía a su lado.",
        )
    ],
    ("cyrano-de-bergerac", 126, "it"): [(14, 3, "."), (14, 4, ".")],
    ("don-quijote", 184, "fr"): [
        (
            2,
            1,
            "— J’aurais parlé plus poliment si j’étais vous, répondit don Quichotte.",
        )
    ],
    ("effi-briest", 81, "es"): [(3, 2, "¿Sientes inclinación hacia uno u otro?")],
    ("i-promessi-sposi", 418, "es"): [
        (1, 2, "mandó al preso detrás de él y después mandó al otro compañero;")
    ],
    ("madame-bovary", 312, "es"): [
        (5, 1, "—¿Quedamos entonces para mañana a las seis, verdad?")
    ],
    ("niebla-nivola", 145, "de"): [(9, 1, "„Nicht einmal sein Gesicht.")],
}


def read_hold(path, book, number, lang, src):
    hold = build.read(path)
    if "donor_reviews" in hold:
        (donor,) = map(Path, hold["donor_reviews"])
        old_num, old_lang = donor.stem.split("-")
        require(
            donor.parents[1].name == book.name
            and old_lang == lang
            and build.read(build.edition_path(donor.parents[1], int(old_num) - 1, src))
            == build.read(build.edition_path(book, number - 1, src)),
            f"Donor mismatch: {path}",
        )
        return build.read(donor)
    return hold


def plan():
    rows = []
    for book in sorted((ROOT / "bundles").iterdir()):
        manifest = build.read(book / "manifest.json")
        src = manifest["source"]
        for path in sorted((book / ".translation-review").glob("*.json")):
            raw, lang = path.stem.split("-")
            n = int(raw)
            hold = read_hold(path, book, n, lang, src)
            req = source_request(
                Edition.model_validate(build.read(build.edition_path(book, n - 1, src)))
            )
            draft = hold.get("draft")
            case = (book.name, n)
            empty = {
                p["par_id"] + 1
                for p in (draft or {}).get("paragraphs", [])
                if any(not s["target"].strip() for s in p["sentences"])
            }
            if case in NOTES:
                scope, note = NOTES[case]
                ids = set(map(int, scope.split())) | empty
                if not scope:
                    ids = {p.par_id + 1 for p in req.paragraphs}
                mode = "validate draft" if case in KEEP else "targeted repair"
            elif draft is None and book.name == "die-verwandlung":
                ids = {p.par_id + 1 for p in req.paragraphs}
                mode, note = (
                    "new draft",
                    "Generate a complete French page and review it against all source keys.",
                )
            elif empty:
                ids = empty
                mode, note = (
                    "punctuation review",
                    "Inspect the standalone punctuation with its neighbors. Preserve natural target typography and the spoken wording exactly once. Flag an incompatible split for source repair if it cannot be expressed naturally under the existing keys.",
                )
            else:
                raise ValueError(f"Untriaged hold: {path}")
            edits = EDITS.get((book.name, n, lang), [])
            if edits:
                mode = "validate proposed edits"

            def neighbor(page):
                if not 1 <= page <= manifest["pages"]:
                    return ""
                pars = build.read(build.edition_path(book, page - 1, src))["paragraphs"]
                texts = [s["target"] for p in pars for s in p["sentences"]]
                return texts[-1] if page < n else texts[0]

            rows.append(
                dict(
                    book=book.name,
                    page=n,
                    source=src,
                    target=lang,
                    mode=mode,
                    paragraphs=sorted(ids),
                    instruction=note,
                    edits=edits,
                    reason=hold["reason"],
                    request=req.model_dump(),
                    draft=draft,
                    previous=neighbor(n - 1),
                    following=neighbor(n + 1),
                )
            )
    return rows


def candidate(row):
    from babeling_nlp.schemas.translate import TranslationRequestPayload

    req = TranslationRequestPayload.model_validate(row["request"])
    draft = row["draft"]
    if row["mode"] == "validate draft":
        return Edition.model_validate(draft)
    if row["edits"]:
        revised = Edition.model_validate(draft)
        for par, sid, text in row["edits"]:
            slot = revised.paragraphs[par - 1].sentences[sid - 1]
            require(
                slot.sent_id == sid - 1
                and revised.paragraphs[par - 1].par_id == par - 1,
                "Unexpected slot IDs",
            )
            slot.target = text
        return revised
    prompt = build.load_prompt("translate_keyed.txt", row["source"], row["target"])
    prompt += (
        "\nEditorial instruction: "
        + row["instruction"]
        + "\nAdjacent source sentences (context only): "
        + json.dumps([row["previous"], row["following"]], ensure_ascii=False)
    )
    if draft:
        prompt += (
            "\nReview this prior draft against the source. Preserve sound wording, and correct omissions and shifted slots.\n"
            + json.dumps(draft, ensure_ascii=False)
        )
    scoped = req.model_copy(
        update={
            "paragraphs": [
                p for p in req.paragraphs if p.par_id + 1 in row["paragraphs"]
            ]
        }
    )
    if len(scoped.paragraphs) < len(req.paragraphs):
        prompt += (
            "\nFull source page for context only: "
            + req.model_dump_json()
            + "\nReturn only the keys in the input."
        )
    revised = build.luna_translation.translate_segmented(scoped, prompt)
    if draft:
        combined = deepcopy(draft)
        for new in revised.paragraphs:
            old = combined["paragraphs"][new.par_id]
            require(
                old["par_id"] == new.par_id and new.par_id + 1 in row["paragraphs"],
                "Paragraph mismatch",
            )
            old.update(new.model_dump())
        return Edition.model_validate(combined)
    return revised


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    args = parser.parse_args()
    with ExitStack() as stack:
        book_lock(stack, OUT)
        rows = plan()
        packet = OUT / "plan.json"
        if args.action == "prepare":
            build.save(packet, rows)
            print(len(rows), dict(Counter(r["mode"] for r in rows)))
            return
        require(
            build.read(packet) == json.loads(json.dumps(rows)),
            "Held inventory changed; prepare a fresh review packet",
        )
        from babeling_nlp.schemas.translate import TranslationRequestPayload

        def process(row):
            path = (
                OUT
                / "candidates"
                / row["book"]
                / f"{row['page']:05}-{row['target']}.json"
            )
            signature = sha(
                json.dumps(row, sort_keys=True, ensure_ascii=False).encode()
            )
            if path.exists():
                require(build.read(path)["signature"] == signature, "Stale candidate")
                return
            req = TranslationRequestPayload.model_validate(row["request"])
            edition = None
            try:
                edition = candidate(row)
                findings = build.alignment_issue(
                    req, edition
                ) or build.acceptance_errors(
                    req, edition, row["source"], row["target"], row["following"]
                )
            except ValueError as exc:
                findings = str(exc)
            build.save(
                path,
                dict(
                    signature=signature,
                    draft=edition.model_dump() if edition else None,
                    findings=findings,
                    status="needs manual review"
                    if findings
                    else "ready for editorial sign-off",
                ),
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(process, rows))


if __name__ == "__main__":
    main()
