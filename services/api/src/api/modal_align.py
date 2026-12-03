"""Private Modal CPU worker for reader alignment."""
import os
from pathlib import Path

import modal

from api.modal_worker import ALIGN_APP

app = modal.App(ALIGN_APP)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("torch==2.8.0", index_url="https://download.pytorch.org/whl/cpu")
    .pip_install(
        "transformers==4.57.3", "sentencepiece", "protobuf", "numpy<2",
        "spacy==3.8.0", "pydantic>=2", "click>=8,<9",
        *(f"https://github.com/explosion/spacy-models/releases/download/{model}-3.8.0/{model}-3.8.0-py3-none-any.whl"
          for model in ("en_core_web_sm", "fr_core_news_sm", "es_core_news_sm", "it_core_news_sm", "de_core_news_sm")),
    )
    .run_commands(
        "python -c \"import spacy; from transformers import AutoModel, AutoTokenizer; "
        "name='microsoft/mdeberta-v3-base'; "
        "AutoTokenizer.from_pretrained(name).save_pretrained('/backbone'); "
        "AutoModel.from_pretrained(name, use_safetensors=True).save_pretrained('/backbone')\""
    )
    .env({"PYTHONPATH": "/app/packages/babeling-nlp/src:/app/packages/binaryalign/src:/app/services/api/src"})
)

if modal.is_local():
    root = Path(__file__).resolve().parents[4]
    checkpoint = Path(os.environ.get(
        "BINARYALIGN_CKPT_PATH",
        root / "artifacts/binaryalign/en-all/model-pretrain-step50000.ckpt",
    ))
    for directory in ("packages/babeling-nlp/src", "packages/binaryalign/src", "services/api/src"):
        image = image.add_local_dir(root / directory, remote_path=f"/app/{directory}")
    image = image.add_local_file(checkpoint, remote_path="/model/align.ckpt")


@app.cls(cpu=8, memory=8192, image=image, scaledown_window=10)
class AlignService:
    @modal.enter()
    def load(self):
        from babeling_nlp.align import Aligner

        self.aligner = Aligner(model_name="/backbone", ckpt_path="/model/align.ckpt")

    @modal.method()
    def align(self, payload: dict) -> dict:
        from api.schemas.align import AlignRequest, ModelAlignment
        from api.services.segmenter import get_segmenter

        req = AlignRequest.model_validate(payload)
        result = self.aligner.align(
            paragraphs=req.paragraphs,
            src_segmenter=get_segmenter(req.src_lang),
            tgt_segmenter=get_segmenter(req.tgt_lang),
            threshold=0.025,
            selective_reverse=req.selective_reverse,
        )
        return ModelAlignment.model_validate(result, from_attributes=True).model_dump()
