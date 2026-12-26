"""Offline budgets for a single intact narration prompt, never a GPU lease."""

from arabic_policy import OMAR, OMAR_TEXT, STUDIO, timing
from .plan import LIMIT

# SILMA revision 2d9ee870, processed at 24 kHz / 256 samples per frame.
# Includes the one-second tail appended by preprocess_ref_audio_text.
SILMA_FRAMES = 4096
REFERENCES = {
    STUDIO: (
        886,
        "ويدقق النظر في القرآن الكريم وسائر الكتب السماوية ويتبع مسالك الرسل العظام عليهم الصلاة والسلام. ",
    ),
    OMAR: (618, OMAR_TEXT + ". "),
}


def silma_budget(text, voice):
    frames, prefix = REFERENCES[voice]
    totals = []
    for attempt in range(3):
        t, n = timing(text, "passage", voice, frames, prefix, attempt)
        totals.append(max(frames + n, len(prefix + t) + 1))
    # Reserve space for all attempts, even though this stage never retries.
    return {
        "reference_frames": frames,
        "total_frames": totals,
        "frame_limit": SILMA_FRAMES,
        "fits": max(totals) <= SILMA_FRAMES,
        "saturated": max(totals) >= 0.9 * SILMA_FRAMES,
    }


# Every Qwen passage gets the same headroom. The model normally stops itself.
PASSAGE_CAP = 2048
# Longest Portuguese prompt with a successful trial. Longer ones need review.
PT_MAX = 1499


def expected_tokens(lang, prompt):
    """V1 length allowance, before its ceiling. Used for screening only."""
    n = len(prompt)
    return max(110, 5 * n) if lang == "ja" else round(95 + 1.55 * n)


def qwen_budget(lang, prompt, cap=PASSAGE_CAP):
    expected = expected_tokens(lang, prompt)
    # Actual generation time is unknown. The hard limit marks a take cut off by
    # the token cap. Twice the V1 allowance marks a short prompt that ran on.
    reject = cap / 12.5 - 0.15
    minimum = max(0.18, sum(c.isalnum() for c in prompt) / 40)
    return {
        "max_new_tokens": cap,
        "reject_at_seconds": round(reject, 3),
        "runaway_at_seconds": round(min(reject, 2 * expected / 12.5), 3),
        "minimum_seconds": minimum,
        "fits": minimum < reject and (lang != "pt" or len(prompt) <= PT_MAX),
        # Beyond the V1 ceiling, so outside its production experience.
        "saturated": expected >= (720 if lang == "ja" else 575),
    }


def route(lang, voice, row, part):
    reasons = set(row["holds"]) | set(part["holds"])
    text = part["spoken"]
    if not text or reasons - {"long_prompt"}:
        return "text_hold", {}
    if lang == "ar":
        budget = silma_budget(text, voice)
    else:
        budget = qwen_budget(lang, text)
        if lang == "ja":
            alternate = part.get("alternate")
            if not alternate:
                return "text_hold", {}
            budget["alternate"] = qwen_budget(lang, alternate)
    variants = [budget] + ([budget["alternate"]] if "alternate" in budget else [])
    if not all(v["fits"] for v in variants):
        return "limit_hold", budget
    if any(v["saturated"] for v in variants):
        return "edge_probe", budget
    if reasons or max(len(text), len(part.get("alternate") or "")) > LIMIT[lang]:
        return "long_probe", budget
    return "baseline", budget
