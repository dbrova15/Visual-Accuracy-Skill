"""Build a small deterministic Blender fixture with recognizable depth planes."""

import argparse
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def material(name, rgb):
    value = bpy.data.materials.new(name)
    value.use_nodes = True
    shader = value.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = 0.68
    return value


def block(name, corner, opposite, height, rgb):
    position = ((corner[0]+opposite[0])/2, (corner[1]+opposite[1])/2, height/2)
    bpy.ops.mesh.primitive_cube_add(size=1, location=position)
    item = bpy.context.object
    item.name = name
    item.dimensions = (opposite[0]-corner[0], opposite[1]-corner[1], height)
    item.data.materials.append(material(name, rgb))


def area(scene, name, position, energy, size):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = energy
    light.shape = "DISK"
    light.size = size
    item = bpy.data.objects.new(name, light)
    scene.collection.objects.link(item)
    item.location = position
    item.rotation_euler = (-Vector(position)).to_track_quat("-Z", "Y").to_euler()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", required=True, type=Path)
    options = cli.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    path = options.output.resolve()
    if path.suffix.lower() != ".blend" or path.exists() or bpy.data.filepath:
        raise RuntimeError("Run with factory startup and a new .blend path")
    for item in list(bpy.context.scene.objects):
        bpy.data.objects.remove(item, do_unlink=True)

    scene = bpy.context.scene
    scene.name = "Three orthographic depth blocks"
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.57, 0.63, 0.72, 1)
    background.inputs["Strength"].default_value = 0.48
    bpy.ops.mesh.primitive_plane_add(size=200)
    ground = bpy.context.object
    ground.name = "Ground"
    ground.data.materials.append(material("Neutral ground", (0.52, 0.55, 0.60)))
    block("Blue tower", (-1.42, -1.53), (-0.04, -0.22), 2.15, (0.105, 0.235, 0.67))
    block("Orange block", (-1.57, 0.07), (-0.10, 1.48), 1.23, (0.75, 0.235, 0.09))
    block("Teal block", (0.14, -0.73), (1.68, 0.83), 0.92, (0.10, 0.44, 0.37))
    area(scene, "Key", (1.1, -4, 7), 720, 4)
    area(scene, "Fill", (-4, 2.8, 5.5), 420, 5)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


if __name__ == "__main__":
    main()
