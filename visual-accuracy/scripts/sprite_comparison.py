"""Compare an atlas against its approved, fixed-grid Visual Profile reference."""

import hashlib
from collections import Counter
from types import SimpleNamespace

from cli_support import InputError
from compare_images import mask_iou, pixel_similarity
from raster import alpha_issue, foreground_mask, load_raster
from sprite_comparison_config import comparison_settings
from sprite_profile import check_profile, parse_profile, read_profile
from validate_sprite import MAX_CELLS, measure_grid


def finding(code, status, message, location, actual=None, expected=None):
    return {
        "code": code, "status": status, "message": message, "location": location,
        "actual": actual, "expected": expected,
    }


def strongest_status(findings):
    observed = {item["status"] for item in findings}
    return next((status for status in ("ERROR", "DIFFERENT", "UNVERIFIED") if status in observed),
                "PASSED")


def atlas_findings(metadata, profile, canvas, source):
    expected = {
        "format": profile["format"],
        "frame_count": 1,
        "size_px": canvas,
    }
    codes = {"format": "FORMAT_MISMATCH", "frame_count": "FRAME_COUNT_MISMATCH",
             "size_px": "GRID_MISMATCH"}
    status = "ERROR" if source == "reference" else "DIFFERENT"
    location = {"scope": "sheet", "source": source}
    problems = []
    for field, value in expected.items():
        if metadata[field] != value:
            problems.append(finding(codes[field], status, f"{source.title()} {field} differs from profile",
                                    location, metadata[field], value))
    policy = profile["grid"]["alpha"]
    message = alpha_issue(metadata, policy)
    if message:
        problems.append(finding("ALPHA_POLICY", status, message, location,
                                {"has_alpha": metadata["has_alpha"], "alpha_min": metadata["alpha_min"]},
                                policy))
    return problems


def review_findings(row, pivot):
    location = {"scope": "row", "row": row["row"]}
    direction = row["reviewed_direction"]
    expected = row["expected_direction"]
    if direction is None:
        return [finding("ROW_REVIEW_UNVERIFIED", "UNVERIFIED",
                        "Direction and pivot lack a matching review for this row",
                        location, row["rgba_sha256"], {"direction": expected, "pivot_px": pivot})]
    problems = []
    if direction != expected:
        problems.append(finding("ROW_ORDER_MISMATCH", "DIFFERENT", "Reviewed row is in another position",
                                location, direction, expected))
    if row["reviewed_pivot_px"] != pivot:
        problems.append(finding("PIVOT_MISMATCH", "DIFFERENT", "Reviewed pivot differs from profile",
                                location, row["reviewed_pivot_px"], pivot))
    return problems


def compare_pixels(candidate, reference, cutoff, thresholds, location, problems):
    candidate_mask = foreground_mask(candidate, cutoff)
    reference_mask = foreground_mask(reference, cutoff)
    candidate_box = candidate_mask.getbbox()
    reference_box = reference_mask.getbbox()
    similarity = pixel_similarity(candidate, reference)
    overlap = mask_iou(candidate_mask, reference_mask)
    metrics = {
        "pixel_similarity": similarity, "silhouette_iou": overlap,
        "candidate_bounds_px": candidate_box, "reference_bounds_px": reference_box,
        "bounds_delta_px": None,
    }
    if candidate_box is None or reference_box is None:
        problems.append(finding("EMPTY_FRAME", "DIFFERENT", "A compared cell has no visible foreground",
                                location, {"candidate": candidate_box, "reference": reference_box},
                                "nonempty foreground in both cells"))
        return metrics
    delta = [candidate_edge - reference_edge for candidate_edge, reference_edge
             in zip(candidate_box, reference_box)]
    metrics["bounds_delta_px"] = delta
    if max(map(abs, delta)) > thresholds["max_bounds_delta_px"]:
        problems.append(finding("BOUNDS_DELTA", "DIFFERENT", "Foreground bounds exceed the tolerance",
                                location, delta, {"max_abs_per_edge_px": thresholds["max_bounds_delta_px"]}))
    if similarity < thresholds["min_pixel_similarity"]:
        problems.append(finding("PIXEL_SIMILARITY", "DIFFERENT", "Visible pixel similarity is below the minimum",
                                location, similarity, thresholds["min_pixel_similarity"]))
    if overlap is None:
        problems.append(finding("SILHOUETTE_UNAVAILABLE", "UNVERIFIED",
                                "Silhouette overlap requires both foreground and background",
                                location, None, thresholds["min_silhouette_iou"]))
    elif overlap < thresholds["min_silhouette_iou"]:
        problems.append(finding("SILHOUETTE_IOU", "DIFFERENT", "Silhouette overlap is below the minimum",
                                location, overlap, thresholds["min_silhouette_iou"]))
    return metrics


def inspect_frame(candidate, reference, validated, scale, row, labels, profile, thresholds):
    grid = profile["grid"]
    row_index, col_index = divmod(validated["frame"] - 1, grid["columns"])
    location = {"scope": "frame", "frame": validated["frame"], "row": row_index + 1,
                "column": col_index + 1, "label": labels[row_index][col_index] if labels else None,
                "expected_direction": row["expected_direction"]}
    observed = row["reviewed_direction"]
    if observed is not None and observed != row["expected_direction"]:
        return {**location, "status": "SKIPPED", "alignment": "MISMATCHED_ROW",
                "metrics": None, "scale": None}, []
    left, top = validated["origin_px"]
    cell = (left, top, left + grid["cell_width"], top + grid["cell_height"])
    problems = []
    metrics = compare_pixels(candidate.crop(cell), reference.crop(cell), grid["alpha_cutoff"],
                             thresholds, location, problems)
    if validated.get("touches_edge"):
        problems.append(finding("CELL_BORDER", "DIFFERENT", "Candidate touches a cell border",
                                location, validated["bounds_px"], "foreground inside the border"))
    if not scale["ok"] and scale["height_px"] is not None:
        problems.append(finding("SCALE_OUT_OF_RANGE", "DIFFERENT", "Projected height differs from scale reference",
                                location, scale["height_px"],
                                {"height_px": scale["reference_height_px"],
                                 "tolerance_px": profile["reference"]["tolerance"]}))
    frame = {**location, "alignment": "REVIEWED" if observed is not None else "DECLARED",
             "metrics": metrics, "scale": scale}
    return frame, problems


def compare_frames(candidate, reference, metadata, profile, settings, report):
    args = SimpleNamespace(**profile["grid"], max_shift=None, max_size_change=None, allow_empty=False)
    cell_size, frames = measure_grid(candidate, args, [])
    review = check_profile(candidate, metadata, profile, cell_size, frames, [])
    report["profile_checks"] = {key: review[key] for key in ("expected_pivot_px", "direction_order", "pivot")}
    report["profile_checks"]["scale"] = review["scale"]["status"]
    row_results = [review_findings(row, profile["pivot"]) for row in review["rows"]]
    for problems in row_results:
        report["findings"].extend(problems)
    for validated, scale in zip(frames, review["scale"]["frames"]):
        row_index = (validated["frame"] - 1) // args.columns
        frame, problems = inspect_frame(candidate, reference, validated, scale, review["rows"][row_index],
                                        settings["slot_labels"], profile, settings["thresholds"])
        if frame.get("status") != "SKIPPED":
            frame["status"] = strongest_status(row_results[row_index] + problems)
        report["frames"].append(frame)
        report["findings"].extend(problems)


def run_comparison(candidate_path, profile_path, report):
    data = read_profile(profile_path)
    profile = parse_profile(data, profile_path)
    report["profile_id"] = profile["id"]
    grid = profile["grid"]
    if grid["frame_count"] > MAX_CELLS:
        raise InputError(f"Grid exceeds {MAX_CELLS} cells")
    canvas = [grid["columns"] * grid["cell_width"], grid["rows"] * grid["cell_height"]]
    report["grid"] = {"columns": grid["columns"], "rows": grid["rows"],
                      "cell_size_px": [grid["cell_width"], grid["cell_height"]], "canvas_size_px": canvas}
    settings = comparison_settings(data["sprite_sheet"], profile_path, grid)
    if settings is None:
        report["findings"].append(finding("REFERENCE_UNVERIFIED", "UNVERIFIED",
                                          "Profile has no approved comparison reference",
                                          {"scope": "sheet", "source": "reference"}))
        return

    report["thresholds"] = settings["thresholds"]
    reference_path = settings["reference_path"]
    proof = report["reference"]
    proof.update(path=str(reference_path), status="ERROR", expected_rgba_sha256=settings["rgba_sha256"])
    reference_info, reference = load_raster(reference_path)
    problems = atlas_findings(reference_info, profile, canvas, "reference")
    if problems:
        report["findings"].extend(problems)
        return
    digest = hashlib.sha256(reference.tobytes()).hexdigest()
    proof["actual_rgba_sha256"] = digest
    if digest != settings["rgba_sha256"]:
        proof["status"] = "UNVERIFIED"
        report["findings"].append(finding("REFERENCE_UNVERIFIED", "UNVERIFIED",
                                          "Reference pixels differ from the approved fingerprint",
                                          {"scope": "sheet", "source": "reference"}, digest, settings["rgba_sha256"]))
        return
    proof["status"] = "VERIFIED"
    if candidate_path.resolve() == reference_path.resolve():
        metadata, candidate = reference_info, reference
    else:
        metadata, candidate = load_raster(candidate_path)
    problems = atlas_findings(metadata, profile, canvas, "candidate")
    if problems:
        report["findings"].extend(problems)
        return
    compare_frames(candidate, reference, metadata, profile, settings, report)


def compare_atlases(candidate, profile):
    report = {
        "report_kind": "sprite_comparison", "candidate": str(candidate), "profile_path": str(profile),
        "profile_id": None, "reference": {"path": None, "status": "UNVERIFIED"},
        "grid": None, "thresholds": None, "frames": [], "findings": [],
    }
    try:
        run_comparison(candidate, profile, report)
    except (InputError, OSError, UnicodeError, RecursionError) as error:
        report["findings"].append(finding("INPUT_ERROR", "ERROR", str(error), {"scope": "sheet"}))
    status = strongest_status(report["findings"])
    counts = Counter(frame["status"] for frame in report["frames"])
    report.update(status=status, ok=status == "PASSED",
                  summary={"total": len(report["frames"]), "passed": counts["PASSED"],
                           "different": counts["DIFFERENT"], "unverified": counts["UNVERIFIED"],
                           "skipped": counts["SKIPPED"]})
    return report
