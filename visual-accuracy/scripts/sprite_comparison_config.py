"""Parse the optional approved-atlas comparison section of a Visual Profile."""

from pathlib import Path, PureWindowsPath

from cli_support import InputError
from sprite_profile import SHA256_PATTERN, integer, mapping, string


def similarity_threshold(value, name):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise InputError(f"{name} must be a number from 0 to 1")
    return value


def slot_labels(comparison, grid):
    if "slot_labels" not in comparison:
        return None
    labels = comparison["slot_labels"]
    if not isinstance(labels, list) or len(labels) != grid["rows"]:
        raise InputError("slot_labels must have one list per atlas row")
    for row in labels:
        if not isinstance(row, list) or len(row) != grid["columns"]:
            raise InputError("Each slot_labels row must match the atlas column count")
        for label in row:
            string(label, "slot_labels entry")
    return labels


def comparison_settings(sheet, profile_path, grid):
    if "comparison" not in sheet:
        return None
    comparison = mapping(sheet["comparison"], "sprite_sheet.comparison")
    reference = mapping(comparison.get("reference"), "comparison.reference")
    relative = string(reference.get("path"), "comparison.reference.path")
    if Path(relative).anchor or PureWindowsPath(relative).anchor:
        raise InputError("comparison.reference.path must be relative to the Visual Profile")
    digest = reference.get("rgba_sha256")
    if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
        raise InputError("comparison.reference.rgba_sha256 must be a lowercase SHA-256")
    thresholds = mapping(comparison.get("thresholds", {}), "comparison.thresholds")
    return {
        "reference_path": profile_path.parent / relative,
        "rgba_sha256": digest,
        "slot_labels": slot_labels(comparison, grid),
        "thresholds": {
            "min_pixel_similarity": similarity_threshold(
                thresholds.get("min_pixel_similarity", 1), "min_pixel_similarity"
            ),
            "min_silhouette_iou": similarity_threshold(
                thresholds.get("min_silhouette_iou", 1), "min_silhouette_iou"
            ),
            "max_bounds_delta_px": integer(
                thresholds.get("max_bounds_delta_px", 0), "max_bounds_delta_px", minimum=0
            ),
        },
    }
