import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch
from tokenizers import Tokenizer, models, processors
from transformers import PreTrainedTokenizerFast

from binaryalign.inference import BinaryAlign
from binaryalign.inference.student_windows import score_windows
from binaryalign.models.student import WordPairStudent


class ExactMatchStudent(WordPairStudent):
    """Return a link for equal fixture words in each encoded pair."""

    def __init__(self):
        torch.nn.Module.__init__(self)
        self.calls = []

    @property
    def device(self):
        return torch.device("cpu")

    def forward(self, sources, targets):
        self.calls.append([len(a) + len(b) + a.count("prefixsuffix") + b.count("prefixsuffix") + 3
                           for a, b in zip(sources, targets)])
        shape = (len(sources), max(map(len, sources)), max(map(len, targets)))
        logits = torch.zeros(shape)
        valid = torch.zeros(shape, dtype=torch.bool)
        for b, (source, target) in enumerate(zip(sources, targets)):
            matches = np.equal.outer(source, target)
            logits[b, :len(source), :len(target)] = torch.from_numpy(np.where(matches, 5., -5.))
            valid[b, :len(source), :len(target)] = True
        return logits, valid


class StudentWindowsTest(unittest.TestCase):
    def setUp(self):
        symbols = ["[UNK]", "[CLS]", "[SEP]", "prefix", "##suffix", *[f"word{i}" for i in range(700)]]
        vocab = {word: i for i, word in enumerate(symbols)}
        tokenizer = Tokenizer(models.WordPiece(vocab, unk_token="[UNK]"))
        tokenizer.post_processor = processors.TemplateProcessing(
            pair="[CLS] $A [SEP] $B:1 [SEP]:1", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
        )
        fast = PreTrainedTokenizerFast(tokenizer_object=tokenizer, unk_token="[UNK]")
        self.model = ExactMatchStudent()
        self.aligner = BinaryAlign(self.model, SimpleNamespace(tokenizer=fast, max_length=512))
        inference = patch("binaryalign.inference.align.encode_pairs",
                          side_effect=lambda tokenizer, src, tgt, device: (src, tgt))
        inference.start()
        self.addCleanup(inference.stop)

    def test_exact_combined_budget_uses_one_forward_pass(self):
        # The source word is two subwords, and pair separators add three more.
        full = ["prefixsuffix", *[f"word{i}" for i in range(506)]]
        scores = self.aligner.word_scores(full[:-1], ["word505"])
        self.assertEqual(self.model.calls, [[511]])
        self.assertEqual(scores.shape, (506, 1))
        self.model.calls.clear()
        scores = self.aligner.word_scores(full, ["word505"])
        self.assertEqual(self.model.calls, [[512]])
        self.assertGreater(scores[-1, 0], 0.725)
        self.model.calls.clear()
        scores = self.aligner.word_scores([*full, "word506"], ["word506"])
        self.assertGreater(sum(map(len, self.model.calls)), 1)
        self.assertGreater(scores[-1, 0], 0.725)

    def test_windows_keep_tail_and_reordered_links_on_original_indices(self):
        words = [f"word{i}" for i in range(600)]
        shifted = words[-200:] + words[:-200]
        scores = self.aligner.word_scores(words, shifted, [599, 399, 0])
        forward, _ = self.aligner._word_links(scores, 0.725)
        self.assertEqual(forward, {0: [199], 1: [599], 2: [200]})
        self.assertTrue(all(max(group) <= 512 for group in self.model.calls))
        self.assertTrue(all(len(group) * max(group)**2 <= 8 * 256**2 for group in self.model.calls))

    def test_page_batches_short_and_full_pairs_and_keeps_global_offsets(self):
        words = [f"word{i}" for i in range(254)]
        pairs = [(["word699"], ["word699"])] * 9 + [(words, words)] * 3
        paragraph = SimpleNamespace(par_id=4, sentences=[
            SimpleNamespace(sent_id=i, source=" ".join(a), target=" ".join(b))
            for i, (a, b) in enumerate(pairs)
        ])
        segmenter = SimpleNamespace(tokenize_with_spaces=lambda text: (text.split(), [" "] * len(text.split())))
        data = self.aligner.align_segmented_pair([paragraph], segmenter, segmenter, threshold=0.725,
                                                 selective_reverse=True)
        self.assertEqual(self.model.calls, [[5] * 8, [5, 511], [511, 511]])
        self.assertEqual(data.src.sent_ids[-1], 11)
        self.assertEqual(data.src.sent_to_word_ids[11][-1], 770)
        self.assertEqual(data.align.src_to_tgt[770], [770])
        self.assertEqual(data.align.tgt_to_src[770], [770])
        self.assertEqual(data.reverse_candidates, {})

    def test_hyphenated_words_recover_links_on_original_reader_indices(self):
        paragraph = SimpleNamespace(par_id=0, sentences=[
            SimpleNamespace(sent_id=0, source="word0", target="word0"),
            SimpleNamespace(sent_id=1, source="word1-word2 word3-word4 word5-word6",
                            target="word1 word2 word3-word4 word5"),
            SimpleNamespace(sent_id=2, source="word7 word8", target="word7‑word8"),
        ])
        segmenter = SimpleNamespace(tokenize_with_spaces=lambda text: (text.split(), [""] * len(text.split())))
        data = self.aligner.align_segmented_pair([paragraph], segmenter, segmenter, threshold=0.725)
        self.assertEqual(data.src.words, ["word0", "word1-word2", "word3-word4", "word5-word6", "word7", "word8"])
        self.assertEqual(data.tgt.words, ["word0", "word1", "word2", "word3-word4", "word5", "word7‑word8"])
        self.assertEqual(data.align.src_to_tgt, {0: [0], 1: [1, 2], 2: [3], 3: [4], 4: [5], 5: [5]})
        self.assertEqual(data.align.tgt_to_src, {0: [0], 1: [1], 2: [1], 3: [2], 4: [3], 5: [4, 5]})
        self.assertEqual(sum(map(len, self.model.calls)), 5)

    def test_unencodable_word_stays_blank_and_neighbor_indices_survive(self):
        def scores(pairs, lengths):
            self.assertTrue(all(length <= 512 for length in lengths))
            return [np.equal.outer(a, b).astype(float) for a, b in pairs]

        grid = score_windows(["oversized", "last"], ["last"], np.array([600, 1]), np.array([1]),
                             512, 3, 0.725, scores)
        self.assertEqual(grid.shape, (2, 1))
        self.assertTrue(np.isneginf(grid[0, 0]))
        self.assertEqual(grid[1, 0], 1.0)


if __name__ == "__main__":
    unittest.main()
