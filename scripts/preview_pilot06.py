"""Score a local AlignRequest JSON without calling Modal, translation or storage."""

import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for folder in (
    "packages/binaryalign/src",
    "packages/babeling-nlp/src",
    "services/api/src",
):
    sys.path.insert(0, str(root / folder))
os.environ["BABELING_ALIGN_BACKEND"] = "local"
os.environ["BINARYALIGN_READER_MODEL"] = "pilot-06"
os.environ["BINARYALIGN_CKPT_PATH"] = str(
    root / "artifacts/binaryalign/distilled-expanded/student-epoch-3.ckpt"
)
os.environ["BINARYALIGN_READER_DIR"] = str(root / "artifacts/binaryalign/pilot-06")


def main():
    from api.schemas.align import AlignRequest
    from api.services.aligner import align_reader, PILOT_ALIGNMENT_VERSION

    req = AlignRequest.model_validate_json(sys.stdin.buffer.read())
    result = align_reader(req)
    if result.reader_alignment_version != PILOT_ALIGNMENT_VERSION:
        raise ValueError("Expected Pilot 06 output")
    sys.stdout.buffer.write(
        result.model_dump_json(by_alias=True).encode("utf-8") + b"\n"
    )


if __name__ == "__main__":
    main()
