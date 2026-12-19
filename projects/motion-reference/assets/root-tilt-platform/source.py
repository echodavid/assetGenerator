"""A compact tilting crate demonstrating local 3D root rotation."""
import bpy

UNIT = 1.0 / 0.28

body_material = bpy.data.materials.new('Deep teal enamel')
body_material.diffuse_color = (0.035, 0.20, 0.22, 1.0)
body_material.use_nodes = True
body_material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = body_material.diffuse_color
body_material.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = 0.24
body_material.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.34
trim_material = bpy.data.materials.new('Warm brass trim')
trim_material.diffuse_color = (0.72, 0.34, 0.07, 1.0)
trim_material.use_nodes = True
trim_material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = trim_material.diffuse_color
trim_material.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = 0.72
trim_material.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.27


def add_box(name, center, dimensions, material, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if bevel:
        modifier = obj.modifiers.new('Soft machined edges', 'BEVEL')
        modifier.width = bevel
        modifier.segments = 2
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return obj


width, depth, height = 1.2 * UNIT, 0.8 * UNIT, 1.6 * UNIT
root = add_box('tilt_root', (0, 0, height / 2), (width, depth, height),
               body_material, bevel=0.045 * UNIT)
# Put the object origin at the bottom center so root rotation tips the crate
# around its planted edge instead of spinning around its visual center.
for vertex in root.data.vertices:
    vertex.co.z += height / 2
root.location.z = 0

parts = [root]
for z in (0.22, 0.62, 1.38, 1.58):
    parts.append(add_box('brass_band_{}'.format(int(z * 100)),
                         (0, 0, z * UNIT),
                         (width * 0.96, depth * 1.015, 0.035 * UNIT),
                         trim_material, bevel=0.008 * UNIT))
for x in (-0.43, 0.43):
    parts.append(add_box('front_latch_{}'.format('left' if x < 0 else 'right'),
                         (x * UNIT, -depth / 2 - 0.018 * UNIT, 0.92 * UNIT),
                         (0.09 * UNIT, 0.036 * UNIT, 0.22 * UNIT),
                         trim_material, bevel=0.012 * UNIT))

# Keep a single Roblox root part while merging authored trim into its mesh.
bpy.ops.object.select_all(action='DESELECT')
for obj in parts:
    obj.select_set(True)
bpy.context.view_layer.objects.active = root
bpy.ops.object.join()
root.name = 'tilt_root'
root.data.name = 'tilting_crate_mesh'
bpy.context.view_layer.update()
root['front_direction'] = '-Y'
