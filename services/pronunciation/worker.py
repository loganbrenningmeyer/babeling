"""Babeling Qwen worker for ABC benchmarks and bounded catalog shards."""

import base64
import gc
import hashlib
from pathlib import Path
import io
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import time
import urllib.request

REVISIONS = {
    "1.7B": "fd4b254389122332181a7c3db7f27e918eec64e3",
    "0.6B": "5d83992436eae1d760afd27aff78a71d676296fc",
}
size = os.getenv("MODEL", "1.7B")
name = os.getenv("NAME", "local")
suite = os.getenv("SUITE", "abc")
clock = time.monotonic
start = clock()
session = secrets.token_hex(16)


def weights():
    from huggingface_hub import snapshot_download

    return snapshot_download(
        "Qwen/Qwen3-TTS-12Hz-" + size + "-Base", revision=REVISIONS[size], max_workers=3
    )


def telemetry():
    fields = "utilization.gpu,clocks.sm,power.draw,power.limit,temperature.gpu,memory.used,driver_version"
    try:
        line = subprocess.check_output(
            [
                "nvidia-smi",
                "-i",
                "0",
                "--query-gpu=" + fields,
                "--format=csv,noheader,nounits",
            ],
            timeout=3,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return dict(zip(fields.split(","), line.strip().split(", ")))
    except (OSError, subprocess.SubprocessError):
        return {}


def word_limit(text):
    """Seconds per spoken prompt. Short tokens retain the original guard."""
    if len(set(text.strip())) < 2:
        return 2.8
    letters = sum(c.isalnum() for c in text)
    extra_words = max(0, len(text.split()) - 1)
    return min(6.0, 2.8 + max(0, letters - 14) * 0.09 + extra_words * 0.14)


def word_cap(texts):
    return max(64, round((max(map(word_limit, texts)) + 1) * 12.5))


def japanese_word_limit(text):
    # Preserve the short-clip guard. Allow slower readings for long kana.
    return min(10.0, max(2.8, 0.65 + len(text.rstrip("。")) / 5))


def japanese_cap(word, texts):
    if word:
        return max(64, round((max(map(japanese_word_limit, texts)) + 1) * 12.5))
    return min(720, max(110, 5 * max(map(len, texts))))


def catalog(data):
    seen = set()
    for job in data["batches"]:
        label, kind, items = job["id"], job["kind"], job["items"]
        if kind not in ("word", "passage") or not 1 <= len(items) <= 24:
            raise ValueError("Invalid batch")
        if (
            not re.fullmatch("[a-zA-Z0-9_+-]{1,120}", label)
            or label in seen
            or label == "warmup"
        ):
            raise ValueError("Invalid or duplicate batch id")
        seen.add(label)
        keys = set()
        for voice, key, ref, text in items:
            if (
                not all(re.fullmatch("[a-zA-Z0-9_+-]{1,120}", v) for v in (voice, key))
                or (voice, key) in keys
            ):
                raise ValueError("Invalid or duplicate clip")
            if ref not in data["refs"] or not text.strip():
                raise ValueError("Invalid prompt or text")
            keys.add((voice, key))
        yield label, kind, items, True, job.get("seed", 14713), {}


def request(route, data):
    req = urllib.request.Request(
        os.environ["URL"] + "/" + route,
        json.dumps(data, allow_nan=False).encode(),
        {
            "Authorization": "Bearer " + os.environ["AUTH"],
            "Content-Type": "application/json",
            "X-Worker": name,
            "X-Session": session,
        },
    )
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                raw = response.read()
                if suite == "fleet" and len(raw) < 100 and json.loads(raw).get("stop"):
                    raise SystemExit(0)
                return raw
        except Exception as exc:
            print("transfer", route, type(exc).__name__, flush=True)
            if i == 3:
                raise
            time.sleep(2**i)


def emit(event, **values):
    row = dict(
        name=name,
        event=event,
        suite=suite,
        model=size,
        elapsed=round(clock() - start, 3),
        **values,
    )
    print(json.dumps(row), flush=True)
    request("event", row)


def trials(data, suite):
    for rep in range(2):
        for mode in "WABC" if (name == "east") != bool(rep) else "CBAW":
            n = {"A": 16, "B": 16, "C": 20, "W": 24}[mode]
            items = data[str(rep)]["B" if mode == "C" else mode]
            for i in range(0, len(items), n):
                yield (
                    f"{mode}_{rep}_{i // n}",
                    "word" if mode == "W" else "passage",
                    items[i : i + n],
                    True,
                    14713 + rep,
                    {},
                )


def run():
    limit = int(os.environ["SECONDS_LIMIT"])
    if suite == "fleet" and os.getenv("STOP_AT"):
        limit = min(limit, int(os.environ["STOP_AT"]) - int(time.time()))
        if limit <= 60:
            raise SystemExit(0)
    deadline = start + limit
    signal.alarm(limit + 60)
    if suite not in ("abc", "catalog", "fleet"):
        raise ValueError("Unknown suite")
    emit(
        "start",
        revision=REVISIONS[size],
        worker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        threads=os.getenv("OMP_NUM_THREADS"),
        backend=os.getenv("ATTENTION", "sdpa"),
    )
    data = json.loads(request("input", {}))
    plan = list(catalog(data) if suite != "abc" else trials(data, suite))
    if not plan:
        raise ValueError("Empty workload")
    refs = data["refs"]
    import numpy as np
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("CUDA with BF16 required")
    emit(
        "loading",
        gpu=torch.cuda.get_device_name(),
        torch=torch.__version__,
        planned=len(plan),
        gpu_stats=telemetry(),
    )
    backend = os.getenv("ATTENTION", "sdpa")
    if backend not in ("sdpa", "eager", "flash-sdpa"):
        raise ValueError("Unknown attention mode")
    model = Qwen3TTSModel.from_pretrained(
        weights(),
        device_map="cuda:0",
        dtype=torch.bfloat16,
        attn_implementation="eager" if backend == "eager" else "sdpa",
    )
    warm = data["0"]["W"][:5] if suite == "abc" else plan[0][2][:1]

    def prompt(j):
        audio, text, _ = refs[j]
        return model.create_voice_clone_prompt(
            ref_audio=sf.read(io.BytesIO(base64.b64decode(audio)), dtype="float32"),
            ref_text=text,
            x_vector_only_mode=False,
        )[0]

    t = clock()
    prompts = {
        j: prompt(j)
        for j in (
            sorted(refs)
            if suite == "fleet"
            else sorted(
                {x[2] for trial in plan for x in trial[2]} | {x[2] for x in warm}
            )
        )
    }
    torch.cuda.synchronize()
    emit("ready", prompt_seconds=clock() - t, prompt_count=len(prompts))

    def bench(label, kind, items, full, seed, opts):
        word = kind in ("word", "original_word")
        cap = word_cap([x[3] for x in items]) if word else min(575, round(95 + 1.55 * max(len(x[3]) for x in items)))
        japanese = all(refs[x[2]][2] == "Japanese" for x in items)
        if japanese:
            cap = japanese_cap(word, [x[3] for x in items])
        if opts.get("original"):
            cap = 80 if word else 600
        # Only the final isolated passage retry may be split. Preserve all words
        # and return one receipt for the original span.
        parts = []
        if opts.get("split") and len(items) == 1 and not word:
            text = items[0][3]
            cuts = [
                m.start()
                for m in re.finditer(r"\s+", text)
                if 8 <= m.start() <= len(text) - 8
            ]
            if cuts:
                cut = min(
                    cuts,
                    key=lambda i: (text[i - 1] not in ",;:.!?", abs(i - len(text) / 2)),
                )
                parts = [text[:cut].strip(), text[cut:].strip()]
        inputs = [[*items[0][:3], t] for t in parts] if parts else items
        torch.manual_seed(seed)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        t = clock()
        import contextlib

        ctx = contextlib.nullcontext()
        if backend == "flash-sdpa":
            from torch.nn.attention import SDPBackend, sdpa_kernel

            ctx = sdpa_kernel([SDPBackend.FLASH_ATTENTION])
        with ctx:
            active = (
                {j: prompt(j) for j in sorted({x[2] for x in items})}
                if opts.get("uncached")
                else prompts
            )
            waves, sr = model.generate_voice_clone(
                text=[x[3] for x in inputs],
                language=[refs[x[2]][2] for x in inputs],
                voice_clone_prompt=[active[x[2]] for x in inputs],
                max_new_tokens=cap,
                non_streaming_mode=full,
                **({"temperature": 0.55} if japanese else {}),
            )
        torch.cuda.synchronize()
        dt = clock() - t
        if len(waves) != len(inputs) or sr != 24000:
            raise ValueError("Unexpected model output")
        failed_part = False
        if parts:
            failed_part = any(
                len(w) / sr < max(0.18, len(t) / 40)
                or np.sum(abs(w) > 0.006) < sr * 0.085
                for w, t in zip(waves, parts)
            )
            waves = [
                np.concatenate(
                    (waves[0], np.zeros(int(0.12 * sr), dtype=waves[0].dtype), waves[1])
                )
            ]
        dur = [round(len(x) / sr, 4) for x in waves]
        bad = [
            bool(
                failed_part
                or not np.isfinite(x).all()
                or d >= cap / 12.5 - 0.15
                or np.sum(abs(x) > 0.006) < sr * 0.085
                or (word and d > (japanese_word_limit(item[3]) if japanese else word_limit(item[3])))
            )
            for x, d, item in zip(waves, dur, items, strict=True)
        ]
        emit(
            "batch" if label != "warmup" else "warmup",
            test=label,
            kind=kind,
            batch=len(items),
            non_streaming=full,
            seed=seed,
            keys=[x[:2] for x in items],
            chars=sum(len(x[3]) for x in items),
            seconds=round(dt, 4),
            durations=dur,
            bad=bad,
            allocated_gib=round(torch.cuda.max_memory_allocated() / 2**30, 3),
            reserved_gib=round(torch.cuda.max_memory_reserved() / 2**30, 3),
            options=opts,
            **({"temperature":0.55,"token_limit":cap} if japanese else {}),
            gpu_stats=telemetry(),
        )
        if label == "warmup" or (suite == "fleet" and label in probe_ids):
            return
        # Archive raw unprocessed samples, with complete coverage for the blind comparison.
        clips = []
        for row, x in list(zip(items, waves)):
            b = io.BytesIO()
            sf.write(b, x, sr, format="WAV", subtype="PCM_16")
            clips.append([row[0], row[1], base64.b64encode(b.getvalue()).decode()])
            if len(clips) == 4:
                request("audio", {"name": name, "test": label, "clips": clips})
                clips = []
        if clips:
            request("audio", {"name": name, "test": label, "clips": clips})

    probe_ids = {b[0] for b in plan}

    def workload():
        yield from plan
        while suite == "fleet" and clock() + 60 < deadline:
            job = json.loads(request("next", {}))
            if job.get("wait"):
                time.sleep(min(job["wait"], 15))
            elif job.get("recheck"):
                yield from plan
            else:
                trial = next(catalog(dict(refs=refs, batches=[job])))
                trial[-1]["split"] = bool(job.get("split"))
                yield trial

    bench("warmup", "word" if suite == "abc" else plan[0][1], warm, True, 42, {})
    completed = 0
    for trial in workload():
        if clock() + 60 > deadline:
            break
        try:
            emit("begin", test=trial[0])
            bench(*trial)
            emit("uploaded", test=trial[0])
            completed += 1
        except torch.cuda.OutOfMemoryError:
            emit("oom", test=trial[0], batch=len(trial[2]))
        except RuntimeError as exc:
            if backend != "flash-sdpa" or "No available kernel" not in str(exc):
                raise
            emit("unsupported", test=trial[0], reason=str(exc)[:180])
        gc.collect()
        torch.cuda.empty_cache()
    emit(
        "done",
        completed=completed,
        planned=len(plan),
        timeout=completed < len(plan) and clock() + 60 > deadline,
    )
    if suite == "catalog" and completed < len(plan):
        raise SystemExit(2)


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        import torch
        from qwen_tts import Qwen3TTSModel

        assert torch.version.cuda == "12.8"
        print(torch.__version__, torch.version.cuda)
        sys.exit(0)
    if sys.argv[1:] == ["--prefetch"]:
        print(weights())
        sys.exit(0)
    if sys.argv[1:] == ["--gpu-check"]:
        import torch
        from qwen_tts import Qwen3TTSModel

        assert torch.cuda.is_bf16_supported()
        Qwen3TTSModel.from_pretrained(
            weights(),
            device_map="cuda:0",
            dtype=torch.bfloat16,
            attn_implementation="sdpa",
        )
        print(torch.cuda.get_device_name(), telemetry())
        sys.exit(0)
    try:
        run()
    except Exception as exc:
        emit("error", reason=type(exc).__name__)
        raise
