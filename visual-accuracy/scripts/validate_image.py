"""Validate encoded raster properties without modifying the file."""

import argparse
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import main, positive_int
from raster import ALPHA_POLICIES, alpha_issue, load_raster

FORMAT_ALIASES = {"JPG": "JPEG", "TIF": "TIFF"}


def check(args):
    metadata, _ = load_raster(args.image)
    actual_width, actual_height = metadata["size_px"]
    issues = []
    if args.format:
        formats = {FORMAT_ALIASES.get(value.upper(), value.upper()) for value in args.format}
        if metadata["format"] not in formats:
            issues.append(f"Unexpected format {metadata['format']}; expected {', '.join(sorted(formats))}")
    if args.width is not None and actual_width != args.width:
        issues.append(f"Width is {actual_width}px; expected {args.width}px")
    if args.height is not None and actual_height != args.height:
        issues.append(f"Height is {actual_height}px; expected {args.height}px")
    if args.frames is not None and metadata["frame_count"] != args.frames:
        issues.append(f"Frame count is {metadata['frame_count']}; expected {args.frames}")
    issue = alpha_issue(metadata, args.alpha)
    if issue:
        issues.append(issue)
    return {"ok": not issues, "image": str(args.image), "metadata": metadata, "issues": issues}


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument("image", type=Path)
    flags.add_argument("--format", action="append", help="Allowed decoded format, repeatable")
    flags.add_argument("--width", type=positive_int)
    flags.add_argument("--height", type=positive_int)
    flags.add_argument("--frames", type=positive_int, help="Number of encoded image frames")
    flags.add_argument("--alpha", choices=ALPHA_POLICIES, default="any")
    return flags


if __name__ == "__main__":
    main(check, parser())
