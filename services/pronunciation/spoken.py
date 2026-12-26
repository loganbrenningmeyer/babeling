"""Prompt-only normalization. Source text and reader lookup keys stay unchanged."""

# Isolated standalone words take precedence over letter names. The shared
# word cache cannot distinguish initials from homographs by context.
WORDS = {"en": "aià", "es": "aeouy", "fr": "aàôy", "it": "aeèio", "de": "o"}
NAMES = {
    "en": "ay bee see dee ee eff gee aitch eye jay kay ell em en oh pee cue ar ess tee you vee double-you ex why zee",
    "de": "ah be ce de eh eff ge ha ih jot ka ell em en oh pe ku er ess te uh fau we iks ypsilon zett",
    "es": "a be ce de e efe ge hache i jota ka ele eme ene o pe cu erre ese te u uve uve-doble equis ye zeta",
    "fr": "a bé cé dé e effe gé ache i ji ka elle emme enne o pé cu erre esse té u vé double-vé ixe i-grec zède",
    "it": "a bi ci di e effe gi acca i i-lunga cappa elle emme enne o pi cu erre esse ti u vi doppia-vu ics ipsilon zeta",
}
LETTERS = {lang: dict(zip("abcdefghijklmnopqrstuvwxyz", names.split(), strict=True))
           for lang, names in NAMES.items()}
EXCLUDE = [("es", "º"), ("it", "ª"), ("es", "ത"), ("es", "alc")]


# Standalone chapter numbers found in the Spain Spanish passage recovery.
# Only use a spoken expansion after the unmodified heading fails.
_NUMBERS = (
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece "
    "catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno "
    "veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete "
    "veintiocho veintinueve treinta"
).split()
_CHAPTERS = {
    "X" * (n // 10) + ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")[n % 10]:
    (_NUMBERS[n] if n <= 30 else "treinta y " + _NUMBERS[n - 30])
    for n in range(1, 38)
}


def prompt(lang, kind, text, voice, attempt):
    if kind == "passage":
        if lang == "es" and voice == "esESm12-v1" and attempt:
            numeral = text.removesuffix(".")
            if numeral in _CHAPTERS:
                return _CHAPTERS[numeral] + "."
        if lang == "es" and text == "“«Tengo entendido que sí».”} തീalc":
            return "“«Tengo entendido que sí».”"
        return text
    if len(text) != 1:
        return text
    key = text.lower()
    if text == "½":
        spoken = {"en": "one half", "it": "un mezzo"}[lang]
    elif key in WORDS[lang]:
        spoken = text
    elif key == "z" and voice.startswith("enGB"):
        spoken = "zed"
    elif key == "w" and voice.startswith("esMX"):
        spoken = "doble u"
    else:
        spoken = LETTERS[lang][key].replace("-", " ")
    # Change prosody on isolated retries without adding carrier words.
    return (spoken + ".", spoken + "!", "«" + spoken + "».")[attempt]


def exclude_artifacts(db):
    # Bound suffixes belong to the full numeric expression. The last two
    # tokens come from one corrupt Spanish passage in the frozen release.
    db.executemany(
        """update jobs set state='excluded',reason='bound suffix or extraction debris'
        where state='pending' and unit in
        (select id from units where lang=? and kind='word' and text=?)""", EXCLUDE)
