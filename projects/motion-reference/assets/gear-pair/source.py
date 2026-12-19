"""Compact two-gear reference with explicit Blender pivots for Motor6D export."""
import bpy
import bmesh
import math
from mathutils import Vector

UNIT = 1 / 0.28


def material(name, color, metallic, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return mat


def box(name, location, dimensions, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * UNIT for v in location))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(v * UNIT for v in dimensions)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


def gear(name, center_x, teeth, pitch_radius, thickness, mat, phase=0.0):
    """Extruded involute-like blockout with softened tooth valleys."""
    outer = pitch_radius + 0.004
    root = pitch_radius - 0.004
    points = []
    for tooth in range(teeth):
        a = 2 * math.pi * tooth / teeth
        # Four points per tooth keep roots narrower and tips broad enough to read.
        for fraction, radius in ((0.00, root), (0.18, root), (0.29, outer),
                                 (0.71, outer), (0.82, root)):
            angle = phase + a + fraction * (2 * math.pi / teeth)
            points.append((center_x + math.cos(angle) * radius,
                           math.sin(angle) * radius))
    count = len(points)
    verts = [(x * UNIT, y * UNIT, z * UNIT)
             for z in (-thickness / 2, thickness / 2) for x, y in points]
    faces = [tuple(range(count - 1, -1, -1)), tuple(range(count, count * 2))]
    for i in range(count):
        j = (i + 1) % count
        faces.append((i, j, count + j, count + i))
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return obj


steel = material('Tempered blue steel', (0.38, 0.58, 0.66), 0.18, 0.3)
brass = material('Bronze drive gear', (0.9, 0.5, 0.2), 0.16, 0.32)
frame_mat = material('Dark cast frame', (0.28, 0.32, 0.33), 0.08, 0.44)
hub_mat = material('Machined hub', (0.92, 0.8, 0.56), 0.32, 0.28)
index_mat = material('Rotation index enamel', (0.95, 0.78, 0.18), 0.24, 0.28)

# Two modules share pitch: radii 0.048/0.096 m and tooth counts 12/24.
# Their centers are exactly tangent at the pitch circles.
small_center = -0.076
large_center = 0.076
small = gear('pinion', small_center, 12, 0.048, 0.018, brass)
large = gear('gear', large_center, 24, 0.096, 0.022, steel, phase=math.pi / 24)

# An off-center enamel index makes each rotation legible even when sampled at
# tooth-symmetry intervals; it is joined into its gear so it remains one part.
for driven, x, radius, z in ((small, small_center + 0.032, 0.006, 0.010),
                             (large, large_center + 0.070 * math.cos(math.pi / 24),
                              0.008, 0.012)):
    index = box('rotation_index', (x, 0, z), (radius * 2, radius * 2, 0.003), index_mat)
    bpy.ops.object.select_all(action='DESELECT')
    driven.select_set(True)
    index.select_set(True)
    bpy.context.view_layer.objects.active = driven
    bpy.ops.object.join()

# Fixed feet and bridge remain a single static root assembly.
frame_parts = [
    box('gear_base', (0, 0, -0.035), (0.34, 0.12, 0.025), frame_mat),
    box('gear_rear_plate', (0, 0.048, 0.0), (0.34, 0.018, 0.18), frame_mat),
    box('gear_left_bearing', (small_center, 0, 0), (0.025, 0.07, 0.12), frame_mat),
    box('gear_right_bearing', (large_center, 0, 0), (0.025, 0.07, 0.12), frame_mat),
]
bpy.ops.object.select_all(action='DESELECT')
for obj in frame_parts:
    obj.select_set(True)
bpy.context.view_layer.objects.active = frame_parts[0]
bpy.ops.object.join()
frame = bpy.context.object
frame.name = 'gear_frame'

# Decorative axle caps follow each moving gear and share its pivot.
for name, x, radius, depth in (('pinion_cap', small_center, .014, .026),
                               ('gear_cap', large_center, .022, .030)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius * UNIT,
        depth=depth * UNIT, location=(x * UNIT, 0, (0.014 if name == 'pinion_cap' else 0.017) * UNIT))
    cap = bpy.context.object
    cap.name = name
    cap.data.materials.append(hub_mat)
    cap.parent = small if name == 'pinion_cap' else large
    cap.matrix_parent_inverse = (small if name == 'pinion_cap' else large).matrix_world.inverted()

for name, x, driven in (('pinion', small_center, small), ('gear', large_center, large)):
    pivot = bpy.data.objects.new(name + '_pivot', None)
    bpy.context.collection.objects.link(pivot)
    pivot.location = (x * UNIT, 0, 0)
    bpy.context.view_layer.update()
    world = driven.matrix_world.copy()
    driven.parent = pivot
    driven.matrix_world = world
