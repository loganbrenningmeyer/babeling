"""Apply the student to overlapping whole-word spans of long sentence pairs."""
from itertools import product

import numpy as np


STUDENT_MAX_SUBWORDS = 512


def subword_sizes(tokenizer, pairs):
    if not pairs:
        return []
    words = [side for pair in pairs for side in pair]
    encoded = tokenizer(words, add_special_tokens=False, is_split_into_words=True,
                        truncation=False, verbose=False)
    sizes = []
    for i, side in enumerate(words):
        word_ids = [j for j in encoded.word_ids(i) if j is not None]
        sizes.append(np.bincount(word_ids, minlength=len(side)))
    return list(zip(sizes[::2], sizes[1::2], strict=True))


def _word_windows(prefix, budget):
    start, size = 0, len(prefix) - 1
    while start < size:
        end = int(np.searchsorted(prefix, prefix[start] + budget, side="right")) - 1
        if end <= start:
            # Keep this word in the reader stream without producing a partial link.
            start += 1
            continue
        yield start, end
        if end == size:
            break
        overlap = int(np.searchsorted(prefix, prefix[end] - budget // 4))
        start = max(start + 1, min(end - 1, overlap))


def _edge_context(span, prefix):
    start, end = span
    left = prefix[start:end] - prefix[start] if start else np.full(end - start, np.inf)
    right = (prefix[end] - prefix[start + 1:end + 1] if end < len(prefix) - 1
             else np.full(end - start, np.inf))
    return np.minimum(left, right)


def _midpoint(span, prefix):
    start, end = span
    return (prefix[start] + prefix[end]) / (2 * prefix[-1])


def _lexical_words(words):
    return np.array([sum(char.isalpha() for char in word) >= 4 for word in words])


def _undercovered(spans, prefix, linked, lexical):
    weak = set()
    for span in spans:
        start, end = span
        centers = (prefix[start:end] + prefix[start + 1:end + 1]) / 2
        # An overlapping window can supply more context for words near a cut.
        core = ((centers >= prefix[start] + (26 if start else 0)) &
                (centers <= prefix[end] - (26 if end < len(linked) else 0)))
        coverage = linked[start:end][core & lexical[start:end]]
        if len(coverage) >= 8 and coverage.mean() < 0.55:
            weak.add(span)
    return weak


def score_windows(source, target, src_size, tgt_size, limit, special, cutoff, score_pairs):
    """Return scores on the original word grid, widening sparse nearby windows."""
    grid = np.full((len(source), len(target)), -np.inf, dtype=np.float32)
    budget = limit - special
    if budget < 2 or not src_size.sum() or not tgt_size.sum():
        return grid
    half = budget // 2
    # If one side is short, spend its unused capacity on the other side.
    desired = min(src_size.sum(), half + max(0, budget - half - tgt_size.sum()))
    lower, upper = max(1, int(src_size.max())), budget - max(1, int(tgt_size.max()))
    source_budget = int(np.clip(desired, lower, upper) if lower <= upper else np.clip(desired, 1, budget - 1))
    src_prefix, tgt_prefix = np.r_[0, src_size.cumsum()], np.r_[0, tgt_size.cumsum()]
    src_windows = list(_word_windows(src_prefix, source_budget))
    tgt_windows = list(_word_windows(tgt_prefix, budget - source_budget))
    if not src_windows or not tgt_windows:
        return grid

    pairs = list(product(src_windows, tgt_windows))
    distance = {(s, t): abs(_midpoint(s, src_prefix) - _midpoint(t, tgt_prefix)) for s, t in pairs}
    nearby = {pair for pair in pairs if distance[pair] <= 0.30}
    nearby.update((s, min(tgt_windows, key=lambda t: distance[s, t])) for s in src_windows)
    nearby.update((min(src_windows, key=lambda s: distance[s, t]), t) for t in tgt_windows)

    def score(work):
        inputs, lengths = [], []
        for (i, j), (k, l) in work:
            inputs.append((source[i:j], target[k:l]))
            lengths.append(int(src_prefix[j] - src_prefix[i] + tgt_prefix[l] - tgt_prefix[k] + special))
        return zip(work, score_pairs(inputs, lengths), strict=True)

    contexts = np.full(grid.shape, -1.0, dtype=np.float32)
    for (s, t), values in score([pair for pair in pairs if pair in nearby]):
        i, j = s
        k, l = t
        area = np.s_[i:j, k:l]
        context = np.minimum(_edge_context(s, src_prefix)[:, None], _edge_context(t, tgt_prefix)[None, :])
        use = context > contexts[area]
        grid[area][use], contexts[area][use] = values[use], context[use]

    src_linked, tgt_linked = (grid >= cutoff).any(axis=1), (grid >= cutoff).any(axis=0)
    src_words, tgt_words = _lexical_words(source), _lexical_words(target)
    weak_src = _undercovered(src_windows, src_prefix, src_linked, src_words)
    weak_tgt = _undercovered(tgt_windows, tgt_prefix, tgt_linked, tgt_words)
    extra_pairs = [(s, t) for s, t in pairs if (s, t) not in nearby and (s in weak_src or t in weak_tgt)]
    if not extra_pairs:
        return grid

    extra = np.full_like(grid, -np.inf)
    for ((i, j), (k, l)), values in score(extra_pairs):
        unlinked = ~src_linked[i:j, None] & ~tgt_linked[None, k:l]
        support = (values >= cutoff) & unlinked & src_words[i:j, None] & tgt_words[None, k:l]
        # Several lexical matches are stronger evidence than a lone repeated word.
        if min(support.any(axis=0).sum(), support.any(axis=1).sum()) >= 4:
            area = extra[i:j, k:l]
            np.maximum(area, np.where(unlinked, values, -np.inf), out=area)
    mutual = (extra == extra.max(axis=1, keepdims=True)) & (extra == extra.max(axis=0, keepdims=True))
    return np.maximum(grid, np.where(mutual, extra, -np.inf))
