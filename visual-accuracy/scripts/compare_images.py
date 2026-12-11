"""Compare decoded rasters, reporting image evidence without judging semantics."""

import argparse
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from cli_support import alpha_cutoff, main, positive_int
from raster import Image, foreground_mask, load_raster, pixel_palette

if Image is not None:
    from PIL import ImageChops


def pixel_similarity(left, right):
    # Composite over black so hidden RGB cannot influence the metric.
    black = Image.new("RGB", left.size)
    left_visible = Image.composite(left.convert("RGB"), black, left.getchannel("A"))
    right_visible = Image.composite(right.convert("RGB"), black, right.getchannel("A"))
    color_hist = ImageChops.difference(left_visible, right_visible).histogram()
    alpha_hist = ImageChops.difference(left.getchannel("A"), right.getchannel("A")).histogram()
    difference_sum = sum((index % 256) * count for index, count in enumerate(color_hist))
    difference_sum += sum(index * count for index, count in enumerate(alpha_hist))
    return 1 - difference_sum / (255 * 4 * left.width * left.height)


def similarity(left, right):
    return round(pixel_similarity(left, right), 6)


def mask_iou(left_mask, right_mask):
    if left_mask.getextrema() != (0, 255) or right_mask.getextrema() != (0, 255):
        return None
    intersection = ImageChops.darker(left_mask, right_mask).histogram()[255]
    union = ImageChops.lighter(left_mask, right_mask).histogram()[255]
    return intersection / union


def silhouette_iou(left, right, cutoff):
    overlap = mask_iou(foreground_mask(left, cutoff), foreground_mask(right, cutoff))
    return round(overlap, 6) if overlap is not None else None


def check(args):
    left_info, left = load_raster(args.left)
    right_info, right = load_raster(args.right)
    left_palette = pixel_palette(left, args.alpha_cutoff, args.palette_limit)
    right_palette = pixel_palette(right, args.alpha_cutoff, args.palette_limit)
    notes = []
    palette_overlap = None
    if left_palette is not None and right_palette is not None:
        union = left_palette | right_palette
        if union:
            palette_overlap = round(len(left_palette & right_palette) / len(union), 6)
        else:
            notes.append("Both first-frame palettes are empty at the alpha cutoff")
    else:
        notes.append("Palette comparison skipped because a palette exceeds the color limit")
    aligned_size = left.size == right.size
    if not aligned_size:
        notes.append("Pixel similarity requires equal canvas sizes")
    silhouette = None
    if args.aligned_alpha:
        if aligned_size:
            silhouette = silhouette_iou(left, right, args.alpha_cutoff)
        if silhouette is None:
            notes.append("Silhouette overlap requires equal canvases and mixed foreground/background masks")
    if max(left_info["frame_count"], right_info["frame_count"]) > 1:
        notes.append("Pixel, palette and silhouette measurements refer to the first encoded frames")
    return {
        "ok": True, "left": left_info, "right": right_info, "same_size": aligned_size,
        "identical_files": left_info["sha256"] == right_info["sha256"],
        "palette_jaccard": palette_overlap,
        "pixel_similarity": similarity(left, right) if aligned_size else None,
        "silhouette_iou": silhouette, "notes": notes,
    }


def parser():
    flags = argparse.ArgumentParser(description=__doc__)
    flags.add_argument("left", type=Path)
    flags.add_argument("right", type=Path)
    flags.add_argument("--palette-limit", type=positive_int, default=4096)
    flags.add_argument("--alpha-cutoff", type=alpha_cutoff, default=1)
    flags.add_argument("--aligned-alpha", action="store_true", help="Compare alpha masks on prealigned canvases")
    return flags


if __name__ == "__main__":
    main(check, parser())
