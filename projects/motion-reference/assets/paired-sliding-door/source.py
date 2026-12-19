"""Two-leaf industrial gate with synchronized opposed prismatic motion."""
import bpy
import math

UNIT = 1 / .28


def material(name, color, metallic=0.0, roughness=0.45):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, 1)
    result.use_nodes = True
    shader = result.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return result


def box(name, center, dimensions, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * UNIT for v in center))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(v * UNIT for v in dimensions)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    bevel = obj.modifiers.new('Soft manufactured edges', 'BEVEL')
    bevel.width = min(.012, min(dimensions) * .2) * UNIT
    bevel.segments = 2
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    return obj


def join_named(objects, active, name):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = active
    bpy.ops.object.join()
    active.name = name
    return active


frame_mat = material('Graphite portal frame', (.075, .09, .105), .72, .3)
leaf_mat = material('Enamel blue gate leaves', (.15, .31, .39), .48, .34)
accent_mat = material('Safety amber', (.92, .37, .055), .32, .34)

# Frame and overhead track stay static. Leaves occupy separate depth planes so
# they can pass the jambs without intersecting while retracting to either side.
frame_parts = [
    box('portal_left_jamb', (-1.92, .10, 1.12), (.18, .18, 2.24), frame_mat),
    box('portal_right_jamb', (1.92, .10, 1.12), (.18, .18, 2.24), frame_mat),
    box('portal_header', (0, .10, 2.20), (3.98, .18, .16), frame_mat),
    box('portal_track', (0, .10, 2.34), (4.05, .22, .09), frame_mat),
]
frame = join_named(frame_parts, frame_parts[0], 'portal_frame')

# Closed leaves meet at the center with a narrow overlap. Each moves outward
# 1.8 m, clearing the 3.64 m opening. The visual safety ribs are joined into
# each leaf so they inherit exactly the same prismatic joint.
leaves = []
for side, center_x, sign in (('left', -.88, -1), ('right', .88, 1)):
    center = (center_x, -.16, 1.08)
    pieces = [
        box(side + '_leaf_panel', center, (1.76, .09, 2.00), leaf_mat),
        box(side + '_leaf_safety_rib', (center_x, -.212, 1.08), (.075, .018, 1.90), accent_mat),
    ]
    leaf = join_named(pieces, pieces[0], side + '_leaf')
    leaves.append((side, leaf, sign, center_x))

# One explicit slider anchor per leaf. The local X axis remains aligned to the
# gate travel axis and the leaf world transform is preserved when parented.
for side, leaf, _sign, center_x in leaves:
    anchor = bpy.data.objects.new(side + '_slider_pivot', None)
    bpy.context.collection.objects.link(anchor)
    anchor.location = (center_x * UNIT, -.16 * UNIT, 1.08 * UNIT)
    bpy.context.view_layer.update()
    world = leaf.matrix_world.copy()
    leaf.parent = anchor
    leaf.matrix_world = world
