"""Compare a sprite sheet with the approved atlas in its Visual Profile."""

import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from sprite_comparison import compare_atlases

EXIT_CODES = {"PASSED": 0, "DIFFERENT": 1, "UNVERIFIED": 1, "ERROR": 2}


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument("image", type=Path, help="Candidate sprite sheet")
    flags.add_argument("--profile", type=Path, required=True, help="Visual Profile JSON file")
    return flags


def main():
    args = parser().parse_args()
    report = compare_atlases(args.image, args.profile)
    print(json.dumps(report, indent=2, allow_nan=False))
    return EXIT_CODES[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
