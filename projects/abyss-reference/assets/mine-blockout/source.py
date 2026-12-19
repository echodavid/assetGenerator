"""Editable mine circulation blockout; metres, Z up, entrance at negative Y."""
import bpy
from assembly import append_blend_asset


def material(name, color):
    value = bpy.data.materials.new(name)
    value.diffuse_color = (*color, 1)
    value.use_nodes = True
    value.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (*color, 1)
    return value


def box(name, location, size, mat):
    # The Roblox profile maps one source unit to 0.28 metres. Author the
    # layout in metres, then convert once to source units for the exporter.
    scale = 1 / METADATA['unit_scale_m']
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * scale for v in location))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(v * scale for v in size)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj

rock = material('blockout_rock', (0.26, 0.235, 0.20))
ground = material('blockout_ground', (0.32, 0.28, 0.23))
wood = material('blockout_support', (0.20, 0.12, 0.065))
metal = material('mine_rail_iron', (0.12, 0.13, 0.13))
# Continuous 4 m wide corridor leads into an 8 m wide chamber.
box('corridor_floor', (0, -5, -0.15), (4.8, 12, 0.3), ground)
box('chamber_floor', (0, 5, -0.15), (10, 8, 0.3), ground)
for side in (-1, 1):
    box('tunnel_wall_' + str(side), (side * 2.3, -4, 2), (0.4, 14, 4), rock)
    box('chamber_wall_' + str(side), (side * 4.8, 5, 2), (0.4, 8, 4), rock)
    box('chamber_front_' + str(side), (side * 3.55, 1.2, 2), (2.5, 0.4, 4), rock)
box('tunnel_roof', (0, -4, 4.15), (5, 14, 0.3), rock)
box('chamber_roof', (0, 5, 4.15), (10, 8, 0.3), rock)
box('chamber_end', (0, 8.8, 2), (10, 0.4, 4), rock)
for index, y in enumerate((-10, -7, -4, -1)):
    for side in (-1, 1):
        box('support_%d_%d' % (index, side), (side * 2.02, y, 1.85), (0.22, 0.25, 3.7), wood)
    box('support_%d_lintel' % index, (0, y, 3.8), (4.25, 0.25, 0.2), wood)

# Functional entry gate: fixed frame, separate leaf and a vertical hinge Empty.
gate_y = -10.72
frame = [box('gate_frame_left', (-0.82, gate_y, 1.1), (0.16, 0.22, 2.2), wood),
         box('gate_frame_right', (0.82, gate_y, 1.1), (0.16, 0.22, 2.2), wood),
         box('gate_frame_header', (0, gate_y, 2.12), (1.8, 0.22, 0.16), wood)]
bpy.ops.object.select_all(action='DESELECT')
for obj in frame:
    obj.select_set(True)
bpy.context.view_layer.objects.active = frame[0]
bpy.ops.object.join()
frame = bpy.context.object
frame.name = 'mine_gate_frame'
leaf = box('mine_gate_leaf', (0, gate_y + 0.08, 1.02), (1.42, 0.10, 2.0), rock)
hinge = bpy.data.objects.new('mine_gate_hinge', None)
bpy.context.collection.objects.link(hinge)
hinge.location = (-0.72 / METADATA['unit_scale_m'],
                  (gate_y + 0.08) / METADATA['unit_scale_m'],
                  1.02 / METADATA['unit_scale_m'])
bpy.context.view_layer.update()
leaf_world = leaf.matrix_world.copy()
leaf.parent = hinge
leaf.matrix_world = leaf_world

# Reused authored mine-cart prop, kept beside the central walking line.
cart_scale = 1 / METADATA['unit_scale_m']
append_blend_asset('ore_cart', ASSET_DIR.parent / 'mine-cart' / 'model.blend',
                   location=(-3.1 * cart_scale, 5.1 * cart_scale, 0))
for rail_x in (-3.69, -2.51):
    box('ore_rail_' + ('left' if rail_x < -3.1 else 'right'),
        (rail_x, 5.1, 0.08), (0.11, 3.7, 0.16), metal)
