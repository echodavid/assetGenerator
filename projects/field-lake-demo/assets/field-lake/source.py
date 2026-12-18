"""Procedural field, pond, one broadleaf tree, ducks and seeded flower drifts."""
import math
import bpy
from mathutils import Matrix, Vector

from assembly import anchor, parent_keep_world
from geometry import cone, cylinder, material, sphere, torus
from generators import scatter_assets, tree
from materials import palette_material


STUD_M = 0.28
TO_STUD = 1.0 / STUD_M
P = PARAMETERS
PALETTE = STYLE['palette']
SEED = int(SEED)

WIDTH_M = float(P.get('field_width_m', 32.0))
DEPTH_M = float(P.get('field_depth_m', 24.0))
LAKE_CENTER_M = (0.0, 1.4)
LAKE_RADII_M = (5.0, 3.6)
WATER_M = 0.28
FLOWER_COUNT = int(P.get('flower_count', 24))
DUCK_COUNT = int(P.get('duck_count', 3))
if (isinstance(P.get('field_width_m', 32.0), bool) or
        not math.isfinite(WIDTH_M) or WIDTH_M != 32.0 or
        isinstance(P.get('field_depth_m', 24.0), bool) or
        not math.isfinite(DEPTH_M) or DEPTH_M != 24.0):
    raise ValueError('Esta escena de prueba requiere un campo de 32 x 24 m')
if isinstance(P.get('duck_count', 3), bool) or DUCK_COUNT != 3:
    raise ValueError('Esta escena de prueba requiere exactamente tres patos')
if isinstance(P.get('flower_count', 24), bool) or FLOWER_COUNT != 24:
    raise ValueError('Esta escena de prueba requiere exactamente 24 racimos de flores')


def s(value):
    return value * TO_STUD


def vec_m(x, y, z):
    return (s(x), s(y), s(z))


def get_material(name, key, roughness=0.8, metallic=0.0):
    return palette_material(name, key, PALETTE, roughness=roughness, metallic=metallic)


# Resolve every palette entry before scene geometry is created.
materials = {
    'grass': get_material('field_grass', 'grass', 0.94),
    'shore': get_material('field_shore', 'shore', 0.88),
    'water': get_material('field_water', 'water', 0.24, 0.04),
    'water_glint': get_material('field_water_glint', 'water_deep', 0.3),
    'bark': get_material('field_tree_bark', 'bark', 0.9),
    'foliage': get_material('field_tree_foliage', 'foliage', 0.92),
    'foliage_light': get_material('field_tree_foliage_light', 'foliage_light', 0.92),
    'duck': get_material('field_duck_yellow', 'duck_yellow', 0.72),
    'wing': get_material('field_duck_wing', 'wing_cream', 0.86),
    'beak': get_material('field_duck_beak', 'beak_orange', 0.72),
    'eye': get_material('field_duck_eye', 'eye', 0.48),
    'stem': get_material('field_flower_stem', 'stem', 0.92),
    'leaf': get_material('field_flower_leaf', 'foliage', 0.92),
    'petal_ivory': get_material('field_petal_ivory', 'flower_ivory', 0.88),
    'petal_pink': get_material('field_petal_pink', 'flower_pink', 0.82),
    'petal_gold': get_material('field_petal_gold', 'flower_gold', 0.78),
}
root = bpy.data.objects.new('field-lake', None)
bpy.context.collection.objects.link(root)
root['scene_role'] = 'root'
root['tree_count'] = 1
root['duck_count'] = DUCK_COUNT
root['flower_count'] = FLOWER_COUNT
root['seed'] = SEED
root['water_plane_m'] = WATER_M


def radial_distance(x_m, y_m):
    dx = x_m - LAKE_CENTER_M[0]
    dy = y_m - LAKE_CENTER_M[1]
    angle = math.atan2(dy / LAKE_RADII_M[1], dx / LAKE_RADII_M[0])
    shoreline = 1.0 + 0.035 * math.sin(angle * 3.0 + 0.4) + 0.022 * math.sin(angle * 7.0 - 0.8)
    return math.hypot(dx / LAKE_RADII_M[0], dy / LAKE_RADII_M[1]) / shoreline


def smooth01(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def field_height_m(x_m, y_m):
    radius = radial_distance(x_m, y_m)
    if radius < 0.90:
        bowl = (radius / 0.90) ** 2
        return WATER_M - 0.78 * (1.0 - bowl)
    if radius < 1.25:
        bank = smooth01((radius - 0.90) / 0.35)
        return WATER_M + 0.36 * bank + 0.018 * math.sin(x_m * 0.9 + y_m * 0.6)
    undulation = (0.045 * math.sin(x_m * 0.57 + y_m * 0.21) +
                  0.035 * math.cos(y_m * 0.73 - x_m * 0.16) +
                  0.022 * math.sin((x_m + y_m) * 1.1))
    return 0.64 + undulation


def make_mesh(name, vertices, faces, mat, parent=root):
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if parent is not None:
        parent_keep_world(obj, parent)
    return obj


# A mildly undulating field with a deterministic shallow basin under the lake.
SEG_X, SEG_Y = 96, 72
ground_vertices = []
for iy in range(SEG_Y + 1):
    y_m = -DEPTH_M / 2.0 + DEPTH_M * iy / SEG_Y
    for ix in range(SEG_X + 1):
        x_m = -WIDTH_M / 2.0 + WIDTH_M * ix / SEG_X
        ground_vertices.append(vec_m(x_m, y_m, field_height_m(x_m, y_m)))
ground_faces = []
row = SEG_X + 1
for iy in range(SEG_Y):
    for ix in range(SEG_X):
        a = iy * row + ix
        ground_faces.append((a, a + 1, a + row + 1, a + row))
ground = make_mesh('field_ground', ground_vertices, ground_faces, materials['grass'])
ground['scene_role'] = 'ground'
ground['dimensions_m'] = [WIDTH_M, DEPTH_M]
ground['surface_function'] = 'smooth basin, shore transition and low deterministic field undulation'


# Irregular shore ring hugs the same height function as the terrain surface.
RING_SEGMENTS = 72
ring_vertices = []
for factor in (0.875, 1.075):
    for index in range(RING_SEGMENTS):
        angle = 2.0 * math.pi * index / RING_SEGMENTS
        shape = 1.0 + 0.035 * math.sin(angle * 3.0 + 0.4) + 0.022 * math.sin(angle * 7.0 - 0.8)
        x_m = LAKE_CENTER_M[0] + math.cos(angle) * LAKE_RADII_M[0] * factor * shape
        y_m = LAKE_CENTER_M[1] + math.sin(angle) * LAKE_RADII_M[1] * factor * shape
        radius = radial_distance(x_m, y_m)
        z_m = field_height_m(x_m, y_m) + 0.008
        if radius < 0.90:
            z_m = WATER_M + 0.008
        ring_vertices.append(vec_m(x_m, y_m, z_m))
ring_faces = []
for index in range(RING_SEGMENTS):
    nxt = (index + 1) % RING_SEGMENTS
    ring_faces.append((index, RING_SEGMENTS + index,
                       RING_SEGMENTS + nxt, nxt))
shore = make_mesh('field_lake_shore', ring_vertices, ring_faces, materials['shore'])
shore['scene_role'] = 'shore'


# Flat, closed fan lake mesh is a single visible, solid-color surface.
WATER_RADIUS_FACTOR = 0.875
water_vertices = [vec_m(LAKE_CENTER_M[0], LAKE_CENTER_M[1], WATER_M)]
for index in range(RING_SEGMENTS):
    angle = 2.0 * math.pi * index / RING_SEGMENTS
    shape = 1.0 + 0.035 * math.sin(angle * 3.0 + 0.4) + 0.022 * math.sin(angle * 7.0 - 0.8)
    x_m = LAKE_CENTER_M[0] + math.cos(angle) * LAKE_RADII_M[0] * WATER_RADIUS_FACTOR * shape
    y_m = LAKE_CENTER_M[1] + math.sin(angle) * LAKE_RADII_M[1] * WATER_RADIUS_FACTOR * shape
    water_vertices.append(vec_m(x_m, y_m, WATER_M))
water_faces = [(0, index + 1, (index + 1) % RING_SEGMENTS + 1)
               for index in range(RING_SEGMENTS)]
water = make_mesh('field_lake_water', water_vertices, water_faces, materials['water'])
water['scene_role'] = 'water'
water['surface_level_m'] = WATER_M
water['closed_boundary'] = True


# Reuse the tested seeded tree generator; keep its one root and inspectable parts.
tree_x_m, tree_y_m = -10.2, 0.25
tree_ground_m = field_height_m(tree_x_m, tree_y_m)
tree_root, tree_parts = tree(
    'field_tree', height=s(3.8), trunk_radius=s(0.14), canopy_radius=s(1.32),
    branch_radius=s(0.05), branch_levels=3, branches_per_level=5,
    leaf_clusters=20, seed=SEED + 17,
    trunk_material=materials['bark'], foliage_material=materials['foliage'],
    location=vec_m(tree_x_m, tree_y_m, tree_ground_m), foliage_shape='broadleaf')
parent_keep_world(tree_root, root)
tree_root['scene_role'] = 'tree'
tree_root['tree_species'] = 'stylized broadleaf'
tree_root['root_count'] = 1
tree_anchor = anchor(tree_root, 'field_tree_ground_anchor', (0, 0, 0))
tree_anchor['anchor_role'] = 'ground_contact'


def attach_mesh(obj, parent, mat):
    obj.data.materials.append(mat)
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    return obj


def ellipsoid(name, parent, center_m, radii_m, mat, low_poly=True):
    segments, rings = (10, 6) if low_poly else (16, 10)
    obj = sphere(name, radius=1.0, segments=segments, rings=rings,
                 location=vec_m(*center_m))
    obj.scale = tuple(s(radius) for radius in radii_m)
    return attach_mesh(obj, parent, mat)


# Three separate stylized duck bodies sit just into the water plane.
duck_layout_m = [(-1.45, 1.35, -0.18), (0.0, 1.05, 0.06),
                 (1.48, 1.62, 0.22)]
for index, (x_m, y_m, yaw) in enumerate(duck_layout_m[:DUCK_COUNT], 1):
    duck = bpy.data.objects.new('field_duck_{:02d}'.format(index), None)
    bpy.context.collection.objects.link(duck)
    duck.location = vec_m(x_m, y_m, WATER_M + 0.20)
    duck.rotation_euler.z = yaw
    duck['scene_role'] = 'duck'
    duck['duck_index'] = index
    duck['vehicle_front'] = '+X'
    parent_keep_world(duck, root)
    ellipsoid(duck.name + '_body', duck, (0, 0, 0), (0.46, 0.30, 0.25), materials['duck'])
    ellipsoid(duck.name + '_neck', duck, (0.22, 0, 0.12), (0.19, 0.17, 0.21), materials['duck'])
    ellipsoid(duck.name + '_head', duck, (0.30, 0, 0.28), (0.20, 0.19, 0.20), materials['duck'])
    beak = cone(duck.name + '_beak', radius=s(0.095), radius_top=s(0.018),
                depth=s(0.20), vertices=8,
                location=vec_m(0.52, 0, 0.25))
    beak.rotation_euler.y = math.pi / 2
    attach_mesh(beak, duck, materials['beak'])
    tail = cone(duck.name + '_tail', radius=s(0.13), radius_top=s(0.012),
                depth=s(0.20), vertices=7,
                location=vec_m(-0.42, 0, 0.10))
    tail.rotation_euler.y = -math.pi / 2
    attach_mesh(tail, duck, materials['wing'])
    for side, sign in (('left', -1), ('right', 1)):
        ellipsoid(duck.name + '_wing_' + side, duck,
                  (-0.08, sign * 0.22, 0.025), (0.27, 0.105, 0.16),
                  materials['wing'])
        ellipsoid(duck.name + '_eye_' + side, duck,
                  (0.365, sign * 0.164, 0.325), (0.035, 0.026, 0.035),
                  materials['eye'])
    for side, sign in (('left', -1), ('right', 1)):
        foot = bpy.data.objects.new(duck.name + '_webbed_foot_' + side, None)
        bpy.context.collection.objects.link(foot)
        foot.parent = duck
        foot.location = vec_m(-0.02, sign * 0.15, -0.205)
        foot['scene_role'] = 'duck_foot'
        web = cylinder(foot.name + '_web', radius=s(0.09), depth=s(0.035),
                       vertices=8, location=vec_m(0, 0, 0))
        web.scale.y = 1.65
        attach_mesh(web, foot, materials['beak'])
    duck['waterline_m'] = WATER_M
    duck['body_center_m'] = WATER_M + 0.20


def flower_prototype(name, petal_material):
    flower = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(flower)
    flower['scene_role'] = 'flower_prototype'
    blooms = [(-0.17, 0.02, 0.43), (0.16, 0.035, 0.59), (0.0, -0.16, 0.49)]
    mesh_parts = []
    for bloom_index, (x, y, head_z) in enumerate(blooms):
        stem_height = head_z - 0.07
        stem = cylinder(name + '_stem_{:02d}'.format(bloom_index),
                        radius=s(0.024), depth=s(stem_height), vertices=7,
                        location=vec_m(x * 0.38, y * 0.38, stem_height / 2))
        attach_mesh(stem, flower, materials['stem'])
        mesh_parts.append(stem)
        for leaf_index, sign in enumerate((-1, 1)):
            leaf = ellipsoid(name + '_leaf_{:02d}_{}'.format(bloom_index, leaf_index), flower,
                             (x * 0.25 + sign * 0.055, y, head_z * 0.42),
                             (0.12, 0.047, 0.035), materials['leaf'])
            leaf.rotation_euler.y = sign * 0.32
            mesh_parts.append(leaf)
        center = ellipsoid(name + '_center_{:02d}'.format(bloom_index), flower,
                           (x, y, head_z), (0.065, 0.065, 0.05), materials['petal_gold'])
        mesh_parts.append(center)
        for petal in range(5):
            angle = 2.0 * math.pi * petal / 5.0
            center_pos = (x + math.cos(angle) * 0.13,
                          y + math.sin(angle) * 0.13, head_z)
            obj = ellipsoid(name + '_petal_{:02d}_{:02d}'.format(bloom_index, petal),
                            flower, center_pos, (0.12, 0.065, 0.04), petal_material)
            obj.rotation_euler.z = angle
            mesh_parts.append(obj)
    # One editable low-poly clump mesh per flower instance keeps the Roblox
    # scene's object count modest while preserving the three palette slots.
    bpy.ops.object.select_all(action='DESELECT')
    for obj in mesh_parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = mesh_parts[0]
    bpy.ops.object.join()
    clump = bpy.context.view_layer.objects.active
    clump.name = name + '_three_bloom_clump'
    clump.parent = flower
    clump.matrix_parent_inverse = Matrix.Identity(4)
    flower['bloom_count'] = 3
    return flower


flower_prototypes = [
    flower_prototype('flower_proto_ivory', materials['petal_ivory']),
    flower_prototype('flower_proto_pink', materials['petal_pink']),
    flower_prototype('flower_proto_gold', materials['petal_gold']),
]
patches = [
    ('field_flowers_north', (0.0, 9.8), (18.0, 2.4), 6),
    ('field_flowers_south', (0.0, -10.0), (18.0, 2.4), 6),
    ('field_flowers_east', (10.5, 0.0), (4.0, 14.0), 6),
    ('field_flowers_west_north', (-10.8, 6.8), (3.8, 3.8), 3),
    ('field_flowers_west_south', (-10.8, -6.8), (3.8, 3.8), 3),
]
flower_instances = []
for patch_index, (name, center_m, size_m, count) in enumerate(patches):
    patch_root, instances = scatter_assets(
        name, flower_prototypes, count=count, width=s(size_m[0]), depth=s(size_m[1]),
        spacing=s(0.48), scale_range=(0.82, 1.18),
        rotation_range=(0.0, 2.0 * math.pi), seed=SEED + 101 + patch_index,
        location=vec_m(center_m[0], center_m[1], 0), surface=ground,
        max_slope_degrees=25.0,
        boundary=[(-s(size_m[0]) / 2, -s(size_m[1]) / 2),
                  (s(size_m[0]) / 2, -s(size_m[1]) / 2),
                  (s(size_m[0]) / 2, s(size_m[1]) / 2),
                  (-s(size_m[0]) / 2, s(size_m[1]) / 2)])
    parent_keep_world(patch_root, root)
    patch_root['scene_role'] = 'flower_patch'
    patch_root['flower_count'] = count
    for instance in instances:
        instance['scene_role'] = 'flower'
        instance['flower_patch'] = name
        flower_instances.append(instance)

assert len([obj for obj in bpy.context.scene.objects if obj.get('scene_role') == 'tree']) == 1
assert len([obj for obj in bpy.context.scene.objects if obj.get('scene_role') == 'duck']) == DUCK_COUNT
assert len(flower_instances) == FLOWER_COUNT
assert all(radial_distance(instance.matrix_world.translation.x * STUD_M,
                           instance.matrix_world.translation.y * STUD_M) > 1.16
           for instance in flower_instances)
assert len([obj for obj in bpy.context.scene.objects if obj.type == 'MESH']) < 512

# Source prototypes are scaffolding; linked copies remain as editable meshes.
for prototype in flower_prototypes:
    prototype_objects = [obj for obj in bpy.context.scene.objects
                         if obj == prototype or obj.parent == prototype]
    for prototype_object in prototype_objects:
        bpy.data.objects.remove(prototype_object, do_unlink=True)

# Parent and location invariants for the scene-level manifest.
parts = [root, ground, shore, water, tree_root]
parts.extend([bpy.data.objects['field_duck_{:02d}'.format(i)]
              for i in range(1, DUCK_COUNT + 1)])
parts.extend([bpy.data.objects[name] for name, _, _, _ in patches])
component_policy = {
    'field_ground': 'open', 'field_lake_shore': 'open', 'field_lake_water': 'open',
    'field_tree': 'solid', 'field_duck_01': 'solid', 'field_duck_02': 'solid',
    'field_duck_03': 'solid', **{name: 'solid' for name, _, _, _ in patches}}
manifest_rows = []
for obj in parts:
    row = {'id': obj.name, 'parent': root.name if obj != root else None,
           'role': obj.get('scene_role', 'root'), 'strategy': 'procedural-scene'}
    if component_policy.get(obj.name) in ('solid', 'open'):
        row['topology_validation'] = {'surface_policy': component_policy[obj.name]}
    manifest_rows.append(row)
ASSET_GENERATED_MANIFEST_PARTS = manifest_rows
for obj in parts:
    if obj != root:
        assert obj.parent == root, (obj.name, obj.parent.name if obj.parent else None)
root['declared_component_count'] = len(parts)
root['mesh_object_count'] = sum(obj.type == 'MESH' for obj in bpy.context.scene.objects)
root['flower_instance_count'] = len(flower_instances)
bpy.context.view_layer.update()
