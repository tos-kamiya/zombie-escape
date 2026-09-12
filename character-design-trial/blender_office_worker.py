"""Build and render the selected office worker in Blender.

Run through Blender, not the project Python interpreter::

    blender --background --python blender_office_worker.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


FRAME_COUNT = 32
RENDER_SIZE = 160
ROOT_NAME = "OfficeWorkerRoot"
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "blender-output-colleague"

COLORS = {
    "shirt": (0.88, 0.92, 0.94, 1.0),
    "shirt_shadow": (0.56, 0.64, 0.69, 1.0),
    "trousers": (0.055, 0.085, 0.15, 1.0),
    "shoes": (0.055, 0.035, 0.025, 1.0),
    "skin": (0.91, 0.68, 0.50, 1.0),
    "hair": (0.16, 0.075, 0.035, 1.0),
    "eyes": (0.025, 0.02, 0.018, 1.0),
    "player_accent": (0.025, 0.18, 0.78, 1.0),
    "buddy_accent": (0.0, 0.48, 0.40, 1.0),
    "badge": (0.84, 0.88, 0.85, 1.0),
    "shirt_colleague": (0.16, 0.58, 0.38, 1.0),
    "shirt_shadow_colleague": (0.07, 0.30, 0.20, 1.0),
    "hair_colleague": (0.045, 0.018, 0.010, 1.0),
    "hair_female": (0.22, 0.075, 0.035, 1.0),
}


def _arguments() -> tuple[Path, int, str, str]:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    output_dir = DEFAULT_OUTPUT_DIR
    frames = FRAME_COUNT
    person = "colleague"
    style = "lit"
    for index, value in enumerate(args):
        if value == "--output-dir" and index + 1 < len(args):
            output_dir = Path(args[index + 1]).resolve()
        elif value == "--frames" and index + 1 < len(args):
            frames = int(args[index + 1])
        elif value == "--person" and index + 1 < len(args):
            person = args[index + 1]
        elif value == "--style" and index + 1 < len(args):
            style = args[index + 1]
    return output_dir, frames, person, style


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
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = color
    principled.inputs["Roughness"].default_value = 0.82
    return material


def _ellipsoid(
    name: str,
    location: tuple[float, float, float],
    radii: tuple[float, float, float],
    material: bpy.types.Material,
    *,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = radii
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = False
    obj.parent = parent
    return obj


def _hair_cap(
    material: bpy.types.Material,
    parent: bpy.types.Object,
) -> None:
    """Create a hair shell that follows the head's ellipsoid exactly."""
    center = (0.0, 0.0, 2.62)
    radii = (0.68, 0.60, 0.68)
    segments = 20
    rings = 7
    vertices: list[tuple[float, float, float]] = [(center[0], center[1], center[2] + radii[2])]

    for ring in range(1, rings + 1):
        for segment in range(segments):
            phi = math.tau * segment / segments
            # Local -Y is the face. The front hairline stops at the forehead;
            # the back smoothly continues down toward the nape.
            rear_amount = (math.sin(phi) + 1.0) * 0.5
            theta_max = 1.0 + rear_amount
            theta = theta_max * ring / rings
            vertices.append(
                (
                    center[0] + radii[0] * math.sin(theta) * math.cos(phi),
                    center[1] + radii[1] * math.sin(theta) * math.sin(phi),
                    center[2] + radii[2] * math.cos(theta),
                )
            )

    faces: list[tuple[int, ...]] = []
    for segment in range(segments):
        next_segment = (segment + 1) % segments
        faces.append((0, 1 + segment, 1 + next_segment))
    for ring in range(1, rings):
        row_start = 1 + (ring - 1) * segments
        next_row_start = row_start + segments
        for segment in range(segments):
            next_segment = (segment + 1) % segments
            faces.append(
                (
                    row_start + segment,
                    next_row_start + segment,
                    next_row_start + next_segment,
                    row_start + next_segment,
                )
            )

    mesh = bpy.data.meshes.new("Hair cap mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = False
    cap = bpy.data.objects.new("Hair cap", mesh)
    bpy.context.collection.objects.link(cap)
    cap.parent = parent


def _lanyard_strap(
    name: str,
    points: tuple[tuple[float, float, float], ...],
    material: bpy.types.Material,
    parent: bpy.types.Object,
) -> None:
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 0.040
    curve.bevel_resolution = 0
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, coordinates in zip(spline.points, points, strict=True):
        point.co = (*coordinates, 1.0)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    obj.parent = parent


def _make_worker(
    accent_name: str,
    *,
    shirt_name: str = "shirt",
    hair_name: str = "hair",
    short_female_hair: bool = False,
) -> bpy.types.Object:
    materials = {name: _material(name, color) for name, color in COLORS.items()}
    root = bpy.data.objects.new(ROOT_NAME, None)
    bpy.context.collection.objects.link(root)

    # A low-poly sphere/ellipsoid construction reads as a person while keeping
    # the deliberately chunky game style. Local -Y is the front.
    for side in (-1, 1):
        _ellipsoid(
            f"Leg.{side}",
            (side * 0.24, 0.02, 0.63),
            (0.23, 0.25, 0.47),
            materials["trousers"],
            parent=root,
        )
        _ellipsoid(
            f"Shoe.{side}",
            (side * 0.24, -0.16, 0.18),
            (0.27, 0.38, 0.14),
            materials["shoes"],
            parent=root,
        )

    _ellipsoid(
        "Shirt",
        (0.0, 0.0, 1.47),
        (0.66, 0.45, 0.53),
        materials[shirt_name],
        parent=root,
    )
    if short_female_hair:
        # A restrained pair of shirt-volume ellipsoids gives the chibi female
        # silhouette a small chest contour without exaggerating it.
        for side in (-1, 1):
            _ellipsoid(
                f"Subtle shirt contour.{side}",
                (side * 0.16, -0.32, 1.52),
                (0.27, 0.14, 0.14),
                materials[shirt_name],
                parent=root,
            )
    for side in (-1, 1):
        _ellipsoid(
            f"Sleeve.{side}",
            (side * 0.64, 0.0, 1.52),
            (0.27, 0.29, 0.30),
            materials[shirt_name],
            parent=root,
        )
        _ellipsoid(
            f"Forearm.{side}",
            (side * 0.68, -0.02, 1.17),
            (0.18, 0.20, 0.28),
            materials["skin"],
            parent=root,
        )

    _ellipsoid(
        "Neck",
        (0.0, 0.0, 2.08),
        (0.20, 0.18, 0.20),
        materials["skin"],
        parent=root,
    )
    _ellipsoid(
        "Head",
        (0.0, 0.0, 2.62),
        (0.64, 0.56, 0.64),
        materials["skin"],
        parent=root,
    )

    _hair_cap(materials[hair_name], root)
    if short_female_hair:
        # The female variant keeps the back short, but uses a swept anime
        # fringe and short locks that frame the cheeks.  These pieces overlap
        # the cap/head slightly so they read as attached hair rather than
        # floating ornaments when the character turns.
        fringe = _ellipsoid(
            "Swept fringe base",
            (-0.18, -0.48, 2.88),
            (0.46, 0.075, 0.13),
            materials[hair_name],
            parent=root,
        )
        fringe.rotation_euler[1] = -0.30
        fringe_tip = _ellipsoid(
            "Swept fringe tip",
            (0.20, -0.50, 2.73),
            (0.28, 0.065, 0.11),
            materials[hair_name],
            parent=root,
        )
        fringe_tip.rotation_euler[1] = -0.52
        for side in (-1, 1):
            lock = _ellipsoid(
                f"Face side hair.{side}",
                (side * 0.49, -0.30, 2.51),
                (0.12, 0.13, 0.37),
                materials[hair_name],
                parent=root,
            )
            lock.rotation_euler[1] = side * 0.12
        _ellipsoid(
            "Short hair nape",
            (0.0, 0.38, 2.45),
            (0.46, 0.17, 0.25),
            materials[hair_name],
            parent=root,
        )

    # Flat eye marks sit almost flush with the face. They remain readable after
    # downsampling but do not look like separate, protruding eyeballs.
    for side in (-1, 1):
        _ellipsoid(
            f"Eye mark.{side}",
            (side * 0.22, -0.552, 2.68),
            (0.075, 0.008, 0.052),
            materials["eyes"],
            parent=root,
        )

    accent = materials[accent_name]
    # Two narrow curves and a rounded badge make the ID lanyard, not a box.
    for side in (-1, 1):
        _lanyard_strap(
            f"Lanyard.{side}",
            (
                (side * 0.19, -0.43, 2.02),
                (side * 0.13, -0.46, 1.79),
                (side * 0.05, -0.47, 1.57),
            ),
            accent,
            root,
        )
    _ellipsoid(
        "ID badge",
        (0.0, -0.47, 1.51),
        (0.19, 0.035, 0.22),
        materials[accent_name],
        parent=root,
    )
    _ellipsoid(
        "ID color mark",
        (0.0, -0.503, 1.53),
        (0.10, 0.015, 0.035),
        materials["badge"],
        parent=root,
    )
    return root


def _look_at(obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _setup_scene(style: str) -> bpy.types.Scene:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = RENDER_SIZE
    scene.render.resolution_y = RENDER_SIZE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.display.shading.light = "FLAT" if style == "flat" else "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = style != "flat"
    scene.display.shading.show_cavity = style != "flat"
    scene.display.shading.cavity_type = "WORLD"
    scene.display.shading.curvature_ridge_factor = 1.3
    scene.display.shading.curvature_valley_factor = 0.8
    scene.display.shading.show_specular_highlight = False
    scene.display.shading.background_type = "VIEWPORT"
    scene.display.shading.background_color = (0.0, 0.0, 0.0)

    camera_data = bpy.data.cameras.new("Fixed orthographic camera")
    camera = bpy.data.objects.new("Fixed orthographic camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (0.0, -5.5, 14.5)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 4.3
    _look_at(camera, (0.0, 0.0, 1.55))
    scene.camera = camera

    world = bpy.data.worlds.new("Soft world") if bpy.data.worlds.get("World") is None else bpy.data.worlds["World"]
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.055, 0.065, 0.08, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.7

    key_data = bpy.data.lights.new("Key", "AREA")
    key_data.energy = 850
    key_data.shape = "DISK"
    key_data.size = 5.0
    key = bpy.data.objects.new("Key", key_data)
    bpy.context.collection.objects.link(key)
    key.location = (-4.0, -5.0, 8.0)
    _look_at(key, (0.0, 0.0, 2.0))

    fill_data = bpy.data.lights.new("Fill", "AREA")
    fill_data.energy = 420
    fill_data.size = 4.0
    fill = bpy.data.objects.new("Fill", fill_data)
    bpy.context.collection.objects.link(fill)
    fill.location = (4.0, 2.0, 5.0)
    _look_at(fill, (0.0, 0.0, 2.2))
    return scene


def _render_person(output_dir: Path, person: str, frames: int, style: str) -> None:
    _clear_scene()
    if person == "colleague":
        root = _make_worker(
            "buddy_accent",
            shirt_name="shirt_colleague",
            hair_name="hair_colleague",
        )
    elif person == "female":
        root = _make_worker(
            "player_accent",
            hair_name="hair_female",
            short_female_hair=True,
        )
    else:
        root = _make_worker("player_accent")
    scene = _setup_scene(style)
    if style == "flat":
        # Workbench FLAT ignores scene lights and gives each material a single
        # stable color, which survives the game's nearest-neighbor downscale.
        scene.display.shading.light = "FLAT"
    elif style != "lit":
        raise ValueError(f"Unknown style: {style}")
    person_dir = output_dir / person
    person_dir.mkdir(parents=True, exist_ok=True)

    for frame in range(frames):
        game_angle = frame * math.tau / frames
        # At game angle 90° (S), local -Y faces the fixed camera. Only the
        # character turns; the camera and its vertical axis never move.
        root.rotation_euler[2] = math.pi / 2 - game_angle
        bpy.context.view_layer.update()
        scene.render.filepath = str(person_dir / f"frame_{frame:02d}.png")
        bpy.ops.render.render(write_still=True)


def main() -> None:
    output_dir, frames, person, style = _arguments()
    output_dir.mkdir(parents=True, exist_ok=True)
    _render_person(output_dir, person, frames, style)
    print(f"Rendered {frames} directions for {person} ({style}) to {output_dir}")


main()
