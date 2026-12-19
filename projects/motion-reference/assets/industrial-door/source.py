"""Editable industrial door, dimensions authored in metres and converted to studs."""
import bpy
from roblox_effects import add_roblox_light

UNIT = 1 / .28


def material(name, color, metallic, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return mat


steel = material('Powder coated frame', (.11, .14, .17), .55, .42)
panel = material('Industrial blue leaf', (.18, .29, .35), .48, .38)


def box(name, center, size, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * UNIT for v in center))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(v * UNIT for v in size)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


# The frame is one mesh, so the root and Motor6D endpoint remain unambiguous.
frame_parts = [box('frame_left', (-.80, -.04, 1.1), (.16, .16, 2.2), steel),
               box('frame_right', (.80, -.04, 1.1), (.16, .16, 2.2), steel),
               box('frame_header', (0, -.04, 2.13), (1.76, .16, .14), steel)]
bpy.ops.object.select_all(action='DESELECT')
for obj in frame_parts:
    obj.select_set(True)
bpy.context.view_layer.objects.active = frame_parts[0]
bpy.ops.object.join()
frame = bpy.context.object
frame.name = 'door_frame'
leaf = box('door_leaf', (0, -.16, 1.03), (1.42, .08, 2.04), panel)
# Place the warning-light host on the front face of the header. Keeping its
# bounds inside the frame preserves the declared door dimensions while making
# the light and its preview emitter visible from the hero camera.
beacon = box('warning_beacon', (0, -.14, 2.13), (.26, .12, .10), steel)
add_roblox_light(beacon, 'door_warning', location=(0, 0, 0), color='#FF351F',
                 brightness=1.5, range_studs=10, profile='constant', enabled=False)
anchor = bpy.data.objects.new('door_hinge_pivot', None)
bpy.context.collection.objects.link(anchor)
anchor.location = (-.72 * UNIT, -.16 * UNIT, 1.03 * UNIT)
bpy.context.view_layer.update()
world = leaf.matrix_world.copy()
leaf.parent = anchor
leaf.matrix_world = world
