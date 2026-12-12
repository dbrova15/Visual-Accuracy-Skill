"""Export registered Blender beauty and native depth PNGs from orthographic views."""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from tempfile import mkdtemp

import bpy
from mathutils import Vector


AZIMUTHS = {"SW": 225, "SE": 315, "NW": 135, "NE": 45}


def parse_args(arguments):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--target", type=float, nargs=3, default=(0, 0, 0))
    parser.add_argument("--ortho-scale", type=float, required=True)
    parser.add_argument("--distance", type=float, required=True)
    parser.add_argument("--elevation", type=float, default=35.26438968)
    parser.add_argument("--resolution", type=int, nargs=2, default=(512, 512))
    parser.add_argument("--clip", type=float, nargs=2, default=(0.1, 100))
    parser.add_argument("--depth-range", type=float, nargs=2, required=True)
    parser.add_argument("--view", action="append", choices=AZIMUTHS)
    args = parser.parse_args(arguments)
    near, far = args.depth_range
    start, end = args.clip
    values = [*args.target, args.ortho_scale, args.distance, args.elevation, near, far, start, end]
    if not all(map(math.isfinite, values)):
        parser.error("Camera and depth settings must be finite")
    if not (0 < start <= near < far <= end and start < args.distance < end):
        parser.error("Require 0 < clip start <= depth near < depth far <= clip end and visible target")
    size_limit = bpy.types.RenderSettings.bl_rna.properties["resolution_x"]
    if (args.ortho_scale <= 0 or not -90 < args.elevation < 90
            or not all(size_limit.hard_min <= value <= size_limit.hard_max for value in args.resolution)):
        parser.error("Specify valid resolution, positive orthographic scale and elevation between -90 and 90")
    args.view = args.view or list(AZIMUTHS)
    if len(set(args.view)) != len(args.view):
        parser.error("Choose each view at most once")
    return args


def file_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def configure_camera(scene, args):
    data = bpy.data.cameras.new("Visual Accuracy Orthographic")
    data.type = "ORTHO"
    data.sensor_fit = "HORIZONTAL"
    data.ortho_scale = args.ortho_scale
    data.clip_start, data.clip_end = args.clip
    camera = bpy.data.objects.new("Visual Accuracy Orthographic", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.resolution_x, scene.render.resolution_y = args.resolution
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.use_border = False
    scene.render.use_multiview = False
    scene.render.use_sequencer = False
    scene.render.use_file_extension = True
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    return camera


def make_compositor(scene, view_layer, depth_range):
    view_layer.use_pass_z = True
    scene.render.use_compositing = True
    tree = bpy.data.node_groups.new("Visual Accuracy Depth Export", "CompositorNodeTree")
    scene.compositing_node_group = tree
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    output = tree.nodes.new("NodeGroupOutput")
    layers = tree.nodes.new("CompositorNodeRLayers")
    layers.scene = scene
    layers.layer = view_layer.name
    tree.links.new(layers.outputs["Image"], output.inputs["Image"])

    normalize = tree.nodes.new("ShaderNodeMapRange")
    normalize.clamp = True
    normalize.inputs["From Min"].default_value, normalize.inputs["From Max"].default_value = depth_range
    normalize.inputs["To Min"].default_value, normalize.inputs["To Max"].default_value = 1.0, 0.0
    tree.links.new(layers.outputs["Depth"], normalize.inputs["Value"])

    depth = tree.nodes.new("CompositorNodeOutputFile")
    depth.file_name = "depth"
    depth.use_file_extension = True
    depth.save_as_render = False
    depth.format.media_type = "IMAGE"
    depth.format.file_format = "PNG"
    depth.format.color_mode = "BW"
    depth.format.color_depth = "8"
    depth.file_output_items.clear()
    depth.file_output_items.new("FLOAT", "")
    tree.links.new(normalize.outputs["Result"], depth.inputs[0])
    return depth


def aim_camera(camera, target, distance, elevation, azimuth):
    pitch, yaw = math.radians(elevation), math.radians(azimuth)
    displacement = Vector((math.cos(pitch)*math.cos(yaw), math.cos(pitch)*math.sin(yaw), math.sin(pitch)))
    camera.location = target + distance * displacement
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()


def render_view(scene, view_layer, camera, depth, folder, view, args):
    view_dir = folder / view
    view_dir.mkdir()
    depth.directory = str(view_dir)
    beauty = view_dir / "reference.png"
    scene.render.filepath = str(beauty)
    aim_camera(camera, Vector(args.target), args.distance, args.elevation, AZIMUTHS[view])
    if "FINISHED" not in bpy.ops.render.render(write_still=True, layer=view_layer.name, scene=scene.name):
        raise RuntimeError(f"Blender did not finish rendering {view}")
    depth_files = list(view_dir.glob("depth*.png"))
    if not beauty.is_file() or len(depth_files) != 1:
        raise RuntimeError(f"Expected exactly one beauty PNG and one depth PNG for {view}")
    depth_path = view_dir / "depth.png"
    if depth_files[0] != depth_path:
        depth_files[0].rename(depth_path)
    return {
        "view": view, "azimuth_deg": AZIMUTHS[view],
        "camera_to_world": [list(row) for row in camera.matrix_world],
        "reference": {"path": beauty.relative_to(folder).as_posix(), "sha256": file_digest(beauty)},
        "depth": {"path": depth_path.relative_to(folder).as_posix(), "sha256": file_digest(depth_path)},
    }


def export(args):
    if bpy.app.version < (5, 0, 0):
        raise RuntimeError("This exporter requires Blender 5.x compositor APIs")
    if not bpy.data.filepath:
        raise RuntimeError("Open a saved and authorized .blend scene in background Blender")
    source = Path(bpy.data.filepath).resolve()
    source_sha256 = file_digest(source)
    scene, layer = bpy.context.scene, bpy.context.view_layer
    args.output_dir.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="blender-references-", dir=args.output_dir.resolve()))
    camera = configure_camera(scene, args)
    depth = make_compositor(scene, layer, args.depth_range)
    views = [render_view(scene, layer, camera, depth, folder, view, args) for view in args.view]
    if file_digest(source) != source_sha256:
        raise RuntimeError("The input .blend changed during export")
    manifest = {
        "blender_version": bpy.app.version_string,
        "source": {"path": str(source), "sha256": source_sha256, "scene": scene.name,
                   "view_layer": layer.name, "frame": scene.frame_current, "engine": scene.render.engine},
        "camera": {"projection": camera.data.type, "ortho_scale": camera.data.ortho_scale,
                   "target": args.target, "distance": args.distance, "elevation_deg": args.elevation,
                   "clip": args.clip, "resolution_px": args.resolution, "pixel_aspect": [1, 1]},
        "depth": {"source_pass": "Depth", "linear_range_scene_units": args.depth_range,
                  "near_value": 255, "far_value": 0, "bit_depth": 8},
        "views": views,
    }
    with (folder / "manifest.json").open("x", encoding="utf-8") as output:
        json.dump(manifest, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(f"Manifest: {folder / 'manifest.json'}")


if __name__ == "__main__":
    export(parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
