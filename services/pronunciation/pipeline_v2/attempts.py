"""Local single-item dispatch and receipt transitions for later rehearsal."""

import hashlib
import io
import json
import secrets

import numpy as np
import soundfile as sf

from arabic_policy import endpoint
from fleet import checked, clip
from worker import japanese_cap, word_cap

from .limits import PASSAGE_CAP, qwen_budget


def checked_passage(raw, budget):
    # V1 fleet.checked has a fixed 48 or 58 s ceiling. Preserve its other PCM gates.
    with sf.SoundFile(io.BytesIO(raw)) as f:
        if (f.format, f.subtype, f.samplerate, f.channels) != (
            "WAV",
            "PCM_16",
            24000,
            1,
        ) or not 0 < len(f) <= 24000 * budget["max_new_tokens"] / 12.5:
            raise ValueError("format")
        samples = f.read(dtype="int16")
        if len(samples) != len(f):
            raise ValueError("short upload")
    duration = len(samples) / 24000
    levels = np.abs(samples.astype("int32"))
    if (levels > 196).sum() < 2040:
        return "silence", None, duration
    if duration < budget["minimum_seconds"]:
        return "truncated", None, duration
    if (levels >= 32766).mean() > 0.01:
        return "clipping", None, duration
    out = io.BytesIO()
    sf.write(out, samples, 24000, format="FLAC", subtype="PCM_16")
    return "", out.getvalue(), duration


def dispatch(db, request):
    """Persist the lease first. Return the same payload after an interruption."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT voice,kind,prompt,state,attempt,lookup FROM request WHERE id=?",
            (request,),
        ).fetchone()
        if not row or row[3] not in ("candidate", "retry", "leased"):
            raise ValueError("Not dispatchable")
        voice, kind, prompt, state, n, k = row
        if state == "leased":
            return json.loads(
                db.execute(
                    "SELECT dispatch FROM attempt WHERE request=? AND number=?",
                    (request, n),
                ).fetchone()[0]
            )
        if not 0 <= n < 3:
            raise ValueError("Exhausted")
        lease = secrets.token_hex(16)
        # A different seed is the only Qwen retry change. SILMA's worker
        # also increases duration according to attempt, as checked in 2A.
        job = {
            "id": lease,
            "kind": kind,
            "split": False,
            "attempt": n,
            "seed": (int(k[:8], 16) + 1000003 * n) % 2147483647,
            "items": [[voice, str(request), voice, prompt]],
        }
        db.execute(
            "INSERT INTO attempt(request,number,lease,dispatch) VALUES(?,?,?,?)",
            (request, n, lease, json.dumps(job)),
        )
        db.execute("UPDATE request SET state='leased' WHERE id=?", (request,))
        return job


def inspect_audio(lang, job, raw, metrics, passage_cap=PASSAGE_CAP):
    """Check one take. Pass the original cap only to recheck historical trials."""
    _voice, _jid, _, text = job["items"][0]
    kind = job["kind"]
    # The pinned SILMA worker reports keys and lease only. Its singleton
    # renderer never splices. Reject any conflicting optional telemetry.
    options = metrics.get("options", {})
    if (
        not isinstance(options, dict)
        or options.get("split", False if lang == "ar" else None) is not False
    ):
        return "unverified split policy", None
    if metrics.get("seed", job["seed"] if lang == "ar" else None) != job["seed"]:
        return "unverified seed", None
    if options.get("attempt", job["attempt"]) != job["attempt"]:
        return "unverified attempt", None
    if metrics.get("bad") != [False]:
        return "worker flag", None
    if not isinstance(raw, bytes) or not raw:
        return "invalid audio", None
    try:
        if lang != "ar" and kind == "passage":
            budget = qwen_budget(lang, text, passage_cap)
            if not budget["fits"]:
                return "passage outside tested range", None
            if (
                len(job["items"]) != 1
                or metrics.get("token_limit") != passage_cap
                or metrics.get("batch") != 1
            ):
                return "passage settings mismatch", None
            reason, data, duration = checked_passage(raw, budget)
        else:
            reason, data, duration = checked(
                raw, kind, text, japanese=lang == "ja", silma=lang == "ar"
            )
    except (RuntimeError, ValueError, TypeError):
        return "invalid audio", None
    if reason:
        return reason, None
    if lang == "ar":
        if endpoint(sf.read(io.BytesIO(data), dtype="float32")[0]):
            return "strong endpoint", None
    else:
        if kind == "passage":
            cap = passage_cap
        else:
            cap = japanese_cap(True, [text]) if lang == "ja" else word_cap([text])
        if lang == "ja" and (
            metrics.get("token_limit") != cap or metrics.get("temperature") != 0.55
        ):
            return "Japanese settings mismatch", None
        if duration >= cap / 12.5 - 0.15:
            return "near token limit", None
        if kind == "passage" and duration >= budget["runaway_at_seconds"]:
            return "implausibly long", None
    return "", data


def complete(db, store, job, metrics, raw):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """select r.id,r.lang,r.attempt,a.dispatch from request r join attempt a
        on a.request=r.id and a.number=r.attempt where r.state='leased' and a.lease=?""",
            (job["id"],),
        ).fetchone()
        if not row:
            raise ValueError("Stale receipt")
        request, lang, n, expected = row
        if json.loads(expected) != job or job.get("split") is not False:
            raise ValueError("Changed dispatch")
        if (
            metrics.get("test") != job["id"]
            or metrics.get("kind") != job["kind"]
            or metrics.get("keys") != [job["items"][0][:2]]
        ):
            raise ValueError("Unrelated receipt")
        reason, data = inspect_audio(lang, job, raw, metrics)
        master = None
        if reason:
            state = "retry" if n < 2 else "quarantine"
        else:
            master = hashlib.sha256(data).hexdigest()
            path = clip(store, master)
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                tmp = path.with_suffix("." + job["id"] + ".tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
            if path.read_bytes() != data:
                raise ValueError("Corrupt stored master")
            state = "review"
        db.execute(
            "update attempt set reason=?,master=?,metrics=? where lease=?",
            (reason, master, json.dumps(metrics, allow_nan=False), job["id"]),
        )
        db.execute(
            "update request set state=?,master=?,attempt=? where id=?",
            (state, master, n + 1, request),
        )
        return state
