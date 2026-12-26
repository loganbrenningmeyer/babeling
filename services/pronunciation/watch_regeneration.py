#!/usr/bin/env python3
"""Read-only progress dashboard for single-pass regeneration."""
import argparse

from prepare import default
from watch import snapshot, watch

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.set_defaults(folder=default.parent / "audio-sentence-24")
    parser.add_argument("--detail", action="store_true", help="Show language and book progress")
    watch(parser, snapshot, 10)
