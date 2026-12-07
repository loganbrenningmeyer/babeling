"""Compare sentence and word-link projections on whole verse paragraphs in a released bundle."""
import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path

from catalog_epub_display import attach_display, compact


def boundaries(runs, src, ids):
    offsets = {}
    pos = 0
    for i in ids:
        offsets[pos] = i
        pos += len(compact(src["words"][i]))
    starts = []
    pos = 0
    for run in runs:
        if run.get("breaks"):
            starts.append((offsets.get(pos), run))
        pos += len(compact(run["text"]))
    return starts


def project(cut, src, tgt, links, target_ids):
    if cut is None:
        return None, "inside source token"
    sid = src["sentIds"][cut]
    source = src["sentToWordIds"][str(sid)]
    target = tgt["sentToWordIds"].get(str(sid), [])
    if not target or not set(target).issubset(target_ids):
        return None, "missing sentence"
    if cut == source[0]:
        return target[0], "sentence"
    # Find a target split separating the French words before/after this break.
    # Reordering inside either half is harmless. Reordering across the cut is ambiguous.
    edges = [(i, j) for i in source for j in links.get(str(i), []) if j in target]
    lexical = [(i, j) for i, j in edges if any(c.isalnum() for c in src["words"][i])
               and any(c.isalnum() for c in tgt["words"][j])]
    left = [j for i, j in lexical if i < cut]
    right = [j for i, j in lexical if i >= cut]
    if not left or not right:
        return None, "missing anchors"
    if not any(0 < cut-i <= 5 for i, j in lexical) or not any(0 <= i-cut < 5 for i, j in lexical):
        return None, "distant anchors"
    choices = [j for j in target[1:] if max(left) < j <= min(right) and tgt["spaces"][j-1]
               and any(c.isalnum() for c in tgt["words"][j])]
    if not choices:
        return None, "crossing links or no word boundary"
    costs = {j: sum((i < cut) != (k < j) for i,k in edges) for j in choices}
    best = [j for j in choices if costs[j] == min(costs.values())]
    if len(best) == 1:
        return best[0], "word"
    punctuation = src["words"][cut - 1]
    if punctuation in {",", ";", ":", ".", "!", "?"}:
        matched = [j for j in best if tgt["words"][j-1] == punctuation]
        if len(matched) == 1:
            return matched[0], "word + punctuation"
    return None, "tied candidates"


def passage(words, spaces, start, end):
    return "".join(words[i] + (spaces[i] if i+1 < end else "") for i in range(start, end))


def experiment(entry):
    bundle, layout, manifest = attach_display(entry)
    rows = []
    skipped = []
    for page in layout["pages"]:
        poems = [b for b in page["blocks"] if (b.get("display") or {}).get("verse")
                 and any(r.get("breaks") for r in b["display"].get("runs", []))]
        for block in poems:
            for lang in entry["targets"]:
                found = []
                for n in page["catalog_pages"]:
                    d = json.loads((bundle/f"pages/{n:05}/{entry['source']}-{lang}.json").read_text())
                    for pid, ids in d["src"]["parToWordIds"].items():
                        if compact(block["text"]) == compact("".join(d["src"]["words"][i] for i in ids)):
                            found.append((n,d,pid,ids))
                if len(found) != 1:
                    skipped.append([page["section"],lang,"No unique whole-paragraph match"])
                    continue
                n,d,pid,ids = found[0]
                src,tgt = d["src"],d["tgt"]
                target = tgt["parToWordIds"][pid]
                runs = block["display"]["runs"]
                cuts = []
                for cut,run in boundaries(runs,src,ids):
                    j,method = project(cut,src,tgt,d["align"]["srcToTgt"],set(target))
                    cuts.append(dict(source=cut,target=j,method=method,indent=run.get("indent",0),
                                     breaks=run["breaks"]))
                # Several source lines can collapse into one phrase. Never overprint a break.
                for a,b in zip([c for c in cuts if c["target"] is not None],
                               [c for c in cuts if c["target"] is not None][1:]):
                    if a["target"] >= b["target"]:
                        raise ValueError(f"Conflicting projected breaks on {n} {lang}")
                versions = {}
                for name,methods in [("sentence",{"sentence"}),("combined",{"sentence","word","word + punctuation"})]:
                    accepted = [c for c in cuts if c["method"] in methods]
                    starts = [target[0]]+[c["target"] for c in accepted]
                    lines = [passage(tgt["words"],tgt["spaces"],i,j)
                             for i,j in zip(starts,starts[1:]+[target[-1]+1])]
                    assert compact("".join(lines)) == compact(passage(tgt["words"],tgt["spaces"],target[0],target[-1]+1))
                    versions[name] = lines
                rows.append(dict(section=page["section"],page=n,lang=lang,paragraph=pid,
                                 source=runs,italic=all(r.get("italic") for r in runs),cuts=cuts,**versions))
    return dict(passages=rows,skipped=skipped)


def render(report):
    sections = []
    for row in sorted(report["passages"],key=lambda r:(r["page"]!=18,r["lang"]!="en",r["page"],r["lang"])):
        cols = []
        for label,lines in [("Original",None),("Sentence boundaries",row["sentence"]),("Sentence + word links",row["combined"])]:
            if lines is None:
                pieces = []
                for run in row["source"]:
                    if not pieces or run.get("breaks"):
                        pieces.append([run["text"],run.get("indent",0)])
                    else:
                        pieces[-1][0] += " "+run["text"]
            else:
                cuts = [c for c in row["cuts"] if c["method"] in ({"sentence"} if label=="Sentence boundaries" else {"sentence","word","word + punctuation"})]
                pieces = zip(lines,[row["source"][0].get("indent",0)]+[c["indent"] for c in cuts])
            body = "".join(f'<div style="margin-inline-start:{float(indent)}em">{escape(line)}</div>' for line,indent in pieces)
            cols.append(f'<article><h3>{label}</h3><section class="{"italic" if row["italic"] else ""}">{body}</section></article>')
        sections.append(f'<h2>{escape(row["section"])} · {row["lang"].upper()} · p. {row["page"]}</h2><main>{"".join(cols)}</main>')
    return '<meta charset=utf-8><title>Perrault verse breaks</title><style>body{margin:3vw;font:17px/1.55 Georgia}main{display:grid;grid-template-columns:repeat(3,1fr);gap:2vw}article{min-width:0}h3{font:600 15px system-ui}.italic{font-style:italic}@media(max-width:800px){main{display:block}}</style>'+"".join(sections)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--book",default="contes-de-perrault")
    args=parser.parse_args()
    entry=next(r for r in json.loads(args.selection.read_text()) if r["id"]==args.book)
    result=experiment(entry)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (args.output/"preview.html").write_text(render(result))
    print(len(result["passages"]),len(result["skipped"]),Counter(c["method"] for r in result["passages"] for c in r["cuts"]))
