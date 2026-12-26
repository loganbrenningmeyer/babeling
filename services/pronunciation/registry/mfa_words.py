import unicodedata

from repair_first import WORD, require


def key(text):
    return "".join(c for c in unicodedata.normalize("NFC", text).lower() if c.isalnum())


def group(text, entries):
    out = []
    i = 0
    for word in WORD.findall(text):
        target = key(word)
        s = ""
        start = i
        while len(s) < len(target) and i < len(entries):
            label = entries[i][2]
            require(key(label) and not label.startswith("<"), "unknown_phone_word")
            s += key(label)
            i += 1
        require(s == target and i > start, "unmapped")
        # MFA has no Whisper token probability. Duration and acoustic gates remain.
        out.append([entries[start][0], entries[i - 1][1], 1])
    require(i == len(entries), "extra_tokens")
    return out
