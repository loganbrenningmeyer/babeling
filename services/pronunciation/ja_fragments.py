"""Derive playback units without touching alignment tokens or passage prompts."""

import re

from japanese import tokenizer


def playback_words(row):
    words = row["words"]
    if "parts" in row:
        return words
    morph = {
        (m.begin(), m.end()): m.part_of_speech()
        for m in tokenizer().tokenize(row["ja"])
    }
    units = []
    i = 0
    while i < len(words):
        a, b, w, r = words[i]
        pos = morph.get((a, b))
        i += 1
        if (
            pos
            and (
                pos[0] in ("動詞", "形容詞")
                or (w.endswith("っ") and pos[0] in ("助動詞", "接尾辞"))
            )
            and pos[-1].startswith(("連用形", "未然形", "仮定形"))
        ):
            while i < len(words):
                start, end, s, y = words[i]
                p = morph.get((start, end))
                if start != b or not p or not re.fullmatch("[ぁ-ゖ]+", s):
                    break
                if p[0] == "助動詞":
                    if p[-2] in ("助動詞-ダ", "助動詞-デス"):
                        break
                elif (
                    s in ("たり", "だり")
                    and p[:2] == ("助詞", "副助詞")
                    or (
                        s in ("て", "で", "ば")
                        and p[:2] == ("助詞", "接続助詞")
                        or (
                            w.endswith(("て", "で"))
                            and p[0] == "動詞"
                            and s
                            in (
                                "い",
                                "いる",
                                "いれ",
                                "いた",
                                "おき",
                                "おく",
                                "しまっ",
                                "しまう",
                            )
                        )
                    )
                ):
                    pass
                else:
                    break
                b = end
                w += s
                r += y
                i += 1
                if s == "ば" or p[-1].startswith(("終止形", "連体形")):
                    break
        units.append([a, b, w, r])
    return units
