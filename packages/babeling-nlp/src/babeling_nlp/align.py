import os
from pathlib import Path
from binaryalign.inference.reader import load_bundle
import torch

from binaryalign.tokenization import BinaryAlignTokenizer, Segmenter
from binaryalign.models import BinaryAlignModel, BinaryAlignClassifier, load_backbone
from binaryalign.models.student import WordPairStudent, checkpoint_backbone
from binaryalign.inference import BinaryAlign, AlignmentData
from binaryalign.inference.student_windows import STUDENT_MAX_SUBWORDS
from babeling_nlp.schemas.align import AlignedParagraph


class Aligner:
    """Load a BinaryAlign checkpoint and align presegmented reader passages."""

    def __init__(self, model_name: str, ckpt_path: str, *, reader_mode: str | None = None):
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        tokenizer = BinaryAlignTokenizer(model_name)
        # Restore on CPU first so a GPU-trained checkpoint also loads on a CPU host.
        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True, mmap=True)
        if ckpt.get("architecture") == "word_pair_student":
            tokenizer.max_length = STUDENT_MAX_SUBWORDS
            backbone = checkpoint_backbone(model_name, tokenizer.vocab_size)
            model = WordPairStudent(backbone, ckpt["projection_dim"])
            self.reader_threshold = float(ckpt["threshold"])
        else:
            backbone = load_backbone(model_name, tokenizer.vocab_size)
            classifier = BinaryAlignClassifier(backbone.config.hidden_size)
            model = BinaryAlignModel(backbone, classifier)
            self.reader_threshold = 0.025

        model.load_state_dict(ckpt["model"])
        model.to(device)
        model.eval()

        self.binaryalign = BinaryAlign(model, tokenizer, student_threshold=self.reader_threshold)

        mode = reader_mode if reader_mode is not None else os.getenv("BINARYALIGN_READER_MODEL", "student")
        if mode == "pilot-06":
            if not isinstance(model, WordPairStudent):
                raise ValueError("Pilot 06 requires the word-pair student")
            folder = os.getenv("BINARYALIGN_READER_DIR", Path(ckpt_path).parent.parent / "pilot-06")
            self.binaryalign.reader = load_bundle(folder, ckpt["model"])
        elif mode != "student":
            raise ValueError(f"Unknown reader model {mode}")

    def align(
        self, 
        paragraphs: list[AlignedParagraph], 
        src_segmenter: Segmenter,
        tgt_segmenter: Segmenter,
        threshold: float = 0.5,
        selective_reverse: bool = False,
        student_blocks: bool = False,
    ) -> AlignmentData:
        """Keep the caller's sentence pairs and return links on page-wide word indices."""
        return self.binaryalign.align_segmented_pair(
            paragraphs=paragraphs,
            src_segmenter=src_segmenter,
            tgt_segmenter=tgt_segmenter, 
            threshold=threshold,
            selective_reverse=selective_reverse,
            student_blocks=student_blocks,
        )
