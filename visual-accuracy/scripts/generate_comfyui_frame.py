"""Generate one local ComfyUI frame and emit its technical assessment."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from urllib.error import HTTPError

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import InputError, positive_int
from comfyui_client import ComfyClient, ComfyError, MAX_IMAGE_BYTES
from comfyui_workflow import read_workflow, workflow_parameters
from raster import load_raster
from sprite_frame_profile import prepare_frame_profile


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument("--server", default="http://127.0.0.1:8188")
    flags.add_argument("--workflow", type=Path, required=True)
    flags.add_argument("--bindings", type=Path, required=True)
    flags.add_argument("--pose", type=Path, required=True)
    flags.add_argument("--design-reference", type=Path)
    flags.add_argument("--profile", type=Path, required=True)
    flags.add_argument("--direction", required=True)
    flags.add_argument("--phase", type=positive_int, required=True)
    flags.add_argument("--output-dir", type=Path, required=True)
    flags.add_argument("--timeout", type=positive_int, default=600)
    return flags


def file_record(path, content):
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(content).hexdigest()}


def write_json(path, document):
    content = json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with path.open("x", encoding="utf-8") as target:
        target.write(content)


def read_image(path):
    with path.open("rb") as stream:
        content = stream.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise InputError(f"Input image is too large: {path}")
    metadata, _ = load_raster(path)
    if metadata["frame_count"] != 1 or metadata["format"] not in ("PNG", "JPEG"):
        raise InputError(f"Input must be a single PNG or JPEG: {path}")
    if metadata["sha256"] != hashlib.sha256(content).hexdigest():
        raise InputError(f"Input image changed while it was being read: {path}")
    return content, ".png" if metadata["format"] == "PNG" else ".jpg"


def receive_frame(client, descriptor, folder, target):
    content = client.download(descriptor)
    with TemporaryDirectory(dir=folder) as scratch:
        incoming = Path(scratch) / "incoming.png"
        incoming.write_bytes(content)
        try:
            metadata, raster = load_raster(incoming)
        except InputError as error:
            raise ComfyError("INVALID_OUTPUT", str(error)) from error
    if metadata["format"] != "PNG":
        raise ComfyError("INVALID_OUTPUT", "The designated output is not a PNG")
    output = folder / "candidate.png"
    with output.open("xb") as stream:
        stream.write(content)
    return str(output), target.check(metadata, raster)


def execute(args, folder, report):
    client = ComfyClient(args.server, args.timeout)
    workflow = read_workflow(args.workflow, args.bindings, args.design_reference is not None)
    target = prepare_frame_profile(args.profile, args.direction, args.phase)
    report.update(profile_id=target.profile["id"], reference=target.reference_info)
    target.reference_cell.save(folder / "approved-frame.png")
    report["visual_reference"] = str(folder / "approved-frame.png")
    pose = read_image(args.pose)
    design = read_image(args.design_reference) if args.design_reference else None
    report["pose"] = file_record(args.pose, pose[0])
    if design:
        report["design_reference"] = file_record(args.design_reference, design[0])
    report["stage"] = "upload"
    graph = workflow.bind(client.upload(*pose), client.upload(*design) if design else None)
    effective_workflow = folder / "effective-workflow.json"
    write_json(effective_workflow, graph)
    report.update(effective_workflow=str(effective_workflow), parameters=workflow_parameters(graph), stage="submit")
    prompt_id, deadline = client.start(graph)
    report.update(prompt_id=prompt_id, stage="execute")
    descriptor = client.result(prompt_id, workflow.output_node, deadline)
    report.update(stage="download", result=descriptor)
    report["candidate"], report["technical"] = receive_frame(client, descriptor, folder, target)
    report.update(stage="completed",
                  status="AWAITING_REVIEW" if report["technical"]["ok"] else "TECHNICAL_FAILED")


def run(args):
    started = time.monotonic()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="comfyui-frame-", dir=args.output_dir.resolve()))
    report = {
        "provider": "ComfyUI", "server": args.server, "profile_path": str(args.profile.resolve()),
        "workflow": str(args.workflow.resolve()), "direction": args.direction, "phase": args.phase,
        "status": "ERROR", "stage": "prepare", "prompt_id": None, "candidate": None,
        "technical": None, "visual_review": "NOT_VERIFIED", "report_path": str(folder / "run.json"),
    }
    try:
        execute(args, folder, report)
    except ComfyError as error:
        report["error"] = {"code": error.code, "message": str(error), "details": error.details}
    except (OSError, ValueError, RecursionError) as error:
        message = f"ComfyUI returned HTTP {error.code}" if isinstance(error, HTTPError) else str(error)
        report["error"] = {"code": "INPUT_ERROR" if report["stage"] == "prepare" else "RUN_ERROR",
                           "message": message}
    report["duration_ms"] = round((time.monotonic() - started) * 1000)
    write_json(folder / "run.json", report)
    return report


def main():
    try:
        report = run(parser().parse_args())
    except OSError as error:
        print(json.dumps({"status": "ERROR", "error": str(error)}))
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return {"AWAITING_REVIEW": 0, "TECHNICAL_FAILED": 1, "ERROR": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
