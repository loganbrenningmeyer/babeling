"""Spoken prompts only. None means human review. Never modify reader strings."""

import re

SMALL = "zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito dezenove".split()
TENS = (
    "zero dez vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
)
HUNDREDS = "zero cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos".split()


def cardinal(n, feminine=False):
    if not 0 <= n < 1000000:
        raise ValueError("Unsupported number")
    if n < 20:
        return {1: "uma", 2: "duas"}.get(n, SMALL[n]) if feminine else SMALL[n]
    if n == 100:
        return "cem"
    join = " e "
    if n < 100:
        top, rest = divmod(n, 10)
        prefix = TENS[top]
    elif n < 1000:
        top, rest = divmod(n, 100)
        prefix = HUNDREDS[top]
        if feminine and top >= 2:
            prefix = prefix[:-2] + "as"
    else:
        top, rest = divmod(n, 1000)
        prefix = "mil" if top == 1 else cardinal(top, feminine) + " mil"
        if rest >= 100 and rest % 100:
            join = " "
    return prefix + join + cardinal(rest, feminine) if rest else prefix


NUM = r"(?:[1-9][0-9]{0,2}(?:\.[0-9]{3})+|0|[1-9][0-9]{0,5})"
TOKEN = re.compile(
    rf"(?<![\w])(?P<currency>US\$\s*|£\s*)?(?P<n>{NUM})(?:(?P<clock>[h:][0-9]{{2}})|,(?P<frac>[0-9]{{1,2}})|(?P<suffix>[A-Zºª]))?(?P<unit>\s*(?:m|km|kg|%))?(?!\w)"
)
ORDINAL = "zero primeiro segundo terceiro quarto quinto sexto sétimo oitavo nono décimo".split()


def portuguese(kind, text):
    if not re.search(r"[\d£$€%§]", text):
        return text
    if re.search(r"\d[—–]|§|[{}]|£\s*[\d.]+\s+\d|\d\s*[-/]\s*\d", text):
        return None
    # A markup opener stranded at the end of an amount has no spoken form.
    text = re.sub(r"(?<=\d)\s+\[$", "", text)
    if "[" in text or "]" in text:
        return None

    def expand(m):
        whole = m["n"].replace(".", "")
        if len(whole) > 6:
            raise ValueError
        n = int(whole)
        unit = (m["unit"] or "").strip()
        cash = (m["currency"] or "").strip()
        frac = m["frac"]
        after = text[m.end() :]
        if sum(bool(x) for x in (unit, cash, m["clock"], m["suffix"])) > 1:
            raise ValueError
        if cash:
            if frac and len(frac) != 2:
                raise ValueError
            pounds = cash == "£"
            label = (
                ("libra", "libras")
                if pounds
                else ("dólar americano", "dólares americanos")
            )
            result = cardinal(n, pounds) + " " + label[n != 1]
            if frac and int(frac):
                if pounds:
                    raise ValueError
                result += (
                    " e "
                    + cardinal(int(frac))
                    + (" centavo" if int(frac) == 1 else " centavos")
                )
            return result
        if m["clock"]:
            minutes = int(m["clock"][1:])
            if n >= 24 or minutes >= 60:
                raise ValueError
            return (
                cardinal(n, True)
                + (" hora" if n == 1 else " horas")
                + (" e " + cardinal(minutes) if minutes else "")
            )
        if m["suffix"]:
            if m["suffix"] in "ºª":
                if not 1 <= n <= 10:
                    raise ValueError
                return ORDINAL[n][:-1] + ("a" if m["suffix"] == "ª" else "o")
            return cardinal(n) + " " + m["suffix"]
        if unit == "m" and frac and n:
            cm = int(frac.ljust(2, "0"))
            return (
                cardinal(n)
                + (" metro" if n == 1 else " metros")
                + (
                    " e "
                    + cardinal(cm)
                    + (" centímetro" if cm == 1 else " centímetros")
                    if cm
                    else ""
                )
            )
        result = cardinal(n, bool(re.match(r"\s+(?:libras?|horas?|milhas?)\b", after)))
        if frac:
            result += (
                " vírgula "
                + ("zero " if len(frac) == 2 and frac[0] == "0" else "")
                + cardinal(int(frac))
            )
        if unit:
            label = {
                "m": "metro",
                "kg": "quilograma",
                "km": "quilômetro",
                "%": "por cento",
            }[unit]
            return (
                result + " " + label + ("s" if unit != "%" and (n != 1 or frac) else "")
            )
        # Preserve ordinary numbers in prose that already read well in context.
        if kind == "passage" and not frac and "." not in m["n"]:
            return m[0]
        return result

    if re.search(r"(?<![\d.,:h])0\d|\d[.,:]\d", TOKEN.sub("", text)) or re.search(
        r"\d[.,:](?=\d)", TOKEN.sub("0", text)
    ):
        return None
    try:
        # Never convert just part of an unsupported expression.
        end = 0
        parts = []
        for m in TOKEN.finditer(text):
            gap = text[end : m.start()]
            if re.search(r"[\d£$€%]", gap):
                return None
            parts.extend([gap, expand(m)])
            end = m.end()
        if re.search(r"[\d£$€%]", text[end:]):
            return None
        return "".join(parts) + text[end:]
    except ValueError:
        return None


def automatic(lang, kind, text):
    if lang == "pt":
        return portuguese(kind, text)
    # Allow Korean numerals and single Latin letters with optional particles.
    if re.search(r"[A-Za-z]{2}|[A-Za-z]-[A-Za-z]|[£$€%]|\d마력", text):
        return None
    return text
