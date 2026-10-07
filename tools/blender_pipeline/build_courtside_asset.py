"""Build an original Blender courtside asset pack.

Run inside Blender's Python, for example:

    blender -b --python build_courtside_asset.py -- \
      --output-dir ./exports --players-per-team 5

This is a production scaffold, not a source of real player likenesses. It creates
an NBA-standard court and bone-parented proxy athletes so the export contract can
be tested before licensed meshes are supplied. Replace the proxy collections with
approved skinned meshes while keeping the skeleton names and manifest contract.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

try:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore
except ImportError:  # Allows syntax checks outside Blender.
    bpy = None
    Vector = None


FT = 0.3048
COURT_W = 50 * FT
COURT_L = 94 * FT
RIM_H = 10 * FT
RIM_INSET = 5.25 * FT

TEAM_COLORS = {"HOU": (0.80, 0.03, 0.20, 1.0), "DAL": (0.02, 0.28, 0.55, 1.0)}

BONES = [
    ("root", None, (0, 0, 0), (0, 0.10, 0)),
    ("pelvis", "root", (0, 0.92, 0), (0, 1.08, 0)),
    ("spine", "pelvis", (0, 1.08, 0), (0, 1.38, 0)),
    ("chest", "spine", (0, 1.38, 0), (0, 1.62, 0)),
    ("neck", "chest", (0, 1.62, 0), (0, 1.75, 0)),
    ("head", "neck", (0, 1.75, 0), (0, 1.96, 0)),
    ("clavicle.L", "chest", (-0.02, 1.57, 0), (-0.28, 1.57, 0)),
    ("upper_arm.L", "clavicle.L", (-0.28, 1.57, 0), (-0.58, 1.30, 0)),
    ("lower_arm.L", "upper_arm.L", (-0.58, 1.30, 0), (-0.70, 1.03, -0.02)),
    ("hand.L", "lower_arm.L", (-0.70, 1.03, -0.02), (-0.73, 0.94, -0.03)),
    ("clavicle.R", "chest", (0.02, 1.57, 0), (0.28, 1.57, 0)),
    ("upper_arm.R", "clavicle.R", (0.28, 1.57, 0), (0.58, 1.30, 0)),
    ("lower_arm.R", "upper_arm.R", (0.58, 1.30, 0), (0.70, 1.03, -0.02)),
    ("hand.R", "lower_arm.R", (0.70, 1.03, -0.02), (0.73, 0.94, -0.03)),
    ("upper_leg.L", "pelvis", (-0.13, 0.95, 0), (-0.18, 0.53, 0)),
    ("lower_leg.L", "upper_leg.L", (-0.18, 0.53, 0), (-0.19, 0.10, 0)),
    ("foot.L", "lower_leg.L", (-0.19, 0.10, 0), (-0.19, 0.05, -0.16)),
    ("toe.L", "foot.L", (-0.19, 0.05, -0.16), (-0.19, 0.05, -0.27)),
    ("upper_leg.R", "pelvis", (0.13, 0.95, 0), (0.18, 0.53, 0)),
    ("lower_leg.R", "upper_leg.R", (0.18, 0.53, 0), (0.19, 0.10, 0)),
    ("foot.R", "lower_leg.R", (0.19, 0.10, 0), (0.19, 0.05, -0.16)),
    ("toe.R", "foot.R", (0.19, 0.05, -0.16), (0.19, 0.05, -0.27)),
]


def require_blender() -> None:
    if bpy is None:
        raise RuntimeError("This script must run inside Blender's bundled Python")


def material(name: str, rgba: tuple[float, float, float, float], roughness: float = 0.75):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def mesh_object(name: str, mesh, mat, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    if mat:
        obj.data.materials.append(mat)
    return obj


def box(name: str, size: tuple[float, float, float], location, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


def cylinder_between(name: str, a, b, radius: float, mat):
    a, b = Vector(a), Vector(b)
    delta = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=radius, depth=delta.length, location=(a + b) / 2)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(delta.normalized())
    obj.data.materials.append(mat)
    return obj


def polyline(name: str, points, mat, bevel: float = 0.018):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = bevel
    curve.bevel_resolution = 2
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for p, co in zip(spline.points, points):
        p.co = (*co, 1.0)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_court():
    court = bpy.data.collections.new("COURT_HQ_ORIGINAL")
    bpy.context.scene.collection.children.link(court)
    floor_mat = material("Court maple", (0.86, 0.72, 0.50, 1), 0.55)
    line_mat = material("Court lines", (0.96, 0.95, 0.88, 1), 0.55)
    rim_mat = material("Rim", (0.80, 0.22, 0.04, 1), 0.45)
    metal_mat = material("Hoop metal", (0.28, 0.32, 0.34, 1), 0.40)
    floor = box("court_floor", (COURT_W, 0.08, COURT_L), (0, -0.04, 0), floor_mat)
    floor.users_collection[0].objects.unlink(floor)
    court.objects.link(floor)
    floor["asset_role"] = "court_surface"
    w, l = COURT_W / 2, COURT_L / 2
    for name, pts in {
        "boundary": [(-w, 0.01, -l), (w, 0.01, -l), (w, 0.01, l), (-w, 0.01, l), (-w, 0.01, -l)],
        "midcourt": [(-w, 0.012, 0), (w, 0.012, 0)],
    }.items():
        obj = polyline(name, pts, line_mat)
        obj.users_collection[0].objects.unlink(obj)
        court.objects.link(obj)
    # Key/paint rectangles and free throw circles are kept deliberately simple;
    # the authored material can be replaced with venue-specific court art later.
    for side in (-1, 1):
        baseline = side * l
        rim_z = side * (l - RIM_INSET)
        ft_z = side * (l - 19 * FT)
        key = [(-8 * FT, 0.014, baseline), (-8 * FT, 0.014, ft_z), (8 * FT, 0.014, ft_z), (8 * FT, 0.014, baseline)]
        obj = polyline(f"key_{side}", key + [key[0]], line_mat)
        obj.users_collection[0].objects.unlink(obj)
        court.objects.link(obj)
        arc = [(6 * FT * math.cos(math.pi * i / 40), 0.014, ft_z + side * 6 * FT * math.sin(math.pi * i / 40)) for i in range(41)]
        obj = polyline(f"free_throw_{side}", arc, line_mat)
        obj.users_collection[0].objects.unlink(obj)
        court.objects.link(obj)
        rim = bpy.data.collections.new(f"HOOP_{side}")
        court.children.link(rim)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.2286, minor_radius=0.014, major_segments=40, location=(0, RIM_H, rim_z), rotation=(math.pi / 2, 0, 0))
        ring = bpy.context.object
        ring.name = f"rim_{side}"
        ring.data.materials.append(rim_mat)
        ring.users_collection[0].objects.unlink(ring)
        rim.objects.link(ring)
        board = box(f"backboard_{side}", (1.83, 1.07, 0.08), (0, 3.6576, side * (l - 4 * FT)), metal_mat)
        board.users_collection[0].objects.unlink(board)
        rim.objects.link(board)
        post = cylinder_between(f"post_{side}", (0, 0, side * (l + 0.5)), (0, 3.7, side * (l + 0.5)), 0.08, metal_mat)
        post.users_collection[0].objects.unlink(post)
        rim.objects.link(post)
    court["asset_id"] = "court_standard_hq_scaffold"
    court["evidence_kind"] = "illustrative"
    court["venue_status"] = "pending_official_confirmation"
    return court


def create_armature(name: str):
    data = bpy.data.armatures.new(name + "_Armature")
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for bone_name, parent_name, head, tail in BONES:
        bone = data.edit_bones.new(bone_name)
        bone.head = head
        bone.tail = tail
        if parent_name:
            bone.parent = data.edit_bones.get(parent_name)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj["skeleton_schema"] = "nba_humanoid_v1"
    obj["up_axis"] = "Y"
    return obj


def bone_part(name: str, armature, bone_name: str, location, scale, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    # Preserve the authored world position while assigning a bone parent. Without
    # this matrix round-trip, the armature's (x, z) placement can be applied twice.
    authored_world = obj.matrix_world.copy()
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_world = authored_world
    obj["binding"] = "bone_parented_proxy"
    return obj


def create_proxy_player(team: str, slot: int, x: float, z: float):
    root = bpy.data.collections.new(f"PLAYER_{team}_{slot:02d}")
    bpy.context.scene.collection.children.link(root)
    arm = create_armature(f"{team}_{slot:02d}_rig")
    arm.users_collection[0].objects.unlink(arm)
    root.objects.link(arm)
    arm.location = (x, 0, z)
    jersey = material(f"{team}_jersey", TEAM_COLORS[team])
    skin = material("generic_skin", (0.48, 0.28, 0.16, 1), 0.8)
    dark = material("shoe", (0.02, 0.025, 0.03, 1), 0.65)
    bone_part(f"{team}_{slot:02d}_torso", arm, "chest", (x, 1.47, z), (0.25, 0.31, 0.14), jersey)
    bone_part(f"{team}_{slot:02d}_head", arm, "head", (x, 1.88, z), (0.13, 0.16, 0.13), skin)
    for side, sx in (("L", -1), ("R", 1)):
        bone_part(f"{team}_{slot:02d}_hand_{side}", arm, f"hand.{side}", (x + sx * 0.72, 0.98, z), (0.06, 0.08, 0.06), skin)
        bone_part(f"{team}_{slot:02d}_shoe_{side}", arm, f"foot.{side}", (x + sx * 0.19, 0.06, z - 0.08), (0.09, 0.04, 0.18), dark)
    arm["entity_ref"] = f"{team}_slot_{slot:02d}"
    arm["asset_role"] = "stylized_no_likeness_proxy"
    arm["license_status"] = "project_original_demo"
    return root


def save_and_export(output_dir: Path, players_per_team: int):
    output_dir.mkdir(parents=True, exist_ok=True)
    blend_path = output_dir / "courtside_proxy.blend"
    glb_path = output_dir / "courtside_proxy.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB", export_apply=True, export_animations=True, export_skins=True)
    manifest = {
        "manifest_version": "asset_manifest.v1",
        "asset_id": "courtside_proxy_blender_scaffold",
        "evidence_kind": "illustrative",
        "venue_status": "pending_official_confirmation",
        "coordinate_frame": {"name": "court_m", "units": "m", "up_axis": "Y"},
        "players_per_team": players_per_team,
        "files": {"blend": blend_path.name, "glb": glb_path.name},
        "skeleton_schema": "nba_humanoid_v1",
        "license_status": "project_original_demo",
        "replace_before_competition": ["proxy_meshes", "venue_materials", "roster_manifest", "official approval"],
    }
    (output_dir / "asset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv=None):
    require_blender()
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("exports/courtside_proxy"))
    parser.add_argument("--players-per-team", type=int, default=5)
    args = parser.parse_args(argv)
    bpy.ops.object.mode_set(mode="OBJECT") if bpy.context.object and bpy.context.object.mode != "OBJECT" else None
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    build_court()
    spots = [(-5.0, -8.0), (0.0, -7.0), (5.0, -8.0), (-2.0, -1.5), (2.0, -1.5)]
    for team, offset in (("HOU", 0.0), ("DAL", 1.0)):
        for slot in range(1, args.players_per_team + 1):
            x, z = spots[(slot - 1) % len(spots)]
            create_proxy_player(team, slot, x + (0.7 if team == "DAL" else 0), z + offset)
    save_and_export(args.output_dir, args.players_per_team)
    print(f"[blender-pipeline] exported {args.output_dir}")


if __name__ == "__main__":
    cli = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    main(cli)
