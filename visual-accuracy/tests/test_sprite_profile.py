"""Exercise profile verification against real, small PNG atlases."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from test_validation import command


class SpriteProfileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.sheet_path = base / "walk.png"
        self.profile_path = base / "profile.json"
        self.sheet = Image.new("RGBA", (32, 32))
        reference = Image.new("RGBA", (32, 16))
        sheet_draw = ImageDraw.Draw(self.sheet)
        reference_draw = ImageDraw.Draw(reference)
        for index, color in enumerate(("#40A441", "#B46588")):
            y = index * 16
            sheet_draw.rectangle((4, y + 3, 9, y + 13), fill=color)
            sheet_draw.rectangle((21, y + 4, 25, y + 13), fill=color)
            x = index * 16
            reference_draw.rectangle((x + 4, 3, x + 9, 13), fill=color)
        reference.save(base / "idle.png")
        self.profile = {
            "id": "test-character",
            "technical": {
                "width_px": 16, "height_px": 16, "alpha": "transparent", "format": "PNG",
                "pivot_px": [8, 13],
            },
            "sprite_sheet": {
                "columns": 2, "row_directions": ["SW", "SE"], "alpha_cutoff": 128,
                "scale": {
                    "reference": {
                        "path": "idle.png", "columns": 2, "directions": ["SW", "SE"],
                        "pivot_px": [8, 13],
                    },
                    "tolerance_px": 1,
                },
                "reviewed_rows": self.review(self.sheet),
            },
        }

    def review(self, image):
        return {
            direction: {
                "rgba_sha256": hashlib.sha256(
                    image.crop((0, index * 16, 32, (index + 1) * 16)).tobytes()
                ).hexdigest(),
                "pivot_px": [8, 13],
            }
            for index, direction in enumerate(("SW", "SE"))
        }

    def run_check(self, *args):
        self.sheet.save(self.sheet_path)
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")
        before = self.sheet_path.read_bytes(), self.profile_path.read_bytes()
        result = command("validate_sprite.py", self.sheet_path, "--profile", self.profile_path, *args)
        self.assertEqual(before, (self.sheet_path.read_bytes(), self.profile_path.read_bytes()))
        return result

    def test_valid_profile_uses_reference_and_reviewed_rows(self):
        code, result = self.run_check("--columns", 2)
        self.assertEqual(code, 0)
        self.assertEqual(result["cell_size_px"], [16, 16])
        profile = result["profile"]
        self.assertEqual(profile["direction_order"], "VERIFIED")
        self.assertEqual(profile["pivot"], "VERIFIED")
        self.assertEqual(profile["scale"]["status"], "VERIFIED")
        self.assertEqual([frame["delta_px"] for frame in profile["scale"]["frames"]], [0, -1, 0, -1])

    def test_swapped_rows_report_the_observed_order(self):
        swap = Image.new("RGBA", self.sheet.size)
        swap.paste(self.sheet.crop((0, 16, 32, 32)), (0, 0))
        swap.paste(self.sheet.crop((0, 0, 32, 16)), (0, 16))
        self.sheet = swap
        code, result = self.run_check()
        profile = result["profile"]
        self.assertEqual(code, 1)
        self.assertEqual(profile["direction_order"], "FAILED")
        self.assertEqual(profile["pivot"], "VERIFIED")
        self.assertEqual([row["reviewed_direction"] for row in profile["rows"]], ["SE", "SW"])

    def test_unknown_pixels_cannot_verify_direction_or_anchor(self):
        self.sheet.putpixel((5, 9), (18, 201, 44, 255))
        code, result = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual(result["profile"]["direction_order"], "UNVERIFIED")
        self.assertEqual(result["profile"]["pivot"], "UNVERIFIED")
        self.assertEqual(result["profile"]["scale"]["status"], "VERIFIED")

    def test_pivot_mismatch_is_reported_with_matching_reviewed_pixels(self):
        self.profile["sprite_sheet"]["reviewed_rows"]["SW"]["pivot_px"] = [7, 12]
        code, result = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual(result["profile"]["direction_order"], "VERIFIED")
        self.assertEqual(result["profile"]["pivot"], "FAILED")

    def test_scale_failure_is_independent_of_valid_row_evidence(self):
        self.sheet.paste((0, 0, 0, 0), (0, 0, 16, 16))
        ImageDraw.Draw(self.sheet).rectangle((4, 7, 10, 13), fill="#40A441")
        self.profile["sprite_sheet"]["reviewed_rows"] = self.review(self.sheet)
        code, result = self.run_check()
        profile = result["profile"]
        self.assertEqual(code, 1)
        self.assertEqual(profile["direction_order"], "VERIFIED")
        self.assertEqual(profile["pivot"], "VERIFIED")
        self.assertEqual(profile["scale"]["status"], "FAILED")
        self.assertEqual(profile["scale"]["frames"][0]["delta_px"], -4)

    def test_conflicting_cli_values_and_ambiguous_evidence_are_input_errors(self):
        code, result = self.run_check("--frame-count", 3)
        self.assertEqual(code, 2)
        self.assertIn("--frame-count", result["error"])
        rows = self.profile["sprite_sheet"]["reviewed_rows"]
        rows["SE"]["rgba_sha256"] = rows["SW"]["rgba_sha256"]
        code, result = self.run_check()
        self.assertEqual(code, 2)
        self.assertIn("distinct", result["error"])

    def test_invalid_cell_dimensions_leave_profile_checks_unverified(self):
        self.sheet = self.sheet.crop((0, 0, 30, 32))
        code, result = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual(result["profile"]["direction_order"], "UNVERIFIED")
        self.assertEqual(result["profile"]["pivot"], "UNVERIFIED")
        self.assertEqual(result["profile"]["scale"]["status"], "UNVERIFIED")

    def test_batch_uses_each_items_profile_and_preserves_order(self):
        self.sheet.save(self.sheet_path)
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")
        another = self.profile_path.with_name("other profile.json")
        other_profile = {**self.profile, "id": "another-character"}
        another.write_text(json.dumps(other_profile), encoding="utf-8")
        code, result = command(
            "validate_sprite_batch.py", "--item", self.sheet_path, another,
            "--item", self.sheet_path, self.profile_path,
        )
        self.assertEqual(code, 0)
        self.assertEqual(result["summary"], {"total": 2, "passed": 2, "failed": 0, "errors": 0})
        self.assertEqual(
            [item["profile"]["id"] for item in result["items"]], ["another-character", "test-character"]
        )
        self.assertTrue(all(item["profile"]["pivot"] == "VERIFIED" for item in result["items"]))

    def test_batch_keeps_validating_after_an_input_error_and_a_failed_check(self):
        self.sheet.save(self.sheet_path)
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")
        changed = self.sheet_path.with_name("changed.png")
        self.sheet.putpixel((5, 9), (18, 201, 44, 255))
        self.sheet.save(changed)
        missing = self.profile_path.with_name("missing-profile.json")
        code, result = command(
            "validate_sprite_batch.py", "--item", self.sheet_path, missing,
            "--item", changed, self.profile_path, "--item", self.sheet_path, self.profile_path,
        )
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["summary"], {"total": 3, "passed": 1, "failed": 1, "errors": 1})
        self.assertEqual([item["status"] for item in result["items"]], ["ERROR", "FAILED", "PASSED"])
        self.assertIn(missing.name, result["items"][0]["error"])
        self.assertEqual(result["items"][1]["profile"]["direction_order"], "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
