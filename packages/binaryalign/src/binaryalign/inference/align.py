from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import torch

from binaryalign.models import BinaryAlignModel
from binaryalign.models.student import WordPairStudent, encode_pairs
from binaryalign.tokenization import BinaryAlignTokenizer, Segmenter
from babeling_nlp.schemas.align import AlignedParagraph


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


class BinaryAlign:
    def __init__(
        self,
        model: BinaryAlignModel | WordPairStudent,
        tokenizer: BinaryAlignTokenizer,
    ):
        self.model = model
        self.tokenizer = tokenizer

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
    def word_scores(self, source, target, source_indices=None):
        """Score requested source rows while retaining sentence-local word indices."""
        if source_indices is None:
            source_indices = list(range(len(source)))
        if isinstance(self.model, WordPairStudent):
            # Keep truncated words in the reader grid, with no predicted links.
            grid = np.full((len(source), len(target)), -np.inf, dtype=np.float32)
            if source and target:
                inputs = encode_pairs(self.tokenizer, [source], [target], self.model.device)
                logits, valid = self.model(*inputs)
                visible = logits[0].sigmoid().masked_fill(~valid[0], -torch.inf).cpu().numpy()
                grid[:visible.shape[0], :visible.shape[1]] = visible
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
            # Score the reverse direction only for blank taps / retain the forward rank.
            reverse_scores = self.word_scores(target, source, blanks)
            best = forward_scores.max(axis=1)
            for row, j in enumerate(blanks):
                matches = {}
                for i in np.flatnonzero(reverse_scores[row] >= threshold):
                    score = forward_scores[i, j]
                    matches[int(i)] = bool(np.isfinite(score) and score == best[i])
                if matches:
                    candidates[j] = matches
        return forward, inverse, candidates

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
    ) -> AlignmentData:
        """Align existing sentence pairs using a shared sentence counter across paragraphs."""
        out = ReaderAlignmentData() if selective_reverse else AlignmentData()
        global_sent_id = 0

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

                if src_spaces and boundary_ws:
                    src_spaces[-1] += boundary_ws
                if tgt_spaces and boundary_ws:
                    tgt_spaces[-1] += boundary_ws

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
                    if isinstance(out, ReaderAlignmentData):
                        src_map, tgt_map, candidates = self.reader_sentence_links(
                            src_words, tgt_words, threshold
                        )
                        for j, matches in candidates.items():
                            out.reverse_candidates[tgt_start + j] = {
                                src_start + i: ranked for i, ranked in matches.items()
                            }
                    else:
                        src_map, tgt_map = self.align_sentence_pair(src_words, tgt_words, threshold)

                    for src_idx, tgt_idxs in src_map.items():
                        out.align.src_to_tgt[src_start + src_idx] = [
                            tgt_start + tgt_idx for tgt_idx in tgt_idxs
                        ]

                    for tgt_idx, src_idxs in tgt_map.items():
                        out.align.tgt_to_src[tgt_start + tgt_idx] = [
                            src_start + src_idx for src_idx in src_idxs
                        ]

                global_sent_id += 1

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
