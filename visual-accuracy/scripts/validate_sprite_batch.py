"""Validate several sprite sheets with individual Visual Profiles."""

import argparse
import sys
from collections import Counter

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import InputError, main
from validate_sprite import check as check_sprite
from validate_sprite import parser as sprite_parser


def check_item(image, profile_path, sprite_flags):
    try:
        result = check_sprite(sprite_flags.parse_args([image, f"--profile={profile_path}"]))
    except (InputError, OSError, UnicodeError, RecursionError) as error:
        return {
            "image": image,
            "profile_path": profile_path,
            "status": "ERROR",
            "ok": False,
            "error": str(error),
        }
    return {
        **result,
        "profile_path": profile_path,
        "status": "PASSED" if result["ok"] else "FAILED",
    }


def check(args):
    sprite_flags = sprite_parser()
    items = [check_item(image, profile, sprite_flags) for image, profile in args.item]
    counts = Counter(item["status"] for item in items)
    return {
        "ok": counts["PASSED"] == len(items),
        "summary": {
            "total": len(items),
            "passed": counts["PASSED"],
            "failed": counts["FAILED"],
            "errors": counts["ERROR"],
        },
        "items": items,
    }


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument(
        "--item", action="append", nargs=2, metavar=("IMAGE", "PROFILE"), required=True,
        help="Image path and its Visual Profile JSON path. Repeat for each image.",
    )
    return flags


if __name__ == "__main__":
    main(check, parser())
