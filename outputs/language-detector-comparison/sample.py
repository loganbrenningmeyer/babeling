"""Build the benchmark locally. Pass a scratch directory for downloaded files and passages."""
import csv
import gzip
import hashlib
import io
import json
import random
import re
import sys
import tarfile
import urllib.request
from collections import Counter
from pathlib import Path

scratch = Path(sys.argv[1])
scratch.mkdir(parents=True, exist_ok=True)
out = Path(__file__).resolve().parent
langs = ["en", "fr", "de", "it", "es"]
names = dict(zip(langs, ["English", "French", "German", "Italian", "Spanish"]))
flores = dict(en="eng", fr="fra", de="deu", it="ita", es="spa", pt="por", nl="nld",
              fi="fin", ca="cat", gl="glg", ro="ron", af="afr", sv="swe", da="dan", pl="pol")
ud = dict(en=("English-EWT", "ewt"), fr=("French-GSD", "gsd"), de=("German-GSD", "gsd"),
          it=("Italian-ISDT", "isdt"), es=("Spanish-AnCora", "ancora"))
prior = {1342, 2701, 17489, 13951, 7205, 2407, 1012, 52484, 2000, 17013}
rows, used = [], set()

def get(url):
    path = scratch / url.split("/")[-1]
    if not path.exists():
        with urllib.request.urlopen(url, timeout=45) as response:
            path.write_bytes(response.read())
    return path

def add(group, lang, source, loc, text):
    text = " ".join(text.split())
    key = hashlib.sha256(text.casefold().encode()).hexdigest()
    assert text and key not in used, (source,loc)
    used.add(key)
    rows.append(dict(group=group, lang=lang, source=source, location=loc,
                     words=len(text.split()), sha256=key, text=text))

def rng(tag):
    return random.Random("Babeling passages v1/" + tag)

def sample_lines(lines, n, tag):
    candidates = [(i,s) for i,s in enumerate(lines) if len(s.split()) >= 2]
    rng(tag).shuffle(candidates)
    seen = set()
    for i,s in candidates:
        key = " ".join(s.casefold().split())
        if key in seen or hashlib.sha256(key.encode()).hexdigest() in used:
            continue
        seen.add(key)
        yield i,s
        if len(seen) == n:
            return
    raise ValueError(tag)

rankings = out.parents[1] / "data/gutenberg/top-100-by-language-downloads.tsv"
with rankings.open() as f:
    books = list(csv.DictReader(f, delimiter="\t"))
for lang in langs:
    pool = [b for b in books if b["Language"] == lang]
    rng("books/"+lang).shuffle(pool)
    authors = set()
    for book in pool:
        bid = int(book["Gutenberg ID"])
        author = book["Author"]
        if bid in prior or author in authors or "downloads" in author:
            continue
        url = f"https://www.gutenberg.org/cache/epub/{bid}/pg{bid}.txt"
        try:
            raw = get(url).read_text(encoding="utf-8-sig")
        except urllib.error.HTTPError as exc:
            if exc.code in (403,404,410): continue
            raise
        if not re.search(r"^Language: "+names[lang]+r"[ \t]*$",raw,re.M): continue
        body = re.split(r"^\*\*\* START OF .*?\*\*\*", raw, maxsplit=1, flags=re.M|re.I)
        if len(body)<2: continue
        words = re.split(r"^\*\*\* END OF ",body[1],maxsplit=1,flags=re.M|re.I)[0].split()
        if len(words)<2000: continue
        authors.add(author)
        for j,length in enumerate([50,100,50,100,50]):
            start = int(len(words)*(j+1)/6)
            add("supported",lang,"Gutenberg",f"{bid}/word-{start}", " ".join(words[start:start+length]))
        if len(authors)==20: break
    assert len(authors)==20, (lang,len(authors))
    print(lang, "20 books",flush=True)

archive=get("https://dl.fbaipublicfiles.com/nllb/flores200_dataset.tar.gz")
with tarfile.open(archive) as tar:
    for lang,code in flores.items():
        filename = f"/devtest/{code}_Latn.devtest"
        member = next(m for m in tar.getmembers() if m.name.endswith(filename))
        lines = tar.extractfile(member).read().decode().splitlines()
        for i,s in sample_lines(lines,100 if lang in langs else 20,"flores/"+lang):
            add("supported" if lang in langs else "unsupported",lang,"FLORES",f"{code}/{i+1}",s)

for lang in flores:
    path=get(f"https://object.pouta.csc.fi/OPUS-TED2020/v1/mono/{lang}.txt.gz")
    with gzip.open(path,"rt") as f:
        lines = f.read().splitlines()
    n = 100 if lang in langs else 20
    for i in range(n):
        start = rng(f"TED/{lang}/{i}").randrange(i*len(lines)//n,(i+1)*len(lines)//n-100)
        length = [50,100][i%2]
        text=" ".join(" ".join(lines[start:start+100]).split()[:length])
        add("supported" if lang in langs else "unsupported",lang,"TED2020",f"{lang}/line-{start+1}",text)
    if lang in langs:
        repo,file=ud[lang]
        url=f"https://raw.githubusercontent.com/UniversalDependencies/UD_{repo}/r2.16/{lang}_{file}-ud-test.conllu"
        sentences=re.findall(r"^# text = (.+)$",get(url).read_text(),re.M)
        for i,s in sample_lines(sentences,100,"UD/"+lang):
            add("supported",lang,"UD",f"{repo}/sentence-{i+1}",s)
    print(lang,"corpora sampled",flush=True)

# Equal proportions; each ordered pair and each construction occurs ten times.
by_lang = {l:[r for r in rows if r["lang"]==l and r["source"] in ("Gutenberg","TED2020")] for l in langs}
for a in langs:
    for b in langs:
        if a==b: continue
        rand=rng(a+b)
        for i in range(10):
            for shape in ("two blocks","interleaved"):
                left,right=[rand.choice(by_lang[l]) for l in (a,b)]
                x,y=[r["text"].split()[:25] for r in (left,right)]
                mixed=x+y if shape=="two blocks" else [w for j in range(0,25,5) for w in x[j:j+5]+y[j:j+5]]
                add("mixed",a+"+"+b,shape,left["location"]+" + "+right["location"]," ".join(mixed))

assert Counter(r["group"] for r in rows)==dict(supported=2000,unsupported=400,mixed=400)
(scratch/"samples.json").write_text(json.dumps(rows,ensure_ascii=False))
