"""Build the offline review page and chart after review_glosses and gloss_replay."""

import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt

PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Babeling · V3 sense review</title>
<style>
body{max-width:1020px;margin:40px auto;padding:0 16px;background:#faf9f5;color:#182c44;font:16px/1.5 system-ui}
h1,h2{font-family:Georgia;margin:10px 0;line-height:1.2}h1{font-size:38px}
section,article{margin:12px 0;background:white;padding:18px;border:1px solid #dddcd4;border-radius:8px}
small,summary{color:#506380}a,strong{color:#066857}img{width:100%}p{max-width:84ch}
input,select,button{padding:9px;font:inherit;margin:3px;background:white;color:inherit;border:1px solid #99a6b8;border-radius:5px;max-width:100%}
button,summary{cursor:pointer}nav{position:sticky;top:0;background:#faf9f5;padding:6px 0;border-bottom:1px solid #ccd2da}
article{overflow-wrap:anywhere;white-space:pre-wrap}button:disabled{opacity:.4}small{display:block}details{margin:8px 0}
</style>
<small>BABELING &nbsp; / &nbsp; DICTIONARY V3 &nbsp; / &nbsp; READ-ONLY AUDIT</small>
<h1>What reached the definition field?</h1>
<p>All 25 study and reference language combinations were scanned. Each retained sense has one primary reason. Repeated patterns were reviewed as groups. A flag can mean a display problem even when the translation is correct.</p>
<img src="flags.png" alt="Flag counts for French to English and the full database">
<section><h2>French words with English selected</h2>
<p><b>Incorrect label.</b> The English edition itself supplies French text for prépa, tailard, wi and we. Six other entries expand a French expression without translating it. These can be useful alongside an English meaning.</p>
<p><b>Fallback.</b> The reader returns French for redéplier and décarafer when no English candidate survives. These are separate from defects in English records. The card can label these as French.</p>
<p><b>Mixed content.</b> For liberté, office, sort and English device, a definition precedes a quotation. Preserve the source and move the quote out of the gloss. Citation-only rows need a different sense.</p>
<details><summary>Inspect isolated preview tests</summary><p>Local preview API, one spelling at a time, no alignment or model annotation. A star marks a retained sense. Rankings can change in context.</p><div id=tests></div></details>
</section>
<details><summary>Methods, limitations and downloads</summary>
<p id=stats></p><p>Rules check citations, markup, notices, placeholders, repetitions, lengths, circular glosses and example overlap. Corpus word frequencies and ELD suggest language conflicts. Short cognates, acronyms, names and quoted examples need judgment. The upload rule requires ten words with two reliable, agreeing halves. Full-gloss votes also cover shorter strings. For example, ELD labeled “torment, torture, pain” French and missed “oui”.</p>
<p>Every retained spelling, source line and ordinal was linked back to the edition archive via V3 evidence. No semantic accuracy estimate or claim of exhaustive recall. The unfiltered file includes false positives and unreviewed disagreements.</p>
<a href=summary.json>Pair totals</a> · <a href=review.jsonl>Retained senses</a> · <a href=signals.jsonl.gz>All signals (gzip)</a> · <a href=preview.json>Preview replay</a>
</details>
<h2>Review senses</h2>
<nav><select aria-label="Language pair" id=pair><option value="">All directions</option></select>
<select id=reason aria-label="Reason"><option value="">All reasons</option></select>
<input id=q type=search placeholder="Find a word or gloss" aria-label=Search>
<div><button id=prev>Previous</button><button id=next>Next</button> <span id=count></span></div></nav>
<div id=cards></div>
<script>
const rows=ROWS_DATA, replay=TEST_DATA, stats=STATS_DATA;
const $=id=>document.getElementById(id),add=(el,tag,txt)=>{let n=document.createElement(tag);n.textContent=txt;el.append(n);return n};
$('stats').textContent='ELD processed '+stats.total.toLocaleString('en-US')+' senses in '+Math.round(stats.seconds)+' seconds. For French → English, '+stats.counts.fren.mismatch.toLocaleString('en-US')+' full-gloss votes disagreed with the edition, including languages other than French. These are raw signals. Source build '+stats.build.slice(0,12)+'.';
for(let t of replay)add($('tests'),'p',t.word+' — '+t.visible.map(([e,g,f])=>(f?'★ ':'')+e+' · '+g).join(' / '));
for(let [id,fn] of [['pair',x=>x.lang+' → '+x.gloss_lang],['reason',x=>x.reason]])
 for(let v of [...new Set(rows.map(fn))].sort())add($(id),'option',v);
$('pair').value='fr → en';
let page=0;
function draw(){
let q=$('q').value.toLowerCase(),pair=$('pair').value,reason=$('reason').value;
let sel=rows.filter(x=>(!pair||pair===x.lang+' → '+x.gloss_lang)&&(!reason||reason===x.reason)&&(!q||(x.lemma+' '+x.gloss).toLowerCase().includes(q)));
let start=page*20;$('prev').disabled=!page;$('next').disabled=start+20>=sel.length;
$('count').textContent=sel.length?(start+1)+'–'+Math.min(start+20,sel.length)+' of '+sel.length:'No matches';
$('cards').replaceChildren();
for(let x of sel.slice(start,start+20)){
let el=add($('cards'),'article','');
add(el,'small',x.lang+' → '+x.gloss_lang+'   /   '+x.reason);
add(el,'h2',x.spelling+' · '+x.pos);add(el,'p',x.gloss);
if(x.candidate)add(el,'strong','Suggested gloss · '+x.candidate);
let d=add(el,'details','');add(d,'summary','Source and checks');add(d,'p',x.gloss_lang+'-extract.jsonl.gz · line '+x.line+' · source '+x.source_id+' · ordinal '+x.ordinal+'\\n'+x.signals.join(', ')+'\\n'+x.path.join(' → '));
}}
for(let id of ['q','pair','reason'])$(id).oninput=()=>{page=0;draw()};
for(let [id,n] of [['prev',-1],['next',1]])$(id).onclick=()=>{page+=n;draw();document.querySelector('nav').scrollIntoView()};
draw();</script></html>"""


def build(out):
    rows = list(map(json.loads, (out / "review.jsonl").read_text().splitlines()))
    stats = json.loads((out / "summary.json").read_text())
    replay = json.loads((out / "preview.json").read_text())
    rows.sort(
        key=lambda r: (
            r["reason"] != "Wrong language",
            r["reason"] != "Untranslated expansion",
            r["lemma"],
        )
    )
    fr = [r for r in rows if r["lang"] == "fr" and r["gloss_lang"] == "en"]
    assert (
        len(rows)
        == stats["issues"]
        == len({(r["lang"], r["source_id"], r["ordinal"]) for r in rows})
    )
    page = PAGE
    for key, data in [
        ("TEST_DATA", replay),
        ("STATS_DATA", stats),
        ("ROWS_DATA", rows),
    ]:
        page = page.replace(
            key, json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        )
    (out / "index.html").write_text(page)
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.1))
    fig.subplots_adjust(left=0.192, right=0.95, wspace=0.87, top=0.70, bottom=0.14)
    fig.text(
        0.027,
        0.90,
        "V3 dictionary   /   Senses flagged for review",
        fontsize=17,
        weight="bold",
        color="#182c44",
    )
    fig.text(
        0.027,
        0.816,
        "One reason per sense. Counts include formatting issues and untranslated expansions.",
        color="#475c78",
        fontsize=11,
    )
    for ax, group, title, total in zip(
        axs,
        [fr, rows],
        ["French → English", "All 25 directions"],
        [stats["counts"]["fren"]["total"], stats["total"]],
    ):
        counts = Counter(x["reason"] for x in group)
        keys = sorted(counts, key=counts.get, reverse=True)
        bars = ax.barh(
            keys,
            [counts[k] for k in keys],
            height=0.65,
            color=[
                "#00796b"
                if k in ("Wrong language", "Untranslated expansion")
                else "#475c78"
                for k in keys
            ],
        )
        ax.bar_label(bars, labels=[f"{counts[k]:,}" for k in keys], padding=5)
        ax.invert_yaxis()
        ax.set_title(title, loc="left", weight="bold", fontsize=12)
        ax.set_xticks([])
        ax.tick_params(length=0, pad=7, labelsize=10)
        ax.spines[:].set_visible(False)
        ax.text(
            0,
            -0.14,
            f"{len(group):,} flagged / {total:,} senses",
            transform=ax.transAxes,
            fontsize=10,
        )
    fig.savefig(out / "flags.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
