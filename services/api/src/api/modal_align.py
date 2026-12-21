"""Private Modal T4 worker for reader alignment."""
import os
from pathlib import Path

import modal

from api.languages_generated import SPACY_MODELS
from api.modal_worker import ALIGN_APP

app = modal.App(ALIGN_APP)

image = (
    modal.Image.from_registry("pytorch/pytorch:2.8.0-cuda12.8-cudnn9-runtime")
    .pip_install(
        "transformers==4.57.3", "sentencepiece", "protobuf", "numpy<2",
        "SudachiPy==0.7.0", "SudachiDict-core==20261015",
        "spacy==3.8.0", "regex>=2024.11.6", "pydantic>=2", "click>=8,<9",
        *(f"https://github.com/explosion/spacy-models/releases/download/{model}-3.8.0/{model}-3.8.0-py3-none-any.whl"
          for model in SPACY_MODELS),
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
        root / "artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt",
    ))
    mode = os.getenv("BINARYALIGN_READER_MODEL", "student")
    if mode == "pilot-06":
        folder = Path(os.getenv("BINARYALIGN_READER_DIR", root / "artifacts/binaryalign/pilot-06"))
        image = image.env({"BINARYALIGN_READER_MODEL": mode, "BINARYALIGN_READER_DIR": "/model/pilot-06"})
        for name in ("manifest.json", "reader.pt"):
            image = image.add_local_file(folder / name, remote_path=f"/model/pilot-06/{name}")
    elif mode != "student":
        raise ValueError(f"Unknown reader model {mode}")
    for directory in ("packages/babeling-nlp/src", "packages/binaryalign/src", "services/api/src"):
        image = image.add_local_dir(root / directory, remote_path=f"/app/{directory}")
    image = image.add_local_file(checkpoint, remote_path="/model/align.ckpt")


@app.cls(gpu="T4", cpu=1, memory=8192, image=image, scaledown_window=10)
class AlignService:
    @modal.enter()
    def load(self):
        from babeling_nlp.align import Aligner

        import torch

        if not torch.cuda.is_available():
            raise RuntimeError("The Modal alignment worker requires CUDA")
        self.aligner = Aligner(model_name="/backbone", ckpt_path="/model/align.ckpt")

    @modal.method()
    def align(self, payload: dict) -> dict:
        from api.schemas.align import AlignRequest
        from api.services.binaryalign_model import score_page

        req = AlignRequest.model_validate(payload)
        return score_page(self.aligner, req).model_dump()
