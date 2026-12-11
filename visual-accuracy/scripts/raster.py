"""Decode safely within a bounded pixel budget and expose raster measurements."""

import hashlib
import warnings

from cli_support import InputError

try:
    from PIL import Image
except ImportError:
    Image = None


MAX_DECODED_PIXELS = 50_000_000
EXIF_ORIENTATION = 274
ALPHA_POLICIES = ("any", "channel", "transparent", "opaque")


def load_raster(path):
    """Verify the container, decode all frames, and retain the first RGBA canvas."""
    if Image is None:
        raise InputError("Pillow is required for raster checks. See README.md.")
    try:
        with warnings.catch_warnings(), path.open("rb") as source:
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            digest = hash_stream(source)
            source.seek(0)
            with Image.open(source) as container:
                container.verify()
            source.seek(0)
            with Image.open(source) as image:
                return decode_frames(image, digest)
    except (OSError, SyntaxError, ValueError, EOFError, IndexError,
            Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise InputError(f"Cannot read {path}: {error}") from error


def hash_stream(source):
    digest = hashlib.sha256()
    for block in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def decode_frames(image, digest):
    metadata = {
        "format": image.format,
        "mode": image.mode,
        "size_px": list(image.size),
        "frame_count": getattr(image, "n_frames", 1),
        "exif_orientation": image.getexif().get(EXIF_ORIENTATION, 1),
        "has_icc_profile": bool(image.info.get("icc_profile")),
        "sha256": digest,
    }
    consumed_pixels = 0
    alpha_min, alpha_max = 255, 0
    has_alpha = False
    for index in range(metadata["frame_count"]):
        image.seek(index)
        consumed_pixels += image.width * image.height
        if consumed_pixels > MAX_DECODED_PIXELS:
            raise InputError(f"Decode limit exceeded ({MAX_DECODED_PIXELS:,} total pixels)")
        has_alpha |= "A" in image.getbands() or "a" in image.getbands() or (
            "transparency" in image.info
        )
        rgba = image.convert("RGBA")
        frame_min, frame_max = rgba.getchannel("A").getextrema()
        alpha_min = min(alpha_min, frame_min)
        alpha_max = max(alpha_max, frame_max)
        if index == 0:
            first_frame = rgba
    metadata.update(has_alpha=has_alpha, alpha_min=alpha_min, alpha_max=alpha_max)
    return metadata, first_frame


def alpha_issue(metadata, policy):
    if policy == "channel" and not metadata["has_alpha"]:
        return "File has no alpha channel or transparency information"
    if policy == "transparent" and metadata["alpha_min"] == 255:
        return "Image has no transparent or translucent pixels"
    if policy == "opaque" and metadata["alpha_min"] < 255:
        return "Image contains transparent or translucent pixels"
    return None


def foreground_mask(image, cutoff):
    return image.getchannel("A").point([0 if value < cutoff else 255 for value in range(256)])


def pixel_palette(image, cutoff, limit):
    """Collect visible RGB colors, stopping once the requested limit is exceeded."""
    colors = set()
    for red, green, blue, alpha in image.getdata():
        if alpha >= cutoff:
            colors.add((red, green, blue))
            if len(colors) > limit:
                return None
    return colors


def hex_color(color):
    return "#{:02X}{:02X}{:02X}".format(*color)
