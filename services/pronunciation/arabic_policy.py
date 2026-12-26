"""Versioned SILMA timing for vocalized catalog text. No model imports."""
import re
import numpy as np

STUDIO = "arSilmaStudioV2"
OMAR = "arSilmaOmarV2"
VOICES = (STUDIO, OMAR)
OMAR_SHA = "031c5ac6169072432b68df25284d797d6e5e50cdb8c8b663337d33135f87d9c2"
OMAR_TEXT = "في صباح يوم جميل، فتحت النافذة واستمعت إلى أصوات العصافير بين الأشجار"


def timing(text, kind, voice, frames, prefix, attempt=0):
    if voice not in VOICES or kind not in ("word", "passage") or attempt not in range(3):
        raise ValueError("Invalid SILMA request")
    # Vocalized readings are authoritative. In particular never turn ةَ into ةْ.
    t = text.strip()
    if not t:
        raise ValueError("Empty reading")
    if t[-1] not in ".,،؟؛:!?;":
        t += ". "
    speed = 1.3 if len(re.findall("[ً-ْ]", text)) > .2 * len(text) else 1.
    if len(t) < 25:
        speed /= 1.3
    length = max(32, int(frames * len(t) / (len(prefix) * speed)))
    if kind == "word" and len(text.strip()) <= 5:
        # Match the original five-character calibration batch even in isolation.
        length = max(length, int(frames * 7 / len(prefix)))
        if voice == STUDIO:
            length += 19
    return t, length + (0, 10, 19)[attempt]


def endpoint(x):
    """Return a diagnostic on strong final 20 ms, never trim off speech."""
    if len(x) < 480 or not np.isfinite(x).all():
        return False
    return bool(np.mean(np.square(x[-480:].astype(float))) > .001)
