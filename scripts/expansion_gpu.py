"""Group Run 2 scoring calls while keeping the normal per-pair catalog journal."""

from collections import defaultdict
from concurrent.futures import Future
from copy import copy
from functools import lru_cache
from threading import BoundedSemaphore, Condition, Lock

from api.schemas.align import ModelAlignment
from api.services.segmenter import get_segmenter
from binaryalign.inference.align import BinaryAlign
from expand_catalog import LANGUAGES, check_alignment, pilot, runtime


class Tokens:
    """Cache exact sentence inputs only. BinaryAlign appends whitespace in place."""

    def __init__(self, lang):
        self.segmenter = get_segmenter(lang)
        self.lock = Lock()
        self.docs = {}
        self.lookup = lru_cache(maxsize=4096)(self._tokenize)
        self.known = set()

    def _tokenize(self, text):
        segmenter = copy(self.segmenter)
        segmenter.nlp = self.docs.__getitem__
        return segmenter.tokenize_with_spaces(text)

    def prepare(self, texts):
        with self.lock:
            missing = list(dict.fromkeys(t for t in texts if t not in self.known))
            if len(self.known) + len(missing) > 4096:
                self.known.clear()
                self.lookup.cache_clear()
                missing = list(dict.fromkeys(texts))
            if len(missing) > 4096:
                raise ValueError("Too many sentences in one GPU group")
            try:
                if missing:
                    self.docs = dict(
                        zip(
                            missing,
                            self.segmenter.nlp.pipe(missing, batch_size=64),
                            strict=True,
                        )
                    )
                result = {t: self.lookup(t) for t in texts}
                self.known.update(missing)
                return result
            finally:
                self.docs.clear()


class Prepared:
    def __init__(self, tokens):
        self.tokens = tokens

    def tokenize_with_spaces(self, text):
        words, spaces = self.tokens[text]
        return words, spaces.copy()


class Links:
    def __init__(self, results):
        self.results = results

    def _page_links(self, pairs, threshold, selective_reverse):
        if len(pairs) != len(self.results):
            raise ValueError("Invalid sentence partition")
        return [(forward, inverse, {}) for forward, inverse in self.results]


class GroupedScorer:
    def __init__(self, remote, budget, size=10):
        self.remote = remote
        self.budget = budget
        self.size = size
        self.tokens = {l: Tokens(l) for l in LANGUAGES}
        self.ready = Condition()
        self.waiting = []
        self.gpus = BoundedSemaphore(pilot.PILOT_CATALOG_GPUS)
        self.failed = None
        self.calls = 0

    def __call__(self, request):
        future = Future()
        with self.ready:
            if self.failed:
                raise self.failed
            group = self.waiting
            group.append((request, future))
            leader = len(group) == 1
            if len(group) >= self.size:
                self.waiting = []
                self.ready.notify_all()
            if leader:
                self.ready.wait_for(lambda: self.waiting is not group, timeout=0.06)
                if self.waiting is group:
                    self.waiting = []
        if leader:
            try:
                results = self.score([r for r, _ in group])
            except Exception as exc:  # noqa: BLE001 - propagate any worker failure to all waiting futures.
                with self.ready:
                    self.failed = exc
                for _, waiter in group:
                    waiter.set_exception(exc)
            else:
                for (_, waiter), result in zip(group, results, strict=True):
                    if isinstance(result, ValueError):
                        waiter.set_exception(result)
                    else:
                        waiter.set_result(result)
        return future.result()

    def score(self, requests):
        texts = defaultdict(list)
        for r in requests:
            for p in r.paragraphs:
                for s in p.sentences:
                    texts[r.src_lang].append(s.source)
                    texts[r.tgt_lang].append(s.target)
        panes = {l: Prepared(self.tokens[l].prepare(texts[l])) for l in sorted(texts)}
        pairs, ranges = [], []
        for r in requests:
            start = len(pairs)
            for p in r.paragraphs:
                for s in p.sentences:
                    a = panes[r.src_lang].tokens[s.source][0]
                    b = panes[r.tgt_lang].tokens[s.target][0]
                    if a and b:
                        pairs.append((a, b))
            ranges.append(slice(start, len(pairs)))
        with self.gpus:
            self.budget.check()
            model, links = self.remote(pairs)
            if model != pilot.MODEL or len(links) != len(pairs):
                raise ValueError("Wrong Pilot model or result count")
            with self.ready:
                self.calls += 1
        results = []
        for r, span in zip(requests, ranges, strict=True):
            raw = BinaryAlign.align_segmented_pair(
                Links(links[span]), r.paragraphs, panes[r.src_lang], panes[r.tgt_lang]
            )
            data = ModelAlignment.model_validate(raw, from_attributes=True)
            data.reader_model = model
            try:
                results.append(
                    check_alignment(
                        r, runtime.reader_alignment(r, data), "Pilot worker"
                    )
                )
            except ValueError as exc:
                if str(exc) not in (
                    "Invalid sentence partition",
                    "Pilot worker: no sentence slots",
                ):
                    raise
                results.append(exc)
        return results
