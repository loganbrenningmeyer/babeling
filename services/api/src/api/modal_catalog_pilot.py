"""Ephemeral batch job. No HTTP endpoint, bucket access or production routing."""
import modal

from api.modal_align import image
from api.modal_worker import ALIGN_APP, PILOT_CATALOG_GPUS

if ALIGN_APP != "babeling-align-pilot-06-251-t4":
    raise RuntimeError("Catalog worker requires Pilot 06 checkpoint 251")

app = modal.App("babeling-catalog-pilot-06-251")


@app.cls(image=image, gpu="T4", cpu=1, memory=8192, max_containers=PILOT_CATALOG_GPUS, scaledown_window=10)
class CatalogPilot:
    @modal.enter()
    def load(self):
        import torch
        from babeling_nlp.align import Aligner
        from binaryalign.inference.reader import READER_ID

        self.model = Aligner(model_name="/backbone", ckpt_path="/model/align.ckpt")
        if not torch.cuda.is_available() or self.model.binaryalign.reader is None:
            raise RuntimeError("Missing GPU or reader weights")
        self.identity = READER_ID

    @modal.method()
    def score(self, pairs: list):
        # Input is already segmented. Only the neural subword tokenizer should run.
        links = self.model.binaryalign._page_links(pairs, self.model.reader_threshold, False)
        return self.identity, [(forward, inverse) for forward, inverse, _ in links]
