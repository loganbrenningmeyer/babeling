"""Draw the private catalog audio schema (migrations 016-021) as an editable SVG.

Usage, from the repository root:

    python3 scripts/diagrams/catalog_audio_schema.py [--out docs/figures/catalog-audio-schema.svg]

Uses the shared drawing kit from the binaryalign repository. Override its location
with ARCH_DIAGRAM_KIT=/path/to/scripts/architecture_diagrams.

Row counts are a snapshot of the local babeling_audio registry on 22 December 2026:
    services/pronunciation/registry/local-db -c "select count(*) from <table>"
Update ROWS and the stat lines when the registry changes.
"""

import argparse
import os
import re
import sys
from pathlib import Path

KIT = Path(
    os.environ.get(
        "ARCH_DIAGRAM_KIT",
        Path.home() / "Documents/GitHub/binaryalign/scripts/architecture_diagrams",
    )
)
sys.path.insert(0, str(KIT))
from kit import PAPER, Box, Diagram, _element, _rect  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
W = 1540
GAP = 40
COL_W = (W - 64 - 3 * GAP) / 4
COLS = [32 + i * (COL_W + GAP) for i in range(4)]
HEADER = 30
LINE = 17

ROLE = {"016": "input", "017": "input", "021": "activation", "018": "operation",
        "019": "operation", "020": "operation"}


def table(d, x, y, w, name, tag, lines, stats=""):
    """A table card: colored header, key lines in bold, one muted stats line."""
    t = d.theme
    h = HEADER + 10 + len(lines) * LINE + (LINE if stats else 0) + 6
    fill = t.fill(ROLE[tag])
    d._marks += [
        _rect(Box(x, y, w, h), rx=t.block_radius, fill=t.paper),
        _rect(Box(x, y, w, HEADER), rx=t.block_radius, fill=fill),
        _rect(Box(x, y + HEADER / 2, w, HEADER / 2), fill=fill),
        _element("line", x1=x, y1=y + HEADER, x2=x + w, y2=y + HEADER, stroke=t.line),
        _rect(Box(x, y, w, h), rx=t.block_radius, fill="none", stroke=t.line),
    ]
    d.text(x + 10, y + 20, name)
    d.text(x + w - 10, y + 20, tag, style="shape", anchor="end")
    cy = y + HEADER + 8
    for line in lines:
        cy += LINE
        key = line.startswith("PK ")
        # Indent by offset and keep column gaps with non-breaking spaces:
        # renderers collapse ordinary runs of spaces in SVG text.
        lead = len(line) - len(line.lstrip(" "))
        line = re.sub(r" {2,}", lambda m: "\u00a0" * len(m[0]), line[lead:])
        d._marks.append(_element(
            "text", line, x=x + 10 + lead * 7.2, y=cy - 4, font_family=t.mono, font_size=12,
            font_weight=700 if key else 400, fill=t.ink))
    if stats:
        cy += LINE
        d._marks.append(_element(
            "text", stats, x=x + 10, y=cy - 3, font_family=t.sans, font_size=12.5,
            font_style="italic", fill=t.muted))
    return Box(x, y, w, h)


def hlink(d, src, dst, *, dashed=False):
    """Header-level arrow between side-by-side cards, child to parent."""
    y = src.y + HEADER / 2
    if src.x > dst.x:
        d.arrow((src.x, y), (dst.x + dst.width, y), dashed=dashed)
    else:
        d.arrow((src.x + src.width, y), (dst.x, y), dashed=dashed)


def legend(d, y):
    t = d.theme
    x = 32
    for label, fill in [("Added in 021 (playback contract)", t.activation),
                        ("Registry 016 / 017", t.input_fill),
                        ("Private staging 018–020", t.operation),
                        ("View", t.output)]:
        d._marks.append(_rect(Box(x, y - 11, 16, 14), rx=3, fill=fill, stroke=t.line))
        d.text(x + 24, y, label, style="note")
        x += 24 + len(label) * 7.3 + 30
    d.arrow((x, y - 4), (x + 40, y - 4))
    d.text(x + 50, y, "Foreign key, child → parent", style="note")
    x += 50 + 205
    d.arrow((x, y - 4), (x + 40, y - 4), dashed=True)
    d.text(x + 50, y, "Shared key, no FK", style="note")


def build():
    d = Diagram(
        "catalog-audio-schema", "Catalog audio database",
        "Tables and views in the private babeling_audio staging registry after "
        "migrations 016 to 021, with row counts from 22 December 2026.",
        width=W, height=1640,
        subtitle="Private staging registry babeling_audio after migrations 016–021 · "
                 "row counts as of 22 Dec 2026 · bold = primary key · "
                 "[lo, hi) = page-relative half-open token range",
    )
    legend(d, 104)
    c1, c2, c3, c4 = COLS
    w = COL_W

    # Row A: reader occurrence -> plan -> rendered asset -> highlights.
    d.section(126, "Reader occurrence → playback plan → rendered asset")
    ya = 176
    unit = table(d, c1, ya, w, "audio_reader_unit", "021", [
        "PK unit_sha",
        "edition, build, book, lang",
        "page, pane_sha, par",
        "sentence_id  (null for paragraph)",
        "kind  word | sentence | paragraph",
        "[lo, hi), text_sha",
    ], "2,603,664 · 2.38M word · 157k sent · 68k par")
    plan = table(d, c2, ya, w, "audio_playback_plan", "021", [
        "PK plan_id",
        "batch_sha, voice",
        "unit_sha → audio_reader_unit",
        "mode  direct | extract | pieces | sequence",
        "expected_parts, gap_after_ms",
        "association  pending | verified | failed",
        "provenance",
        "unique (batch_sha, unit_sha, voice)",
    ], "7,848,746 · 50 batches · 14 voices")
    deriv = table(d, c3, ya, w, "audio_derivative", "021", [
        "PK (plan_id, recipe_sha, asset_sha)",
        "plan_id → audio_playback_plan",
        "object_key, sample_rate, frames",
        "timeline  [outLo, outHi, part,",
        "           rawLo, rawHi]",
    ], "0 rows · insert only verified renders")
    hl = table(d, c4, ya, w, "audio_highlights", "021", [
        "PK (plan_id, recipe_sha, asset_sha)",
        "   → audio_derivative",
        "state  pending | mfa | whisper-base",
        "       | unavailable",
        "timings  [tokLo, tokHi, outLo, outHi]",
    ], "0 rows · no row means pending")
    hlink(d, plan, unit)
    hlink(d, deriv, plan)
    hlink(d, hl, deriv)
    row_a = max(b.y + b.height for b in (unit, plan, deriv, hl))

    # Row B: plan parts, and the read path through the views.
    yb = row_a + 56
    part = table(d, c2, yb, w, "audio_playback_part", "021", [
        "PK (plan_id, ordinal)",
        "plan_id → audio_playback_plan",
        "lookup_sha → audio_request",
        "(lookup_sha, master_sha) → audio_take",
        "(edition_sha, campaign, source_job,",
        " master_sha) → audio_source",
        "[start_sample, end_sample)  master frames",
        "extraction  unnecessary | pending |",
        "            verified | failed",
        "boundary_method, boundary_version",
        "alignment_source  mfa | whisper-base",
        "word_lo, word_hi, token_map, pause_ms",
    ], "7,760,517 · 7.47M whole · 196k cut · 92k pending")
    d.arrow(part.port("top"), plan.port("bottom"))

    views = d.group(c3 - 14, yb - 8, 2 * w + GAP + 28, 34 + 3 * 52 + 2 * 30 + 18,
                    "Read path (views) · use audio_playback_readiness for eligibility")
    vy = [views.y + 34 + i * 82 for i in range(3)]
    v_plan = d.block(c4, vy[0], w, 52, "audio_plan_readiness",
                     "internal part check per plan", role="output")
    v_seq = d.block(c3, vy[1], w, 52, "audio_sequence_members",
                    "paragraph → its reader sentences by lo", role="output")
    v_ready = d.block(c4, vy[1], w, 52, "audio_playback_readiness",
                      "source eligibility, sequences included", role="output")
    v_assets = d.block(c4, vy[2], w, 52, "audio_playback_assets",
                       "ready plan + render + highlight state", role="output")
    d.chain(v_plan, v_ready, v_assets)
    d.arrow(v_plan.port("left"), v_seq.port("top"),
            via=((v_seq.x + w / 2, v_plan.y + 26),))
    d.arrow(v_seq.port("right"), v_ready.port("left"))
    for i, line in enumerate([
        "Fails closed on counts, ordering, receipt",
        "identity, narrator, language, take validity",
        "and frame bounds. Timing never gates audio.",
    ]):
        d.text(c3 + 4, vy[2] + 14 + i * 18, line, style="note")

    # Row C: generation identity and receipts.
    yc = max(part.y + part.height, views.y + views.height) + 64
    req = table(d, c1, yc, w, "audio_request", "021", [
        "PK lookup_sha",
        "lang, voice",
        "kind  word | sentence | passage",
        "requested_text",
        "profile  voice, model, budget policy",
    ], "715,670 · one request, many takes")
    take = table(d, c2, yc, w, "audio_take", "016", [
        "PK (lookup_sha, master_sha)",
        "run_sha, source_job",
        "voice, lang",
        "kind  word | passage | sentence",
        "byte_count",
    ], "715,670 · master_sha = FLAC SHA-256")
    src = table(d, c3, yc, w, "audio_source", "017", [
        "PK (edition_sha, campaign,",
        "    source_job, master_sha)",
        "(lookup_sha, master_sha) → audio_take",
        "source_unit, requested_text",
        "frames, sample_rate, attempt, image",
        "sentence_provenance",
    ], "715,670 · receipt is evidence, not approval")
    span = table(d, c4, yc, w, "audio_source_span", "017", [
        "PK (edition_sha, book, page, lang, lo)",
        "hi, sentence_ids",
        "original_unit  ~ source_unit",
    ], "102,869 · legacy span map")
    hlink(d, req, take, dashed=True)
    hlink(d, src, take)
    hlink(d, span, src, dashed=True)

    ym = yc - 30
    pb = part.y + part.height
    d.arrow(part.port("bottom", 0.12), req.port("top"),
            via=((part.x + 0.12 * w, ym), (req.x + w / 2, ym)))
    d.arrow(part.port("bottom"), take.port("top"))
    d.arrow(part.port("bottom", 0.88), src.port("top", 0.3),
            via=((part.x + 0.88 * w, ym), (src.x + 0.3 * w, ym)))
    assert pb < ym

    # Row D: take validity and the (still empty) publication tables.
    row_c = max(b.y + b.height for b in (req, take, src, span))
    pub_y = row_c + 44
    yd = pub_y + 34
    status = table(d, c1, yd, w, "audio_take_status", "021", [
        "PK (lookup_sha, master_sha)",
        "   → audio_take",
        "validity  pending | valid | failed",
        "policy, diagnostics",
    ], "715,558 valid · 112 pending")
    choice = table(d, c2, yd, w, "audio_choice", "016", [
        "PK lookup_sha",
        "(lookup_sha, master_sha) → audio_take",
        "approved_by, approved_at",
    ], "0 rows · approval kept separate")
    rel = table(d, c3, yd, w, "audio_release", "016", [
        "PK manifest_sha",
        "recipe_sha",
        "book, edition, build, lang, voice",
    ], "0 rows")
    pin = table(d, c4, yd, w, "audio_pin", "016", [
        "PK (book, edition, build, lang, voice)",
        "manifest_sha → audio_release",
        "previous_sha → audio_release  rollback",
    ], "0 rows")
    row_d = max(b.y + b.height for b in (status, choice, rel, pin))
    d.group(c2 - 14, pub_y, 3 * w + 2 * GAP + 28, row_d - pub_y + 14,
            "Publication · empty, nothing pinned")
    d.arrow(choice.port("top", 0.85), take.port("bottom", 0.85))
    yr = pub_y - 16
    d.arrow(status.port("top"), take.port("bottom", 0.2),
            via=((status.x + w / 2, yr), (take.x + 0.2 * w, yr)))
    hlink(d, pin, rel)

    # Section: private B.2-B.4 staging, keyed by revision and selection batch.
    ys = row_d + 40
    d.section(ys, "Private staging before 021 · corrections (018), selections (019), quality audit (020)")
    sw = (W - 64 - 4 * 36) / 5
    sx = [32 + i * (sw + 36) for i in range(5)]
    r1 = ys + 76
    head = table(d, sx[0], r1, sw, "audio_revision_head", "018", [
        "PK edition_sha",
        "revision → active revision",
    ], "1 row")
    rev = table(d, sx[1], r1, sw, "audio_revision", "018", [
        "PK revision  (64 hex)",
        "edition_sha, inputs, applied_at",
    ], "1 row")
    par = table(d, sx[2], r1, sw, "audio_paragraph", "018", [
        "PK (revision, book, page,",
        "    lang, par)",
        "pane_sha, build, source_sha",
        "[lo, hi), holds",
    ], "67,920")
    rule = table(d, sx[3], r1, sw, "audio_rule", "018", [
        "paragraph key → audio_paragraph",
        "[lo, hi), job, body",
        "mode  word | passage | sentence",
        "  | edit | word_owner | word_gap",
        "  | approved_cut | acoustic …",
    ], "820,824")
    rem = table(d, sx[4], r1, sw, "audio_remedy", "018", [
        "PK (revision, job)",
        "unit, lang, voice, kind",
        "action  number | group | expand",
        "  | recover | context_only",
        "  | excluded",
    ], "163")
    hlink(d, head, rev)
    hlink(d, par, rev)
    hlink(d, rule, par)
    yt = r1 - 16
    d.arrow(rem.port("top"), rev.port("top", 0.75),
            via=((rem.x + sw / 2, yt), (rev.x + 0.75 * sw, yt)))

    r2 = max(b.y + b.height for b in (head, rev, par, rule, rem)) + 50
    shead = table(d, sx[0], r2, sw, "audio_selection_head", "019", [
        "PK revision",
        "batch → active batch",
    ], "1 row")
    batch = table(d, sx[1], r2, sw, "audio_selection_batch", "019", [
        "PK batch  (64 hex)",
        "revision → audio_revision",
    ], "1 row")
    sel = table(d, sx[2], r2, sw, "audio_selection", "019", [
        "PK (batch, book, lang, voice,",
        "    page, par)",
        "paragraph key → audio_paragraph",
        "mapping, counts",
    ], "190,176")
    qual = table(d, sx[3], r2, sw, "audio_quality", "020", [
        "PK selection key + policy",
        "→ audio_selection",
        "recipe, manifest",
        "decisions, counts",
    ], "134,248")
    hlink(d, shead, batch)
    hlink(d, sel, batch)
    hlink(d, qual, sel)
    d.arrow(batch.port("top"), rev.port("bottom"))
    d.arrow(sel.port("top"), par.port("bottom"))

    nx, ny = sx[4], r2
    d.text(nx, ny + 16, "Staging views", style="heading")
    wrap = [
        "audio_current_rule",
        "audio_occurrence_policy",
        "audio_sentence_overlay",
        "audio_source_repair",
        "audio_alignment_status",
        "audio_number_candidate",
        "audio_current_selection",
        "audio_selection_coverage",
        "audio_quality_summary",
    ]
    for i, name in enumerate(wrap):
        d._marks.append(_element("text", name, x=nx, y=ny + 40 + i * 17,
                                 font_family=d.theme.mono, font_size=12, fill=d.theme.ink))
    bottom = max(b.y + b.height for b in (shead, batch, sel, qual))
    bottom = max(bottom, ny + 40 + 8 * 17)
    d.text(32, bottom + 34,
           "The 021 plans were backfilled from reader panes and existing receipts "
           "(migration21 revision2 index). Legacy selection identifiers live in plan "
           "provenance, not as foreign keys to these staging tables.", style="note")
    d.height = bottom + 60
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=REPO / "docs/figures/catalog-audio-schema.svg")
    out = ap.parse_args().out
    out.parent.mkdir(parents=True, exist_ok=True)
    build().write(out)
    print(out)


if __name__ == "__main__":
    main()
