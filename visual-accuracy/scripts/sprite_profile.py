"""Read an opt-in Visual Profile and check atlas layout evidence and scale."""

import hashlib
import re

from cli_support import InputError, parse_json
from raster import ALPHA_POLICIES, alpha_issue, foreground_mask, load_raster

SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


def mapping(value, name):
    if not isinstance(value, dict):
        raise InputError(f"{name} must be an object")
    return value


def integer(value, name, minimum=1):
    if type(value) is not int or value < minimum:
        raise InputError(f"{name} must be an integer >= {minimum}")
    return value


def string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{name} must be a nonempty string")
    return value


def direction_list(value, name):
    if not isinstance(value, list) or not value:
        raise InputError(f"{name} must be a nonempty list of direction names")
    names = [string(item, name) for item in value]
    if len(names) != len(set(names)):
        raise InputError(f"{name} must contain unique direction names")
    return names


def cell_pivot(value, cell_size, name):
    if not isinstance(value, list) or len(value) != 2:
        raise InputError(f"{name} must contain an X and a Y coordinate in pixels")
    for coordinate, extent in zip(value, cell_size):
        if type(coordinate) is not int or not 0 <= coordinate < extent:
            raise InputError(f"{name} must be an integer point inside its cell")
    return value


def reviewed_rows(value, directions, cell_size):
    evidence_by_hash = {}
    for direction, record in mapping(value, "reviewed_rows").items():
        if direction not in directions:
            raise InputError(f"Unexpected direction in reviewed_rows: {direction}")
        record = mapping(record, f"reviewed_rows.{direction}")
        digest = record.get("rgba_sha256")
        if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
            raise InputError(f"reviewed_rows.{direction}.rgba_sha256 must be a lowercase SHA-256")
        if digest in evidence_by_hash:
            raise InputError("Reviewed rows must have distinct rgba_sha256 values")
        pivot = cell_pivot(record.get("pivot_px"), cell_size, f"reviewed_rows.{direction}.pivot_px")
        evidence_by_hash[digest] = (direction, pivot)
    return evidence_by_hash


def read_profile(path):
    return mapping(parse_json(path.read_text(encoding="utf-8-sig")), "Visual Profile")


def load_profile(path):
    return parse_profile(read_profile(path), path)


def parse_profile(data, path):
    technical = mapping(data.get("technical"), "technical")
    sheet = mapping(data.get("sprite_sheet"), "sprite_sheet")
    scale = mapping(sheet.get("scale"), "sprite_sheet.scale")
    reference = mapping(scale.get("reference"), "sprite_sheet.scale.reference")
    width = integer(technical.get("width_px"), "technical.width_px")
    height = integer(technical.get("height_px"), "technical.height_px")
    alpha = technical.get("alpha")
    if alpha not in ALPHA_POLICIES:
        raise InputError("technical.alpha must be an accepted alpha policy")
    directions = direction_list(sheet.get("row_directions"), "sprite_sheet.row_directions")
    columns = integer(sheet.get("columns"), "sprite_sheet.columns")
    cutoff = integer(sheet.get("alpha_cutoff"), "sprite_sheet.alpha_cutoff")
    if cutoff > 255:
        raise InputError("sprite_sheet.alpha_cutoff must be <= 255")
    reference_order = direction_list(reference.get("directions"), "scale.reference.directions")
    reference_columns = integer(reference.get("columns"), "scale.reference.columns")
    if set(reference_order) != set(directions) or len(reference_order) % reference_columns:
        raise InputError("Scale reference must have a complete grid with the same directions")
    cell_size = [width, height]
    return {
        "id": string(data.get("id"), "id"),
        "format": string(technical.get("format"), "technical.format").upper(),
        "pivot": cell_pivot(technical.get("pivot_px"), cell_size, "technical.pivot_px"),
        "directions": directions,
        "evidence": reviewed_rows(sheet.get("reviewed_rows", {}), directions, cell_size),
        "grid": {
            "columns": columns, "rows": len(directions), "cell_width": width, "cell_height": height,
            "frame_count": columns * len(directions), "margin": 0, "spacing": 0,
            "alpha": alpha, "alpha_cutoff": cutoff, "clear_border": True,
        },
        "reference": {
            "path": path.parent / string(reference.get("path"), "scale.reference.path"),
            "columns": reference_columns, "directions": reference_order,
            "pivot": cell_pivot(reference.get("pivot_px"), cell_size, "scale.reference.pivot_px"),
            "tolerance": integer(scale.get("tolerance_px"), "scale.tolerance_px", minimum=0),
        },
    }


def compare_rows(image, profile, row_height, issues):
    direction_status, pivot_status = "VERIFIED", "VERIFIED"
    rows = []
    for index, expected in enumerate(profile["directions"]):
        row = image.crop((0, index * row_height, image.width, (index + 1) * row_height))
        digest = hashlib.sha256(row.tobytes()).hexdigest()
        observed, pivot = profile["evidence"].get(digest, (None, None))
        rows.append({
            "row": index + 1, "expected_direction": expected, "reviewed_direction": observed,
            "reviewed_pivot_px": pivot, "rgba_sha256": digest,
        })
        if observed is None:
            issues.append(f"Row {index + 1} has no matching direction and pivot review")
            if direction_status == "VERIFIED":
                direction_status = "UNVERIFIED"
            if pivot_status == "VERIFIED":
                pivot_status = "UNVERIFIED"
            continue
        if observed != expected:
            issues.append(f"Row {index + 1} has direction {observed}; expected {expected}")
            direction_status = "FAILED"
        if pivot != profile["pivot"]:
            issues.append(f"Row {index + 1} has reviewed pivot {pivot}; expected {profile['pivot']}")
            pivot_status = "FAILED"
    return rows, direction_status, pivot_status


def reference_heights(profile, cell_size):
    reference = profile["reference"]
    metadata, image = load_raster(reference["path"])
    width, height = cell_size
    columns = reference["columns"]
    directions = reference["directions"]
    expected_size = (columns * width, len(directions) // columns * height)
    if (
        metadata["frame_count"] != 1 or image.size != expected_size
        or metadata["format"] != profile["format"] or alpha_issue(metadata, profile["grid"]["alpha"])
    ):
        raise InputError(f"Scale reference must be a single {expected_size[0]}x{expected_size[1]} "
                         f"{profile['format']} with the profile's alpha policy")
    heights = {}
    for index, direction in enumerate(directions):
        row, column = divmod(index, columns)
        x, y = column * width, row * height
        cell = image.crop((x, y, x + width, y + height))
        box = foreground_mask(cell, profile["grid"]["alpha_cutoff"]).getbbox()
        if box is None or box[1] >= reference["pivot"][1]:
            raise InputError(f"Scale reference has no foreground above the pivot for {direction}")
        heights[direction] = reference["pivot"][1] - box[1]
    return heights


def compare_scale(profile, cell_size, frames, issues):
    baseline = reference_heights(profile, cell_size)
    tolerance = profile["reference"]["tolerance"]
    results = []
    for frame in frames:
        row = (frame["frame"] - 1) // profile["grid"]["columns"]
        direction = profile["directions"][row]
        box = frame["bounds_px"]
        projected = profile["pivot"][1] - box[1] if box is not None else None
        deviation = projected - baseline[direction] if projected is not None else None
        passed = (
            projected is not None and projected > 0 and abs(deviation) <= tolerance
        )
        if not passed:
            issues.append(f"Frame {frame['frame']} ({direction}) has projected height {projected}; "
                          f"expected {baseline[direction]} ± {tolerance}px")
        results.append({
            "frame": frame["frame"], "direction": direction, "height_px": projected,
            "reference_height_px": baseline[direction], "delta_px": deviation, "ok": passed,
        })
    return {
        "status": "VERIFIED" if all(frame["ok"] for frame in results) else "FAILED",
        "metric": "foreground_top_to_expected_pivot_y",
        "tolerance_px": tolerance,
        "frames": results,
    }


def check_profile(image, metadata, profile, cell_size, frames, issues):
    result = {
        "id": profile["id"], "expected_row_order": profile["directions"],
        "expected_pivot_px": profile["pivot"], "rows": [], "direction_order": "UNVERIFIED",
        "pivot": "UNVERIFIED", "scale": {"status": "UNVERIFIED"},
    }
    if metadata["format"] != profile["format"]:
        issues.append(f"Unexpected format {metadata['format']}; expected {profile['format']}")
    grid = profile["grid"]
    if cell_size != [grid["cell_width"], grid["cell_height"]]:
        return result
    rows, direction_status, pivot_status = compare_rows(image, profile, grid["cell_height"], issues)
    result.update(
        rows=rows, direction_order=direction_status, pivot=pivot_status,
        scale=compare_scale(profile, cell_size, frames, issues),
    )
    return result
