"""Word timings for accepted V2 sentence recordings, for reader highlighting.

    python time_words.py ENGINE FOLDER OUT.db [--jobs ids.json] [--limit N]

ENGINE is qwen (every language but Arabic), ctc (Arabic) or whisper (a second
opinion on the words another run found, given with --words-from). FOLDER is a
cloud folder holding queue.db and masters/. It is only read. A unit is
[lo, hi, start, end]: a span of the spoken prompt and its time in seconds.
A rerun skips recordings already in OUT.db.
"""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path

QWEN = "Qwen/Qwen3-ForcedAligner-0.6B"
CTC = "jonatasgrosman/wav2vec2-large-xlsr-53-arabic"
CTC_REVISION = "af46c2d8531b8dcbb5e23b952f739b372c2e5d2d"
NAMES = {"ja": "Japanese", "ko": "Korean", "pt": "Portuguese", "de": "German", "en": "English",
         "es": "Spanish", "fr": "French", "it": "Italian"}
MARKS = re.compile("[\u064b-\u065f\u0670\u0640]")
ARABIC_WORD = re.compile("[\u0621-\u065f\u0670-\u06d3]+")


def spoken(char):
    return char.isalnum()


def fold(text):
    """Lowercase one letter at a time, so positions never move (German sharp s, Turkish dotted i)."""
    return "".join(low if len(low := c.lower()) == 1 else c for c in text)


def locate(words, prompt):
    """Spans of the aligner's words in the prompt, in order. None if any is missing."""
    spans, at = [], 0
    folded = fold(prompt)
    for word in words:
        letters = [c for c in fold(word) if spoken(c)]
        if not letters:
            return None
        # Aligners drop punctuation inside words, so match letter by letter.
        first = None
        for letter in letters:
            while at < len(folded) and folded[at] != letter:
                at += 1
            if at == len(folded):
                return None
            first = at if first is None else first
            at += 1
        spans.append((first, at))
    return spans


def arabic_words(prompt):
    """(lo, hi, letters) for each word. None if something spoken is not Arabic."""
    found = [(m.start(), m.end(), MARKS.sub("", m.group())) for m in ARABIC_WORD.finditer(prompt)]
    rest = ARABIC_WORD.sub("", prompt)
    if any(spoken(c) for c in rest):
        return None
    return [w for w in found if w[2]]


def bare(text):
    """Positions and casefolded letters of text without Arabic vowel marks."""
    at = [k for k, c in enumerate(text) if not MARKS.match(c)]
    return at, "".join(text[k].casefold() if len(text[k].casefold()) == 1 else text[k] for k in at)


def map_tokens(words, spaces, prompt, units):
    """Times for reader tokens. The prompt may differ from the text shown.

    Returns one [start, end] or None per token.
    """
    text, owner = [], []
    for i, (word, space) in enumerate(zip(words, spaces, strict=True)):
        text.append(word + space)
        owner += [i] * len(word) + [None] * len(space)
    text = "".join(text)
    seen, shown = bare(text)
    heard, voiced = bare(prompt)
    chars = {}
    for tag, a, a_end, b, b_end in SequenceMatcher(None, shown, voiced, autojunk=False).get_opcodes():
        if tag == "equal":
            pairs = zip(seen[a:a_end], ([k] for k in heard[b:b_end]))
        elif tag == "replace":
            # A reading or number spelled differently. The words share its time.
            pairs = ((k, heard[b:b_end]) for k in seen[a:a_end])
        else:
            continue
        for k, said in pairs:
            if owner[k] is not None:
                chars.setdefault(owner[k], []).extend(c for c in said if spoken(prompt[c]))
    out = []
    for i in range(len(words)):
        hit = [(s, e) for lo, hi, s, e in units if any(lo <= c < hi for c in chars.get(i, ()))]
        out.append([min(s for s, _ in hit), max(e for _, e in hit)] if hit else None)
    return out


def check(units, seconds):
    """Why a timing should not be used, or None."""
    if not units:
        return "no words"
    starts = [u[2] for u in units]
    if any(b < a for a, b in zip(starts, starts[1:])):
        return "words out of order"
    if any(u[2] < 0 or u[3] > seconds + 0.1 or u[3] < u[2] for u in units):
        return "outside the recording"
    if len(units) > 3 and sum(u[3] - u[2] < 0.02 for u in units) > len(units) / 4:
        return "many words with no duration"
    return None


def qwen_engine():
    import torch
    from qwen_asr import Qwen3ForcedAligner

    model = Qwen3ForcedAligner.from_pretrained(QWEN, dtype=torch.bfloat16, device_map="cuda:0")

    def run(lang, batch):
        results = model.align(
            audio=[str(b["path"]) for b in batch],
            text=[b["prompt"] for b in batch],
            language=[NAMES[lang]] * len(batch),
        )
        for item, result in zip(batch, results, strict=True):
            spans = locate([w.text for w in result], item["prompt"])
            if spans is None:
                yield None, "aligner words do not match the text"
            else:
                yield [[lo, hi, w.start_time, w.end_time] for (lo, hi), w in zip(spans, result)], None

    return run


def ctc_engine():
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    from huggingface_hub import snapshot_download
    from scipy.signal import resample_poly
    from transformers import Wav2Vec2ForCTC

    folder = Path(snapshot_download(CTC, revision=CTC_REVISION, ignore_patterns=["*.msgpack", "*.h5"]))
    vocab = json.loads((folder / "vocab.json").read_text())
    model = Wav2Vec2ForCTC.from_pretrained(folder).eval().half().cuda()

    @torch.inference_mode()
    def run(lang, batch):
        waves = []
        for item in batch:
            x, rate = sf.read(item["path"], dtype="float32")
            y = resample_poly(x, 16000, rate)
            waves.append(torch.from_numpy(((y - y.mean()) / np.sqrt(y.var() + 1e-7)).astype("float32")))
        lengths = torch.tensor([len(w) for w in waves])
        padded = torch.nn.utils.rnn.pad_sequence(waves, batch_first=True)
        mask = (torch.arange(padded.size(1))[None, :] < lengths[:, None]).long()
        scores = model(padded.cuda().half(), attention_mask=mask.cuda()).logits.float().log_softmax(-1).cpu()
        for item, length, score in zip(batch, lengths, scores):
            words = arabic_words(item["prompt"])
            if not words:
                yield None, "something to say that is not Arabic letters"
                continue
            labels = "|".join(w[2] for w in words)
            if any(c not in vocab for c in labels):
                yield None, "letter the model does not know"
                continue
            frames = score[: (int(length) - 400) // 320 + 1]
            target = torch.tensor([[vocab[c] for c in labels]], dtype=torch.int32)
            if target.size(1) > frames.size(0):
                yield None, "text longer than the recording"
                continue
            path = torchaudio.functional.forced_align(frames[None].contiguous(), target)[0][0].numpy()
            first = np.flatnonzero((path != 0) & (path != np.r_[0, path[:-1]]))
            last = np.flatnonzero((path != 0) & (path != np.r_[path[1:], 0]))
            units, at = [], 0
            for lo, hi, letters in words:
                units.append([lo, hi, round(0.02 * int(first[at]) + 0.0125, 3),
                              round(0.02 * int(last[at + len(letters) - 1]) + 0.0325, 3)])
                at += len(letters) + 1
            yield units, None

    return run


def whisper_engine():
    """Times the same words with a different model, to compare."""
    import whisper
    from whisper.timing import find_alignment
    from whisper.tokenizer import get_tokenizer

    model = whisper.load_model("large-v3", device="cuda")

    class Words:
        def __init__(self, base, words):
            self.sot_sequence, self.no_timestamps, self.eot = base.sot_sequence, base.no_timestamps, base.eot
            self.words, self.groups = words, [base.encode(w) for w in words]
            self.tokens = [t for g in self.groups for t in g]

        def split_to_word_tokens(self, tokens):
            return self.words + [""], self.groups + [[self.eot]]

    def run(lang, batch):
        base = get_tokenizer(True, language=lang, task="transcribe")
        for item in batch:
            audio = whisper.load_audio(str(item["path"]))
            spans = item["spans"]
            if len(audio) > 480000 or not spans:
                yield None, "longer than 30 seconds" if spans else "no words to compare"
                continue
            words = [(" " if not lo or item["prompt"][lo - 1].isspace() else "") + item["prompt"][lo:hi]
                     for lo, hi in spans]
            mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(audio), model.dims.n_mels).to(model.device)
            tokens = Words(base, words)
            found = find_alignment(model, tokens, tokens.tokens, mel, len(audio) // 160)
            yield [[lo, hi, round(float(w.start), 3), round(float(w.end), 3)]
                   for (lo, hi), w in zip(spans, found)], None

    return run


ENGINES = {"qwen": qwen_engine, "ctc": ctc_engine, "whisper": whisper_engine}


def clip(folder, sha):
    return folder / "masters" / sha[:2] / sha[2:4] / (sha + ".flac")


def pending(folder, out, jobs=None, limit=None, words_from=None):
    with closing(sqlite3.connect((folder / "queue.db").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        meta = dict(db.execute("select * from meta"))
        rows = db.execute(
            """select j.id,j.sha,t.prompt,j.seconds from jobs j join takes t on t.job=j.id and t.sha=j.sha
            where j.state='accepted' and j.kind='passage' order by j.id"""
        ).fetchall()
    done = {tuple(r) for r in out.execute("select job,sha from timings")}
    wanted = None if jobs is None else set(jobs)
    spans = {}
    if words_from:
        with closing(sqlite3.connect(words_from.resolve().as_uri() + "?mode=ro", uri=True)) as other:
            spans = {(j, s): [u[:2] for u in json.loads(units)] for j, s, units in
                     other.execute("select job,sha,units from timings where units is not null")}
    items = [
        dict(job=job, sha=sha, prompt=prompt, seconds=seconds, path=clip(folder, sha),
             spans=spans.get((job, sha)))
        for job, sha, prompt, seconds in rows
        if (job, sha) not in done and (wanted is None or job in wanted) and (not words_from or (job, sha) in spans)
    ]
    return meta["lang"], items[:limit] if limit else items


def time_all(run, lang, items, out, engine, batch_size=16, report=print):
    # Similar lengths together waste less padding.
    items = sorted(items, key=lambda i: i["seconds"])
    done = 0
    for at in range(0, len(items), batch_size):
        batch = items[at : at + batch_size]
        try:
            results = list(run(lang, batch))
        except Exception as error:  # one bad recording must not stop the rest
            results = []
            for item in batch:
                try:
                    results += list(run(lang, [item]))
                except Exception as single:
                    results.append((None, f"aligner error: {type(single).__name__}"))
            report(f"retried a batch one by one after {type(error).__name__}")
        with out:
            for item, (units, reason) in zip(batch, results, strict=True):
                reason = reason or check(units, item["seconds"])
                out.execute(
                    "insert into timings values(?,?,?,?,?,?)",
                    (item["job"], item["sha"], engine, "held" if reason else "ok", reason,
                     None if units is None else json.dumps(units)),
                )
        done += len(batch)
        if done % (batch_size * 20) == 0 or done == len(items):
            report(f"{engine} {lang} {done} {len(items)}")


def open_out(path):
    out = sqlite3.connect(path, timeout=60)
    out.execute(
        "create table if not exists timings(job int,sha text,engine text,status text,reason text,units text,"
        "primary key(job,sha))"
    )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("engine", choices=ENGINES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=Path, help="JSON list of job ids")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--words-from", type=Path)
    args = parser.parse_args()
    if (args.engine == "whisper") != bool(args.words_from):
        parser.error("--words-from goes with whisper")
    with closing(open_out(args.out)) as out:
        jobs = json.loads(args.jobs.read_text()) if args.jobs else None
        lang, items = pending(args.folder, out, jobs, args.limit, args.words_from)
        if items:
            time_all(ENGINES[args.engine](), lang, items, out, args.engine,
                     batch_size=1 if args.engine == "whisper" else 16,
                     report=lambda line: print(line, flush=True))
        print("status", dict(out.execute("select status,count(*) from timings group by 1")), flush=True)


if __name__ == "__main__":
    main()
