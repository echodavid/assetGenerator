"""Direct bpy construction for the condition-B tool cabinet benchmark."""
import bpy

STYLE_PALETTE = {
    'industrial_yellow': '#FFBE32',
    'charcoal': '#29313A',
    'steel_blue': '#6B8CA8',
}


def srgb_to_linear(channel):
    channel /= 255.0
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def make_material(name, color, metallic=0.0, roughness=0.55):
    rgb = tuple(srgb_to_linear(int(color[index:index + 2], 16)) for index in (1, 3, 5))
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*rgb, 1.0)
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*rgb, 1.0)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return material


charcoal = make_material('Cabinet Charcoal', STYLE_PALETTE['charcoal'], 0.18, 0.62)
yellow = make_material('Safety Yellow', STYLE_PALETTE['industrial_yellow'], 0.12, 0.48)
steel = make_material('Steel Blue Hardware', STYLE_PALETTE['steel_blue'], 0.72, 0.34)


def group(name, parent):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.empty_display_type = 'PLAIN_AXES'
    obj.parent = parent
    return obj


def box(name, dimensions, center, material, parent, bevel=0.008):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    obj.parent = parent
    if bevel:
        modifier = obj.modifiers.new('Soft Edges', 'BEVEL')
        modifier.width = min(bevel, min(dimensions) * 0.25)
        modifier.segments = 2
    return obj


root = group('cabinet-b1', None)
case = group('cabinet-b1_case', root)
base = group('cabinet-b1_raised_base', root)

# The main shell is 1.16 m wide and 0.54 m deep to leave room for the front pulls.
box('cabinet-b1_back', (1.16, 0.025, 0.77), (0, 0.2575, 0.59), charcoal, case)
box('cabinet-b1_left', (0.025, 0.54, 0.77), (-0.5675, 0, 0.59), charcoal, case)
box('cabinet-b1_right', (0.025, 0.54, 0.77), (0.5675, 0, 0.59), charcoal, case)
box('cabinet-b1_bottom', (1.15, 0.54, 0.04), (0, 0, 0.22), charcoal, case)
box('cabinet-b1_top', (1.20, 0.56, 0.04), (0, 0, 0.98), charcoal, case)

left_door = box('cabinet-b1_door_left', (0.55, 0.025, 0.70), (-0.281, -0.285, 0.60), yellow, root)
right_door = box('cabinet-b1_door_right', (0.55, 0.025, 0.70), (0.281, -0.285, 0.60), yellow, root)

# Two independent vertical pulls with a pair of short steel stand-offs each.
for side, x in (('left', -0.058), ('right', 0.058)):
    box('cabinet-b1_handle_' + side, (0.026, 0.025, 0.11), (x, -0.313, 0.60), steel, root, 0.01)
    for index, z in enumerate((0.555, 0.645)):
        box('cabinet-b1_handle_mount_{}_{}'.format(side, index),
            (0.026, 0.025, 0.022), (x, -0.306, z), steel, root, 0.006)

# Four feet lift the case 0.17 m; a rectangular charcoal rail frame ties them together.
for x_side, x in (('left', -0.51), ('right', 0.51)):
    for y_side, y in (('front', -0.21), ('rear', 0.21)):
        box('cabinet-b1_leg_{}_{}'.format(x_side, y_side),
            (0.07, 0.07, 0.17), (x, y, 0.085), charcoal, base, 0.012)
box('cabinet-b1_base_front', (1.02, 0.05, 0.08), (0, -0.21, 0.17), charcoal, base)
box('cabinet-b1_base_rear', (1.02, 0.05, 0.08), (0, 0.21, 0.17), charcoal, base)
box('cabinet-b1_base_left', (0.05, 0.37, 0.08), (-0.51, 0, 0.17), charcoal, base)
box('cabinet-b1_base_right', (0.05, 0.37, 0.08), (0.51, 0, 0.17), charcoal, base)

