"""Arabic-only Salad worker. Keep all source text and Luna credentials on the host."""

import base64
import io
import hashlib
import tempfile
import json
import os
import re
import signal
import time

import numpy as np
import soundfile as sf
import torch
import torchaudio

from worker import catalog, clock, emit, request, start, telemetry

from arabic_policy import OMAR, STUDIO, OMAR_SHA, OMAR_TEXT, VOICES, timing
REFERENCE = "ويدقق النظر في القرآن الكريم وسائر الكتب السماوية ويتبع مسالك الرسل العظام عليهم الصلاة والسلام."


class Renderer:
    @torch.inference_mode()
    def __init__(self, device, omar=None):
        from silma_tts import api
        from silma_tts.infer import utils_infer as u

        self.u = u
        api.cached_path = lambda uri, **kw: "silma/" + uri.split("/")[-1]
        self.model = api.SilmaTTS(
            vocoder_local_path="vocosmodel",
            enable_normalizer=False,
            force_tashkeel=False,
            device=device,
        )
        self.device = device
        self.refs = {}
        self.cache(STUDIO, os.path.join(os.path.dirname(u.__file__),
                   "ref_audio_samples/silma-ref-voice-commercial.wav"), REFERENCE)
        if omar is not None:
            if hashlib.sha256(omar).hexdigest() != OMAR_SHA:
                raise ValueError("Wrong Omar reference")
            with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                f.write(omar)
                f.flush()
                self.cache(OMAR, f.name, OMAR_TEXT)

    def cache(self, voice, file, text):
        device = self.device
        path, prefix = self.u.preprocess_ref_audio_text(file, text, max_allowed_ref_duration=9.0)
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        audio = torch.from_numpy(audio.T).mean(0, keepdim=True)
        gain = min(1.0, float(audio.square().mean().sqrt()) / 0.1)
        audio = torchaudio.functional.resample(audio / gain, sr, 24000).to(device)
        frames = audio.shape[-1] // 256
        cond = self.model.ema_model.mel_spec(audio).transpose(1, 2)

        self.refs[voice] = (prefix, frames, cond, gain)

    @torch.inference_mode()
    def render(self, texts, seed, voice=STUDIO, kind="passage", attempt=0):
        torch.manual_seed(seed)
        prefix, frames, cond, gain = self.refs[voice]
        specs = [timing(t, kind, voice, frames, prefix, attempt) for t in texts]
        prompts = [prefix + t for t, _ in specs]
        durations = [frames + max(n for _, n in specs)] * len(specs)
        mel, trajectory = self.model.ema_model.sample(
            cond=cond.expand(len(texts), -1, -1),
            text=prompts,
            duration=torch.tensor(durations, device=cond.device),
            steps=16,
            cfg_strength=2.0,
            sway_sampling_coef=-1.0,
        )
        del trajectory
        waves = []
        for i, end in enumerate(durations):
            # Decode each unpadded mel to avoid introducing a false end boundary.
            crop = mel[i : i + 1, frames : end].float().transpose(1, 2)
            wave = self.model.vocoder.decode(crop).flatten().cpu().numpy() * gain
            waves.append(self.u.fast_trim(wave, top_db=40, dont_trim_end=True))
        return waves


def run():
    limit = min(
        int(os.environ["SECONDS_LIMIT"]), int(os.environ["STOP_AT"]) - int(time.time())
    )
    if limit <= 60:
        return
    signal.alarm(limit + 60)
    emit("start")
    data = json.loads(request("input", {}))
    plan = list(catalog(data))
    if set(data["refs"]) != set(VOICES) or not plan:
        raise ValueError("Expected SILMA queue")
    engine = Renderer("cuda", base64.b64decode(data["refs"][OMAR], validate=True))
    engine.render([plan[0][2][0][3]], 42, plan[0][2][0][0], plan[0][1])
    emit("ready")

    def bench(trial, probe=False):
        label, kind, items, _, seed, opts = trial
        emit("begin", test=label)
        before = clock()
        waves = [None] * len(items)
        buckets = {}
        attempt = opts.get("attempt", 0)
        for i, (voice, _, ref, text) in enumerate(items):
            if voice != ref:
                raise ValueError("Reference mismatch")
            prefix, frames, _, _ = engine.refs[voice]
            _, length = timing(text, kind, voice, frames, prefix, attempt)
            # Do not stretch short prompts to the longest passage in a lease.
            bucket = length // (10 if kind == "word" else 48)
            buckets.setdefault((voice, bucket), []).append(i)
        width = 1 if opts.get("split") else (24 if kind == "word" else 8)
        for (voice, _), indices in buckets.items():
            for i in range(0, len(indices), width):
                ids = indices[i:i + width]
                audio = engine.render([items[j][3] for j in ids], seed + ids[0],
                                      voice, kind, attempt)
                for j, wave in zip(ids, audio, strict=True):
                    waves[j] = wave
        bad = [
            bool(
                not np.isfinite(x).all()
                or (abs(x) > 0.006).sum() < 2040
                or (kind == "word" and len(x) > 67200)
            )
            for x in waves
        ]
        emit(
            "batch",
            test=label,
            kind=kind,
            keys=[x[:2] for x in items],
            seconds=clock() - before,
            bad=bad,
            gpu_stats=telemetry(),
        )
        if probe:
            return
        for i in range(0, len(items), 4):
            clips = []
            for row, wave in zip(items[i : i + 4], waves[i : i + 4], strict=True):
                buf = io.BytesIO()
                sf.write(
                    buf,
                    np.nan_to_num(wave) if len(wave) else np.zeros(2400),
                    24000,
                    format="WAV",
                    subtype="PCM_16",
                )
                clips.append([*row[:2], base64.b64encode(buf.getvalue()).decode()])
            request("audio", {"test": label, "clips": clips})
        emit("uploaded", test=label)

    recheck = True
    while clock() + 60 < start + limit:
        if recheck:
            for trial in plan:
                bench(trial, True)
            recheck = False
        job = json.loads(request("next", {}))
        if job.get("wait"):
            time.sleep(min(15, job["wait"]))
        elif job.get("recheck"):
            recheck = True
        else:
            trial = next(catalog({"refs": data["refs"], "batches": [job]}))
            trial[-1]["split"] = job.get("split")
            trial[-1]["attempt"] = job["attempt"]
            try:
                bench(trial)
            except torch.cuda.OutOfMemoryError:
                emit("oom", test=trial[0])
                torch.cuda.empty_cache()
    emit("done")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        emit("error", reason=type(exc).__name__)
        raise
