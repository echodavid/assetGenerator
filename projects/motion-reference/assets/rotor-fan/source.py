"""Table fan with a single Motor6D-driven three-blade rotor."""
import bpy
import bmesh
import math
from mathutils import Vector

UNIT = 1 / 0.28  # author in metres; Roblox profile stores studs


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
    return obj


def cylinder(name, center, radius, depth, mat, rotation=(0, 0, 0), vertices=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius * UNIT,
        depth=depth * UNIT, location=tuple(v * UNIT for v in center), rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def join_named(objects, active, name):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = active
    bpy.ops.object.join()
    active.name = name
    return active


housing = material('Warm ivory enamel', (.78, .75, .67), .22)
dark = material('Graphite frame', (.075, .09, .105), .68)
blade_mat = material('Satin blue rotor', (.12, .42, .55), .52)
accent = material('Brushed brass controls', (.68, .39, .12), .76, .28)

# Stationary stand and guard, all kept in one exportable static part.
stator_parts = [
    box('fan_base', (0, 0, .018), (.19, .14, .036), dark),
    box('fan_neck', (0, 0, .105), (.045, .045, .16), housing),
    cylinder('fan_motor_housing', (0, .035, .275), .06, .055, dark,
             rotation=(math.pi / 2, 0, 0)),
    cylinder('fan_control', (0, -.077, .066), .018, .012, accent,
             rotation=(math.pi / 2, 0, 0), vertices=20),
]

# Front guard ring and radial bars sit ahead of the blades with visible clearance.
bpy.ops.mesh.primitive_torus_add(major_radius=.148 * UNIT, minor_radius=.0045 * UNIT,
    major_segments=48, minor_segments=8, location=(0, -.052 * UNIT, .275 * UNIT),
    rotation=(math.pi / 2, 0, 0))
guard_ring = bpy.context.object
guard_ring.name = 'fan_guard_ring'
guard_ring.data.materials.append(dark)
stator_parts.append(guard_ring)
bpy.ops.mesh.primitive_torus_add(major_radius=.145 * UNIT, minor_radius=.012 * UNIT,
    major_segments=48, minor_segments=8, location=(0, .018 * UNIT, .275 * UNIT),
    rotation=(math.pi / 2, 0, 0))
housing_ring = bpy.context.object
housing_ring.name = 'fan_housing_ring'
housing_ring.data.materials.append(housing)
stator_parts.append(housing_ring)
for index in range(12):
    angle = 2 * math.pi * index / 12
    radius = .073
    start = Vector((0, -.054, .275))
    end = Vector((math.sin(angle) * radius, -.054, .275 + math.cos(angle) * radius))
    delta = (end - start) * UNIT
    center = (start + end) * (.5 * UNIT)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=.0016 * UNIT,
        depth=delta.length, location=center, rotation=delta.to_track_quat('Z', 'Y').to_euler())
    rod = bpy.context.object
    rod.name = 'fan_guard_spoke_{:02d}'.format(index)
    rod.data.materials.append(dark)
    stator_parts.append(rod)
frame = join_named(stator_parts, stator_parts[0], 'fan_frame')

# Rotor mesh is authored around the origin so the Motor6D axis passes through its hub.
rotor_center = (0, -.022, .275)
hub = cylinder('fan_rotor_hub', rotor_center, .028, .025, accent,
               rotation=(math.pi / 2, 0, 0), vertices=32)
blades = []
for index in range(3):
    angle = 2 * math.pi * index / 3
    radial = Vector((math.sin(angle), math.cos(angle)))
    tangent = Vector((radial.y, -radial.x))
    inner, outer = .022, .139
    inner_width, outer_width = .024, .035
    outline = [
        radial * inner - tangent * inner_width / 2,
        radial * outer - tangent * outer_width / 2,
        radial * outer + tangent * outer_width / 2,
        radial * inner + tangent * inner_width / 2,
    ]
    vertices = []
    for y in (-.005, .005):
        vertices.extend((point.x * UNIT, rotor_center[1] * UNIT + y * UNIT,
                         rotor_center[2] * UNIT + point.y * UNIT) for point in outline)
    faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    mesh = bpy.data.meshes.new('fan_blade_mesh_{:02d}'.format(index))
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(blade_mat)
    blade = bpy.data.objects.new('fan_blade_{:02d}'.format(index), mesh)
    bpy.context.collection.objects.link(blade)
    blades.append(blade)
rotor = join_named([hub] + blades, hub, 'fan_rotor')
bm = bmesh.new()
bm.from_mesh(rotor.data)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(rotor.data)
bm.free()

# A shared explicit pivot Empty is used to derive the two Motor6D attachment frames.
pivot = bpy.data.objects.new('fan_rotor_pivot', None)
bpy.context.collection.objects.link(pivot)
pivot.location = tuple(v * UNIT for v in rotor_center)
bpy.context.view_layer.update()
rotor_world = rotor.matrix_world.copy()
rotor.parent = pivot
rotor.matrix_world = rotor_world
