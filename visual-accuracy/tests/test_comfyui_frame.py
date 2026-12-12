"""Exercise local ComfyUI orchestration and single-frame profile checks."""

import argparse
import hashlib
import io
import json
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from comfyui_client import ComfyClient
from generate_comfyui_frame import run
from raster import load_raster
from sprite_frame_profile import prepare_frame_profile


@contextmanager
def server_with(responses):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def serve(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            route = self.path.split("?", 1)[0]
            requests.append((self.command, route, body))
            status, data = responses[self.command, route]
            if not isinstance(data, bytes):
                data = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = serve

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            worker.join()


class FramePilot(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.profile = self.create_profile()
        self.target = prepare_frame_profile(self.profile, "NE", 3)
        self.pose = self.folder / "pose.png"
        self.target.reference_cell.save(self.pose)
        self.workflow = self.folder / "workflow.json"
        self.bindings = self.folder / "bindings.json"
        self.workflow.write_text(json.dumps({
            "1": {"class_type": "LoadImage", "inputs": {"image": "original.png"}},
            "2": {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": "test"}},
            "3": {"class_type": "ControlNetApplyAdvanced", "inputs": {"image": ["1", 0]}},
            "4": {"class_type": "TestSampler", "inputs": {"conditioning": ["3", 0]}},
        }), encoding="utf-8")
        self.bindings.write_text(json.dumps({
            "pose": {"node_id": "1", "input": "image"}, "output_node": "2",
        }), encoding="utf-8")
        self.output = {"filename": "test.png", "subfolder": "test", "type": "output"}
        self.responses = {
            ("POST", "/upload/image"): (200, {"name": "pose.png", "subfolder": "", "type": "input"}),
            ("POST", "/prompt"): (200, {"prompt_id": "job"}),
            ("GET", "/history/job"): (200, self.history([self.output])),
            ("GET", "/view"): (200, self.pose.read_bytes()),
        }

    def create_profile(self):
        cell = Image.new("RGBA", (128, 128))
        art = ImageDraw.Draw(cell)
        art.rectangle((54, 12, 70, 78), fill="white")
        art.line(((66, 70), (78, 102)), fill="white", width=4)
        art.line(((59, 70), (43, 112)), fill="white", width=4)
        images = {"approved.png": (4, 4), "scale.png": (2, 2)}
        for name, (columns, rows) in images.items():
            atlas = Image.new("RGBA", (128 * columns, 128 * rows))
            for row in range(rows):
                for col in range(columns):
                    atlas.paste(cell, (128 * col, 128 * row))
            atlas.save(self.folder / name)
            if name == "approved.png":
                digest = hashlib.sha256(atlas.tobytes()).hexdigest()
        directions = ["SW", "SE", "NW", "NE"]
        profile = {
            "id": "test", "technical": {"width_px": 128, "height_px": 128, "format": "PNG",
                                       "alpha": "transparent", "pivot_px": [64, 112]},
            "sprite_sheet": {
                "columns": 4, "row_directions": directions, "alpha_cutoff": 128,
                "scale": {"reference": {"path": "scale.png", "columns": 2,
                                        "directions": directions, "pivot_px": [64, 112]}, "tolerance_px": 2},
                "comparison": {
                    "reference": {"path": "approved.png", "rgba_sha256": digest},
                    "slot_labels": [[f"{d} {p}" for p in ("contact 1", "passing 1", "contact 2", "passing 2")]
                                    for d in directions],
                },
            },
        }
        path = self.folder / "profile.json"
        path.write_text(json.dumps(profile), encoding="utf-8")
        return path

    def history(self, images):
        return {"job": {"status": {"completed": True, "status_str": "success"},
                        "outputs": {"2": {"images": images}}}}

    def run_with_server(self, **options):
        with server_with(self.responses) as (server, requests):
            return self.invoke(server, **options), requests

    def invoke(self, server, **options):
        args = dict(
            server=server, workflow=self.workflow, bindings=self.bindings, pose=self.pose,
            design_reference=None, profile=self.profile, direction="NE", phase=3, timeout=2,
            output_dir=self.folder, animal_reference=None, species=None, control=None, reference=None,
        )
        args.update(options)
        return run(argparse.Namespace(**args))

    def pose_format(self, name):
        bindings = json.loads(self.bindings.read_text(encoding="utf-8"))
        bindings["pose_format"] = name
        self.bindings.write_text(json.dumps(bindings), encoding="utf-8")

    def png_bytes(self, image):
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        return stream.getvalue()

    def test_one_job_and_provenance_with_visual_review_pending(self):
        originals = {path: path.read_bytes() for path in (self.workflow, self.pose, self.profile)}
        report, requests = self.run_with_server()
        self.assertEqual(report["status"], "AWAITING_REVIEW")
        self.assertEqual(report["pose_format"], "openpose")
        self.assertEqual(report["visual_review"], "NOT_VERIFIED")
        self.assertEqual(report["technical"]["expected_pivot_px"], [64, 112])
        self.assertEqual(report["technical"]["pivot_status"], "NOT_VERIFIED")
        self.assertEqual(report["technical"]["scale"]["reference_height_px"], 100)
        self.assertEqual(report["reference"]["label"], "NE contact 2")
        self.assertEqual(report["pose"]["sha256"], hashlib.sha256(self.pose.read_bytes()).hexdigest())
        self.assertEqual(Path(report["candidate"]).read_bytes(), self.pose.read_bytes())
        self.assertEqual(json.loads(Path(report["report_path"]).read_text(encoding="utf-8")), report)
        self.assertEqual([(verb, route) for verb, route, _ in requests], [
            ("POST", "/upload/image"), ("POST", "/prompt"), ("GET", "/history/job"), ("GET", "/view"),
        ])
        self.assertIn(self.pose.read_bytes(), requests[0][2])
        self.assertEqual(json.loads(requests[1][2])["prompt"]["1"]["inputs"]["image"], "pose.png")
        for path, content in originals.items():
            self.assertEqual(path.read_bytes(), content)

    def test_workflow_rejection_and_ambiguous_submission(self):
        for http_status, response, code in (
            (400, {"node_errors": {"1": "missing model"}}, "WORKFLOW_REJECTED"),
            (200, b"broken reply", "SUBMISSION_UNKNOWN"),
        ):
            with self.subTest(code=code):
                self.responses["POST", "/prompt"] = http_status, response
                report, requests = self.run_with_server()
                self.assertEqual(report["error"]["code"], code)
                self.assertIsNone(report["candidate"])
                self.assertEqual([route for _, route, _ in requests].count("/prompt"), 1)

    def test_error_multiple_outputs_and_corrupt_png(self):
        for history, output, code in (
            ({"job": {"status": {"status_str": "error", "messages": ["bad node"]}}}, b"", "EXECUTION_ERROR"),
            (self.history([self.output, self.output]), b"", "OUTPUT_COUNT"),
            (self.history([self.output]), b"invalid image", "INVALID_OUTPUT"),
        ):
            with self.subTest(code=code):
                self.responses["GET", "/history/job"] = 200, history
                self.responses["GET", "/view"] = 200, output
                report, _ = self.run_with_server()
                self.assertEqual(report["prompt_id"], "job")
                self.assertEqual(report["error"]["code"], code)
                self.assertIsNone(report["candidate"])

    def test_timeout_retains_job_without_second_submission(self):
        self.responses["GET", "/history/job"] = 200, {}
        with patch.object(ComfyClient, "start", return_value=("job", 0)):
            report, requests = self.run_with_server()
        self.assertEqual(report["prompt_id"], "job")
        self.assertEqual(report["error"]["code"], "TIMEOUT")
        self.assertEqual([route for _, route, _ in requests], ["/upload/image"])

    def test_non_local_server_is_rejected(self):
        report = self.invoke("http://192.0.2.1:8188")
        self.assertEqual(report["error"]["code"], "INPUT_ERROR")
        self.assertIsNone(report["prompt_id"])

    def test_pose_branch_must_feed_the_selected_output(self):
        graph = json.loads(self.workflow.read_text(encoding="utf-8"))
        graph["2"]["inputs"]["images"] = ["1", 0]
        self.workflow.write_text(json.dumps(graph), encoding="utf-8")
        report, requests = self.run_with_server()
        self.assertIn("ControlNet", report["error"]["message"])
        self.assertEqual(requests, [])

    def test_dwpose_uses_existing_sprite_profile(self):
        self.pose_format("dwpose")
        report, _ = self.run_with_server()
        self.assertEqual(report["pose_format"], "dwpose")
        self.assertTrue(report["technical"]["ok"])
        self.assertEqual(report["technical"]["expected_pivot_px"], [64, 112])

    def test_animal_pose_reference_and_unverified_visual_checks(self):
        self.pose_format("animal-pose")
        params = dict(profile=None, direction=None, phase=None, animal_reference=self.pose, species="dog")
        report, _ = self.run_with_server(**params)
        self.assertEqual(report["status"], "AWAITING_REVIEW")
        self.assertEqual(report["reference"]["species"], "dog")
        self.assertIsNone(report["profile_path"])
        self.assertEqual(report["technical"]["visual_checks"], dict.fromkeys(
            ("species", "anatomy", "ground_contact"), "NOT_VERIFIED"))
        smaller = self.target.reference_cell.resize((96,96))
        self.responses["GET", "/view"] = 200, self.png_bytes(smaller)
        report, _ = self.run_with_server(**params)
        self.assertEqual(report["status"], "TECHNICAL_FAILED")

    def test_pose_variants_reject_incompatible_input_before_upload(self):
        for pose_format, options, message in (
            ("animal-pose", {}, "--animal-reference"),
            ("dwpose", {"animal_reference": self.pose, "species": "dog"}, "animal-pose"),
            ("unknown", {}, "pose_format"),
        ):
            with self.subTest(pose_format=pose_format):
                self.pose_format(pose_format)
                report, requests = self.run_with_server(**options)
                self.assertIn(message, report["error"]["message"])
                self.assertEqual(requests, [])

    def test_blank_pose_map_rejected_for_dwpose(self):
        self.pose_format("dwpose")
        Image.new("RGB",(128,128)).save(self.pose)
        report, requests = self.run_with_server()
        self.assertIn("nonempty PNG pose map", report["error"]["message"])
        self.assertEqual(requests, [])

    def test_invalid_technical_output_is_retained_without_approval(self):
        original = self.target.reference_cell
        short = Image.new("RGBA", original.size)
        short.paste(original, (0, 7))
        edge = original.copy()
        edge.putpixel((0, 2), (255, 0, 0, 255))
        examples = (
            (original.resize((127, 128)), "size_px"),
            (original.convert("RGB"), "transparent"),
            (Image.new("RGBA", original.size), "no visible foreground"),
            (edge, "touches the frame border"),
            (short, "profile tolerance"),
        )
        for image, issue in examples:
            with self.subTest(issue=issue):
                self.responses["GET", "/view"] = 200, self.png_bytes(image)
                report, _ = self.run_with_server()
                self.assertEqual(report["status"], "TECHNICAL_FAILED")
                self.assertTrue(Path(report["candidate"]).is_file())
                self.assertTrue(any(issue in message for message in report["technical"]["issues"]))

    def test_modified_pose_can_pass_technical_checks_without_verifying_contact(self):
        swapped = self.target.reference_cell.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        swapped.save(self.pose)
        metadata, image = load_raster(self.pose)
        result = self.target.check(metadata, image)
        self.assertTrue(result["ok"])
        self.assertEqual(result["pivot_status"], "NOT_VERIFIED")

    def test_rejects_modified_reference_fingerprint(self):
        data = json.loads(self.profile.read_text(encoding="utf-8"))
        atlas = data["sprite_sheet"]["comparison"]["reference"]
        stale = self.folder / "stale-atlas.png"
        with Image.open(self.folder / atlas["path"]) as image:
            image.putpixel((0, 0), (255, 255, 255, 255))
            image.save(stale)
        atlas["path"] = stale.name
        local_profile = self.folder / "stale-profile.json"
        local_profile.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            prepare_frame_profile(local_profile, "NE", 3)
