"""Exercise geometry inputs, segment selection and exact protected pixels."""

import argparse
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from test_comfyui_frame import server_with

from comfyui_geometry import changed_pixels, editable_mask, read_geometry_workflow
from generate_comfyui_frame import run


def node(class_type, **inputs):
    return {"class_type": class_type, "inputs": inputs}


class GeometryWorkflowTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.reference = self.folder / "reference.png"
        self.control = self.folder / "control.png"
        self.workflow = self.folder / "workflow.json"
        self.bindings = self.folder / "bindings.json"
        self.candidate = self.folder / "candidate.png"
        self.image = Image.new("RGBA", (16, 16), (10, 20, 30, 255))
        self.image.save(self.reference)
        self.target = (5, 4)
        self.untouched = (6, 4)
        self.color = (255, 0, 64)
        self.blank = Image.new("RGB", self.image.size)
        self.blank.putpixel(self.target, self.color)
        self.blank.putpixel(self.untouched, (255, 0, 63))
        self.blank.save(self.control)

    def configure(self, mode):
        graph = {
            "1": node("LoadImage", image="map.png"),
            "2": node("LoadImage", image="ref.png"),
            "3": node("ControlNetApplyAdvanced", image=["1", 0]),
            "4": node("ImageCompositeMasked", destination=["2", 0], source=["3", 0]),
            "5": node("SaveImage", images=["4", 0]),
        }
        bindings = {"geometry_mode": mode, "output_node": "5", "control": {"node_id": "1", "input": "image"},
                    "reference": {"node_id": "2", "input": "image"}}
        if mode == "segmentation":
            graph["3"] = node("ImageColorToMask", image=["1", 0], color=0xff0040)
            graph["4"] = node("ImageCompositeMasked", destination=["2", 0], mask=["3", 0])
            bindings["selector_node"] = "3"
        self.workflow.write_text(json.dumps(graph), encoding="utf-8")
        self.bindings.write_text(json.dumps(bindings), encoding="utf-8")
        return graph

    def invoke(self, candidate):
        candidate.save(self.candidate)
        responses = {
            ("POST", "/upload/image"): (200, {"name": "uploaded.png", "type": "input"}),
            ("POST", "/prompt"): (200, {"prompt_id": "job"}),
            ("GET", "/history/job"): (200, {"job": {"status": {"completed": True},
                 "outputs": {"5": {"images": [{"filename": "one.png", "type": "output"}]}}}}),
            ("GET", "/view"): (200, self.candidate.read_bytes()),
        }
        with server_with(responses) as (endpoint, requests):
            result = run(argparse.Namespace(server=endpoint, timeout=2, workflow=self.workflow,
                         bindings=self.bindings, output_dir=self.folder, pose=None, control=self.control,
                         reference=self.reference, profile=None, direction=None, phase=None,
                         animal_reference=None, species=None, design_reference=None))
            return result, requests

    def test_geometry_controlnet_routes(self):
        for mode in ("depth", "canny", "lineart"):
            with self.subTest(mode=mode):
                self.configure(mode)
                report, requests = self.invoke(self.image)
                self.assertEqual(report["geometry_mode"], mode)
                self.assertEqual(report["status"], "AWAITING_REVIEW")
                self.assertEqual(report["technical"]["visual_geometry"], "NOT_VERIFIED")
                self.assertEqual([verb for verb, _, _ in requests].count("POST"), 3)

    def test_segmentation_selects_exact_rgb_and_detects_alpha_leak(self):
        self.configure("segmentation")
        result = self.image.copy()
        result.putpixel(self.target, (255, 203, 0, 255))
        report, _ = self.invoke(result)
        self.assertEqual(report["status"], "AWAITING_REVIEW")
        self.assertEqual(report["technical"]["mask"], {
            "editable_pixels": 1, "changed_inside_px": 1, "changed_outside_px": 0,
            "protected_rgba_identical": True,
        })
        result.putpixel(self.untouched, (10, 20, 30, 254))
        report, _ = self.invoke(result)
        self.assertEqual(report["status"], "TECHNICAL_FAILED")
        self.assertEqual(report["technical"]["mask"]["changed_outside_px"], 1)

    def test_inpainting_requires_binary_mask_and_changes_inside_it(self):
        self.configure("inpainting")
        report, requests = self.invoke(self.image)
        self.assertEqual(report["error"]["code"], "INPUT_ERROR")
        self.assertEqual(requests, [])
        mask = Image.new("L", self.image.size)
        mask.putpixel(self.target, 255)
        mask.save(self.control)
        report, _ = self.invoke(self.image)
        self.assertEqual(report["status"], "TECHNICAL_FAILED")
        result = self.image.copy()
        result.putpixel(self.target, (80, 20, 30, 255))
        report, _ = self.invoke(result)
        self.assertEqual(report["status"], "AWAITING_REVIEW")
        self.assertTrue(report["technical"]["mask"]["protected_rgba_identical"])

    def test_protected_transparent_rgb_counts_as_changed(self):
        mask = editable_mask(self.blank.convert("RGBA"), "segmentation", 0xff0040)
        a = Image.new("RGBA", self.image.size)
        b = a.copy()
        b.putpixel(self.untouched, (9, 0, 0, 0))
        self.assertEqual(changed_pixels(a, b, mask)["changed_outside_px"], 1)

    def test_unconnected_depth_control_is_rejected(self):
        graph = self.configure("depth")
        graph["3"] = node("LoadImage", image="other.png")
        self.workflow.write_text(json.dumps(graph), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ControlNet"):
            read_geometry_workflow(self.workflow, self.bindings)
