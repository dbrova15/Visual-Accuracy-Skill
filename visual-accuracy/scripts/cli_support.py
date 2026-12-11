"""Shared input and JSON output conventions for the read-only CLIs."""

import argparse
import json
import math
import sys


class InputError(ValueError):
    """The requested check cannot be performed with these inputs."""


def reject_constant(token):
    raise InputError(f"Invalid JSON number: {token}")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_json(text):
    try:
        return json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except json.JSONDecodeError as error:
        raise InputError(f"Invalid JSON: {error}") from error


def nonnegative_int(value):
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected an integer") from error
    if parsed < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return parsed


def positive_int(value):
    parsed = nonnegative_int(value)
    if parsed == 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return parsed


def alpha_cutoff(value):
    parsed = positive_int(value)
    if parsed > 255:
        raise argparse.ArgumentTypeError("expected an integer from 1 to 255")
    return parsed


def nonnegative_number(value):
    try:
        parsed = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected a number") from error
    if not math.isfinite(parsed) or parsed < 0:
        raise argparse.ArgumentTypeError("expected a finite nonnegative number")
    return parsed


def finish(check, args):
    try:
        result = check(args)
    except (InputError, OSError, UnicodeError, RecursionError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, indent=2))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["ok"] else 1


def main(check, parser):
    sys.exit(finish(check, parser.parse_args()))
