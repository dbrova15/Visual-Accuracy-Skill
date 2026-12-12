"""Перевірити спрайт-лист перед імпортом і зберегти рішення в історії."""

import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import InputError
from raster import hash_stream
from sprite_check_history import record_identity, save_record
from sprite_comparison import compare_atlases
from sprite_comparison_config import comparison_settings
from sprite_profile import parse_profile, read_profile


DECISIONS = {"PASSED": "PASSED", "DIFFERENT": "FAILED", "UNVERIFIED": "UNVERIFIED", "ERROR": "ERROR"}
EXIT_CODES = {"PASSED": 0, "FAILED": 1, "UNVERIFIED": 1, "ERROR": 2}
SOURCES = ("candidate", "profile", "approved_atlas", "scale_reference")


def add_issue(record, code, message, source=None):
    record["issues"].append({"code": code, "message": message, "source": source})


def file_sha256(path):
    if not path.is_file():
        raise OSError(f"Потрібен доступний файл: {path}")
    with path.open("rb") as stream:
        return hash_stream(stream)


def snapshot(record, key, path, **attributes):
    source = {"path": str(path.absolute()), "sha256": None, **attributes}
    record[key] = source
    try:
        source["sha256"] = file_sha256(path)
    except OSError as error:
        add_issue(record, "INPUT_ERROR", str(error), key)


def collect_inputs(record, candidate, profile_path):
    snapshot(record, "candidate", candidate)
    snapshot(record, "profile", profile_path, id=None)
    if record["profile"]["sha256"] is None:
        return
    try:
        data = read_profile(profile_path)
        profile = parse_profile(data, profile_path)
        record["profile"]["id"] = profile["id"]
        snapshot(record, "scale_reference", profile["reference"]["path"])
        settings = comparison_settings(data["sprite_sheet"], profile_path, profile["grid"])
    except (InputError, OSError, UnicodeError, RecursionError) as error:
        add_issue(record, "INPUT_ERROR", str(error), "profile")
        return
    if settings is not None:
        snapshot(record, "approved_atlas", settings["reference_path"],
                 expected_rgba_sha256=settings["rgba_sha256"], actual_rgba_sha256=None,
                 status="UNVERIFIED")


def verify_inputs(record):
    for key in SOURCES:
        source = record[key]
        if source is None or source["sha256"] is None:
            continue
        try:
            actual = file_sha256(Path(source["path"]))
        except OSError as error:
            add_issue(record, "INPUT_CHANGED", str(error), key)
        else:
            if actual != source["sha256"]:
                add_issue(record, "INPUT_CHANGED", "Файл змінився під час перевірки.", key)


def decision(record, comparison):
    if record["issues"]:
        return "ERROR"
    status = comparison["status"]
    if status != "PASSED":
        finding = next(item for item in comparison["findings"] if item["status"] == status)
        add_issue(record, finding["code"], finding["message"], "comparison")
        return DECISIONS[status]
    checks = comparison["profile_checks"]
    grid = comparison["grid"]
    if (any(checks[key] != "VERIFIED" for key in ("direction_order", "pivot", "scale"))
            or comparison["reference"]["status"] != "VERIFIED"
            or comparison["summary"]["passed"] != grid["rows"] * grid["columns"]):
        add_issue(record, "EVIDENCE_UNVERIFIED", "Бракує обов’язкового підтвердження для допуску.")
        return "UNVERIFIED"
    return "PASSED"


def check_sprite_for_import(candidate, profile, history_dir):
    record = {**record_identity(), **dict.fromkeys(SOURCES), "status": "ERROR", "admitted": False,
              "history_path": None, "issues": [], "comparison": None}
    collect_inputs(record, candidate, profile)
    if not record["issues"]:
        comparison = compare_atlases(candidate, profile)
        record["comparison"] = comparison
        atlas = record["approved_atlas"]
        if atlas is not None:
            reference = comparison["reference"]
            atlas.update(status=reference["status"], actual_rgba_sha256=reference.get("actual_rgba_sha256"))
        verify_inputs(record)
        record["status"] = decision(record, comparison)
    try:
        return save_record(history_dir, record)
    except OSError as error:
        add_issue(record, "HISTORY_WRITE_FAILED", str(error), "history")
        record["status"] = "ERROR"
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Спрайт-лист кандидата")
    parser.add_argument("--profile", type=Path, required=True, help="Visual Profile у форматі JSON")
    parser.add_argument("--history-dir", type=Path, required=True, help="Каталог історії перевірок")
    args = parser.parse_args()
    record = check_sprite_for_import(args.image, args.profile, args.history_dir)
    print(json.dumps(record, indent=2, allow_nan=False))
    return EXIT_CODES[record["status"]]


if __name__ == "__main__":
    sys.exit(main())
