"""Apply catalog-only dialogue and abbreviation rules before keyed translation."""
import re

TITLE = {
    "fr": r"Mr|Mrs|Mlle|Mme|M|Dr",
    "it": r"Dott|Dr|Sig|Prof",
    "es": r"Sr|Sra|Srta|Dr|Dña|Ud",
    "en": r"Mr|Mrs|Ms|Dr|Prof",
    "de": r"Hr|Fr|Dr|Prof",
}
ATTRIBUTION = re.compile(
    r"[?!…]\s*»\s*,?\s*(?=(?:dit|demanda|répondit|reprit|ajouta|fit|cria|"
    r"s[’']écria|murmura|poursuivit|répliqua|observa|continua|soupira)\b)"
)


def refine(request, raw, lang):
    cursor = 0
    for par in request.paragraphs:
        starts = []
        for sentence in par.sentences:
            start = raw.index(sentence.source, cursor)
            starts.append(start)
            cursor = start + len(sentence.source)
        if not starts:
            continue
        text = raw[starts[0]:cursor]
        cuts = {i - starts[0] for i in starts}
        for match in re.finditer(r"\b(?i:" + TITLE[lang] + r")\.\s+(?=[A-ZÀ-ÖØ-Þ])", text):
            cuts.discard(match.end())
        for match in re.finditer(r"\bCap\.\s+(?=[IVXLCDM]+\b)", text):
            cuts.discard(match.end())
        if lang == "fr":
            for match in ATTRIBUTION.finditer(text):
                cuts = {c for c in cuts if not match.start() < c <= match.end()}
        if lang in ("fr", "it"):
            for match in re.finditer(r"[.?!…]\s*»\s*(?=«)", text):
                cuts = {c for c in cuts if not match.start() < c < match.end()}
                cuts.add(match.end())
        if lang == "es":
            for match in re.finditer(r"\?\s*(?=¡)", text):
                cuts.add(match.end())
            for match in re.finditer(r"\?\s*¡[^!?¿¡\n]+!\s+(?=[A-ZÁÉÍÓÚÜÑ])", text):
                cuts.add(match.end())
        if cuts == {i - starts[0] for i in starts}:
            continue
        bounds = sorted(cuts) + [len(text)]
        cls = type(par.sentences[0])
        par.sentences = [cls(sent_id=i, source=text[a:b].strip())
                         for i, (a, b) in enumerate(zip(bounds, bounds[1:]))]
    return request
