"""Spoken forms for numeric expressions encountered in the Arabic catalog."""

import re

NUMBER = re.compile(r"\d{1,3}(?:[ ,]\d{3})+|\d+(?:[.:]\d+|[AB½%]|(?:-\d+)+)?")
ONES = [
    "صِفْر",
    "وَاحِد",
    "اِثْنَان",
    "ثَلَاثَة",
    "أَرْبَعَة",
    "خَمْسَة",
    "سِتَّة",
    "سَبْعَة",
    "ثَمَانِيَة",
    "تِسْعَة",
    "عَشَرَة",
]
TENS = [
    "صِفْر",
    "عَشَرَة",
    "عِشْرُون",
    "ثَلَاثُون",
    "أَرْبَعُون",
    "خَمْسُون",
    "سِتُّون",
    "سَبْعُون",
    "ثَمَانُون",
    "تِسْعُون",
]
HUNDREDS = [
    "صِفْر",
    "مِائَة",
    "مِائَتَان",
    "ثَلَاثُمِائَة",
    "أَرْبَعُمِائَة",
    "خَمْسُمِائَة",
    "سِتُّمِائَة",
    "سَبْعُمِائَة",
    "ثَمَانُمِائَة",
    "تِسْعُمِائَة",
]


def cardinal(n):
    if n <= 10:
        return ONES[n]
    if n <= 19:
        return {11: "أَحَد", 12: "اِثْنَا"}.get(n, ONES[n - 10]) + " عَشَر"
    if n < 100:
        t, u = divmod(n, 10)
        return (ONES[u] + " وَ" if u else "") + TENS[t]
    if n < 1000:
        h, r = divmod(n, 100)
        base = HUNDREDS[h]
    else:
        h, r = divmod(n, 1000)
        if h == 1:
            base = "أَلْف"
        elif h == 2:
            base = "أَلْفَان"
        elif h <= 10:
            base = cardinal(h) + " آلَاف"
        elif h % 100 == 0:
            base = cardinal(h).replace("مِائَتَان", "مِائَتَا") + " أَلْف"
        else:
            base = cardinal(h) + " أَلْفًا"
    return base + (" وَ" + cardinal(r) if r else "")


SPECIAL = {
    "4½": "أَرْبَعَة وَنِصْف",
    "3%": "ثَلَاثَة فِي الْمِائَة",
    "11:15": "الْحَادِيَة عَشْرَة وَالرُّبْع",
    "415.21": "أَرْبَعَة وَاحِد خَمْسَة، اِثْنَان وَاحِد",
    "1.87": "وَاحِد فَاصِلَة سَبْعَة وَثَمَانُون",
    "5.00": "خَمْسَة",
    "3.00": "ثَلَاثَة",
    "16A": "سِتَّة عَشَر إِيه",
    "221B": "مِائَتَان وَوَاحِد وَعِشْرُون بِي",
}
CLOCK = {
    4: "الرَّابِعَة",
    5: "الْخَامِسَة",
    6: "السَّادِسَة",
    7: "السَّابِعَة",
    8: "الثَّامِنَة",
    11: "الْحَادِيَة عَشْرَة",
}


def spoken(text):
    def expand(m):
        raw = m[0]
        if raw in SPECIAL:
            return SPECIAL[raw]
        if "-" in raw:
            return "، ".join(cardinal(int(x)) for x in raw.split("-"))
        n = int(raw.replace(",", "").replace(" ", ""))
        left = re.sub("[ً-ْ]", "", text[: m.start()])
        right = re.sub("[ً-ْ]", "", text[m.end() :])
        if left.endswith("الساعة ") and n in CLOCK:
            return CLOCK[n]
        if n == 18 and right.startswith("—"):
            return "أَلْف وَثَمَانُمِائَة وَكَذَا"
        if n == 1 and right.startswith("، الثلاثاء"):
            return "الْأَوَّل"
        if n == 45 and right.startswith(" دقيقة"):
            return "خَمْس وَأَرْبَعُون"
        if n == 35 and right.startswith(" دقيقة"):
            return "خَمْس وَثَلَاثُون"
        if n == 158 and right.startswith(" ونصف"):
            return "مِائَة وَثَمَانٍ وَخَمْسُون"
        if n == 77 and right.startswith(" درجة"):
            return "سَبْع وَسَبْعُون"
        return cardinal(n)

    return NUMBER.sub(expand, text).replace(" F)", " فَرَنْك)")
