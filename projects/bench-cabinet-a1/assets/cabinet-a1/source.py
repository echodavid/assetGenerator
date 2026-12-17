"""Direct Blender-Python cabinet for baseline A; uses primitive bpy operations only."""
import bpy
import math


def to_linear(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)


def mat(name, hex_color, metallic, roughness):
    rgba = (*to_linear(hex_color), 1.0)
    result = bpy.data.materials.new(name)
    result.diffuse_color = rgba
    result.use_nodes = True
    node = result.node_tree.nodes.get('Principled BSDF')
    node.inputs['Base Color'].default_value = rgba
    node.inputs['Metallic'].default_value = metallic
    node.inputs['Roughness'].default_value = roughness
    return result


yellow = mat('Industrial yellow', '#FFBE32', 0.12, 0.5)
dark = mat('Charcoal structure', '#29313A', 0.2, 0.65)
blue = mat('Steel blue pulls', '#6B8CA8', 0.7, 0.35)

root = bpy.data.objects.new('cabinet-a1', None)
bpy.context.collection.objects.link(root)
shell = bpy.data.objects.new('cabinet-a1_shell', None)
bpy.context.collection.objects.link(shell)
shell.parent = root
support = bpy.data.objects.new('cabinet-a1_support_frame', None)
bpy.context.collection.objects.link(support)
support.parent = root


def make_box(name, size, location, material, parent, edge=0.006):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    obj.parent = parent
    if edge > 0:
        bevel = obj.modifiers.new('Rounded edge', 'BEVEL')
        bevel.width = min(edge, min(size) * 0.25)
        bevel.segments = 3
    return obj


def make_handle_mount(name, location):
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.012, depth=0.028,
                                        location=location, rotation=(math.pi / 2, 0, 0))
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(blue)
    obj.parent = root
    return obj


# Charcoal box shell, bounded to 1.2 x 0.54 m behind the front hardware.
make_box('cabinet-a1_back', (1.16, 0.025, 0.77), (0, 0.2575, 0.59), dark, shell)
make_box('cabinet-a1_side_left', (0.025, 0.54, 0.77), (-0.5675, 0, 0.59), dark, shell)
make_box('cabinet-a1_side_right', (0.025, 0.54, 0.77), (0.5675, 0, 0.59), dark, shell)
make_box('cabinet-a1_bottom', (1.15, 0.54, 0.04), (0, 0, 0.22), dark, shell)
make_box('cabinet-a1_top', (1.20, 0.56, 0.04), (0, 0, 0.98), dark, shell)

# Separate yellow doors and steel pull bars.
make_box('cabinet-a1_door_left', (0.55, 0.025, 0.70), (-0.281, -0.285, 0.60), yellow, root)
make_box('cabinet-a1_door_right', (0.55, 0.025, 0.70), (0.281, -0.285, 0.60), yellow, root)
for side, x in (('left', -0.058), ('right', 0.058)):
    make_box('cabinet-a1_handle_' + side, (0.022, 0.02, 0.105), (x, -0.313, 0.60), blue, root, 0.008)
    for number, z in enumerate((0.56, 0.64)):
        make_handle_mount('cabinet-a1_handle_mount_{}_{}'.format(side, number), (x, -0.307, z))

# Four short supports with perimeter rails form the raised base.
for horizontal, x in (('left', -0.51), ('right', 0.51)):
    for depth, y in (('front', -0.21), ('rear', 0.21)):
        make_box('cabinet-a1_leg_{}_{}'.format(horizontal, depth),
                 (0.07, 0.07, 0.17), (x, y, 0.085), dark, support, 0.012)
make_box('cabinet-a1_rail_front', (1.02, 0.05, 0.08), (0, -0.21, 0.17), dark, support)
make_box('cabinet-a1_rail_rear', (1.02, 0.05, 0.08), (0, 0.21, 0.17), dark, support)
make_box('cabinet-a1_rail_left', (0.05, 0.37, 0.08), (-0.51, 0, 0.17), dark, support)
make_box('cabinet-a1_rail_right', (0.05, 0.37, 0.08), (0.51, 0, 0.17), dark, support)
