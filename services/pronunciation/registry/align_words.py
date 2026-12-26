"""Match the pilot's Whisper alignment to accepted FLACs, never to a different take."""

import operator
import re
import threading
from functools import lru_cache, reduce
from pathlib import Path

lock = threading.Lock()
MODEL = Path.home() / ".cache/whisper/base.pt"
pattern = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|&|\d+")


@lru_cache(maxsize=1)
def load():
    import torch
    import whisper

    torch.set_num_threads(3)
    return whisper.load_model(str(MODEL), device="cpu")


class ReaderTokens:
    """Preserve the reader's groups even when a contraction spans two tokens."""

    def __init__(self, tokenizer, words):
        self.sot_sequence = tokenizer.sot_sequence
        self.no_timestamps = tokenizer.no_timestamps
        self.eot = tokenizer.eot
        self.words = words
        self.groups = [tokenizer.encode(w) for w in words]
        self.tokens = reduce(operator.iadd, self.groups, [])

    def split_to_word_tokens(self, tokens):
        assert tokens == self.tokens + [self.eot]
        return self.words + [""], self.groups + [[self.eot]]


def times(path, lang, text):
    import whisper
    from whisper.timing import find_alignment
    from whisper.tokenizer import get_tokenizer

    model = load()
    matches = list(pattern.finditer(text))
    if len(matches) <= 1:
        return [0] if matches else []
    words = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        words.append(
            (" " if not i or text[m.start() - 1].isspace() else "")
            + text[m.start() : end].rstrip()
        )
    wav = whisper.load_audio(str(path))
    if len(wav) > 480000:
        raise ValueError("Clip exceeds alignment window")
    tokens = ReaderTokens(get_tokenizer(True, language=lang, task="transcribe"), words)
    mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(wav))
    result = find_alignment(model, tokens, tokens.tokens, mel, len(wav) // 160)
    starts = [round(float(w.start), 3) for w in result]
    if len(starts) != len(matches):
        raise ValueError("Incomplete alignment")
    starts[0] = 0
    limit = len(wav) / 16000
    for i in range(1, len(starts)):
        starts[i] = max(starts[i], starts[i - 1] + 0.045)
    for i in reversed(range(len(starts))):
        starts[i] = round(min(starts[i], limit - 0.045), 3)
        limit = starts[i]
    if starts[0] != 0:
        raise ValueError("Recording too short")
    return starts
