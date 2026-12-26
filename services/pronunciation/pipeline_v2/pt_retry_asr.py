"""Independent full-clip and final-10-second checks for the Portuguese trial."""

import sys
from pathlib import Path

import torch
import whisper


def screen(folder):
    torch.set_num_threads(4)
    model = whisper.load_model(
        str(Path.home() / ".cache/whisper/small.pt"), device="cpu"
    )
    for receipt in sorted(folder.glob("*.json")):
        samples = whisper.load_audio(str(receipt.with_suffix(".wav")))
        for suffix, signal in ((".txt", samples), (".end", samples[-160000:])):
            dest = receipt.with_suffix(suffix)
            if not dest.exists():
                result = model.transcribe(
                    signal,
                    language="pt",
                    fp16=False,
                    temperature=0,
                    condition_on_previous_text=False,
                )
                dest.write_text(result["text"].strip())
            print(receipt.stem[:6], suffix, dest.read_text()[-86:])


if __name__ == "__main__":
    screen(Path(sys.argv[1]) / "pt-1280")
