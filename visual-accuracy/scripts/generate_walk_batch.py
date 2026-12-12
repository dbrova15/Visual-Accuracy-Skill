"""Згенерувати пакет кадрів ходьби та перевірити окремі атласи-кандидати."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from tempfile import mkdtemp

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import InputError, parse_json, positive_int
from generate_comfyui_frame import run as generate_frame, write_json
from raster import load_raster
from sprite_profile import integer, mapping, string
from validate_sprite_for_import import check_sprite_for_import, file_sha256


def path_in_manifest(item, key, parent):
    return parent / string(item.get(key), key)


def frame_inputs(item, args, folder):
    parent = args.manifest.absolute().parent
    return argparse.Namespace(
        server=args.server, timeout=args.timeout, output_dir=folder,
        workflow=path_in_manifest(item, "workflow", parent),
        bindings=path_in_manifest(item, "bindings", parent),
        pose=path_in_manifest(item, "pose", parent),
        design_reference=path_in_manifest(item, "design_reference", parent) if "design_reference" in item else None,
        profile=path_in_manifest(item, "profile", parent),
        direction=string(item.get("direction"), "direction"), phase=integer(item.get("phase"), "phase"),
        control=None, reference=None, animal_reference=None, species=None,
    )


def assemble_atlas(generation, output):
    reference = generation["reference"]
    _, atlas = load_raster(Path(reference["path"]))
    if hashlib.sha256(atlas.tobytes()).hexdigest() != reference["rgba_sha256"]:
        raise InputError("Затверджений атлас змінився під час генерації.")
    metadata, frame = load_raster(Path(generation["candidate"]))
    if metadata["sha256"] != generation["technical"]["metadata"]["sha256"]:
        raise InputError("Згенерований кадр змінився після технічної перевірки.")
    atlas.paste(frame, tuple(reference["origin_px"]))
    with output.open("xb") as stream:
        atlas.save(stream, format="PNG")


def run_item(item, index, args, batch_dir, seen):
    result = {"index": index, "id": None, "status": "ERROR", "generation": None,
              "candidate": None, "validation": None, "issues": []}
    try:
        item = mapping(item, "batch item")
        identifier = string(item.get("id"), "id")
        result["id"] = identifier
        if identifier in seen:
            raise InputError(f"Повторний ідентифікатор задачі: {identifier}")
        seen.add(identifier)
        folder = batch_dir / f"item-{index:03d}"
        inputs = frame_inputs(item, args, folder)
        profile_sha256 = file_sha256(inputs.profile)
        generation = generate_frame(inputs)
        result["generation"] = {key: generation[key] for key in ("status", "report_path", "prompt_id")}
        if generation["status"] != "AWAITING_REVIEW":
            result["status"] = generation["status"]
            if "error" in generation:
                result["issues"].append(generation["error"])
            else:
                result["issues"] = [{"code": "TECHNICAL_FAILED", "message": message}
                                    for message in generation["technical"]["issues"]]
            return result
        if file_sha256(inputs.profile) != profile_sha256:
            raise InputError("Visual Profile змінився під час генерації.")
        candidate = folder / "candidate-atlas.png"
        assemble_atlas(generation, candidate)
        result["candidate"] = str(candidate)
        validation = check_sprite_for_import(candidate, inputs.profile, args.history_dir)
        result["validation"] = {key: validation[key] for key in ("status", "admitted", "run_id", "history_path")}
        if validation["profile"]["sha256"] != profile_sha256:
            raise InputError("Visual Profile змінився перед перевіркою кандидата.")
        result["status"] = validation["status"]
        result["issues"] = validation["issues"]
    except (InputError, OSError, UnicodeError, RecursionError) as error:
        result["issues"].append({"code": "ITEM_ERROR", "message": str(error)})
    return result


def run(args):
    data = mapping(parse_json(args.manifest.read_text(encoding="utf-8-sig")), "batch manifest")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        raise InputError("Пакет має містити непорожній масив items.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="walk-batch-", dir=args.output_dir.resolve()))
    seen = set()
    results = [run_item(item, index, args, folder, seen) for index, item in enumerate(items, start=1)]
    counts = Counter(item["status"] for item in results)
    report_path = folder / "batch.json"
    status = "ERROR" if counts["ERROR"] else "PASSED" if counts["PASSED"] == len(results) else "FAILED"
    report = {"status": status, "summary": {"total": len(results), "by_status": dict(counts)},
              "report_path": str(report_path), "items": results}
    write_json(report_path, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--server", default="http://127.0.0.1:8188")
    parser.add_argument("--timeout", type=positive_int, default=600)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--history-dir", type=Path, required=True)
    try:
        report = run(parser.parse_args())
    except (InputError, OSError, UnicodeError, RecursionError) as error:
        report = {"status": "ERROR", "error": str(error)}
    print(json.dumps(report, indent=2, allow_nan=False))
    return {"PASSED": 0, "FAILED": 1, "ERROR": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
