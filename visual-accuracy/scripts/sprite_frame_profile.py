"""Check a generated frame with the scale and reference rules of a Visual Profile."""

import hashlib
from dataclasses import dataclass

from cli_support import InputError
from raster import alpha_issue, load_raster
from sprite_comparison import atlas_findings
from sprite_comparison_config import comparison_settings
from sprite_profile import parse_profile, read_profile, reference_heights
from validate_sprite import MAX_CELLS, cell_metrics


@dataclass(frozen=True)
class FrameProfile:
    profile: dict
    direction: str
    phase: int
    reference_height: int
    reference_info: dict
    reference_cell: object

    @property
    def cell_size(self):
        grid = self.profile["grid"]
        return [grid["cell_width"], grid["cell_height"]]

    def check(self, metadata, raster):
        grid = self.profile["grid"]
        pivot = self.profile["pivot"]
        tolerance = self.profile["reference"]["tolerance"]
        issues = []
        for key, expected in (("format", self.profile["format"]), ("frame_count", 1),
                              ("size_px", self.cell_size)):
            if metadata[key] != expected:
                issues.append(f"Expected {key} {expected}, got {metadata[key]}")
        issue = alpha_issue(metadata, grid["alpha"])
        if issue:
            issues.append(issue)
        metrics = cell_metrics(raster, grid["alpha_cutoff"])
        bounds = metrics["bounds_px"]
        if bounds is None:
            issues.append("The frame has no visible foreground")
        elif metrics["touches_edge"]:
            issues.append("Foreground touches the frame border")
        height = pivot[1] - bounds[1] if bounds and metadata["size_px"] == self.cell_size else None
        delta = height - self.reference_height if height is not None else None
        scale_ok = delta is not None and height > 0 and abs(delta) <= tolerance
        if not scale_ok:
            issues.append("The projected height is unavailable or outside the profile tolerance")
        return {
            "ok": not issues, "metadata": metadata, "bounds_px": bounds,
            "expected_pivot_px": pivot, "pivot_status": "NOT_VERIFIED",
            "scale": {"ok": scale_ok, "height_px": height, "reference_height_px": self.reference_height,
                      "delta_px": delta, "tolerance_px": tolerance}, "issues": issues,
        }


def prepare_frame_profile(path, direction, phase):
    data = read_profile(path)
    profile = parse_profile(data, path)
    grid = profile["grid"]
    if grid["frame_count"] > MAX_CELLS or direction not in profile["directions"] or not 1 <= phase <= grid["columns"]:
        raise InputError("Invalid direction, phase or grid size for the Visual Profile")
    if profile["format"] != "PNG":
        raise InputError("The ComfyUI frame workflow requires a PNG Visual Profile")
    settings = comparison_settings(data["sprite_sheet"], path, grid)
    if settings is None:
        raise InputError("The Visual Profile needs an approved comparison atlas")
    width, height = grid["cell_width"], grid["cell_height"]
    canvas = [width * grid["columns"], height * grid["rows"]]
    source = settings["reference_path"]
    metadata, atlas = load_raster(source)
    if problems := atlas_findings(metadata, profile, canvas, "reference"):
        raise InputError(problems[0]["message"])
    digest = hashlib.sha256(atlas.tobytes()).hexdigest()
    if digest != settings["rgba_sha256"]:
        raise InputError("The approved atlas does not match its RGBA fingerprint")
    row = profile["directions"].index(direction)
    left, top = (phase - 1) * width, row * height
    cell = atlas.crop((left, top, left + width, top + height))
    heights = reference_heights(profile, [width, height])
    labels = settings["slot_labels"]
    info = {"path": str(source.resolve()), "rgba_sha256": digest,
            "origin_px": [left, top], "label": labels[row][phase - 1] if labels else None}
    return FrameProfile(profile, direction, phase, heights[direction], info, cell)
