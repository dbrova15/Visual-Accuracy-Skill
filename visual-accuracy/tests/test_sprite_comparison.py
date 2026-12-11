"""Exercise sprite comparisons with temporary approved and modified atlases."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, PngImagePlugin

from test_validation import command


class SpriteComparisonTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.reference = self.root / "approved.png"
        self.candidate = self.root / "candidate.png"
        self.profile_path = self.root / "profiles" / "asset.json"
        self.profile_path.parent.mkdir()
        self.atlas = Image.new("RGBA", (256, 256))
        self.scale = Image.new("RGBA", (256, 128))
        atlas_draw = ImageDraw.Draw(self.atlas)
        scale_draw = ImageDraw.Draw(self.scale)
        reviewed = {}
        for index, (label, color) in enumerate((("SW", "#30A560"), ("SE", "#704BC5"))):
            y = index * 128
            atlas_draw.rectangle((25, y + 20, 60, y + 110), fill=color)
            atlas_draw.rectangle((128 + 26, y + 21, 128 + 58, y + 109), fill=color)
            x = index * 128
            scale_draw.rectangle((x + 25, 20, x + 60, 110), fill=color)
            row = self.atlas.crop((0, y, 256, y + 128))
            reviewed[label] = {"rgba_sha256": hashlib.sha256(row.tobytes()).hexdigest(),
                               "pivot_px": [64, 112]}
        self.atlas.save(self.reference)
        self.scale.save(self.root / "scale.png")
        self.profile = {
            "id": "test-comparison",
            "technical": {"format": "PNG", "alpha": "transparent", "width_px": 128, "height_px": 128,
                          "pivot_px": [64, 112]},
            "sprite_sheet": {
                "columns": 2, "row_directions": ["SW", "SE"], "alpha_cutoff": 128,
                "scale": {"reference": {"path": "../scale.png", "columns": 2,
                                        "directions": ["SW", "SE"], "pivot_px": [64, 112]},
                          "tolerance_px": 2},
                "reviewed_rows": reviewed,
                "comparison": {
                    "reference": {"path": "../approved.png",
                                  "rgba_sha256": hashlib.sha256(self.atlas.tobytes()).hexdigest()},
                    "slot_labels": [["SW contact", "SW passing"], ["SE contact", "SE passing"]],
                },
            },
        }

    def run_comparison(self, image=None):
        if image is not None:
            image.save(self.candidate)
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")
        return command("compare_sprite_sheets.py", self.candidate, "--profile", self.profile_path)

    def findings_by_code(self, report):
        return {item["code"]: item for item in report["findings"]}

    def test_exact_rgba_survives_png_reencoding(self):
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Description", "Another PNG container")
        self.atlas.save(self.candidate, pnginfo=metadata)
        before = self.candidate.read_bytes(), self.reference.read_bytes()
        self.assertNotEqual(*before)
        code, report = self.run_comparison()
        self.assertEqual((code, report["status"], report["findings"]), (0, "PASSED", []))
        self.assertEqual(report["summary"], {"total": 4, "passed": 4, "different": 0,
                                              "unverified": 0, "skipped": 0})
        self.assertEqual(report["reference"]["status"], "VERIFIED")
        self.assertEqual(report["frames"][0]["label"], "SW contact")
        self.assertEqual(report["frames"][0]["metrics"]["pixel_similarity"], 1)
        self.assertEqual(before, (self.candidate.read_bytes(), self.reference.read_bytes()))

    def test_shift_reports_signed_local_bounds_without_alignment(self):
        shifted = self.atlas.copy()
        first = shifted.crop((0, 0, 128, 128))
        shifted.paste((0, 0, 0, 0), (0, 0, 128, 128))
        shifted.paste(first.crop((0, 0, 123, 128)), (5, 0))
        code, report = self.run_comparison(shifted)
        self.assertEqual((code, report["status"]), (1, "DIFFERENT"))
        delta = self.findings_by_code(report)["BOUNDS_DELTA"]
        self.assertEqual((delta["location"]["row"], delta["location"]["column"]), (1, 1))
        self.assertEqual(delta["actual"], [5, 0, 5, 0])
        self.assertEqual(report["frames"][0]["alignment"], "DECLARED")
        self.assertEqual(report["frames"][1]["status"], "UNVERIFIED")
        self.assertEqual(report["profile_checks"]["pivot"], "UNVERIFIED")

    def test_single_visible_channel_change_is_detected_before_rounding(self):
        shifted = self.atlas.copy()
        shifted.putpixel((30, 25), (49, 165, 96, 255))
        code, report = self.run_comparison(shifted)
        self.assertEqual((code, report["status"]), (1, "DIFFERENT"))
        finding = self.findings_by_code(report)["PIXEL_SIMILARITY"]
        self.assertLess(finding["actual"], 1)
        self.assertEqual(round(finding["actual"], 6), 1)
        self.assertEqual(report["frames"][0]["metrics"]["silhouette_iou"], 1)

    def test_hidden_rgb_does_not_reduce_similarity(self):
        changed = self.atlas.copy()
        changed.putpixel((0, 0), (180, 120, 90, 0))
        code, report = self.run_comparison(changed)
        self.assertEqual((code, report["status"]), (1, "UNVERIFIED"))
        self.assertEqual(report["frames"][0]["metrics"]["pixel_similarity"], 1)
        self.assertNotIn("PIXEL_SIMILARITY", self.findings_by_code(report))

    def test_swapped_rows_do_not_get_pixel_metrics(self):
        swapped = Image.new("RGBA", self.atlas.size)
        swapped.paste(self.atlas.crop((0, 128, 256, 256)), (0, 0))
        swapped.paste(self.atlas.crop((0, 0, 256, 128)), (0, 128))
        code, report = self.run_comparison(swapped)
        self.assertEqual((code, report["status"], report["summary"]["skipped"]), (1, "DIFFERENT", 4))
        self.assertTrue(all(item["metrics"] is None for item in report["frames"]))
        self.assertEqual(self.findings_by_code(report)["ROW_ORDER_MISMATCH"]["actual"], "SW")

    def test_empty_candidate_frame_has_unavailable_bounds_and_overlap(self):
        changed = self.atlas.copy()
        changed.paste((0, 0, 0, 0), (0, 0, 128, 128))
        code, report = self.run_comparison(changed)
        self.assertEqual((code, report["status"]), (1, "DIFFERENT"))
        self.assertIn("EMPTY_FRAME", self.findings_by_code(report))
        self.assertIsNone(report["frames"][0]["metrics"]["silhouette_iou"])
        self.assertIsNone(report["frames"][0]["metrics"]["bounds_delta_px"])

    def test_out_of_range_scale_and_reviewed_pivot_keep_expected_values(self):
        changed = self.atlas.copy()
        first = changed.crop((0, 0, 128, 128))
        changed.paste((0, 0, 0, 0), (0, 0, 128, 128))
        changed.paste(first.crop((0, 0, 128, 123)), (0, 5))
        sheet = self.profile["sprite_sheet"]
        sheet["reviewed_rows"]["SW"] = {
            "rgba_sha256": hashlib.sha256(changed.crop((0, 0, 256, 128)).tobytes()).hexdigest(),
            "pivot_px": [63, 112],
        }
        sheet["comparison"]["thresholds"] = {
            "min_pixel_similarity": 0, "min_silhouette_iou": 0, "max_bounds_delta_px": 5,
        }
        code, report = self.run_comparison(changed)
        self.assertEqual((code, report["status"]), (1, "DIFFERENT"))
        findings = self.findings_by_code(report)
        self.assertEqual(findings["PIVOT_MISMATCH"]["expected"], [64, 112])
        self.assertEqual(findings["SCALE_OUT_OF_RANGE"]["actual"], 87)
        self.assertNotIn("BOUNDS_DELTA", findings)

    def test_candidate_and_reference_grid_errors_have_distinct_status(self):
        wrong_size = self.atlas.crop((0, 0, 248, 256))
        code, report = self.run_comparison(wrong_size)
        self.assertEqual((code, report["status"], report["frames"]), (1, "DIFFERENT", []))
        self.assertIn("GRID_MISMATCH", self.findings_by_code(report))
        wrong_size.save(self.reference)
        code, report = self.run_comparison(self.atlas)
        self.assertEqual((code, report["status"], report["reference"]["status"]), (2, "ERROR", "ERROR"))

    def test_reference_hash_mismatch_blocks_all_frame_metrics(self):
        changed = self.atlas.copy()
        changed.putpixel((30, 25), (70, 75, 82, 255))
        changed.save(self.reference)
        code, report = self.run_comparison(self.atlas)
        self.assertEqual((code, report["status"], report["frames"]), (1, "UNVERIFIED", []))
        self.assertNotEqual(report["reference"]["actual_rgba_sha256"],
                            report["reference"]["expected_rgba_sha256"])

    def test_missing_reference_or_invalid_comparison_configuration_is_an_input_error(self):
        self.reference.rename(self.reference.with_suffix(".backup"))
        code, report = self.run_comparison(self.atlas)
        self.assertEqual((code, report["status"]), (2, "ERROR"))
        self.assertIn("approved.png", self.findings_by_code(report)["INPUT_ERROR"]["message"])
        sheet = self.profile["sprite_sheet"]
        sheet["comparison"]["thresholds"] = {"min_silhouette_iou": True}
        code, report = self.run_comparison()
        self.assertEqual((code, report["status"]), (2, "ERROR"))
        self.assertIn("min_silhouette_iou", self.findings_by_code(report)["INPUT_ERROR"]["message"])

    def test_profile_without_comparison_remains_valid_for_legacy_validation(self):
        self.profile["sprite_sheet"].pop("comparison")
        code, report = self.run_comparison(self.atlas)
        self.assertEqual((code, report["status"]), (1, "UNVERIFIED"))
        code, report = command("validate_sprite.py", self.candidate, "--profile", self.profile_path)
        self.assertEqual((code, report["ok"]), (0, True))


if __name__ == "__main__":
    unittest.main()
