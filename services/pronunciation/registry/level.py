"""Listening Room variant of outputs/hood17/finish.py and the API's trim_word_tail."""

import itertools

import numpy as np
import pyloudnorm as pl
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.signal import resample_poly

OPTIONS = {
    "level",
    "local",
    "leading",
    "trailing",
    "inhale",
    "exhale",
    "pauses",
    "peak",
}


def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def breath_cut(energy, first):
    """Look only beyond a voice anchor, with a quiet gap before a detached burst."""
    strong = np.flatnonzero(energy[first:] > 10 ** (-32 / 10)) + first
    if len(strong) < 5:
        return None
    for start, end in runs(energy < 10 ** (-52 / 10)):
        if start <= strong[4] or end == len(energy) or end - start < 12:
            continue
        tail = energy[end:]
        audible = np.flatnonzero(tail > 10 ** (-51 / 10))
        if not len(audible) or audible[-1] >= 30:
            continue
        if tail.max() >= energy[first:start].max() / 10:
            continue
        if strong[-1] < start or end - start >= 25:
            return int(start + 6)
    return None


def process(x, rate, starts, enabled):
    n = round(rate * 0.01)
    blocks = np.pad(x, (0, (-len(x)) % n)).reshape(-1, n)
    energy = np.mean(blocks**2, axis=1)
    level = 10 * np.log10(np.maximum(energy, 1e-16))
    threshold = np.percentile(level, 95) - 24
    y = x.copy()
    if "local" in enabled:

        def estimate(a):
            b = a[a > threshold]
            return np.percentile(b, 70) if len(b) >= 8 else np.nan

        centers = np.arange(0, len(level), 10)
        local = np.array([estimate(level[max(0, i - 45) : i + 45]) for i in centers])
        valid = np.isfinite(local)
        if valid.any():
            local = np.interp(centers, centers[valid], local[valid])
            gain = gaussian_filter1d(np.clip(np.median(local) - local, -5, 5), 1.5)
            y *= 10 ** (np.interp(np.arange(len(x)), centers * n, gain) / 20)

    # All cut coordinates refer to the original FLAC, including reversed onset checks.
    left, right = 0, len(x)
    if "inhale" in enabled:
        anchor = len(energy) - round(starts[1] * rate / n) if len(starts) > 1 else 0
        cut = breath_cut(energy[::-1], max(0, anchor))
        if cut:
            left = (len(energy) - cut) * n
    if "exhale" in enabled:
        cut = breath_cut(energy, int(starts[-1] * rate / n))
        if cut:
            right = cut * n
    quiet = (level < min(-51, threshold - 6)) & (
        np.max(abs(blocks), axis=1) < 10 ** (-42 / 20)
    )
    cuts = []
    for i, j in runs(quiet):
        if i == 0:
            if "leading" in enabled:
                left = max(left, (j - 8) * n)
        elif j == len(quiet):
            if "trailing" in enabled:
                right = min(right, (i + 12) * n)
        elif j - i > 60 and "pauses" in enabled and left < i * n and j * n < right:
            cuts.append(((i + 21) * n, (j - 21) * n))
    if right - left < 0.08 * rate:
        return x, starts
    if left:
        cuts.insert(0, (0, left))
    if right < len(x):
        cuts.append((right, len(x)))
    for a, b in reversed(cuts):
        fade = min(round(0.004 * rate), a, len(y) - b)
        if fade:
            y[a - fade : a] *= np.linspace(1, 0, fade)
            y[b : b + fade] *= np.linspace(0, 1, fade)
        y = np.r_[y[:a], y[b:]]
    mapped = [
        round(float(t - sum(max(0, min(t, b / rate) - a / rate) for a, b in cuts)), 6)
        for t in starts
    ]
    # Ambiguous timing marks must not create an empty sentence selection.
    if cuts and (
        any(b <= a for a, b in itertools.pairwise(mapped))
        or mapped[-1] >= len(y) / rate
    ):
        return process(x, rate, starts, enabled & {"level", "local", "peak"})
    meter = pl.Meter(rate)

    def loud():
        return meter.integrated_loudness(
            np.pad(y, (0, max(0, int(0.41 * rate) - len(y))))
        )

    if "level" in enabled:
        before = loud()
        if np.isfinite(before):
            y *= 10 ** ((-20 - before) / 20)
    if "peak" in enabled:
        peak = maximum_filter1d(abs(y), int(0.04 * rate))
        y *= gaussian_filter1d(
            np.minimum(1, 0.77 / np.maximum(peak, 1e-8)), int(0.004 * rate)
        )
        ceiling = -2 - 20 * np.log10(max(1e-8, np.max(abs(resample_poly(y, 4, 1)))))
        y *= 10 ** (min(-20 - loud() if "level" in enabled else 0, ceiling) / 20)
    else:
        y /= max(1, np.max(abs(y)))
    return y, mapped
