"""Single-pass reader. Input is one unpadded frozen-student word logit matrix."""

import numpy as np
import torch
from torch import nn


def network():
    return nn.Sequential(nn.Linear(9, 16), nn.GELU(), nn.Linear(16, 1))


def load(path):
    model = network()
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return model.eval()


def candidates(z, left, right):
    """Singleton nulls, all single-linkage merges up to 6 per pane, best matches ± one neighbor."""
    n, m = z.shape
    nodes = [((i,), ()) for i in range(n)] + [((), (j,)) for j in range(m)]
    groups = set(nodes)
    x, y = [
        [i for i, w in enumerate(words) if any(c.isalnum() for c in w)]
        for words in (left, right)
    ]
    if not x or not y:
        return sorted(groups)
    block = z[np.ix_(x, y)]
    labels = list(range(n + m))
    for k in (-block).argsort(axis=None).tolist():
        i, j = divmod(k, len(y))
        a, b = labels[x[i]], labels[n + y[j]]
        if a == b:
            continue
        union = tuple(tuple(sorted(l + r)) for l, r in zip(nodes[a], nodes[b]))
        if max(map(len, union)) <= 6:
            groups.add(union)
        for h in nodes[b][0]:
            labels[h] = a
        for h in nodes[b][1]:
            labels[n + h] = a
        nodes[a] = union
        if len(union[0]) + len(union[1]) == len(x) + len(y):
            break
    for reverse, (scores, src, tgt) in enumerate(((block, x, y), (block.T, y, x))):
        for i, order in zip(src, (-scores).argsort(1).tolist()):
            j = tgt[order[0]]
            for h in (j - 1, j, j + 1):
                if h in tgt:
                    pair = ((i,), tuple(sorted({j, h})))
                    groups.add(pair[::-1] if reverse else pair)
    return sorted(groups)


def features(z, groups):
    v = z.clip(-16, 16) / 8
    # Six internal members at most, so seven top entries suffice for the strongest outsider.
    sides = [(a, (-a).argsort(1)[:, :7].tolist()) for a in (v, v.T)]
    rows = []
    for a, b in groups:
        edges = [v[i, j] for i in a for j in b] or [-2.0]
        inside = []
        outside = []
        gaps = []
        for (u, order), src, tgt in zip(sides, (a, b), (b, a)):
            if src:
                gaps.append(min(1, (src[-1] - src[0] + 1 - len(src)) / 5))
            for i in src:
                inside.append(max((u[i, j] for j in tgt), default=-2.0))
                outside.append(next((u[i, j] for j in order[i] if j not in tgt), -2.0))
        rows.append(
            [
                min(edges),
                max(edges),
                sum(edges) / len(edges),
                np.float32(len(a) / 3) + np.float32(len(b) / 3),
                abs(np.float32(len(a) / 3) - np.float32(len(b) / 3))
                if a and b
                else 0.0,
                min(inside),
                max(outside),
                min(i - o for i, o in zip(inside, outside)),
                max(gaps),
            ]
        )
    return np.asarray(rows, dtype=np.float32)


@torch.no_grad()
def decode(model, logits, left, right):
    z = logits.detach().cpu().float().numpy()
    if (
        z.shape != (len(left), len(right))
        or not left
        or not right
        or not np.isfinite(z).all()
    ):
        raise ValueError("Expected one finite unpadded matrix with nonempty word lists")
    groups = candidates(z, left, right)
    return select(model, z, groups)


@torch.no_grad()
def select(model, z, groups):
    scores = model(torch.from_numpy(features(z, groups))).flatten().numpy()
    used_left = set()
    used_right = set()
    result = []
    for k in (-scores).argsort().tolist():
        a, b = groups[k]
        if used_left.isdisjoint(a) and used_right.isdisjoint(b):
            result.append((a, b))
            used_left.update(a)
            used_right.update(b)
    return result


READER_ID = "pilot-06-251-v1"


def student_digest(state):
    """Hash tensor contents independently of checkpoint packaging and optimizer state."""
    import hashlib

    digest = hashlib.sha256()
    for key, tensor in sorted(state.items()):
        digest.update(f"{key}:{tensor.dtype}:{tuple(tensor.shape)};".encode())
        digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def load_bundle(directory, student_state):
    """Verify both files before serving a versioned pair of weights."""
    import hashlib
    import json
    from pathlib import Path

    root = Path(directory)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf8"))
    if manifest["id"] != READER_ID:
        raise ValueError("Unexpected reader version")
    if student_digest(student_state) != manifest["student_weights_sha256"]:
        raise ValueError(f"Unexpected student weights for {READER_ID}")
    path = root / "reader.pt"
    if (
        manifest["reader_sha256"]
        != "13afa9482bb23974406a72dbdabc5622d41b8761b0202e76cf16bd43ed2039cd"
        or hashlib.sha256(path.read_bytes()).hexdigest() != manifest["reader_sha256"]
    ):
        raise ValueError(f"Unexpected reader weights for {READER_ID}")
    return load(path)


def unit_maps(model, grid, left, right):
    """Encode each bilingual unit as a complete reciprocal block. Missing keys are singletons."""
    z = np.asarray(grid, dtype=np.float32)
    if z.shape != (len(left), len(right)) or np.isnan(z).any() or np.isposinf(z).any():
        raise ValueError("Invalid student logit matrix")
    if not left or not right:
        return {}, {}
    if np.isfinite(z).all():
        units = decode(model, torch.from_numpy(z), left, right)
    else:
        # -inf means no window scored this pair. Never introduce a link across that gap.
        groups = [
            (a, b)
            for a, b in candidates(z, left, right)
            if all(np.isfinite(z[i, j]) for i in a for j in b)
        ]
        units = select(model, z, groups)
    return (
        {i: list(b) for a, b in units if b for i in a},
        {j: list(a) for a, b in units if a for j in b},
    )
