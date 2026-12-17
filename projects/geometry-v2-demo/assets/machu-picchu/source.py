"""Ciudadela de Machu Picchu sobre terreno andino continuo y cerrado."""
import math

import bpy
import bmesh
from mathutils import Vector


UNIT = 1 / .28  # metros físicos -> studs Roblox
PARAMS = globals().get('PARAMETERS', {})
GRID_X = int(PARAMS.get('grid_x', 49))
GRID_Y = int(PARAMS.get('grid_y', 39))
if (isinstance(GRID_X, bool) or not isinstance(GRID_X, int) or not 33 <= GRID_X <= 65 or
        isinstance(GRID_Y, bool) or not isinstance(GRID_Y, int) or not 29 <= GRID_Y <= 57):
    raise ValueError('Resolución fuera de rango: grid_x 33-65, grid_y 29-57')
if GRID_X % 2 == 0:
    GRID_X += 1
if GRID_Y % 2 == 0:
    GRID_Y += 1


def mat(name, color, roughness=.82, metallic=0.0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return material


grass = mat('Andes_Mountain_Grass', (.16, .27, .16))
rock = mat('Andes_Weathered_Rock', (.31, .34, .30))
high_rock = mat('Andes_Summit_Stone', (.43, .44, .39))
stone = mat('Inca_Granite', (.43, .41, .36))
stone_light = mat('Inca_Light_Cut_Stone', (.56, .53, .47))
roof_mat = mat('Andes_Thatch_Roofs', (.34, .22, .12), roughness=.95)
dark = mat('Temple_Recesses', (.105, .10, .08))


class MeshBatch:
    def __init__(self, name, material):
        self.name, self.material = name, material
        self.vertices, self.faces = [], []

    def box(self, center, axis_x, axis_y, axis_z, width, depth, height):
        center = Vector(center) * UNIT
        x, y, z = (Vector(axis).normalized() for axis in (axis_x, axis_y, axis_z))
        base = len(self.vertices)
        for sz in (-.5, .5):
            for sy in (-.5, .5):
                for sx in (-.5, .5):
                    self.vertices.append(tuple(center + x * (sx * width * UNIT) +
                                               y * (sy * depth * UNIT) + z * (sz * height * UNIT)))
        self.faces.extend(tuple(base + i for i in face) for face in (
            (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

    def beam(self, start, end, width, depth=None):
        start, end = Vector(start) * UNIT, Vector(end) * UNIT
        delta = end - start
        if delta.length <= 1e-5:
            raise ValueError('Barra degenerada')
        axis_z = delta.normalized()
        reference = Vector((0, 0, 1)) if abs(axis_z.z) < .94 else Vector((1, 0, 0))
        axis_x = reference.cross(axis_z).normalized()
        axis_y = axis_z.cross(axis_x).normalized()
        self.box((start + end) * .5 / UNIT, axis_x, axis_y, axis_z,
                 width, depth if depth is not None else width, delta.length / UNIT)

    def make(self, role):
        mesh = bpy.data.meshes.new(self.name + '_Mesh')
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update(calc_edges=True)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        if bm.faces:
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.collection.objects.link(obj)
        mesh.materials.append(self.material)
        obj['component_role'] = role
        obj['primitive_count'] = len(self.faces) // 6
        return obj


def smooth(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


def terrain_height(x, y):
    peak_w = 139 * math.exp(-((x + 92) / 34) ** 2 - ((y - 59) / 42) ** 2)
    peak_e = 119 * math.exp(-((x - 87) / 31) ** 2 - ((y - 55) / 38) ** 2)
    ridge = 66 * math.exp(-((x / 67) ** 4) - ((y + 1) / 35) ** 2)
    natural = max(0.0, peak_w, peak_e, ridge)
    edge = max(abs(x) / 120, abs(y) / 95)
    natural *= smooth((1 - edge) / .20)
    # Hold the whole lowest terrace footprint at the same supporting elevation;
    # the mountain only blends into its natural profile beyond that perimeter.
    plateau_x = smooth((80 - abs(x)) / 15)
    plateau_y = smooth((60 - abs(y)) / 15)
    plateau = plateau_x * plateau_y
    return natural * (1 - plateau) + 56 * plateau


def make_mountain():
    nx, ny = GRID_X, GRID_Y
    xs = [-120 + 240 * ix / (nx - 1) for ix in range(nx)]
    ys = [-95 + 190 * iy / (ny - 1) for iy in range(ny)]
    vertices = []
    heights = []
    for y in ys:
        row = []
        for x in xs:
            z = terrain_height(x, y)
            row.append(z)
            vertices.append((x * UNIT, y * UNIT, z * UNIT))
        heights.append(row)
    top_count = len(vertices)
    vertices.extend((x * UNIT, y * UNIT, -1.0 * UNIT) for y in ys for x in xs)
    faces = []
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            a = iy * nx + ix
            faces.append((a, a + 1, a + nx + 1, a + nx))
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            a = top_count + iy * nx + ix
            faces.append((a, a + nx, a + nx + 1, a + 1))
    boundary = []
    boundary.extend(range(nx))
    boundary.extend(iy * nx + nx - 1 for iy in range(1, ny))
    boundary.extend((ny - 1) * nx + ix for ix in range(nx - 2, -1, -1))
    boundary.extend(iy * nx for iy in range(ny - 2, 0, -1))
    for index, current in enumerate(boundary):
        following = boundary[(index + 1) % len(boundary)]
        faces.append((current, following, top_count + following, top_count + current))
    mesh = bpy.data.meshes.new('MachuPicchu_Mountain_Closed_Terrain_Mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update(calc_edges=True)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.materials.append(grass)
    mesh.materials.append(rock)
    mesh.materials.append(high_rock)
    obj = bpy.data.objects.new('MachuPicchu_Mountain_Terrain', mesh)
    bpy.context.collection.objects.link(obj)
    for polygon in mesh.polygons:
        physical_z = polygon.center.z / UNIT
        if polygon.normal.z < .5:
            polygon.material_index = 1
        elif physical_z > 108:
            polygon.material_index = 2
        elif physical_z > 72:
            polygon.material_index = 1
        else:
            polygon.material_index = 0
    obj['component_role'] = 'closed two-summit Andean mountain with a central saddle'
    obj['grid_vertices_per_surface'] = nx * ny
    obj['closed_boundary'] = True
    obj['summit_count'] = 2
    return obj


root = bpy.data.objects.new('MachuPicchuRoot', None)
bpy.context.collection.objects.link(root)
root['entity_id'] = 'machu_picchu'
root['component_role'] = 'mountain citadel and agricultural terraces'
root['coordinate_convention'] = 'Z up; ground at Z=0; meters converted to Roblox studs'

terrain_obj = make_mountain()

# Four filled stone terraces form a continuous stepped retaining mass.
terrace_levels = [(60, 65, 45, 55.6), (64, 58, 39, 59.8),
                  (68, 51, 33, 63.8), (72, 44, 27, 67.8)]
terrace_objects = []
for index, (top, half_x, half_y, bottom) in enumerate(terrace_levels, 1):
    batch = MeshBatch('MachuPicchu_Terrace_{:02d}'.format(index), stone_light if index % 2 else stone)
    batch.box((0, 0, (top + bottom) * .5), (1, 0, 0), (0, 1, 0), (0, 0, 1),
              half_x * 2, half_y * 2, top - bottom)
    obj = batch.make('continuous retaining platform at elevation {}'.format(top))
    obj['top_elevation_m'] = top
    obj['bottom_elevation_m'] = bottom
    obj['half_width_m'] = half_x
    obj['half_depth_m'] = half_y
    terrace_objects.append(obj)

# A switchback set of overlapping stone treads touches each consecutive terrace.
stair_batch = MeshBatch('MachuPicchu_Stone_Connecting_Stairs', stone_light)
stair_flights = [(-48, -45, -39, 60, 64), (-22, -39, -33, 64, 68),
                 (22, -33, -27, 68, 72)]
stair_count = 0
for x, start_y, end_y, low_z, high_z in stair_flights:
    count = 10
    run = abs(end_y - start_y) / count
    for index in range(count):
        top = low_z + (high_z - low_z) * (index + 1) / count
        y = start_y + (end_y - start_y) * (index + .5) / count
        stair_batch.box((x, y, top - .24), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                        4.6, run + .24, .55)
        stair_count += 1
stairs_obj = stair_batch.make('stone switchback stairs linking all four terrace levels')
stairs_obj['flight_count'] = len(stair_flights)
stairs_obj['step_count'] = stair_count

architecture = MeshBatch('MachuPicchu_Stone_Buildings_and_Temple', stone)
roofs = MeshBatch('MachuPicchu_Gabled_Thatch_Roofs', roof_mat)
house_positions = [(-33, 18), (-18, 18), (18, 18), (33, 18),
                   (-33, -18), (-18, -18), (18, -18), (33, -18),
                   (-36, -5), (-36, 5), (36, -5), (36, 5)]
for x, y in house_positions:
    width, depth, floor_z = 10.0, 8.0, 71.8
    architecture.box((x, y, floor_z + .32), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                     width + .8, depth + .8, .64)
    wall_h, wall_t = 4.0, .75
    architecture.box((x - width / 2 + wall_t / 2, y, floor_z + .64 + wall_h / 2),
                     (0, 1, 0), (1, 0, 0), (0, 0, 1), depth, wall_t, wall_h)
    architecture.box((x + width / 2 - wall_t / 2, y, floor_z + .64 + wall_h / 2),
                     (0, 1, 0), (1, 0, 0), (0, 0, 1), depth, wall_t, wall_h)
    architecture.box((x, y + depth / 2 - wall_t / 2, floor_z + .64 + wall_h / 2),
                     (1, 0, 0), (0, 1, 0), (0, 0, 1), width, wall_t, wall_h)
    # The south facade is split around a real open doorway.
    door_w = 1.8
    panel_w = (width - door_w) / 2
    architecture.box((x - door_w / 2 - panel_w / 2, y - depth / 2 + wall_t / 2,
                      floor_z + .64 + wall_h / 2),
                     (1, 0, 0), (0, 1, 0), (0, 0, 1), panel_w, wall_t, wall_h)
    architecture.box((x + door_w / 2 + panel_w / 2, y - depth / 2 + wall_t / 2,
                      floor_z + .64 + wall_h / 2),
                     (1, 0, 0), (0, 1, 0), (0, 0, 1), panel_w, wall_t, wall_h)
    architecture.box((x, y - depth / 2 + wall_t / 2, floor_z + .64 + wall_h - .2),
                     (1, 0, 0), (0, 1, 0), (0, 0, 1), door_w, wall_t, .4)
    eave_z, ridge_z = floor_z + .64 + wall_h, floor_z + 6.1
    slope_run, rise = width / 2, ridge_z - eave_z
    slope_len = math.sqrt(slope_run ** 2 + rise ** 2)
    for sign in (-1, 1):
        axis = Vector((sign * slope_run, 0, rise)).normalized()
        normal = Vector((-sign * rise, 0, slope_run)).normalized()
        center = Vector((x + sign * slope_run / 2, y, (eave_z + ridge_z) / 2))
        roofs.box(center, axis, (0, 1, 0), normal, slope_len, depth + .7, .32)

# Small open semicircular Sun Temple at the heart of the plaza.
temple_radius = 8.0
for index in range(16):
    angle = math.pi * index / 15
    center = Vector((temple_radius * math.cos(angle), temple_radius * math.sin(angle), 74.0))
    tangent = Vector((-math.sin(angle), math.cos(angle), 0))
    radial = Vector((math.cos(angle), math.sin(angle), 0))
    architecture.box(center, tangent, radial, (0, 0, 1), 1.9, .9, 4.4)
architecture.box((0, temple_radius * .72, 76.55), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                 temple_radius * 1.3, temple_radius * .25, .8)

houses_obj = architecture.make('twelve stone houses with open doorways and a semicircular temple')
houses_obj['house_count'] = len(house_positions)
houses_obj['open_doorway_count'] = len(house_positions)
roofs_obj = roofs.make('twelve separate pitched thatch roofs')
roofs_obj['roof_count'] = len(house_positions)

# The Intihuatana-like summit marker is positioned from the sampled terrain surface.
marker_xy = (-92.0, 59.0)
marker_origin = Vector((marker_xy[0] * UNIT, marker_xy[1] * UNIT, 180 * UNIT))
hit, location, normal, face = terrain_obj.ray_cast(marker_origin,
                                                  Vector((0, 0, -1)))
if not hit:
    raise RuntimeError('No se encontró superficie para el monumento de cumbre')
marker_z = location.z / UNIT
monument = MeshBatch('MachuPicchu_Summit_Marker', stone_light)
monument.box((marker_xy[0], marker_xy[1], marker_z + .35),
             (1, 0, 0), (0, 1, 0), (0, 0, 1), 5.0, 5.0, .9)
monument.box((marker_xy[0], marker_xy[1], marker_z + 2.2),
             (1, 0, 0), (0, 1, 0), (0, 0, 1), 1.2, 1.2, 3.5)
monument.box((marker_xy[0] - 1.2, marker_xy[1], marker_z + 1.4),
             (1, 0, 0), (0, 1, 0), (0, 0, 1), 2.4, .7, 1.5)
monument_obj = monument.make('stone summit marker seated directly on the mountain peak')
monument_obj['terrain_contact_z_m'] = marker_z
monument_obj['marker_position_m'] = [marker_xy[0], marker_xy[1], marker_z]

objects = [terrain_obj] + terrace_objects + [stairs_obj, houses_obj, roofs_obj, monument_obj]
roles = {
    'MachuPicchu_Mountain_Terrain': 'closed Andean mountain terrain with two summits',
    'MachuPicchu_Stone_Connecting_Stairs': 'switchback stone stairs between terrace elevations',
    'MachuPicchu_Stone_Buildings_and_Temple': 'twelve stone buildings, open doors and Sun Temple',
    'MachuPicchu_Gabled_Thatch_Roofs': 'pitched roofs over the citadel houses',
    'MachuPicchu_Summit_Marker': 'summit monument placed at sampled terrain surface',
}
parts = []
for obj in objects:
    obj.parent = root
    role = roles.get(obj.name, 'continuous agricultural terrace at matching retaining height')
    obj['component_role'] = role
    parts.append({'id': obj.name, 'parent': root.name, 'role': role,
                  'strategy': 'closed-terrain-and-terrace-assembly'})
bpy.context.scene['machu_picchu_terrace_count'] = len(terrace_objects)
bpy.context.scene['machu_picchu_stair_flights'] = len(stair_flights)
bpy.context.scene['machu_picchu_houses'] = len(house_positions)
bpy.context.scene['machu_picchu_mountain_grid'] = [GRID_X, GRID_Y]
bpy.context.scene.frame_set(1)
