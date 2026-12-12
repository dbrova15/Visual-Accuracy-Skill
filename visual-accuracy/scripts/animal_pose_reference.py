"""Prepare an animal reference for a registered pose comparison."""

from dataclasses import dataclass

from cli_support import InputError
from raster import load_raster


@dataclass(frozen=True)
class AnimalPoseReference:
    reference_info: dict
    reference_cell: object

    def check(self, metadata, _raster):
        issues = []
        if metadata["format"] != "PNG" or metadata["frame_count"] != 1:
            issues.append("Expected one PNG frame")
        if metadata["size_px"] != self.reference_info["size_px"]:
            issues.append("Output dimensions differ from the animal reference")
        if metadata["alpha_max"] == 0:
            issues.append("The animal frame is fully transparent")
        return {
            "ok": not issues, "metadata": metadata, "issues": issues,
            "visual_checks": dict.fromkeys(("species", "anatomy", "ground_contact"), "NOT_VERIFIED"),
        }


def prepare_animal_reference(path, species):
    metadata, raster = load_raster(path)
    if (metadata["frame_count"] != 1 or metadata["format"] not in ("PNG", "JPEG")
            or metadata["alpha_max"] == 0):
        raise InputError("Provide one visible PNG or JPEG as the animal reference")
    return AnimalPoseReference(
        {"path": str(path.resolve()), "species": species.strip(), "sha256": metadata["sha256"],
         "size_px": metadata["size_px"]},
        raster,
    )
