"""Apply catalog-only dialogue and abbreviation rules before keyed translation."""
import re

TITLE = {
    "pt": r"Sr|Sra|Srta|Dr|Dra|Prof|Profa|D",
    "ja": r"Mr|Mrs|Dr|Prof", "ko": r"Mr|Mrs|Dr|Prof", "ar": r"Mr|Mrs|Dr|Prof",
    "fr": r"Mr|Mrs|Mlle|Mme|M|Dr",
    "it": r"Dott|Dr|Sig|Prof",
    "es": r"Excmo|Excma|Sr|Sra|Srta|Dr|Dña|Ud",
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
            # Split dates and titles create untranslatable fragments such as RR.
            for match in re.finditer(r"\b(?:(?:ant\.\s*(?:de\s+)?|antes de\.\s*)J\.\s*C\.|VV\.\s*RR\.|V\.\s*E\.)", text, re.I):
                cuts = {c for c in cuts if not match.start() < c < match.end()}
            for match in re.finditer(r"\bV\.\s+(?=[a-záéíóúñü])", text):
                cuts.discard(match.end())
        if lang == "en":
            # In “Go! ’Tis time” the apostrophe starts the second sentence.
            for match in re.finditer(r"(?<=[.!?])\s+([’'])\s*(?=(?:Tis|Twas|Twill|Twould)\b)", text):
                if any(match.start() < c <= match.end() for c in cuts):
                    cuts = {c for c in cuts if not match.start() < c <= match.end()}
                    cuts.add(match.start(1))
        if lang == "de":
            for match in re.finditer(r"\b[IVXLCDM]+\.\s+(?=Jahrhundert\w*\b)", text, re.I):
                cuts.discard(match.end())
        # A segmentation cut before the subject of a short question can
        # leave a single pronoun with no standalone equivalent in another language.
        if lang in ("de", "fr"):
            subject = (r"(?:du|ihr|Sie|er|sie|es|wir)" if lang == "de"
                       else r"(?:Votre|Son|Sa)\s+(?:Éminence|Altesse|Majesté|Excellence)")
            for match in re.finditer(r"(?<=[^\W\d_])\s+(?=" + subject + r"\s*\?)", text):
                cuts.discard(match.end())
        if lang == "es":
            for match in re.finditer(r"\bVV\.\s*RR\.\s*(?=[a-záéíóúñü!?])", text):
                cuts.discard(match.end())
        # Keep orphan opening punctuation with its clause within this paragraph.
        ordered = sorted(cuts)
        for a, b in zip(ordered, ordered[1:]):
            if re.fullmatch(r"[¡¿«“„‘「『]+", text[a:b].strip()):
                cuts.discard(b)
        if cuts == {i - starts[0] for i in starts}:
            continue
        bounds = sorted(cuts) + [len(text)]
        cls = type(par.sentences[0])
        par.sentences = [cls(sent_id=i, source=text[a:b].strip())
                         for i, (a, b) in enumerate(zip(bounds, bounds[1:]))]
    return request
