"""Render player and colleague studies with the zombie's box-shaped body.

This is a new comparison experiment; the original rounded worker renderer is
left untouched. Run with Blender::

    blender --background --python blender_box_characters.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

FRAME_COUNT = 16
RENDER_SIZE = 128
HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = HERE / "blender-output-box"
COLORS = {
    "skin": (0.91, 0.68, 0.50, 1.0),
    "hair": (0.16, 0.075, 0.035, 1.0),
    "hair_female": (0.22, 0.075, 0.035, 1.0),
    "hair_colleague": (0.045, 0.018, 0.010, 1.0),
    "eyes": (0.025, 0.02, 0.018, 1.0),
    "shirt": (0.88, 0.92, 0.94, 1.0),
    "shirt_colleague": (0.16, 0.58, 0.38, 1.0),
    "trousers": (0.055, 0.085, 0.15, 1.0),
    "shoes": (0.055, 0.035, 0.025, 1.0),
    "player_accent": (0.025, 0.18, 0.78, 1.0),
    "buddy_accent": (0.0, 0.48, 0.40, 1.0),
}


def _arguments() -> tuple[Path, int, str]:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    output, frames, person = DEFAULT_OUTPUT, FRAME_COUNT, "both"
    for index, value in enumerate(args):
        if value == "--output-dir" and index + 1 < len(args):
            output = Path(args[index + 1]).resolve()
        elif value == "--frames" and index + 1 < len(args):
            frames = int(args[index + 1])
        elif value == "--person" and index + 1 < len(args):
            person = args[index + 1]
    return output, frames, person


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
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    return material


def _ico(name: str, location: tuple[float, float, float], scale: tuple[float, float, float], material: bpy.types.Material, parent: bpy.types.Object) -> bpy.types.Object:
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.0, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = False
    obj.parent = parent
    return obj


def _box(name: str, location: tuple[float, float, float], scale: tuple[float, float, float], material: bpy.types.Material, parent: bpy.types.Object) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(value * 2 for value in scale)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    obj.parent = parent
    return obj


def _make_character(person: str) -> bpy.types.Object:
    materials = {name: _material(name, color) for name, color in COLORS.items()}
    root = bpy.data.objects.new(f"Box{person.title()}Root", None)
    bpy.context.collection.objects.link(root)
    shirt = materials["shirt_colleague" if person == "colleague" else "shirt"]
    if person == "colleague":
        hair = materials["hair_colleague"]
    elif person == "female":
        hair = materials["hair_female"]
    else:
        hair = materials["hair"]
    accent = materials["buddy_accent" if person == "colleague" else "player_accent"]

    # The torso is intentionally a plain cuboid: this is the key comparison
    # against the rounded worker and the already-approved square zombie body.
    for side in (-1, 1):
        _ico(f"Leg.{side}", (side * 0.23, 0.03, 0.58), (0.22, 0.24, 0.43), materials["trousers"], root)
        _ico(f"Shoe.{side}", (side * 0.23, -0.17, 0.16), (0.25, 0.34, 0.13), materials["shoes"], root)
        _ico(f"Arm.{side}", (side * 0.68, 0.0, 1.48), (0.22, 0.24, 0.32), shirt, root)
        _ico(f"Hand.{side}", (side * 0.70, -0.02, 1.16), (0.17, 0.19, 0.22), materials["skin"], root)
    torso_width = 0.54 if person == "female" else 0.60
    _box("Square shirt torso", (0.0, 0.02, 1.45), (torso_width, 0.42, 0.50), shirt, root)
    _ico("Neck", (0.0, 0.0, 2.04), (0.20, 0.18, 0.20), materials["skin"], root)
    _ico("Head", (0.0, -0.01, 2.60), (0.64, 0.56, 0.64), materials["skin"], root)
    hair_center = (0.0, 0.10, 2.84) if person == "female" else (0.0, 0.12, 2.91)
    hair_scale = (0.65, 0.58, 0.46) if person == "female" else (0.65, 0.58, 0.38)
    _ico("Hair", hair_center, hair_scale, hair, root)
    if person == "female":
        # Side locks begin high on the hair mass and frame the cheeks without
        # adding a separate floating fringe in the front view.
        for side in (-1, 1):
            lock = _ico(f"Female side lock.{side}", (side * 0.49, -0.27, 2.65), (0.12, 0.13, 0.45), hair, root)
            lock.rotation_euler[1] = side * 0.12
        _ico("Female short nape", (0.0, 0.38, 2.45), (0.46, 0.17, 0.25), hair, root)
    for side in (-1, 1):
        _ico(f"Eye.{side}", (side * 0.22, -0.55, 2.67), (0.075, 0.012, 0.052), materials["eyes"], root)
    # A single flat accent keeps the player/buddy distinction at sprite scale.
    _box("Chest accent", (0.0, -0.435, 1.48), (0.10, 0.018, 0.20), accent, root)
    return root


def _look_at(obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _setup_scene() -> bpy.types.Scene:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = RENDER_SIZE
    scene.render.resolution_y = RENDER_SIZE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = False
    scene.display.shading.show_cavity = False
    camera_data = bpy.data.cameras.new("Fixed orthographic camera")
    camera = bpy.data.objects.new("Fixed orthographic camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (0.0, -5.5, 14.5)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 4.3
    _look_at(camera, (0.0, 0.0, 1.55))
    scene.camera = camera
    return scene


def _render(output: Path, frames: int, person: str) -> None:
    _clear_scene()
    root = _make_character(person)
    scene = _setup_scene()
    target = output / person
    target.mkdir(parents=True, exist_ok=True)
    for frame in range(frames):
        root.rotation_euler[2] = math.pi / 2 - frame * math.tau / frames
        bpy.context.view_layer.update()
        scene.render.filepath = str(target / f"frame_{frame:02d}.png")
        bpy.ops.render.render(write_still=True)


def main() -> None:
    output, frames, person = _arguments()
    people = ("player", "female", "colleague") if person == "both" else (person,)
    if any(value not in {"player", "female", "colleague"} for value in people):
        raise ValueError(f"Unknown person: {person}")
    output.mkdir(parents=True, exist_ok=True)
    for value in people:
        _render(output, frames, value)
    print(f"Rendered {frames} box-body directions for {', '.join(people)} to {output}")


main()
