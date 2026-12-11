"""Measure fixed-grid sprites and sprite sheets without modifying the file."""

import argparse
import sys
import re
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import InputError, alpha_cutoff, main, nonnegative_int, nonnegative_number, positive_int
from raster import ALPHA_POLICIES, alpha_issue, foreground_mask, hex_color, load_raster
from sprite_profile import check_profile, load_profile

MAX_CELLS = 4096
COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")
GRID_DEFAULTS = {
    "columns": 1, "rows": 1, "margin": 0, "spacing": 0, "alpha": "transparent",
    "alpha_cutoff": 1, "clear_border": False,
}


def palette_color(value):
    if not COLOR_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError("expected an RGB color such as #4287F5")
    return tuple(bytes.fromhex(value[1:]))


def cell_metrics(cell, cutoff):
    box = foreground_mask(cell, cutoff).getbbox()
    if box is None:
        return {"bounds_px": None}
    left, top, right, bottom = box
    return {
        "bounds_px": list(box),
        "size_px": [right - left, bottom - top],
        "center_px": [(left + right) / 2, (top + bottom) / 2],
        "touches_edge": left == 0 or top == 0 or right == cell.width or bottom == cell.height,
    }


def compare_cells(previous, current, args, issues):
    if previous["bounds_px"] is None or current["bounds_px"] is None:
        return
    label = f"Frames {previous['frame']} to {current['frame']}"
    center_pairs = zip(previous["center_px"], current["center_px"])
    shift = [right - left for left, right in center_pairs]
    size_pairs = zip(previous["size_px"], current["size_px"])
    change = [max(left, right) / min(left, right) - 1 for left, right in size_pairs]
    current["from_previous"] = {
        "center_shift_px": shift,
        "size_change_fraction": [round(value, 6) for value in change],
    }
    if args.max_shift is not None and max(map(abs, shift)) > args.max_shift:
        issues.append(f"{label}: bounds center shift exceeds {args.max_shift}px")
    if args.max_size_change is not None and round(max(change), 12) > args.max_size_change:
        issues.append(f"{label}: bounds size change exceeds {args.max_size_change:g}")


def measure_grid(image, args, issues):
    columns, rows = args.columns, args.rows
    capacity = columns * rows
    if capacity > MAX_CELLS:
        raise InputError(f"Grid exceeds {MAX_CELLS} cells")
    count = args.frame_count or capacity
    if count > capacity:
        raise InputError("Expected frame count exceeds the grid capacity")
    margin, spacing = args.margin, args.spacing
    total_width = image.width - 2 * margin - (columns - 1) * spacing
    total_height = image.height - 2 * margin - (rows - 1) * spacing
    width, extra_width = divmod(total_width, columns)
    height, extra_height = divmod(total_height, rows)
    if min(width, height) < 1 or extra_width or extra_height:
        issues.append("Image dimensions do not fit the requested grid, margin and spacing")
        return None, []
    if args.cell_width is not None and width != args.cell_width:
        issues.append(f"Cell width is {width}px; expected {args.cell_width}px")
    if args.cell_height is not None and height != args.cell_height:
        issues.append(f"Cell height is {height}px; expected {args.cell_height}px")
    frames = []
    for index in range(capacity):
        row, column = divmod(index, columns)
        left = margin + column * (width + spacing)
        top = margin + row * (height + spacing)
        cell = image.crop((left, top, left + width, top + height))
        current = cell_metrics(cell, args.alpha_cutoff)
        if index >= count:
            if current["bounds_px"] is not None:
                issues.append(f"Unexpected occupied cell {index + 1} after the declared frames")
            continue
        current.update(frame=index + 1, origin_px=[left, top])
        if current["bounds_px"] is None and not args.allow_empty:
            issues.append(f"Expected frame {index + 1} is empty")
        if args.clear_border and current.get("touches_edge"):
            issues.append(f"Frame {index + 1} reaches its cell border")
        if frames:
            compare_cells(frames[-1], current, args, issues)
        frames.append(current)
    return [width, height], frames


def check_palette(image, args, issues):
    if not args.palette:
        return
    allowed = set(args.palette)
    unexpected = set()
    for red, green, blue, alpha in image.getdata():
        color = (red, green, blue)
        if alpha >= args.alpha_cutoff and color not in allowed:
            unexpected.add(hex_color(color))
            if len(unexpected) >= 12:
                break
    if unexpected:
        issues.append("Unexpected visible RGB colors (sample): " + ", ".join(sorted(unexpected)))


def grid_arguments(args, profile):
    settings = profile["grid"] if profile else GRID_DEFAULTS
    values = vars(args).copy()
    for key, value in settings.items():
        if values[key] is None:
            values[key] = value
        elif profile and values[key] != value:
            raise InputError(f"--{key.replace('_', '-')} conflicts with the Visual Profile")
    return argparse.Namespace(**values)


def check(args):
    profile = load_profile(args.profile) if args.profile is not None else None
    args = grid_arguments(args, profile)
    metadata, raster = load_raster(args.image)
    if metadata["frame_count"] != 1:
        raise InputError("A fixed-grid sheet must be a single encoded image")
    issues = []
    issue = alpha_issue(metadata, args.alpha)
    if issue:
        issues.append(issue)
    if args.binary_alpha and any(raster.getchannel("A").histogram()[1:255]):
        issues.append("Found intermediate alpha values")
    cell_size, frames = measure_grid(raster, args, issues)
    check_palette(raster, args, issues)
    result = {
        "ok": not issues, "image": str(args.image), "metadata": metadata,
        "cell_size_px": cell_size, "frames": frames, "issues": issues,
    }
    if profile is not None:
        result["profile"] = check_profile(raster, metadata, profile, cell_size, frames, issues)
        result["ok"] = not issues
    return result


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument("image", type=Path)
    flags.add_argument("--profile", type=Path, help="Check a sheet against a Visual Profile JSON file")
    flags.add_argument("--columns", type=positive_int)
    flags.add_argument("--rows", type=positive_int)
    flags.add_argument("--cell-width", type=positive_int)
    flags.add_argument("--cell-height", type=positive_int)
    flags.add_argument("--margin", type=nonnegative_int)
    flags.add_argument("--spacing", type=nonnegative_int)
    flags.add_argument("--frame-count", type=positive_int)
    flags.add_argument("--allow-empty", action="store_true")
    flags.add_argument("--alpha", choices=ALPHA_POLICIES)
    flags.add_argument("--alpha-cutoff", type=alpha_cutoff)
    flags.add_argument("--binary-alpha", action="store_true")
    flags.add_argument("--clear-border", action="store_true", default=None)
    flags.add_argument("--max-shift", type=nonnegative_number, help="Max change on either axis, pixels")
    flags.add_argument("--max-size-change", type=nonnegative_number, help="Max relative change on either axis")
    flags.add_argument("--palette", type=palette_color, action="append", help="Allowed RGB color, repeatable")
    return flags


if __name__ == "__main__":
    main(check, parser())
