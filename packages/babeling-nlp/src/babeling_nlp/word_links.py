"""Conservative repairs to the reader's existing word links."""

from .phrase_alignment import TokenBlock


def _unique_words(block: TokenBlock) -> dict[tuple[int, str], int]:
    positions = {}
    for i, (sentence, word) in enumerate(zip(block.sent_ids, block.words)):
        if len(word) >= 4 and word.isalpha():
            key = (sentence, word.lower())
            positions[key] = None if key in positions else i
    return {key: i for key, i in positions.items() if i is not None}


def prune_cross_links(
    source: TokenBlock, target: TokenBlock,
    forward: dict[int, list[int]], inverse: dict[int, list[int]],
) -> bool:
    """Remove an isolated extra link between two separately supported exact matches."""
    src = _unique_words(source)
    tgt = _unique_words(target)
    # Both maps must already support each same-spelling match.
    matches = {
        src[key]: tgt[key] for key in src.keys() & tgt.keys()
        if tgt[key] in forward.get(src[key], ()) and src[key] in inverse.get(tgt[key], ())
    }
    if len(matches) < 2:
        return False
    # An intervening word can support separation through an exact match or a
    # reciprocal one-to-one translation. Neither depends on the pruning order.
    separators = matches.copy()
    for p, links in forward.items():
        if len(links) == 1 and inverse.get(links[0]) == [p]:
            q = links[0]
            if (0 <= p < len(source.words) and 0 <= q < len(target.words)
                    and source.words[p].isalpha() and target.words[q].isalpha()):
                separators[p] = q
    changed = False
    for i, j in matches.items():
        # i → j and k → l are exact. Only i → l can be removed.
        targets = forward[i]
        if len(targets) != 2 or inverse[j] != [i]:
            continue
        other_target = targets[1] if targets[0] == j else targets[0]
        sources = inverse.get(other_target, [])
        if len(sources) != 2 or i not in sources:
            continue
        k = sources[1] if sources[0] == i else sources[0]
        if matches.get(k) != other_target or forward[k] != [other_target]:
            continue
        if source.sent_ids[i] != source.sent_ids[k] or (k - i) * (other_target - j) <= 0:
            continue
        # Require an independent word pair between the matches in both panes.
        # This excludes adjacent names, compounds and unsupported phrase boundaries.
        lo, hi = sorted((j, other_target))
        if any(lo < separators.get(p, -1) < hi for p in range(min(i, k) + 1, max(i, k))):
            forward[i] = [j]
            inverse[other_target] = [k]
            changed = True
    return changed
