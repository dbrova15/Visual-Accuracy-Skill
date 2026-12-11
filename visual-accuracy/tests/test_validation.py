"""Exercise the four entry points with actual PNG, GIF, JPEG and JSON inputs."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ("anatomy", "geometry", "perspective", "physics", "lighting", "consistency")
RED = (255, 0, 0, 255)


def command(script, *arguments, stdin=None):
    process = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts" / script), *(str(arg) for arg in arguments)],
        input=stdin, encoding="utf-8", capture_output=True, check=False, timeout=20,
    )
    if not process.stdout:
        raise AssertionError(process.stderr)
    return process.returncode, json.loads(process.stdout)


def report(**overrides):
    data = {
        "asset": "fixture.png", "profile": "balanced", "status": "PASSED",
        "visual_inspected": True, "overall_score": 95, "confidence": "high",
        "scores": dict.fromkeys(CATEGORIES, 95), "critical_checks": [], "issues": [],
        "iterations": 0, "stop_reason": "completed", "generator": None,
    }
    data.update(overrides)
    return data


def defect(severity="CRITICAL", finding="CONFIRMED"):
    return {
        "id": "TEST-1", "category": "geometry", "severity": severity,
        "confidence": "high", "finding": finding, "location": "rim",
        "description": "Shape violates the brief", "evidence": "Visible duplicate contour",
        "correction": "Restore the single rim",
    }


class RasterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)

    def save(self, name, image, **options):
        location = self.base / name
        image.save(location, **options)
        return location

    def test_correct_png_checks_and_no_writes(self):
        path = self.save("preview.png", Image.new("RGBA", (8, 6)))
        before = path.read_bytes(), path.stat().st_mtime_ns
        code, result = command("validate_image.py", path, "--format", "PNG",
                               "--width", 8, "--height", 6, "--alpha", "transparent")
        self.assertEqual(code, 0)
        self.assertTrue(result["metadata"]["has_alpha"])
        self.assertEqual(before, (path.read_bytes(), path.stat().st_mtime_ns))
        self.assertEqual(list(self.base.iterdir()), [path])

    def test_opaque_alpha_channel_is_distinct_from_transparency(self):
        path = self.save("opaque.png", Image.new("RGBA", (8, 6), RED))
        self.assertEqual(command("validate_image.py", path, "--alpha", "channel")[0], 0)
        self.assertEqual(command("validate_image.py", path, "--alpha", "transparent")[0], 1)
        self.assertEqual(command("validate_image.py", path, "--alpha", "opaque")[0], 0)

    def test_palette_transparency_counts(self):
        path = self.save("indexed.png", Image.new("P", (8, 6)), transparency=0)
        code, result = command("validate_image.py", path, "--alpha", "transparent")
        self.assertEqual(code, 0)
        self.assertEqual(result["metadata"]["alpha_min"], 0)

    def test_decode_checks_all_frames_but_sprite_requires_single_canvas(self):
        first = Image.new("RGBA", (8, 6), RED)
        second = Image.new("RGBA", (8, 6), (0, 0, 255, 0))
        path = self.save("animated.gif", first, save_all=True, append_images=[second])
        self.assertEqual(command("validate_image.py", path, "--frames", 2)[0], 0)
        self.assertEqual(command("validate_sprite.py", path)[0], 2)

    def test_native_size_and_exif_orientation(self):
        image = Image.new("RGB", (8, 6))
        exif = Image.Exif()
        exif[274] = 6
        path = self.save("oriented.jpg", image, exif=exif)
        code, result = command("validate_image.py", path, "--width", 8, "--format", "JPG")
        self.assertEqual(code, 0)
        self.assertEqual(result["metadata"]["exif_orientation"], 6)

    def test_missing_malformed_and_mismatched_inputs(self):
        invalid = self.base / "invalid.png"
        invalid.write_bytes(b"this is not an image")
        valid = self.save("valid.png", Image.new("RGB", (8, 6)))
        self.assertEqual(command("validate_image.py", invalid)[0], 2)
        self.assertEqual(command("validate_image.py", self.base / "missing.png")[0], 2)
        self.assertEqual(command("validate_image.py", valid, "--format", "JPEG", "--width", 7)[0], 1)
        truncated = self.base / "truncated.png"
        truncated.write_bytes(valid.read_bytes()[:52])
        self.assertEqual(command("validate_image.py", truncated)[0], 2)

    def test_sheet_padding_trailing_cells_and_half_open_bounds(self):
        image = Image.new("RGBA", (16, 6))
        drawing = ImageDraw.Draw(image)
        drawing.rectangle((2, 2, 3, 3), fill=RED)
        drawing.rectangle((7, 2, 8, 3), fill=RED)
        path = self.save("sheet.png", image)
        arguments = ["--columns", 3, "--spacing", 1, "--margin", 1,
                     "--frame-count", 2, "--palette", "#FF0000"]
        code, result = command("validate_sprite.py", path, *arguments)
        self.assertEqual(code, 0)
        self.assertEqual(result["cell_size_px"], [4, 4])
        self.assertEqual(result["frames"][0]["bounds_px"], [1, 1, 3, 3])
        self.assertEqual(result["frames"][1]["from_previous"]["center_shift_px"], [0, 0])
        drawing.point((12, 2), fill=RED)
        path = self.save("extra.png", image)
        self.assertEqual(command("validate_sprite.py", path, *arguments)[0], 1)

    def test_sprite_defects_and_invalid_grid(self):
        sheet = Image.new("RGBA", (8, 4))
        draw = ImageDraw.Draw(sheet)
        draw.rectangle((0, 0, 0, 1), fill=RED)
        draw.rectangle((5, 1, 7, 3), fill=(0, 0, 255, 200))
        path = self.save("sheet.png", sheet)
        code, result = command("validate_sprite.py", path, "--columns", 2, "--clear-border",
                               "--max-shift", 0, "--max-size-change", 0, "--binary-alpha",
                               "--palette", "#FF0000")
        self.assertEqual(code, 1)
        self.assertEqual(len(result["issues"]), 6)
        self.assertEqual(command("validate_sprite.py", path, "--columns", 3)[0], 1)
        self.assertEqual(command("validate_sprite.py", path, "--frame-count", 2)[0], 2)

    def test_compare_identical_files_and_shifted_masks(self):
        left = Image.new("RGBA", (4, 2), (0, 0, 200, 0))
        right = Image.new("RGBA", (4, 2))
        left.paste(RED, (0, 0, 2, 2))
        right.paste(RED, (1, 0, 3, 2))
        first, second = self.save("left.png", left), self.save("right.png", right)
        code, result = command("compare_images.py", first, first, "--aligned-alpha")
        self.assertEqual(code, 0)
        self.assertTrue(result["identical_files"])
        self.assertEqual((result["pixel_similarity"], result["silhouette_iou"]), (1, 1))
        _, shifted = command("compare_images.py", first, second, "--aligned-alpha")
        self.assertFalse(shifted["identical_files"])
        self.assertEqual(shifted["silhouette_iou"], 0.333333)
        self.assertEqual(shifted["palette_jaccard"], 1)
        self.assertLess(shifted["pixel_similarity"], 1)

    def test_compare_skips_incompatible_canvas_palette_and_opaque_silhouette(self):
        rainbow = Image.new("RGB", (2, 1))
        rainbow.putdata([(255, 0, 0), (0, 0, 255)])
        first = self.save("two-colors.png", rainbow)
        second = self.save("different-size.png", Image.new("RGB", (1, 1)))
        _, result = command("compare_images.py", first, second, "--palette-limit", 1, "--aligned-alpha")
        self.assertFalse(result["same_size"])
        for name in ("silhouette_iou", "palette_jaccard", "pixel_similarity"):
            self.assertIsNone(result[name])


class ReportTests(unittest.TestCase):
    def validate(self, data):
        return command("validate_report.py", "-", stdin=json.dumps(data))

    def test_shipped_markdown_example(self):
        example = (ROOT / "templates" / "validation-report.md").read_text(encoding="utf-8")
        payload = example.split("```json\n", 1)[1].split("```", 1)[0]
        self.assertEqual(command("validate_report.py", "-", stdin=payload)[0], 0)

    def test_weighted_score_excludes_nonapplicable_and_unverified(self):
        scores = dict.fromkeys(CATEGORIES, "NOT_APPLICABLE")
        scores.update(anatomy=90, physics=82, geometry="NOT_VERIFIED")
        code, result = self.validate(report(scores=scores, overall_score=87, status="PASSED_WITH_WARNINGS"))
        self.assertEqual(code, 0)
        self.assertTrue(result["provisional_score"])
        self.assertEqual(self.validate(report(scores=scores, overall_score=88))[0], 1)

    def test_critical_cannot_pass_even_with_high_score(self):
        self.assertEqual(self.validate(report(issues=[defect()]))[0], 1)
        data = report(issues=[defect()], status="FAILED", stop_reason="limit", iterations=1, correction_limit=1)
        self.assertEqual(self.validate(data)[0], 0)
        data["correction_limit"] = 0
        self.assertEqual(self.validate(data)[0], 1)

    def test_likely_critical_and_hidden_requirement_prevent_acceptance(self):
        self.assertEqual(self.validate(report(issues=[defect(finding="LIKELY")], status="UNVERIFIED"))[0], 0)
        checks = [{"id": "X", "requirement": "Show right arm", "evidence": "Occluded by pillar",
                   "status": "NOT_VERIFIED"}]
        code, result = self.validate(report(critical_checks=checks))
        self.assertEqual((code, result["expected_status"]), (1, "UNVERIFIED"))

    def test_no_vision_never_counts_as_success(self):
        scores = dict.fromkeys(CATEGORIES, "NOT_VERIFIED")
        data = report(visual_inspected=False, scores=scores, overall_score=None,
                      status="BLOCKED", stop_reason="tool_unavailable")
        self.assertEqual(self.validate(data)[0], 0)
        data["scores"]["geometry"] = 99
        self.assertEqual(self.validate(data)[0], 1)

    def test_production_and_strict_gates_and_budget(self):
        major = report(profile="production", issues=[defect("MAJOR")], status="NEEDS_CORRECTION")
        self.assertEqual(self.validate(major)[0], 0)
        uncertain = report(profile="production", issues=[defect("MAJOR", "LIKELY")], status="UNVERIFIED")
        self.assertEqual(self.validate(uncertain)[0], 0)
        strict = report(profile="strict", issues=[defect("MINOR")], stop_reason="budget", status="FAILED")
        self.assertEqual(self.validate(strict)[0], 0)
        self.assertEqual(self.validate(report(profile="production", issues=[defect("MINOR")],
                                              status="PASSED_WITH_WARNINGS"))[0], 0)

    def test_report_rejects_invalid_types_duplicate_keys_and_nonfinite_values(self):
        data = report()
        data["scores"]["physics"] = True
        self.assertEqual(self.validate(data)[0], 1)
        self.assertEqual(self.validate(report(profile=[]))[0], 1)
        self.assertEqual(command("validate_report.py", "-", stdin='{"status": 1, "status": 2}')[0], 2)
        self.assertEqual(command("validate_report.py", "-", stdin='{"overall_score": NaN}')[0], 2)


if __name__ == "__main__":
    unittest.main()
