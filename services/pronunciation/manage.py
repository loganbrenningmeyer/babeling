"""Set the maximum adaptive stage. Never launches or stops a group directly."""

import argparse
import os

from adaptive import STEPS
from prepare import default

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["scale"])
    parser.add_argument("limit", type=int, choices=STEPS)
    args = parser.parse_args()
    temp = default / f".scale-{os.getpid()}"
    temp.write_text(str(args.limit))
    temp.replace(default / "scale-limit")
    print(f"Audio First ceiling {args.limit}.")
