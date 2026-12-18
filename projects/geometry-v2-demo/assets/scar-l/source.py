"""SCAR-L de videojuego: carabina modular estilizada, editable y sin texturas externas.

La geometría se expresa en studs Roblox; el perfil del asset convierte cada
stud a 0.28 m para métricas y exportación. El arma es una utilería de juego,
no un diseño mecánico funcional.
"""
import math
import bpy
from mathutils import Vector

PARAMS = globals().get('PARAMETERS', {})
SEED = int(globals().get('SEED', 4242))
if PARAMS.get('style', 'fde') not in ('fde', 'black'):
    raise ValueError('style debe ser fde o black')
STYLE = PARAMS.get('style', 'fde')

PALETTE = {
    'fde': {
        'polymer': (0.36, 0.245, 0.135, 1),
        'polymer_light': (0.48, 0.345, 0.205, 1),
        'metal': (0.095, 0.12, 0.145, 1),
        'metal_light': (0.19, 0.235, 0.27, 1),
        'rubber': (0.055, 0.065, 0.07, 1),
        'sight': (0.045, 0.055, 0.062, 1),
        'glass': (0.08, 0.27, 0.32, 1),
        'accent': (0.88, 0.48, 0.12, 1),
    },
    'black': {
        'polymer': (0.055, 0.065, 0.07, 1),
        'polymer_light': (0.12, 0.14, 0.15, 1),
        'metal': (0.075, 0.09, 0.105, 1),
        'metal_light': (0.20, 0.23, 0.25, 1),
        'rubber': (0.035, 0.04, 0.045, 1),
        'sight': (0.025, 0.03, 0.035, 1),
        'glass': (0.055, 0.22, 0.26, 1),
        'accent': (0.88, 0.48, 0.12, 1),
    },
}


def make_material(name, color, metallic=0.0, roughness=0.62):
    material = bpy.data.materials.new('SCAR_' + name)
    material.diffuse_color = color
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    return material


COLORS = PALETTE[STYLE]
MATERIALS = {
    key: make_material(key, color,
                       metallic=.72 if key.startswith('metal') else .08,
                       roughness=.34 if key.startswith('metal') else .7)
    for key, color in COLORS.items()
}
GROUPS = {}


def record(group, obj, material):
    obj.name = group + '_piece'
    obj.data.materials.append(MATERIALS[material])
    GROUPS.setdefault(group, []).append(obj)
    return obj


def box(group, name, center, size, material='metal', bevel=.025, rotation=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    if rotation is not None:
        obj.rotation_euler = rotation
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        modifier = obj.modifiers.new('manufactured_edge_break', 'BEVEL')
        modifier.width = min(bevel, min(size) * .22)
        modifier.segments = 2
        modifier.profile = .5
        obj.modifiers.new('weighted_corner_normals', 'WEIGHTED_NORMAL')
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        bpy.ops.object.modifier_apply(modifier='weighted_corner_normals')
    return record(group, obj, material)


def beam(group, name, start, end, width, depth, material='metal', bevel=.01):
    a, b = Vector(start), Vector(end)
    delta = b - a
    bpy.ops.mesh.primitive_cube_add(size=1, location=(a + b) * .5)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = (width, depth, delta.length)
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = delta.to_track_quat('Z', 'Y')
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        modifier = obj.modifiers.new('edge_break', 'BEVEL')
        modifier.width = min(bevel, width * .2, depth * .2)
        modifier.segments = 1
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return record(group, obj, material)


def cylinder(group, name, center, radius, depth, material='metal', axis='X', vertices=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius,
                                        depth=depth, location=center)
    obj = bpy.context.object
    obj.name = name
    if axis == 'X':
        obj.rotation_euler[1] = math.pi / 2
    elif axis == 'Y':
        obj.rotation_euler[0] = math.pi / 2
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return record(group, obj, material)


def make_weapon():
    root = bpy.data.objects.new('SCARL_Root', None)
    bpy.context.collection.objects.link(root)
    root['asset_id'] = 'scar-l'
    root['coordinate_convention'] = 'Blender Z-up; barrel points +X; dimensions in Roblox studs'
    root['use'] = 'stylized game prop; Roblox Tool is installed by roblox/InstallScarTool.luau'

    # Long upper receiver and recognizable separate lower receiver.
    box('SCAR_UpperReceiver', 'SCAR_upper_receiver', (-.20, 0, .095),
        (1.04, .34, .235), 'metal', .035)
    box('SCAR_UpperReceiver', 'SCAR_ejection_port', (.03, -.176, .105),
        (.25, .012, .075), 'rubber', .008)
    box('SCAR_UpperReceiver', 'SCAR_ejection_cover', (.04, -.185, .11),
        (.19, .012, .04), 'metal_light', .006)
    box('SCAR_LowerReceiver', 'SCAR_lower_receiver', (-.22, 0, -.075),
        (.78, .285, .13), 'polymer', .022)
    box('SCAR_LowerReceiver', 'SCAR_magazine_well', (-.12, 0, -.18),
        (.28, .245, .115), 'metal', .015)

    # Handguard, full-length upper rail, and segmented side rails.
    box('SCAR_Handguard', 'SCAR_handguard_shell', (.56, 0, .085),
        (.66, .31, .205), 'polymer', .025)
    for side in (-1, 1):
        y = side * .163
        box('SCAR_Handguard', 'SCAR_side_rail', (.56, y, .09),
            (.53, .045, .12), 'metal', .009)
        for index in range(11):
            x = .32 + index * .047
            box('SCAR_Handguard', 'SCAR_picatinny_tooth', (x, side * .19, .09),
                (.026, .035, .14), 'metal_light', .004)
    box('SCAR_TopRail', 'SCAR_rail_base', (.10, 0, .235),
        (1.28, .115, .045), 'metal', .008)
    for index in range(24):
        x = -.51 + index * .052
        box('SCAR_TopRail', 'SCAR_top_rail_tooth', (x, 0, .267),
            (.028, .135, .025), 'metal_light', .003)

    # Long barrel, short flash hider, and a clear muzzle aperture.
    cylinder('SCAR_Barrel', 'SCAR_barrel', (1.30, 0, .105), .038, .96, 'metal', 'X', 20)
    cylinder('SCAR_Barrel', 'SCAR_gas_block', (.93, 0, .105), .07, .13, 'metal_light', 'X')
    cylinder('SCAR_Muzzle', 'SCAR_flash_hider', (1.80, 0, .105), .063, .18, 'metal', 'X', 12)
    cylinder('SCAR_Muzzle', 'SCAR_muzzle_crown', (1.895, 0, .105), .047, .012, 'rubber', 'X', 16)

    # Folding polymer stock: twin braces preserve the open, angular silhouette.
    box('SCAR_Stock', 'SCAR_stock_hinge', (-.76, 0, .105),
        (.16, .39, .24), 'metal', .025)
    for side in (-1, 1):
        y = side * .145
        beam('SCAR_Stock', 'SCAR_stock_upper_strut', (-.80, y, .18),
             (-1.49, y, .18), .075, .07, 'polymer_light', .012)
        beam('SCAR_Stock', 'SCAR_stock_lower_strut', (-.80, y, -.01),
             (-1.49, y, .06), .075, .07, 'polymer', .012)
        beam('SCAR_Stock', 'SCAR_stock_diagonal', (-1.17, y, .17),
             (-1.38, y, -.01), .06, .06, 'polymer_light', .009)
    box('SCAR_Stock', 'SCAR_cheek_riser', (-1.13, 0, .24),
        (.52, .34, .085), 'polymer_light', .025)
    box('SCAR_Stock', 'SCAR_buttpad', (-1.57, 0, .075),
        (.16, .39, .29), 'rubber', .035)
    box('SCAR_Stock', 'SCAR_stock_adjustment_latch', (-1.03, -.20, .005),
        (.18, .025, .08), 'metal', .008)

    # Pistol grip and subtly curved, detachable box magazine.
    beam('SCAR_Grip', 'SCAR_pistol_grip', (-.31, 0, -.115),
         (-.39, 0, -.50), .20, .225, 'polymer', .025)
    box('SCAR_Grip', 'SCAR_grip_panel_left', (-.39, -.119, -.34),
        (.14, .018, .26), 'polymer_light', .014, (0, -.20, 0))
    box('SCAR_Grip', 'SCAR_grip_panel_right', (-.39, .119, -.34),
        (.14, .018, .26), 'polymer_light', .014, (0, -.20, 0))
    beam('SCAR_Magazine', 'SCAR_magazine_body', (-.10, 0, -.14),
         (-.02, 0, -.59), .225, .205, 'polymer', .018)
    box('SCAR_Magazine', 'SCAR_magazine_floorplate', (-.02, 0, -.62),
        (.26, .23, .045), 'rubber', .01)
    for side in (-1, 1):
        box('SCAR_Magazine', 'SCAR_magazine_witness_ridge', (-.055, side*.108, -.39),
            (.075, .014, .29), 'polymer_light', .008)

    # Trigger guard is an open loop; the short trigger remains easy to read.
    beam('SCAR_Trigger', 'SCAR_guard_front', (.04, 0, -.12),
         (.01, 0, -.30), .035, .04, 'metal_light', .008)
    beam('SCAR_Trigger', 'SCAR_guard_bottom', (.01, 0, -.30),
         (-.27, 0, -.30), .035, .04, 'metal_light', .008)
    beam('SCAR_Trigger', 'SCAR_guard_rear', (-.27, 0, -.30),
         (-.31, 0, -.13), .035, .04, 'metal_light', .008)
    beam('SCAR_Trigger', 'SCAR_trigger', (-.10, -.005, -.12),
         (-.13, -.005, -.25), .027, .03, 'metal', .006)

    # Folded backup sights, simple optic body and tinted glass lenses.
    for x, label in ((-.47, 'rear'), (.76, 'front')):
        box('SCAR_Sights', 'SCAR_' + label + '_sight_base', (x, 0, .315),
            (.11, .11, .07), 'metal', .009)
        box('SCAR_Sights', 'SCAR_' + label + '_sight_post', (x, 0, .385),
            (.035, .035, .10 if label == 'front' else .075), 'sight', .006)
        if label == 'rear':
            for side in (-1, 1):
                box('SCAR_Sights', 'SCAR_rear_sight_ears', (x, side*.055, .37),
                    (.04, .025, .09), 'metal_light', .006)
    box('SCAR_Optic', 'SCAR_optic_mount', (-.12, 0, .345),
        (.28, .17, .09), 'metal', .012)
    box('SCAR_Optic', 'SCAR_optic_housing', (-.12, 0, .48),
        (.25, .20, .22), 'sight', .035)
    cylinder('SCAR_Optic', 'SCAR_optic_front_lens', (.005, 0, .48), .073, .012, 'glass', 'X', 20)
    cylinder('SCAR_Optic', 'SCAR_optic_rear_lens', (-.245, 0, .48), .073, .012, 'glass', 'X', 20)

    # Ejection port, charging handle, controls, pins and a restrained safety accent.
    box('SCAR_Controls', 'SCAR_charging_handle', (.05, -.215, .215),
        (.13, .075, .045), 'metal_light', .01)
    for side in (-1, 1):
        cylinder('SCAR_Controls', 'SCAR_selector_axle', (-.38, side*.16, -.055),
                 .052, .055, 'metal', 'Y', 12)
        beam('SCAR_Controls', 'SCAR_selector_lever', (-.38, side*.19, -.055),
             (-.46, side*.19, -.015), .028, .025, 'accent', .005)
        for x in (-.58, -.29, .18):
            cylinder('SCAR_Details', 'SCAR_receiver_pin', (x, side*.176, .025),
                     .023, .018, 'metal_light', 'Y', 12)
    box('SCAR_Details', 'SCAR_bolt_release', (-.34, -.195, -.075),
        (.08, .025, .075), 'metal_light', .008)
    box('SCAR_Details', 'SCAR_mag_release', (.01, -.20, -.11),
        (.065, .025, .045), 'accent', .006)
    box('SCAR_Details', 'SCAR_serial_plate', (-.38, -.184, .115),
        (.19, .012, .035), 'metal_light', .005)

    # Join repeated details by semantic subassembly while retaining parts.
    assembled = {}
    for name, members in GROUPS.items():
        bpy.ops.object.select_all(action='DESELECT')
        for obj in members:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = members[0]
        if len(members) > 1:
            bpy.ops.object.join()
        result = bpy.context.object
        result.name = name
        result['component_role'] = name.replace('SCAR_', '').lower().replace('_', ' ')
        result['asset_generator_part'] = True
        assembled[name] = result

    parents = {
        'SCAR_UpperReceiver': root,
        'SCAR_LowerReceiver': 'SCAR_UpperReceiver',
        'SCAR_Handguard': 'SCAR_UpperReceiver',
        'SCAR_TopRail': 'SCAR_UpperReceiver',
        'SCAR_Barrel': 'SCAR_UpperReceiver',
        'SCAR_Muzzle': 'SCAR_Barrel',
        'SCAR_Stock': 'SCAR_UpperReceiver',
        'SCAR_Grip': 'SCAR_LowerReceiver',
        'SCAR_Magazine': 'SCAR_LowerReceiver',
        'SCAR_Trigger': 'SCAR_LowerReceiver',
        'SCAR_Sights': 'SCAR_TopRail',
        'SCAR_Optic': 'SCAR_TopRail',
        'SCAR_Controls': 'SCAR_LowerReceiver',
        'SCAR_Details': 'SCAR_LowerReceiver',
    }
    for name, parent_name in parents.items():
        obj = assembled[name]
        parent = assembled[parent_name] if isinstance(parent_name, str) else parent_name
        world_matrix = obj.matrix_world.copy()
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
        obj.matrix_world = world_matrix

    root['component_names'] = sorted(GROUPS)
    root['barrel_axis'] = '+X'


make_weapon()
