import re
from functools import partial
from math import log
from .reader import unit_maps
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import torch

from binaryalign.models import BinaryAlignModel
from binaryalign.models.student import WordPairStudent, encode_pairs
from binaryalign.tokenization import BinaryAlignTokenizer, Segmenter
from babeling_nlp.schemas.align import AlignedParagraph

from .student_windows import score_windows, subword_sizes


@dataclass
class DomainData:
    """One pane's render tokens and their page-wide sentence / paragraph indices."""

    words: list[str] = field(default_factory=list)
    spaces: list[str] = field(default_factory=list)
    sent_ids: list[int] = field(default_factory=list)
    par_ids: list[int] = field(default_factory=list)
    sent_to_par_ids: dict[int, int] = field(default_factory=dict)
    par_to_sent_ids: dict[int, list[int]] = field(
        default_factory=lambda: defaultdict(list)
    )
    sent_to_word_ids: dict[int, list[int]] = field(
        default_factory=lambda: defaultdict(list)
    )
    par_to_word_ids: dict[int, list[int]] = field(
        default_factory=lambda: defaultdict(list)
    )


@dataclass
class AlignMaps:
    """Word links in both directions, indexed against each pane's token stream."""

    src_to_tgt: dict[int, list[int]] = field(default_factory=dict)
    tgt_to_src: dict[int, list[int]] = field(default_factory=dict)


@dataclass
class AlignmentData:
    """Source / target token streams and the links between them."""

    src: DomainData = field(default_factory=DomainData)
    tgt: DomainData = field(default_factory=DomainData)
    align: AlignMaps = field(default_factory=AlignMaps)


@dataclass
class ReaderAlignmentData(AlignmentData):
    # Blank target word -> reverse candidate source word -> ranked first forward.
    reverse_candidates: dict[int, dict[int, bool]] = field(default_factory=dict)


STUDENT_BATCH_SIZE = 8
# Keep the previous eight-row, 256-token attention budget when batching longer inputs.
STUDENT_BATCH_ATTENTION_BUDGET = STUDENT_BATCH_SIZE * 256**2
INTERNAL_HYPHEN = re.compile(r"(?<=[^\W_])([-\u2010\u2011])(?=[^\W_])")


def _split_unlinked_words(words, links):
    """Expand hyphenated words for scoring and retain their original indices."""
    expanded, word_ids, piece_indices = [], [], set()
    for i, word in enumerate(words):
        parts = [word] if i in links else INTERNAL_HYPHEN.split(word)
        if len(parts) > 1:
            piece_indices.update(range(len(expanded), len(expanded) + len(parts), 2))
        expanded.extend(parts)
        word_ids.extend(i if part % 2 == 0 else None for part in range(len(parts)))
    return expanded, word_ids, piece_indices


class BinaryAlign:
    def __init__(
        self,
        model: BinaryAlignModel | WordPairStudent,
        tokenizer: BinaryAlignTokenizer,
        *,
        student_threshold: float = 0.725,
    ):
        self.reader = None
        self.model = model
        self.tokenizer = tokenizer
        self.student_threshold = student_threshold

    def align_sentence_pair(
        self, src_words: list[str], tgt_words: list[str], threshold: float = 0.1
    ) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
        scores = self.word_scores(src_words, tgt_words)
        return self._word_links(scores, threshold)

    @staticmethod
    def _word_links(scores, threshold):
        forward, inverse = defaultdict(list), defaultdict(list)
        for i, j in zip(*np.nonzero(scores >= threshold)):
            forward[int(i)].append(int(j))
            inverse[int(j)].append(int(i))
        return dict(forward), dict(inverse)

    @torch.inference_mode()
    def _student_grids(self, pairs, *, raw=False):
        """Score full pairs when possible and retain the full word grid for overflow."""
        if not pairs:
            return []
        tokenizer = self.tokenizer.tokenizer
        limit = self.tokenizer.max_length
        special = tokenizer.num_special_tokens_to_add(pair=True)
        sizes = subword_sizes(tokenizer, pairs)
        lengths = [int(a.sum() + b.sum() + special) for a, b in sizes]
        grids = [None] * len(pairs)
        full = [i for i, length in enumerate(lengths) if length <= limit]
        score = partial(self._student_batch_grids, raw=True) if raw else self._student_batch_grids
        threshold = self.student_threshold
        if raw:
            threshold = log(threshold / (1 - threshold))
        scores = score([pairs[i] for i in full], [lengths[i] for i in full])
        for i, grid in zip(full, scores, strict=True):
            grids[i] = grid
        for i, ((source, target), (a, b)) in enumerate(zip(pairs, sizes, strict=True)):
            if lengths[i] > limit:
                grids[i] = score_windows(source, target, a, b, limit, special,
                                         threshold, score)
        return grids

    def _student_batch_grids(self, pairs, lengths, *, raw=False):
        """Batch fitting inputs by length while bounding each padded attention grid."""
        order = sorted(range(len(pairs)), key=lengths.__getitem__)
        grids = [None] * len(pairs)
        start = 0
        while start < len(order):
            end = start + 1
            while end < len(order) and end - start < STUDENT_BATCH_SIZE:
                if (end - start + 1) * lengths[order[end]]**2 > STUDENT_BATCH_ATTENTION_BUDGET:
                    break
                end += 1
            group = order[start:end]
            sources, targets = zip(*(pairs[i] for i in group))
            inputs = encode_pairs(self.tokenizer, list(sources), list(targets), self.model.device)
            logits, valid = self.model(*inputs)
            scores = (logits if raw else logits.sigmoid()).masked_fill(~valid, -torch.inf).cpu().numpy()
            for row, index in enumerate(group):
                # Crop batch padding and keep words that emitted no subwords unlinked.
                shape = (len(sources[row]), len(targets[row]))
                grid = np.full(shape, -np.inf, dtype=np.float32)
                visible = scores[row, :shape[0], :shape[1]]
                grid[:visible.shape[0], :visible.shape[1]] = visible
                grids[index] = grid
            start = end
        return grids

    @torch.inference_mode()
    def word_scores(self, source, target, source_indices=None):
        """Score requested source rows while retaining sentence-local word indices."""
        if source_indices is None:
            source_indices = list(range(len(source)))
        if isinstance(self.model, WordPairStudent):
            if source and target:
                grid, = self._student_grids([(source, target)])
            else:
                grid = np.full((len(source), len(target)), -np.inf, dtype=np.float32)
            return grid[source_indices]

        encoding, ids, attention, target_mask = self.create_batch(source, target, source_indices)
        _, scores, mask = self.model.predict(ids, attention, target_mask)
        scores, mask = scores.cpu().numpy(), mask.cpu().numpy()
        result = np.full((len(source_indices), len(target)), -np.inf, dtype=np.float32)
        for row in range(len(source_indices)):
            word_ids = encoding.word_ids(row)
            # A target word can span several model tokens. Keep its strongest score.
            for token in np.flatnonzero(mask[row]):
                word = word_ids[token]
                if word is not None:
                    result[row, word] = max(result[row, word], scores[row, token])
        return result

    def reader_sentence_links(self, source, target, threshold):
        forward_scores = self.word_scores(source, target)
        forward, inverse = self._word_links(forward_scores, threshold)
        blanks = [j for j in range(len(target)) if j not in inverse]
        candidates = {}
        if blanks:
            reverse_scores = self.word_scores(target, source, blanks)
            candidates = self._reverse_candidates(forward_scores, reverse_scores, blanks, threshold)
        return forward, inverse, candidates

    @staticmethod
    def _reverse_candidates(forward_scores, reverse_rows, blanks, threshold):
        best = forward_scores.max(axis=1)
        candidates = {}
        for j, row in zip(blanks, reverse_rows, strict=True):
            matches = {}
            for i in np.flatnonzero(row >= threshold):
                score = forward_scores[i, j]
                matches[int(i)] = bool(np.isfinite(score) and score == best[i])
            if matches:
                candidates[j] = matches
        return candidates

    def _fill_hyphen_links(self, pairs, links, threshold):
        retry_pairs = []
        retries = []
        for (source, target), (forward, inverse, _) in zip(pairs, links, strict=True):
            src, src_ids, src_pieces = _split_unlinked_words(source, forward)
            tgt, tgt_ids, tgt_pieces = _split_unlinked_words(target, inverse)
            if src_pieces or tgt_pieces:
                retry_pairs.append((src, tgt))
                retries.append((forward, inverse, src_ids, tgt_ids, src_pieces, tgt_pieces))

        for retry, scores in zip(retries, self._student_grids(retry_pairs), strict=True):
            forward, inverse, src_ids, tgt_ids, src_pieces, tgt_pieces = retry
            # Only import links involving a split piece, excluding the hyphen itself.
            recovered = {
                (src_ids[i], tgt_ids[j])
                for i, j in zip(*np.nonzero(scores >= threshold))
                if src_ids[i] is not None and tgt_ids[j] is not None
                and (i in src_pieces or j in tgt_pieces)
            }
            for i, j in sorted(recovered):
                forward[i] = sorted({*forward.get(i, []), j})
                inverse[j] = sorted({*inverse.get(j, []), i})

    def _student_blocks(self, pairs, threshold):
        """Close connected student links into complete reciprocal reader units."""
        links = [(*self._word_links(g, threshold), {}) for g in self._student_grids(pairs)]
        self._fill_hyphen_links(pairs, links, threshold)
        for forward, reverse, _ in links:
            left, right = {}, {}
            for start in forward:
                if start in left:
                    continue
                sources = {start}
                while True:
                    targets = {j for i in sources for j in forward[i]}
                    expanded = {i for j in targets for i in reverse[j]}
                    if expanded == sources:
                        break
                    sources = expanded
                for i in sources:
                    left[i] = sorted(targets)
                for j in targets:
                    right[j] = sorted(sources)
            yield left, right, {}

    def _page_links(self, pairs, threshold, selective_reverse):
        if not isinstance(self.model, WordPairStudent):
            for source, target in pairs:
                if selective_reverse:
                    yield self.reader_sentence_links(source, target, threshold)
                else:
                    forward, inverse = self.align_sentence_pair(source, target, threshold)
                    yield forward, inverse, {}
            return

        if self.reader is not None:
            grids = self._student_grids(pairs, raw=True)
            for grid, (source, target) in zip(grids, pairs, strict=True):
                yield (*unit_maps(self.reader, grid, source, target), {})
            return

        grids = self._student_grids(pairs)
        links = [(*self._word_links(grid, threshold), {}) for grid in grids]
        self._fill_hyphen_links(pairs, links, threshold)
        if selective_reverse:
            reverse_pairs = []
            reverse_jobs = []
            for i, ((source, target), (_, inverse, _)) in enumerate(zip(pairs, links, strict=True)):
                blanks = [j for j in range(len(target)) if j not in inverse]
                if blanks:
                    reverse_pairs.append((target, source))
                    reverse_jobs.append((i, blanks))

            for (i, blanks), reverse in zip(reverse_jobs, self._student_grids(reverse_pairs), strict=True):
                links[i][2].update(self._reverse_candidates(grids[i], reverse[blanks], blanks, threshold))
        yield from links

    def align_text_pair(
        self,
        source: str,
        target: str,
        src_segmenter: Segmenter,
        tgt_segmenter: Segmenter,
        threshold: float = 0.5,
    ) -> AlignmentData:
        """Segment two raw passages and map paired sentences onto the original token streams."""
        out = AlignmentData()

        # -------------------------
        # Segment source / target into pars -> sents -> words
        # -------------------------
        src_par_sent_words = src_segmenter.split_par_sent_words(source)
        tgt_par_sent_words = tgt_segmenter.split_par_sent_words(target)

        for i, (src_par, tgt_par) in enumerate(zip(src_par_sent_words, tgt_par_sent_words)):
            if len(src_par) != len(tgt_par):
                print(f"----- [ MISMATCH ( Paragraph {i} ) ] -----")
                for j, src_sent in enumerate(src_par):
                    print(f"[ Source Sentence {j} ]: {' '.join(src_sent)}")
                for j, tgt_sent in enumerate(tgt_par):
                    print(f"[ Target Sentence {j} ]: {' '.join(tgt_sent)}")

        # -------------------------
        # Build one canonical token stream for rendering
        # -- This is the exact tokenization of the original text that the UI
        #    should render. Sentence-level tokenization is mapped back onto
        #    this stream so words/spaces never drift apart.
        # -------------------------
        src_full_words, src_full_spaces = src_segmenter.tokenize_with_spaces(source)
        tgt_full_words, tgt_full_spaces = tgt_segmenter.tokenize_with_spaces(target)

        out.src.words = list(src_full_words)
        out.src.spaces = list(src_full_spaces)

        out.tgt.words = list(tgt_full_words)
        out.tgt.spaces = list(tgt_full_spaces)

        # -------------------------
        # Align sentence pairs / map them onto full token stream
        # -------------------------
        src_cursor = 0
        tgt_cursor = 0

        sent_id = 0
        # -- For each paragraph...
        for par_id, (src_par, tgt_par) in enumerate(
            zip(src_par_sent_words, tgt_par_sent_words)
        ):
            # -- For words in each sentence...
            for src_words, tgt_words in zip(src_par, tgt_par):
                # -------------------------
                # Map sentence tokens to the canonical full token stream
                # -- We search from the current cursor forward so repeated
                #    words map to the correct occurrence in reading order.
                # -------------------------
                src_start, src_end = src_segmenter.find_token_span(
                    src_full_words,
                    src_words,
                    src_cursor,
                )
                tgt_start, tgt_end = tgt_segmenter.find_token_span(
                    tgt_full_words,
                    tgt_words,
                    tgt_cursor,
                )

                # -------------------------
                # Align source / target sentence pair
                # -------------------------
                src_alignments, tgt_alignments = self.align_sentence_pair(
                    src_words, tgt_words, threshold
                )

                # -------------------------
                # Update global alignments w/ src and tgt offset indices
                # -------------------------
                for src_idx, tgt_idxs in src_alignments.items():
                    tgt_idxs_global = [tgt_start + tgt_idx for tgt_idx in tgt_idxs]
                    out.align.src_to_tgt[src_start + src_idx] = tgt_idxs_global

                for tgt_idx, src_idxs in tgt_alignments.items():
                    src_idxs_global = [src_start + src_idx for src_idx in src_idxs]
                    out.align.tgt_to_src[tgt_start + tgt_idx] = src_idxs_global

                # -------------------------
                # [Source]: Assign sentence / paragraph ids
                # -------------------------
                out.src.par_to_sent_ids[par_id].append(sent_id)

                for src_idx_global in range(src_start, src_end):
                    # -- Sentence / Paragraph IDs
                    out.src.sent_ids.append(sent_id)
                    out.src.par_ids.append(par_id)
                    # -- Sentence / Paragraph IDs --> Words
                    out.src.sent_to_word_ids[sent_id].append(src_idx_global)
                    out.src.par_to_word_ids[par_id].append(src_idx_global)
                    # -- Sentence <--> Paragraph Mappings
                    out.src.sent_to_par_ids[sent_id] = par_id

                # -------------------------
                # [Target]: Assign sentence / paragraph ids
                # -------------------------
                out.tgt.par_to_sent_ids[par_id].append(sent_id)

                for tgt_idx_global in range(tgt_start, tgt_end):
                    # -- Sentence / Paragraph IDs
                    out.tgt.sent_ids.append(sent_id)
                    out.tgt.par_ids.append(par_id)
                    # -- Sentence / Paragraph IDs --> Words
                    out.tgt.sent_to_word_ids[sent_id].append(tgt_idx_global)
                    out.tgt.par_to_word_ids[par_id].append(tgt_idx_global)
                    # -- Sentence <--> Paragraph Mappings
                    out.tgt.sent_to_par_ids[sent_id] = par_id

                # -- Advance sentence id / token cursors
                sent_id += 1
                src_cursor = src_end
                tgt_cursor = tgt_end

        # -------------------------
        # Convert defaultdicts to dicts
        # -------------------------
        out.src.sent_to_word_ids = dict(out.src.sent_to_word_ids)
        out.tgt.sent_to_word_ids = dict(out.tgt.sent_to_word_ids)

        out.src.par_to_word_ids = dict(out.src.par_to_word_ids)
        out.tgt.par_to_word_ids = dict(out.tgt.par_to_word_ids)

        out.src.par_to_sent_ids = dict(out.src.par_to_sent_ids)
        out.tgt.par_to_sent_ids = dict(out.tgt.par_to_sent_ids)

        return out
    
    def align_segmented_pair(
        self,
        paragraphs: list[AlignedParagraph],
        src_segmenter: Segmenter,
        tgt_segmenter: Segmenter,
        threshold: float = 0.5,
        selective_reverse: bool = False,
        student_blocks: bool = False,
    ) -> AlignmentData:
        """Align existing sentence pairs using a shared sentence counter across paragraphs."""
        out = ReaderAlignmentData() if selective_reverse else AlignmentData()
        global_sent_id = 0
        pairs = []
        offsets = []

        for par_idx, par in enumerate(paragraphs):
            par_id = par.par_id
            is_last_par = par_idx == len(paragraphs) - 1

            for sent_idx, sent in enumerate(par.sentences):
                is_last_sent = sent_idx == len(par.sentences) - 1

                src_words, src_spaces = src_segmenter.tokenize_with_spaces(sent.source)
                tgt_words, tgt_spaces = tgt_segmenter.tokenize_with_spaces(sent.target)

                # -------------------------
                # Add trailing whitespace to sentences / paragraphs
                # -------------------------
                if not is_last_sent:
                    boundary_ws = " "
                elif not is_last_par:
                    boundary_ws = "\n\n"
                else:
                    boundary_ws = ""

                if src_spaces:
                    gap = getattr(sent, "source_gap", None)
                    if gap is None:
                        gap = getattr(src_segmenter, "sentence_gap", " ") if not is_last_sent else boundary_ws
                    src_spaces[-1] += gap
                if tgt_spaces and boundary_ws:
                    tgt_spaces[-1] += getattr(tgt_segmenter, "sentence_gap", " ") if not is_last_sent else boundary_ws

                # Offset sentence-local word IDs into each pane's page-wide token stream.
                src_start = len(out.src.words)
                tgt_start = len(out.tgt.words)

                out.src.words.extend(src_words)
                out.src.spaces.extend(src_spaces)
                out.tgt.words.extend(tgt_words)
                out.tgt.spaces.extend(tgt_spaces)

                out.src.par_to_sent_ids[par_id].append(global_sent_id)
                out.tgt.par_to_sent_ids[par_id].append(global_sent_id)
                out.src.sent_to_par_ids[global_sent_id] = par_id
                out.tgt.sent_to_par_ids[global_sent_id] = par_id

                for i in range(len(src_words)):
                    idx = src_start + i
                    out.src.sent_ids.append(global_sent_id)
                    out.src.par_ids.append(par_id)
                    out.src.sent_to_word_ids[global_sent_id].append(idx)
                    out.src.par_to_word_ids[par_id].append(idx)

                for i in range(len(tgt_words)):
                    idx = tgt_start + i
                    out.tgt.sent_ids.append(global_sent_id)
                    out.tgt.par_ids.append(par_id)
                    out.tgt.sent_to_word_ids[global_sent_id].append(idx)
                    out.tgt.par_to_word_ids[par_id].append(idx)

                if src_words and tgt_words:
                    pairs.append((src_words, tgt_words))
                    offsets.append((src_start, tgt_start))

                global_sent_id += 1

        page_links = (self._student_blocks(pairs, threshold) if student_blocks
                      else self._page_links(pairs, threshold, selective_reverse))
        for (src_start, tgt_start), (forward, inverse, candidates) in zip(offsets, page_links, strict=True):
            if isinstance(out, ReaderAlignmentData):
                for j, matches in candidates.items():
                    out.reverse_candidates[tgt_start + j] = {
                        src_start + i: ranked for i, ranked in matches.items()
                    }
            for i, targets in forward.items():
                out.align.src_to_tgt[src_start + i] = [tgt_start + j for j in targets]
            for j, sources in inverse.items():
                out.align.tgt_to_src[tgt_start + j] = [src_start + i for i in sources]

        out.src.sent_to_word_ids = dict(out.src.sent_to_word_ids)
        out.tgt.sent_to_word_ids = dict(out.tgt.sent_to_word_ids)
        out.src.par_to_word_ids = dict(out.src.par_to_word_ids)
        out.tgt.par_to_word_ids = dict(out.tgt.par_to_word_ids)
        out.src.par_to_sent_ids = dict(out.src.par_to_sent_ids)
        out.tgt.par_to_sent_ids = dict(out.tgt.par_to_sent_ids)

        return out

    def create_batch(self, src_words: list[str], tgt_words: list[str], src_idxs=None):
        """Build one marked sentence pair per selected source word / keep the target mask."""
        # -- Align for all source words
        if src_idxs is None:
            src_idxs = list(range(len(src_words)))

        # -- Form batch for each source word
        src_batch = [src_words] * len(src_idxs)
        tgt_batch = [tgt_words] * len(src_idxs)

        # -- Mark / encode batch
        encoding = self.tokenizer.encode_marked_batch(src_batch, tgt_batch, src_idxs)

        input_ids = encoding["input_ids"].to(self.model.device)
        attention_mask = encoding["attention_mask"].to(self.model.device)
        target_mask = (encoding["token_type_ids"] == 1).to(self.model.device)

        return encoding, input_ids, attention_mask, target_mask
