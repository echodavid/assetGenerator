"""Deterministic Blender source for a stylized shoulder rocket launcher prop."""
import bpy
import math
from mathutils import Quaternion
from collision import box_collider_from_mesh


PALETTE = {
    "olive": (0.20, 0.25, 0.16, 1), "olive_light": (0.31, 0.36, 0.23, 1),
    "steel": (0.13, 0.15, 0.15, 1), "steel_light": (0.30, 0.32, 0.30, 1),
    "rubber": (0.055, 0.065, 0.06, 1), "orange": (0.85, 0.20, 0.075, 1),
    "cream": (0.72, 0.65, 0.45, 1), "glass": (0.10, 0.30, 0.32, 1),
}


def material(name, color, metallic=0.0, roughness=0.55):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = PALETTE[color]
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = PALETTE[color]
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


MATS = {key: material("Launcher_" + key, key, 0.62 if "steel" in key else 0.08)
        for key in PALETTE}


def tag(obj, part_id, mat):
    obj.name = "Launcher_" + part_id
    obj.data.materials.append(MATS[mat])
    obj["asset_id"] = "rocket-launcher"
    obj["component"] = part_id
    return obj


def box(part_id, loc, scale, mat, bevel=0.035):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = obj.modifiers.new("Soft machined edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
    return tag(obj, part_id, mat)


def cylinder(part_id, loc, radius, depth, mat, vertices=24, axis="X", radius2=None):
    if radius2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius, radius2=radius2, depth=depth, location=loc)
    obj = bpy.context.object
    if axis == "X":
        obj.rotation_euler[1] = math.pi / 2
    elif axis == "Y":
        obj.rotation_euler[0] = math.pi / 2
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    mod = obj.modifiers.new("Edge normals", "WEIGHTED_NORMAL")
    return tag(obj, part_id, mat)


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def build():
    clear_scene()
    # Main barrel is Blender +X; the dark bore and orange reinforced muzzle remain legible.
    cylinder("LaunchTube", (0, 0, 0), .135, 1.55, "olive", 32)
    cylinder("RearCap", (-.80, 0, 0), .15, .16, "rubber", 32)
    cylinder("RearRim", (-.70, 0, 0), .158, .075, "steel_light", 32)
    cylinder("MuzzleCollar", (.80, 0, 0), .205, .19, "steel_light", 32)
    cylinder("MuzzleWarningBand", (.68, 0, 0), .145, .055, "orange", 32)
    cylinder("BoreDarkness", (.902, 0, 0), .155, .012, "rubber", 32)
    cylinder("InnerBore", (.91, 0, 0), .105, .014, "steel", 32)
    for i, x in enumerate((-.53, -.18, .37, .57)):
        cylinder(f"ReinforcementBand_{i+1}", (x, 0, 0), .151, .065, "steel", 28)
    # Upper carry handle and iron sights.
    box("CarryHandleBase", (-.08, 0, .19), (.65, .105, .09), "steel")
    box("CarryHandleFrontPost", (.18, 0, .34), (.09, .085, .22), "steel_light")
    box("CarryHandleRearPost", (-.39, 0, .30), (.10, .085, .16), "steel_light")
    box("CarryHandleBridge", (-.10, 0, .40), (.56, .065, .065), "olive_light")
    box("FrontSightPost", (.61, 0, .25), (.045, .05, .23), "steel_light")
    box("FrontSightGuardLeft", (.61, -.09, .23), (.11, .035, .055), "steel")
    box("FrontSightGuardRight", (.61, .09, .23), (.11, .035, .055), "steel")
    box("RearSightAperture", (-.50, 0, .31), (.07, .11, .07), "rubber")
    # Lower handgrip and forward support.
    box("TriggerBlock", (-.20, 0, -.17), (.23, .23, .24), "steel")
    box("TriggerGuard", (-.20, 0, -.31), (.28, .20, .045), "steel_light", .015)
    box("Trigger", (-.18, 0, -.27), (.045, .04, .14), "orange", .012)
    box("RearGrip", (-.29, 0, -.47), (.18, .19, .40), "rubber", .055)
    box("RearGripPanelLeft", (-.29, -.105, -.48), (.12, .025, .26), "olive_light", .018)
    box("RearGripPanelRight", (-.29, .105, -.48), (.12, .025, .26), "olive_light", .018)
    box("ForwardSupport", (.34, 0, -.24), (.18, .22, .29), "olive_light", .045)
    box("ForwardGrip", (.34, 0, -.47), (.15, .17, .25), "rubber", .04)
    # Rivets, warning plates and raised identification stripe.
    for side in (-1, 1):
        for i, x in enumerate((-.56, -.26, .26, .53)):
            cylinder(f"SidePin_{side}_{i}", (x, side * .145, 0), .025, .018, "steel_light", 12, "Y")
    box("WarningPlate", (.12, -.148, .07), (.28, .018, .095), "orange", .012)
    box("SerialPlate", (-.44, -.147, .03), (.20, .018, .06), "cream", .009)
    # A separate display rocket for presentation renders; in Roblox, the projectile is generated on firing.
    cylinder("DisplayRocketBody", (-.06, .32, 0), .072, .71, "steel_light", 24)
    cylinder("DisplayRocketNose", (.33, .32, 0), .072, .17, "orange", 24, radius2=.005)
    cylinder("DisplayRocketTail", (-.45, .32, 0), .078, .11, "orange", 24)
    for i in range(4):
        angle = math.pi * .5 * i
        obj = box(f"DisplayRocketFin_{i}", (-.40, .32 + math.cos(angle) * .08, math.sin(angle) * .08), (.16, .045, .10), "olive_light", .01)
        obj.rotation_euler[0] = angle
    # Apply edge modifiers and consolidate by material to stay under the prop object budget.
    groups = {}
    for obj in list(bpy.context.scene.objects):
        if obj.type != "MESH":
            continue
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        for modifier in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=modifier.name)
        obj.select_set(False)
        key = obj.data.materials[0].name if obj.data.materials else "Launcher_Unassigned"
        groups.setdefault(key, []).append(obj)
    for key, group in groups.items():
        if len(group) > 1:
            bpy.ops.object.select_all(action="DESELECT")
            for obj in group:
                obj.select_set(True)
            bpy.context.view_layer.objects.active = group[0]
            bpy.ops.object.join()
            combined = bpy.context.object
        else:
            combined = group[0]
        combined.name = key.replace("Launcher_", "Launcher_Material_")
        combined["asset_id"] = "rocket-launcher"
        combined["material_role"] = key.replace("Launcher_", "")
    # The main tube gets a low-cost closed collision proxy; display details and
    # the presentation-only projectile remain visual geometry.
    tube = bpy.data.objects.get("Launcher_Material_olive")
    if tube is None:
        raise RuntimeError("No se generó el mesh principal del tubo para el collider")
    collider = box_collider_from_mesh(
        "Launcher_Collider_Barrel", tube, padding=0.015, min_thickness=0.04)
    collider["asset_id"] = "rocket-launcher"
    return len(groups) + 1


if __name__ == "__main__":
    print(f"Built rocket launcher with {build()} objects")
