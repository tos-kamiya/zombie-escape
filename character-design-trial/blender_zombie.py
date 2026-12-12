"""Render a deliberately low-cost zombie study in the existing character style.

Run with Blender, for example::

    blender --background --python blender_zombie.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

FRAME_COUNT = 16
RENDER_SIZE = 128
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "blender-output-zombie"
COLORS = {
    "skin": (0.34, 0.48, 0.39, 1.0),
    "skin_shadow": (0.20, 0.29, 0.25, 1.0),
    "shirt": (0.24, 0.045, 0.035, 1.0),
    "shirt_shadow": (0.10, 0.018, 0.016, 1.0),
    "trousers": (0.075, 0.085, 0.11, 1.0),
    "shoes": (0.035, 0.025, 0.022, 1.0),
    "eyes": (0.78, 0.88, 0.56, 1.0),
}


def _arguments() -> tuple[Path, int, str, int]:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    output, frames, style, size = DEFAULT_OUTPUT_DIR, FRAME_COUNT, "flat", RENDER_SIZE
    for index, value in enumerate(args):
        if value == "--output-dir" and index + 1 < len(args):
            output = Path(args[index + 1]).resolve()
        elif value == "--frames" and index + 1 < len(args):
            frames = int(args[index + 1])
        elif value == "--style" and index + 1 < len(args):
            style = args[index + 1]
        elif value == "--size" and index + 1 < len(args):
            size = int(args[index + 1])
    return output, frames, style, size


def _clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for datablock in list(datablocks):
            datablocks.remove(datablock)


def _material(name: str, color: tuple[float, float, float, float]) -> bpy.types.Material:
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = color
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return material


def _chunk(name: str, location: tuple[float, float, float], radii: tuple[float, float, float], material: bpy.types.Material, parent: bpy.types.Object, rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> bpy.types.Object:
    """One coarse icosphere: cheap geometry with a readable faceted style."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.0, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = radii
    obj.rotation_euler = rotation
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = False
    obj.parent = parent
    return obj


def _make_zombie() -> bpy.types.Object:
    materials = {name: _material(name, color) for name, color in COLORS.items()}
    root = bpy.data.objects.new("ZombieRoot", None)
    bpy.context.collection.objects.link(root)

    # Same scale as the office workers, with a small forward lean.
    for side in (-1, 1):
        _chunk(f"Leg.{side}", (side * 0.23, 0.04, 0.58), (0.22, 0.24, 0.43), materials["trousers"], root, (0.0, side * 0.12, 0.0))
        _chunk(f"Bare foot.{side}", (side * 0.23, -0.18, 0.16), (0.115, 0.155, 0.060), materials["skin"], root)
    _chunk("Torn shirt torso", (0.0, 0.05, 1.43), (0.63, 0.43, 0.50), materials["shirt"], root, (math.radians(-8), 0.0, 0.0))
    _chunk("Shirt shadow", (0.0, -0.39, 1.36), (0.34, 0.025, 0.18), materials["shirt_shadow"], root)
    # Both arms hang in the relaxed reference pose.  Wall-crawling variants
    # can enlarge and reposition only the hand on the wall-facing side.
    _chunk("Left drooping forearm", (-0.67, 0.09, 1.38), (0.18, 0.20, 0.30), materials["skin_shadow"], root, (math.radians(12), 0.0, math.radians(-8)))
    _chunk("Left tiny palm", (-0.70, -0.02, 1.09), (0.045, 0.050, 0.060), materials["skin_shadow"], root, (math.radians(12), 0.0, math.radians(-8)))
    _chunk("Drooping forearm", (0.67, 0.09, 1.38), (0.18, 0.20, 0.30), materials["skin_shadow"], root, (math.radians(12), 0.0, math.radians(8)))
    _chunk("Drooping tiny palm", (0.70, -0.02, 1.09), (0.045, 0.050, 0.060), materials["skin_shadow"], root, (math.radians(12), 0.0, math.radians(8)))
    _chunk("Neck", (0.0, 0.02, 2.04), (0.19, 0.17, 0.18), materials["skin_shadow"], root)
    _chunk("Low poly head", (0.0, -0.02, 2.55), (0.61, 0.54, 0.62), materials["skin"], root, (math.radians(-10), 0.0, 0.0))
    for side in (-1, 1):
        _chunk(f"Dead eye.{side}", (side * 0.21, -0.55, 2.61), (0.075, 0.012, 0.045), materials["eyes"], root)
    return root


def _look_at(obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _setup_scene(style: str, size: int) -> bpy.types.Scene:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.display.shading.light = "FLAT" if style == "flat" else "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = style != "flat"
    scene.display.shading.show_cavity = style != "flat"
    scene.display.shading.cavity_type = "WORLD"
    scene.display.shading.curvature_ridge_factor = 1.3
    scene.display.shading.curvature_valley_factor = 0.8
    scene.display.shading.show_specular_highlight = False
    camera_data = bpy.data.cameras.new("Fixed orthographic camera")
    camera = bpy.data.objects.new("Fixed orthographic camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (0.0, -5.5, 14.5)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 4.3
    _look_at(camera, (0.0, 0.0, 1.55))
    scene.camera = camera
    return scene


def main() -> None:
    output, frames, style, size = _arguments()
    if style not in {"flat", "lit"}:
        raise ValueError(f"Unknown style: {style}")
    _clear_scene()
    root = _make_zombie()
    scene = _setup_scene(style, size)
    output.mkdir(parents=True, exist_ok=True)
    for frame in range(frames):
        root.rotation_euler[2] = math.pi / 2 - frame * math.tau / frames
        bpy.context.view_layer.update()
        scene.render.filepath = str(output / f"frame_{frame:02d}.png")
        bpy.ops.render.render(write_still=True)
    print(f"Rendered {frames} directions ({style}) to {output}")


main()
