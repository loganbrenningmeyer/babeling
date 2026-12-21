"""Find translation review candidates locally and write a standalone HTML table.

Run from the repository root with Python 3.10+. Defaults to the three published
snapshots of the first 50 books. Use the Babeling Python environment for its local spaCy
models. For another run, pass book directories or a
directory containing completed books. Never modifies the inputs or calls a model.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

# Match build_catalog when this audit runs without the API's path setup.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/binaryalign/src"))

from catalog_text import lexical_words as words, wrong_direction
from catalog_punctuation import punctuation_patch
from catalog_quotation_scope import early_closes, mapped_span_patch


def pattern(expr):
    return re.compile(r"(?<!\w)(?:" + expr + r")(?!\w)", re.IGNORECASE)


@dataclass(frozen=True)
class Signals:
    not_all: re.Pattern
    none: re.Pattern
    almost_stop: re.Pattern
    stopped: re.Pattern
    near: re.Pattern
    plural_noun: re.Pattern
    see_plural: re.Pattern
    see_singular: re.Pattern


# Surface cues, not a general coreference resolver. Match an explicit contrast
# on both sides rather than treating a missing literal equivalent as an error.
def signals(*expressions):
    return Signals(*(pattern(expr) for expr in expressions))


# Japanese can attach a particle directly to a noun or numeral.
def japanese(expr):
    return re.compile(expr)


LANG = {
    'ja': Signals(*map(japanese, (
        r"全員ではない|すべてではない", r"誰もいない|一人もいない",
        r"やめそうになった|やめかけた", r"やめた", r"もう少しで|ほとんど|危うく",
        r"両目|複数の鍵", r"彼らを見た|それらを見た", r"彼を見た|彼女を見た|それを見た"))),
    'ko': signals(r"모두가 아니다|전부는 아니다", r"아무도 없다|아무도 없었다",
                  r"그만둘 뻔했다", r"그만두었다|그만뒀다", r"거의|하마터면",
                  r"두 눈|열쇠들", r"그들을 보았다", r"그를 보았다|그녀를 보았다"),
    'ar': signals(r"ليس الجميع|ليس كل", r"لا أحد|لم يكن أحد",
                  r"كاد يتوقف|أوشك أن يتوقف", r"توقف|توقفت", r"كاد|كادت|أوشك|تقريبا",
                  r"عيون|مفاتيح|دبابيس", r"رآهم|رآهن", r"رآه|رآها"),

    'en': signals(r"not (?:all|every(?:one|body)?)", r"no one|nobody|none of",
                  r"(?:almost|nearly) (?:stopped|gave up)", r"stopped|gave up",
                  r"almost|nearly|close to|all but", r"eyes|brooches|keys",
                  r"(?:see|seen|saw) them", r"(?:see|seen|saw) (?:her|him|it)"),
    'de': signals(r"nicht alle", r"niemand(?:en|em)?|kein einziger",
                  r"(?:fast|beinahe) aufgehört|hörte (?:fast|beinahe) auf", r"hörte auf|aufgehört",
                  r"fast|beinahe|um ein Haar", r"Augen|Broschen|Schlüssel",
                  r"die hätten Sie sehen sollen|beide gesehen|beide zu sehen", r"ihn (?:zu )?sehen|ihn gesehen|es gesehen"),
    'es': signals(r"no tod[oa]s", r"nadie|ningun[oa] de",
                  r"casi (?:dejó|dejaron) de", r"dej(?:ó|aron) de",
                  r"casi|a punto de|por poco", r"ojos|broches|llaves",
                  r"ver(?:los|las)|(?:los|las) (?:vio|vi|vieron)", r"ver(?:lo|la)|(?:lo|la) (?:vio|vi|vieron)"),
    'fr': signals(r"pas tou(?:s|tes|t)|pas chacun", r"personne ne|aucun(?:e)? (?:de|des)",
                  r"(?:failli|presque) (?:cesser|arrêter)", r"(?:cessé|arrêté) (?:de|d')",
                  r"failli|presque|sur le point|peu s'en est fallu", r"yeux|broches|clés|clefs",
                  r"les (?:voir|voyiez|avez vu(?:e)?s)", r"(?:la|le) (?:voir|voyiez)"),
    'it': signals(r"non tutt[ei]", r"nessun[oa]?|neanche uno",
                  r"(?:quasi|per) smettere|quasi smesso", r"smise di|smesso di",
                  r"quasi|per poco|sul punto|stava per", r"occhi|spille|chiavi",
                  r"veder(?:li|le)|(?:li|le) (?:vide|vidi)", r"veder(?:lo|la)|(?:lo|la) (?:vide|vidi)"),
}
# Restrict "only" checks to an explicit count of two. Other paraphrases,
# e.g. "no more than two", are common and should suppress a finding.
TWO = dict(ar="اثنان|اثنين|اثنتان|اثنتين|٢", ko="두|둘", en="two", es="dos", fr="deux", de="zwei", it="due")
ONLY_TWO = {lang: pattern(expr) for lang, expr in {
    'ko': '오직 두|단 두|두 개만|둘뿐', 'ar': '(?:اثنان|اثنين|اثنتان|اثنتين|٢|2) فقط',
    'en': 'only (?:two|2)', 'es': 's[oó]lo (?:dos|2)', 'fr': 'seulement (?:deux|2)',
    'de': 'nur (?:zwei|2)', 'it': '(?:solo|soltanto) (?:due|2)',
}.items()}
LIMIT = {lang: pattern(expr) for lang, expr in {
    'ko': '오직|단|겨우|개만|둘뿐|개뿐', 'ar': 'فقط|إلا|سوى|مجرد|وحدهما',
    'en': 'only|just|merely|alone|more than|most', 'es': 's[oó]lo|solamente|únicamente|apenas|más que|más de',
    'fr': 'seuls?|seules?|seulement|que|plus de|à peine', 'de': 'nur|bloß|lediglich|mehr als|höchstens',
    'it': 'sol[ioe]|soltanto|appena|unicamente|più di|più che',
}.items()}
COUNT_TWO = {lang: pattern(word+'|2') for lang,word in TWO.items()}


ONLY_TWO["ja"] = japanese(r"(?:たった|わずか)(?:二|ふた|2)|(?:二|2)(?:人|つ|個)だけ")
COUNT_TWO["ja"] = japanese(r"二人|二つ|二個|ふたつ|(?<!\d)2(?!\d)")
LIMIT["ja"] = japanese(r"だけ|しか|わずか|たった|のみ|ばかり|にすぎ")


@lru_cache(maxsize=5)
def noun_tagger(lang):
    # Existing local language models only. No model download or network fallback.
    import spacy
    model = f"{lang}_core_{'web' if lang == 'en' else 'news'}_sm"
    return spacy.load(model, exclude=['parser', 'ner'])


def preceding_plural(context, lang):
    known = LANG[lang].plural_noun.search(context)
    if known:
        return known[0]
    if lang in {"ar", "ko", "ja"}:
        # No number-tagging spaCy model is packaged for these languages.
        return None
    tokens = noun_tagger(lang)(context[-450:])
    return next((token.text for token in reversed(tokens)
                 if token.pos_ == 'NOUN' and 'Plur' in token.morph.get('Number')), None)


BAD_VERB = pattern(r"vollimo|vollemmo")

def spans(tokens, size=12):
    return (tokens[i:i+size] for i in range(len(tokens)-size+1))


def repeated_span(tokens):
    first = {}
    for i, span in enumerate(spans(tokens)):
        if i - first.setdefault(span, i) >= len(span):
            return span
    return ()


def structural_findings(source_text, target_text, previous):
    source, target = words(source_text), words(target_text)
    if source and not target:
        yield 'Empty translation', 'Source contains words but target contains no words.'
    if len(source) >= 8 and source == target:
        yield 'Source copied verbatim', 'All source words appear unchanged and in order.'
    if len(target) >= 24:
        repeated = repeated_span(target)
        if repeated and not repeated_span(source):
            yield 'Repeated passage within sentence', 'Repeated target words: ' + ' '.join(repeated)
    if previous is None or not target:
        return
    prior_source, prior_target = map(words, previous)
    if target == prior_target and source_text.split() != previous[0].split():
        yield 'Repeated translation across sentences', 'Check whether the repeated translation fits each source line in context.'
        return
    if prior_source == source:
        return
    if len(target) >= 12 and len(prior_target) >= 12:
        previous_spans = set(spans(prior_target))
        shared = next((s for s in spans(target) if s in previous_spans), None)
        if not shared:
            return
        issue, evidence = 'Shared passage across translations', 'Successive translations share: ' + ' '.join(shared)
    else:
        return
    if SequenceMatcher(None, source, prior_source, autojunk=False).ratio() < 0.80:
        yield issue, evidence


ROMAN_YEAR = re.compile(r"\b(?=[MDCLXVI]+\b)M{1,2}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\b")
ROMAN_DIGIT = dict(M=1000, D=500, C=100, L=50, X=10, V=5, I=1)
YEAR = re.compile(r'(?<!\w)(?:1[0-9]{3}|20[0-9]{2})(?!\w)')


def year_values(text):
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    values = set(YEAR.findall(text))
    values.update(re.findall(r"(?<!\d)(?:1[0-9]{3}|20[0-9]{2})(?=[年년])", text))
    for match in ROMAN_YEAR.finditer(text):
        digits = [ROMAN_DIGIT[ch] for ch in match[0]]
        number = sum(-d if d < following else d for d, following in zip(digits, digits[1:] + [0]))
        if 1000 <= number <= 2099 and len(digits) >= 3:
            values.add(str(number))
    return values


# These signals compare coverage within each paragraph. Positions in evidence
# are one-based reading order, independent of the bundle's sentence IDs.
def coverage_findings(src, tgt):
    source = [words(line) for line in src]
    target = [words(line) for line in tgt]
    ns = sum(map(len, source))
    nt = sum(map(len, target))
    if ns >= 30 and 3 * nt < ns:
        yield 0, 'Possible paragraph omission', f'{ns} source words and {nt} target words in this paragraph.'
    if nt >= 45 and nt > 3 * max(ns, 1):
        yield 0, 'Possible paragraph expansion', f'{ns} source words and {nt} target words in this paragraph.'

    # Years are often preserved across editions. Counting across
    # the paragraph avoids calling a shifted date an outright omission.
    originals = [year_values(s) for s in src]
    translations = [year_values(t) for t in tgt]
    all_source = set().union(*originals)
    all_target = set().union(*translations)
    for i, (s, t) in enumerate(zip(source, target, strict=True)):
        for missing, issue in [(originals[i] - all_target, 'Source year absent in paragraph'),
                               (translations[i] - all_source, 'New year in translation')]:
            if missing:
                yield i, issue, 'Check numeric form and meaning of ' + ', '.join(sorted(missing)) + '.'
        if not s and len(t) >= 4:
            yield i, 'Words assigned to punctuation-only source', f'{len(t)} target words occupy a source slot without words.'
        # Compare shares of this paragraph, allowing normal language expansion.
        if len(s) >= 8 and nt and ns and len(t) * ns * 4 < len(s) * nt:
            for j in (i-1, i+1):
                if 0 <= j < len(src) and len(target[j]) >= 8 and len(target[j])*ns > 2*len(source[j])*nt:
                    yield i, 'Possible content in neighboring slot', f'Slot {i+1} is unusually short and slot {j+1} unusually long relative to their source shares.'
                    break

    # Match long chunks even with intervening sentences or edited endings.
    seen = {}
    for i, tokens in enumerate(target):
        for phrase in spans(tokens):
            prior = seen.setdefault(phrase, i)
            if i - prior >= 2 and phrase not in set(spans(target[i-1])):
                if not (set(spans(source[i], 5)) & set(spans(source[prior], 5))) and source[i] != source[prior]:
                    yield i, 'Nonadjacent repeated passage', f'Slots {prior+1} and {i+1} share “{" ".join(phrase)}”.'
                    break

    # A unique shared name/number appearing in another slot can locate a shift
    # even if both slots contain fluent, nonempty translations.
    if len(src) < 2:
        return
    anchor = re.compile(r'\b(?:[A-ZÀ-ÖØ-Þ][^\W\d_]{3,}|\d{3,})\b')
    def positions(lines):
        result = {}
        for i, line in enumerate(lines):
            for match in anchor.finditer(line):
                # Skip sentence-initial common words. A name later in the line
                # or a number anywhere makes a more useful anchor.
                word = match.group()
                if word.isdigit() or re.search(r'\w', line[:match.start()]):
                    result.setdefault(word, set()).add(i)
        return result
    left, right = positions(src), positions(tgt)
    moved = {}
    for word in sorted(left.keys() & right.keys()):
        if len(left[word]) == len(right[word]) == 1 and left[word] != right[word]:
            i, j = next(iter(left[word])), next(iter(right[word]))
            moved.setdefault((i, j), []).append(word)
    for (i, j), terms in moved.items():
        if len(terms) >= 2 or len(target[i]) <= 2:
            yield i, 'Anchors moved to another slot', f'Source slot {i+1} matches target slot {j+1} on {", ".join(terms)}.'


ARTIFACTS = {
    'Introduced encoding damage': re.compile('\ufffd'),
    'Introduced output markup': re.compile(r'```|</?(?:assistant|source|target|translation|html|body|p)\b[^>]*>', re.I),
    'Introduced template placeholder': re.compile(r'\{\{[^{}]{1,60}\}\}|\[(?:insert translation|translation here|target text)\]', re.I),
}


def scan(src, tgt, a, b, previous=None):
    """Yield (sentence index, issue, evidence) within one aligned paragraph."""
    yield from coverage_findings(src, tgt)
    for i, revised in punctuation_patch(src, tgt, b).items():
        yield i, "Paired punctuation", f"Source-supported repair: {revised}"
    for i, revised in mapped_span_patch(src, tgt, a, b).items():
        yield i, "Nested quotation marks", f"Source-supported repair: {revised}"
    left, right = LANG[a], LANG[b]
    target_ends = early_closes(src, tgt, a, b)
    for i, (source, target) in enumerate(zip(src, tgt, strict=True)):
        for label, artifact in ARTIFACTS.items():
            match = artifact.search(target)
            if match and not artifact.search(source):
                yield i, label, f"Target contains {match[0]!r}."
        if wrong_direction(source, target, a, b):
            yield i, 'Possible reversed translation', f'Expected {b} but found prose in {a}.'
        current = source, target
        for issue, reason in structural_findings(*current, previous):
            yield i, issue, reason
        previous = current
        s, t = (v.replace('’', "'") for v in (source, target))
        if b == 'it' and (m := BAD_VERB.search(t)):
            yield i, 'Italian verb form', f'{m[0]} → check against standard Italian volemmo.'
        for original, translated, label in [
            (left.not_all, right.none, 'Not all → none'),
            (left.none, right.not_all, 'None → not all'),
        ]:
            x, y = original.search(s), translated.search(t)
            if x and y:
                yield i, 'Negation scope', f'{label}: “{x[0]}” / “{y[0]}”. Check whether they govern the same clause.'
        quantity = ONLY_TWO[a].search(s)
        if quantity and COUNT_TWO[b].search(t) and not LIMIT[b].search(t):
            yield i, 'Possible dropped only', f'“{quantity[0]}” has a matching count but no recognized target limiter.'
        x, y = left.almost_stop.search(s), right.stopped.search(t)
        if x and y and not right.near.search(t):
            yield i, 'Almost versus completed action', f'“{x[0]}” / “{y[0]}”. Check whether the action actually stopped.'
        x, y = left.see_plural.search(s), right.see_singular.search(t)
        if x and y:
            context = ' '.join(src[max(0, i-1):i] + [s[:x.start()]])
            noun = preceding_plural(context, a)
            if noun:
                yield i, 'Possible pronoun number change', f'Check “{noun}” and “{x[0]}” against singular “{y[0]}”.'
        if i in target_ends:
            yield i, 'Possible early dialogue close', 'Target closes speech here; source quote continues within this paragraph.'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def paragraphs(path):
    result = {}
    for par in load(path)['paragraphs']:
        key = par['par_id']
        sentences = {s['sent_id']: s['target'] for s in par['sentences']}
        if key in result or len(sentences) != len(par['sentences']):
            raise ValueError(f'Duplicate paragraph or sentence ID: {path}')
        result[key] = sentences
    return result


def bundles(paths):
    if not paths:
        base = Path('work/catalog-50-proposed')
        paths = [base/f'publish-{n}'/'books'/entry['id'] for n in (18,30,50)
                 for entry in load(base/f'publish-{n}'/'selection.json')]
    found = {}
    for path in paths:
        books = [path] if (path/'manifest.json').exists() else sorted(p.parent for p in path.glob('*/manifest.json'))
        if not books:
            raise ValueError(f'No catalog bundles in {path}')
        for book in books:
            if book.name in found:
                raise ValueError(f'Duplicate book: {book.name}')
            found[book.name] = book
    return found


def audit(books):
    rows, counts = [], Counter()
    for slug, book in books.items():
        m = load(book/'manifest.json')
        if load(book/'complete.json') != m:
            raise ValueError(f'Incomplete catalog bundle: {book}')
        a = m['source']
        previous = {}
        for n in range(1, m['pages']+1):
            page = book/'pages'/f'{n:05}'
            original = paragraphs(page/f'{a}.json')
            for b in m['languages']:
                if b == a:
                    continue
                translated = paragraphs(page/f'{b}.json')
                if list(original) != list(translated):
                    raise ValueError(f'Paragraph mismatch: {page} {a}-{b}')
                counts['page pairs'] += 1
                for pid, sentences in original.items():
                    if list(sentences) != list(translated[pid]):
                        raise ValueError(f'Sentence mismatch: {page} {pid} {a}-{b}')
                    ids = list(sentences)
                    src, tgt = list(sentences.values()), list(translated[pid].values())
                    counts['sentence pairs'] += len(src)
                    prior = previous.get(b)
                    for i, issue, reason in scan(src,tgt,a,b,prior):
                        rows.append([issue,slug,f'{a} → {b}',f'{n} / {pid} / {ids[i]}',reason,src[i],tgt[i],
                                     ' '.join(([prior[0]] if prior and i == 0 else []) + src[max(0,i-1):i+2]),
                                     ' '.join(([prior[1]] if prior and i == 0 else []) + tgt[max(0,i-1):i+2])])
                    if src:
                        previous[b] = src[-1], tgt[-1]
    return rows, counts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bundles', nargs='*', type=Path)
    ap.add_argument('--output', type=Path, default=Path('work/catalog-translation-audit/findings.html'))
    args = ap.parse_args()
    books = bundles(args.bundles)
    rows, counts = audit(books)
    import html
    headers = ['Issue','Book','Direction','Page / paragraph ID / sentence ID','Evidence','Source sentence','Translation']
    summary = f"{len(rows):,} review candidates · {len(books)} books · {counts['page pairs']:,} page pairs · {counts['sentence pairs']:,} sentence pairs"
    body = []
    for row in rows:
        cells = ''.join('<td>'+html.escape(v)+'</td>' for v in row[:7])
        context = '<details><summary>Context</summary>'+html.escape(row[7])+'<hr>'+html.escape(row[8])+'</details>'
        body.append('<tr>'+cells+'<td>'+context+'</td></tr>')
    report = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Catalog translation audit</title>'
              '<style>body{font:16px system-ui;margin:2em;color:#182e33}table{border-collapse:collapse;width:100%}'
              'td,th{padding:.6em;border-bottom:1px solid #ccd6d6;text-align:left;vertical-align:top}'
              'th{background:#edf4f3}input{padding:.5em;width:22em}</style><h1>Catalog translation audit</h1><p>'
              + summary + '</p><p>Pattern matches for review. Unflagged sentences have not been verified for meaning.</p>'
              + '<p>'+html.escape(' · '.join(f'{k}: {v}' for k,v in sorted(Counter(r[0] for r in rows).items())))+'</p>'
              + '<label>Filter findings <input id="filter" type="search"></label><table><thead><tr>'
              + ''.join('<th>'+h+'</th>' for h in headers+['Adjacent sentences'])+'</tr></thead><tbody>'
              + ''.join(body)+'</tbody></table><script>document.querySelector("#filter").oninput=function(){'
              'const q=this.value.toLowerCase();for(const r of document.querySelectorAll("tbody tr"))'
              'r.hidden=!r.textContent.toLowerCase().includes(q)}</script></html>')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(report,encoding='utf-8')
    print(summary, args.output, Counter(r[0] for r in rows))


if __name__ == '__main__':
    main()
