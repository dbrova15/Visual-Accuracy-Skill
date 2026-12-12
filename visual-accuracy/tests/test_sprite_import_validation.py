"""Перевірити допуск, діагностику та історію на тимчасових атласах."""

import hashlib
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

from test_validation import command


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class SpriteImportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.history = root / "history"
        self.profile_path = root / "profile.json"
        self.candidate = root / "candidate.png"
        self.approved = root / "approved.png"
        self.scale = root / "scale.png"

        self.sheet = Image.new("RGBA", (128, 256))
        draw = ImageDraw.Draw(self.sheet)
        draw.rectangle((30, 12, 88, 113), fill="#248966")
        draw.rectangle((40, 140, 91, 241), fill="#653bc8")
        self.sheet.save(self.approved)
        self.sheet.save(self.candidate)
        self.sheet.save(self.scale)
        rows = {}
        for index, direction in enumerate(("SW", "NE")):
            height = index * 128
            row = self.sheet.crop((0, height, 128, height + 128))
            rows[direction] = {"rgba_sha256": sha256(row.tobytes()), "pivot_px": [64, 112]}
        self.profile = {
            "id": "import-test",
            "technical": {"format": "PNG", "alpha": "transparent", "width_px": 128, "height_px": 128,
                          "pivot_px": [64, 112]},
            "sprite_sheet": {
                "columns": 1, "row_directions": ["SW", "NE"], "alpha_cutoff": 128,
                "scale": {"reference": {"path": "scale.png", "columns": 1, "directions": ["SW", "NE"],
                                        "pivot_px": [64, 112]}, "tolerance_px": 2},
                "reviewed_rows": rows,
                "comparison": {"reference": {"path": "approved.png", "rgba_sha256": sha256(self.sheet.tobytes())},
                               "slot_labels": [["SW1"], ["NE1"]]},
            },
        }
        self.write_profile()

    def write_profile(self):
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")

    def check(self, expected_code, expected_status, stored=True):
        code, report = command("validate_sprite_for_import.py", self.candidate, "--profile", self.profile_path,
                               "--history-dir", self.history)
        self.assertEqual((code, report["status"], report["admitted"]),
                         (expected_code, expected_status, expected_status == "PASSED"))
        if stored:
            path = Path(report["history_path"])
            self.assertEqual(path, self.history / report["run_id"] / "report.json")
            self.assertEqual(report, json.loads(path.read_text(encoding="utf-8")))
        else:
            self.assertIsNone(report["history_path"])
        return report

    def test_concurrent_and_repeated_runs_keep_inputs_and_previous_records(self):
        files = (self.candidate, self.approved, self.scale, self.profile_path)
        before = [path.read_bytes() for path in files]
        with ThreadPoolExecutor(max_workers=2) as executor:
            pending = [executor.submit(self.check, 0, "PASSED") for _ in range(2)]
            first, second = [item.result() for item in pending]
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertEqual(first["schema_version"], 1)
        self.assertEqual(datetime.fromisoformat(first["checked_at_utc"]).tzinfo, timezone.utc)
        self.assertEqual(first["comparison"]["summary"]["passed"], 2)
        for key, content in zip(("candidate", "approved_atlas", "scale_reference", "profile"), before):
            self.assertEqual(first[key]["sha256"], sha256(content))
        self.assertEqual(before, [path.read_bytes() for path in files])
        recorded = Path(first["history_path"]).read_bytes()
        self.profile["revision_note"] = "Друга редакція"
        self.write_profile()
        third = self.check(0, "PASSED")
        self.assertEqual(third["profile"]["id"], first["profile"]["id"])
        self.assertNotEqual(third["profile"]["sha256"], first["profile"]["sha256"])
        self.assertEqual(recorded, Path(first["history_path"]).read_bytes())
        self.assertEqual(len(list(self.history.glob("*/report.json"))), 3)

    def test_scale_regression_is_localized(self):
        changed = self.sheet.copy()
        ImageDraw.Draw(changed).rectangle((0, 128, 127, 147), fill=(0, 0, 0, 0))
        changed.save(self.candidate)
        report = self.check(1, "FAILED")
        findings = [issue for issue in report["comparison"]["findings"] if issue["code"] == "SCALE_OUT_OF_RANGE"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["location"]["label"], "NE1")
        self.assertEqual((findings[0]["actual"], findings[0]["expected"]["height_px"]), (92, 100))

    def test_swapped_rows_are_flagged_without_comparing_wrong_pairs(self):
        swapped = Image.new("RGBA", self.sheet.size)
        swapped.paste(self.sheet.crop((0, 0, 128, 128)), (0, 128))
        swapped.paste(self.sheet.crop((0, 128, 128, 256)), (0, 0))
        swapped.save(self.candidate)
        report = self.check(1, "FAILED")
        comparison = report["comparison"]
        self.assertEqual(comparison["summary"]["skipped"], 2)
        self.assertEqual({item["code"] for item in comparison["findings"]}, {"ROW_ORDER_MISMATCH"})

    def test_unverified_reference_and_row_evidence_both_block(self):
        reference = self.profile["sprite_sheet"]["comparison"]["reference"]
        expected = reference["rgba_sha256"]
        reference["rgba_sha256"] = "0" * 64
        self.write_profile()
        report = self.check(1, "UNVERIFIED")
        self.assertEqual(report["approved_atlas"]["actual_rgba_sha256"], expected)
        reference["rgba_sha256"] = expected
        del self.profile["sprite_sheet"]["reviewed_rows"]["NE"]
        self.write_profile()
        report = self.check(1, "UNVERIFIED")
        self.assertEqual(report["comparison"]["profile_checks"]["pivot"], "UNVERIFIED")

    def test_input_errors_are_recorded(self):
        self.candidate.write_bytes(b"damaged image")
        report = self.check(2, "ERROR")
        self.assertEqual(report["candidate"]["sha256"], sha256(b"damaged image"))
        self.profile_path.write_text("{", encoding="utf-8")
        report = self.check(2, "ERROR")
        self.assertIsNone(report["profile"]["id"])

    def test_history_failure_prevents_admission(self):
        self.history.write_bytes(b"existing file")
        report = self.check(2, "ERROR", stored=False)
        self.assertEqual(report["comparison"]["status"], "PASSED")
        self.assertEqual(report["issues"][-1]["code"], "HISTORY_WRITE_FAILED")
        self.assertEqual(self.history.read_bytes(), b"existing file")
