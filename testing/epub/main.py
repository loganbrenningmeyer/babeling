"""Manual EPUB fixture harness with paths relative to the repository root."""

from __future__ import annotations

from pathlib import Path
import re

from .parser import EpubParser
from .document import EpubDocument


def main():
    epub_name = "the-brothers-karamazov"
    epub_path = Path(f"testing/epub/{epub_name}.epub")  # change as needed

    parser = EpubParser()
    doc = parser.build_document(epub_path=epub_path)

    out_path = f"testing/epub/{epub_name}/pages.txt"

    doc.save_pages(out_path)


if __name__ == "__main__":
    main()
