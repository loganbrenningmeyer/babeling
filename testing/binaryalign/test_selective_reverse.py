"""Selective reverse highlights at the model, reader and saved-page boundaries."""

import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import torch
from api.schemas.align import AlignRequest, AlignResponse
from api.services.aligner import (
    align_reader,
    apply_selective_reverse,
    saved_reader_alignment,
    upgrade_saved_alignment,
)
from binaryalign.inference import BinaryAlign
from binaryalign.models.student import WordPairStudent
from tokenizers import Tokenizer, models
from transformers import PreTrainedTokenizerFast


def page():
    # Use the serialized reader shape to exercise the same validation as saved pages.
    def block(words):
        ids = list(range(len(words)))
        return {
            "words": words,
            "spaces": [" "] * (len(words) - 1) + [""],
            "sentIds": [0] * len(words),
            "parIds": [3] * len(words),
            "sentToParIds": {0: 3},
            "sentToWordIds": {0: ids},
            "parToSentIds": {3: [0]},
            "parToWordIds": {3: ids},
        }

    return {
        "src": block(["was", "aware"]),
        "tgt": block(["savais", "bien"]),
        "align": {"srcToTgt": {}, "tgtToSrc": {}},
    }


class SelectiveReverseTest(unittest.TestCase):
    def test_batched_student_preserves_order_padding_truncation_and_reverse_links(self):
        model = Mock(spec=WordPairStudent)
        vocab = {word: i for i, word in enumerate(["[UNK]", *map(str, range(14))])}
        tokenizer = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
        fast = PreTrainedTokenizerFast(tokenizer_object=tokenizer, unk_token="[UNK]")
        aligner = BinaryAlign(model, SimpleNamespace(tokenizer=fast, max_length=512))
        pairs = [(list(map(str, range(i, i + 1 + i % 4))), list(map(str, range(i, i + 3))))
                 for i in reversed(range(11))]

        def score_batch(sources, targets):
            # Return up to three visible words on each side to exercise grid padding.
            h = min(3, max(map(len, sources)))
            w = min(3, max(map(len, targets)))
            scores = torch.zeros(len(sources), h, w)
            valid = torch.zeros_like(scores, dtype=torch.bool)
            for b, (source, target) in enumerate(zip(sources, targets)):
                for i, left in enumerate(source[:h]):
                    for j, right in enumerate(target[:w]):
                        scores[b, i, j] = 3 if int(left) == int(right) + 1 else -3
                        valid[b, i, j] = True
            return scores, valid

        model.side_effect = score_batch
        with patch("binaryalign.inference.align.encode_pairs",
                   side_effect=lambda tokenizer, src, tgt, device: (src, tgt)):
            for reverse in (False, True):
                expected = []
                for src, tgt in pairs:
                    if reverse:
                        expected.append(aligner.reader_sentence_links(src, tgt, 0.7))
                    else:
                        expected.append((*aligner.align_sentence_pair(src, tgt, 0.7), {}))
                model.reset_mock()
                self.assertEqual(list(aligner._page_links(pairs, 0.7, reverse)), expected)
                sizes = [len(call.args[0]) for call in model.call_args_list]
                self.assertEqual(sizes[:2], [8, 3])
                self.assertEqual(len(sizes), 4 if reverse else 2)
                self.assertLessEqual(max(sizes), 8)

    def test_reverse_queries_only_blanks_and_retains_below_cutoff_ranks(self):
        aligner = BinaryAlign(None, None)
        forward = np.array(
            [[0.003, 0.001, 0.002], [0.1, 0.3, -np.inf], [0.01, 0.002, 0.022]]
        )
        reverse = np.array([[0.001, 0.2, 0.025]])
        with patch.object(
            aligner, "word_scores", side_effect=[forward, reverse]
        ) as score:
            # Only target 2 is blank. The evidence is ranked separately for each source.
            src, tgt, candidates = aligner.reader_sentence_links(
                ["a", "b", "c"], ["x", "y", "z"], 0.025
            )
        self.assertEqual(score.call_args.args, (["x", "y", "z"], ["a", "b", "c"], [2]))
        self.assertEqual(src, {1: [0, 1]})
        self.assertEqual(tgt, {0: [1], 1: [1]})
        self.assertEqual(candidates, {2: {1: False, 2: True}})

    def test_no_second_pass_when_every_target_has_links(self):
        aligner = BinaryAlign(None, None)
        with patch.object(
            aligner, "word_scores", return_value=np.ones((1, 1))
        ) as score:
            self.assertEqual(aligner.reader_sentence_links(["a"], ["b"], 0.025)[2], {})
        score.assert_called_once()

    def test_dictionary_and_rank_gates_mirror_only_accepted_links(self):
        result = AlignResponse.model_validate(page())
        result.align.src_to_tgt[1] = [0]
        result.align.tgt_to_src[0] = [1]
        candidates = {0: {0: True}, 1: {0: False, 1: True}}
        for phrases, expected in ((set(), [1]), ({1}, [0, 1])):
            with (
                self.subTest(phrases=phrases),
                patch("api.services.aligner.verb_phrases"),
                patch("api.services.aligner.get_segmenter"),
                patch("api.services.aligner.reader_phrase_words", return_value=phrases),
            ):
                output = result.model_copy(deep=True)
                apply_selective_reverse(output, candidates, "fr")
                self.assertEqual(output.align.tgt_to_src, {0: [1], 1: expected})
                self.assertEqual(
                    output.align.src_to_tgt,
                    {1: [0, 1], **({0: [1]} if phrases else {})},
                )

    @patch("api.services.aligner.ALIGN_BACKEND", "local")
    def test_local_alignment_skips_modal_and_applies_reader_links(self):
        from api.schemas.align import ModelAlignment

        req = AlignRequest(paragraphs=[], src_lang="en", tgt_lang="fr")
        model = ModelAlignment.model_validate(dict(page(), reverse_candidates={0: {1: True}}))
        with (
            patch("api.services.binaryalign_model.align_locally", return_value=model) as local,
            patch("api.services.aligner.modal.Cls.from_name") as lookup,
        ):
            result = align_reader(req)
        local.assert_called_once_with(req)
        lookup.assert_not_called()
        self.assertEqual(result.align.tgt_to_src, {0: [1]})
        self.assertEqual(result.reader_alignment_version, 2)

    @patch("api.services.aligner.ALIGN_BACKEND", "modal")
    def test_modal_contract_accepts_new_and_old_worker_outputs(self):
        req = AlignRequest(paragraphs=[], src_lang="en", tgt_lang="fr")
        with patch("api.services.aligner.modal.Cls.from_name") as lookup:
            remote = lookup.return_value.return_value.align.remote
            payload = page()
            remote.return_value = dict(
                payload, reverse_candidates={"0": {"1": True}}
            )
            result = align_reader(req)
            lookup.assert_called_once_with("babeling-align-student-t4", "AlignService")
            remote.assert_called_once_with(req.model_dump())
            self.assertEqual(result.align.tgt_to_src, {0: [1]})
            self.assertEqual(result.reader_alignment_version, 2)
            self.assertEqual(result.align.src_to_tgt, {1: [0]})
            self.assertNotIn("reverse_candidates", result.model_dump())
            remote.return_value = payload
            self.assertEqual(align_reader(req).reader_alignment_version, 0)

    def test_version_one_savais_links_work_both_ways_without_inference(self):
        for forward, inverse, version in (
            ("srcToTgt", "tgtToSrc", "readerAlignmentVersion"),
            ("src_to_tgt", "tgt_to_src", "reader_alignment_version"),
        ):
            original = page()
            original[version] = 1
            original["align"] = {forward: {"1": [1]}, inverse: {"0": [0, 1], "1": [1]}}
            before = deepcopy(original)
            with (
                self.subTest(version=version),
                patch("api.services.aligner.align_reader") as infer,
            ):
                read = saved_reader_alignment(original, "en", "fr")
                self.assertEqual(read["align"][forward], {0: [0], 1: [0, 1]})
                self.assertEqual(read["align"][inverse], {0: [0, 1], 1: [1]})
                self.assertEqual(read[version], 2)
                self.assertEqual(upgrade_saved_alignment(original, "en", "fr"), read)
                self.assertIs(saved_reader_alignment(read, "en", "fr"), read)
                self.assertEqual(original, before)
                infer.assert_not_called()

    def test_saved_refresh_preserves_ids_existing_links_and_future_versions(self):
        original = page()
        original["align"]["tgtToSrc"] = {"1": [0]}
        updated = AlignResponse.model_validate(page())
        updated.reader_alignment_version = 2
        updated.align.tgt_to_src = {0: [0, 1], 1: [1]}
        with patch("api.services.aligner.align_reader", return_value=updated) as infer:
            saved = upgrade_saved_alignment(original, "en", "fr")
            self.assertEqual(saved["align"]["tgtToSrc"], {0: [0, 1], 1: [0]})
            self.assertEqual(saved["align"]["srcToTgt"], {0: [0, 1], 1: [0]})
            self.assertIs(saved["tgt"], original["tgt"])
            self.assertIs(upgrade_saved_alignment(saved, "en", "fr"), saved)
            self.assertEqual(infer.call_count, 1)
            stale = deepcopy(original)
            stale["tgt"]["words"].reverse()
            self.assertIs(upgrade_saved_alignment(stale, "en", "fr"), stale)
            infer.side_effect = OSError("offline")
            self.assertIs(upgrade_saved_alignment(original, "en", "fr"), original)
