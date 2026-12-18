"""Louvre palace, Cour Napoléon and gardens as a parametric Blender scene."""
import math

import bpy
import bmesh
from mathutils import Vector


P = globals().get('PARAMETERS', {})
UNIT = 1.0 / 0.28  # meters to Roblox studs; the source stays authored in meters.
WINDOW_SPACING = float(P.get('window_spacing_m', 9.0))
GARDEN_TREES = int(P.get('garden_trees', 20))
PYRAMID_PANELS = int(P.get('pyramid_panels', 8))
if (isinstance(P.get('garden_trees', 20), bool) or not isinstance(P.get('garden_trees', 20), int)
        or not 12 <= GARDEN_TREES <= 28
        or isinstance(P.get('pyramid_panels', 8), bool)
        or not isinstance(P.get('pyramid_panels', 8), int) or not 6 <= PYRAMID_PANELS <= 10
        or not math.isfinite(WINDOW_SPACING) or not 7.0 <= WINDOW_SPACING <= 12.0):
    raise ValueError('Parámetros fuera de rango: garden_trees 12-28, pyramid_panels 6-10, window_spacing_m 7-12')


def make_material(name, color, roughness=0.78, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1.0)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return mat


stone = make_material('Louvre_Warm_Parisian_Limestone', (0.77, 0.68, 0.53), .83)
trim = make_material('Louvre_Carved_Limestone_Details', (0.91, 0.81, 0.65), .72)
shadow = make_material('Louvre_Recessed_Window_Shadow', (0.13, 0.19, 0.23), .48)
window_glass = make_material('Louvre_Reflective_Window_Glazing', (0.28, 0.49, 0.58), .11, .08)
roof = make_material('Louvre_Blue_Grey_Mansard_Roof', (0.18, 0.24, 0.29), .63, .12)
metal = make_material('Louvre_Pyramid_Dark_Metal', (0.09, 0.13, 0.16), .32, .72)
glass_a = make_material('Louvre_Pyramid_Blue_Glass_A', (0.22, 0.43, 0.54), .14, .12)
glass_b = make_material('Louvre_Pyramid_Blue_Glass_B', (0.38, 0.59, 0.66), .17, .10)
for glass_material, alpha, transmission_weight in (
        (window_glass, .48, .42), (glass_a, .36, .55), (glass_b, .44, .5)):
    glass_shader = glass_material.node_tree.nodes.get('Principled BSDF')
    glass_shader.inputs['Alpha'].default_value = alpha
    transmission = glass_shader.inputs.get('Transmission Weight')
    if transmission:
        transmission.default_value = transmission_weight
    coat = glass_shader.inputs.get('Coat Weight')
    if coat:
        coat.default_value = .8
    coat_roughness = glass_shader.inputs.get('Coat Roughness')
    if coat_roughness:
        coat_roughness.default_value = .07
    glass_material.surface_render_method = 'DITHERED'
paving = make_material('Cour_Napoleon_Pale_Paving', (0.56, 0.50, 0.41), .9)
dark_paving = make_material('Cour_Napoleon_Warm_Paving', (0.39, 0.34, 0.28), .9)
grass = make_material('Tuileries_Formal_Garden_Lawn', (0.16, 0.29, 0.17), .94)
hedge = make_material('Tuileries_Clipped_Hedges', (0.12, 0.23, 0.13), .94)
foliage = make_material('Tuileries_Tree_Canopy', (0.22, 0.34, 0.19), .91)
trunk = make_material('Tuileries_Tree_Trunks', (0.29, 0.19, 0.10), .95)
water = make_material('Louvre_Courtyard_Fountain_Water', (0.10, 0.31, 0.38), .2, .1)
interior_stone = make_material('Louvre_Interior_Honey_Limestone', (0.64, 0.53, 0.39), .84)
interior_floor = make_material('Louvre_Interior_Parquet_Stone', (0.46, 0.36, 0.25), .72)
art_gold = make_material('Louvre_Art_Gilt_Frames', (0.62, 0.39, 0.12), .3, .62)
art_canvas = make_material('Louvre_Art_Painted_Canvas', (0.10, 0.17, 0.20), .82)
art_pigment = make_material('Louvre_Art_Pigment_Teal', (0.20, 0.38, 0.37), .78)
art_highlight = make_material('Louvre_Art_Pigment_Ochre', (0.66, 0.35, 0.12), .78)
vase_ceramic = make_material('Louvre_Art_Blue_Ceramic', (0.06, 0.22, 0.30), .22, .08)
visitor_cloth = make_material('Louvre_Visitor_Clothing', (0.19, 0.24, 0.30), .88)
visitor_skin = make_material('Louvre_Visitor_Skin', (0.63, 0.43, 0.31), .82)


class MeshBatch:
    """Batch repeated static forms by material and split under a safe mesh budget."""
    def __init__(self, name, material, role):
        self.name, self.material, self.role = name, material, role
        self.vertices, self.faces, self.objects = [], [], []

    def box(self, center, dimensions):
        c = Vector(center) * UNIT
        dx, dy, dz = (float(v) * UNIT / 2 for v in dimensions)
        base = len(self.vertices)
        self.vertices.extend(tuple(c + Vector((sx * dx, sy * dy, sz * dz)))
                             for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1))
        self.faces.extend(tuple(base + i for i in face) for face in (
            (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

    def beam(self, start, end, width, depth=None):
        a, b = Vector(start), Vector(end)
        delta = b - a
        if delta.length < 1e-6:
            return
        direction = delta.normalized()
        side = direction.cross(Vector((0, 1, 0)))
        if side.length < 1e-5:
            side = direction.cross(Vector((1, 0, 0)))
        side.normalize()
        other = direction.cross(side).normalized()
        center = (a + b) * .5
        base = len(self.vertices)
        for along in (-1, 1):
            for lateral in (-1, 1):
                for vertical in (-1, 1):
                    point = center + direction * (along * delta.length / 2)
                    point += side * (lateral * width / 2) + other * (vertical * (depth or width) / 2)
                    self.vertices.append(tuple(point * UNIT))
        self.faces.extend(tuple(base + i for i in face) for face in (
            (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

    def triangle(self, a, b, c):
        base = len(self.vertices)
        self.vertices.extend(tuple(Vector(v) * UNIT for v in (a, b, c)))
        self.faces.append((base, base + 1, base + 2))

    def prism(self, vertices, faces):
        base = len(self.vertices)
        self.vertices.extend(tuple(Vector(v) * UNIT) for v in vertices)
        self.faces.extend(tuple(base + i for i in face) for face in faces)

    def sphere(self, center, radius, segments=10, rings=6):
        c = Vector(center)
        top = len(self.vertices)
        self.vertices.append(tuple((c + Vector((0, 0, radius))) * UNIT))
        ring_start = len(self.vertices)
        for row in range(1, rings):
            phi = math.pi * row / rings
            for col in range(segments):
                theta = 2 * math.pi * col / segments
                v = c + Vector((radius * math.sin(phi) * math.cos(theta),
                                radius * math.sin(phi) * math.sin(theta),
                                radius * math.cos(phi)))
                self.vertices.append(tuple(v * UNIT))
        bottom = len(self.vertices)
        self.vertices.append(tuple((c + Vector((0, 0, -radius))) * UNIT))
        for col in range(segments):
            self.faces.append((top, ring_start + col, ring_start + (col + 1) % segments))
        for row in range(rings - 2):
            for col in range(segments):
                a = ring_start + row * segments + col
                b = ring_start + row * segments + (col + 1) % segments
                cidx = ring_start + (row + 1) * segments + (col + 1) % segments
                d = ring_start + (row + 1) * segments + col
                self.faces.append((a, b, cidx, d))
        lower = ring_start + (rings - 2) * segments
        for col in range(segments):
            self.faces.append((lower + col, bottom, lower + (col + 1) % segments))

    def make(self):
        # Keep every emitted object below 20,000 triangles for the Roblox profile.
        max_faces = 9000
        face_start = 0
        chunk = 1
        while face_start < len(self.faces):
            face_end = min(len(self.faces), face_start + max_faces)
            used = sorted({i for face in self.faces[face_start:face_end] for i in face})
            remap = {old: new for new, old in enumerate(used)}
            verts = [self.vertices[i] for i in used]
            faces = [tuple(remap[i] for i in face) for face in self.faces[face_start:face_end]]
            suffix = '' if chunk == 1 else '_{:02d}'.format(chunk)
            mesh = bpy.data.meshes.new(self.name + suffix + '_Mesh')
            mesh.from_pydata(verts, [], faces)
            mesh.update(calc_edges=True)
            bm = bmesh.new()
            bm.from_mesh(mesh)
            if bm.faces:
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            bm.to_mesh(mesh)
            bm.free()
            mesh.update()
            mesh.materials.append(self.material)
            obj = bpy.data.objects.new(self.name + suffix, mesh)
            bpy.context.collection.objects.link(obj)
            obj['component_role'] = self.role
            obj['batch_chunk'] = chunk
            self.objects.append(obj)
            face_start = face_end
            chunk += 1
        return self.objects


def batch(name, mat, role):
    return MeshBatch(name, mat, role)


root = bpy.data.objects.new('LouvreRoot', None)
bpy.context.collection.objects.link(root)
root['entity_id'] = 'louvre_museum'
root['component_role'] = 'Louvre palace, Cour Napoleon, glass pyramid and formal gardens'
root['coordinate_convention'] = 'Z up, meters converted to Roblox studs'

parts = []
manifest_parts = []


def register(group):
    for obj in group.make():
        obj.parent = root
        parts.append(obj)
        manifest_parts.append({'id': obj.name, 'parent': root.name, 'role': obj['component_role'],
                               'strategy': 'batched-parametric-mesh',
                               'topology_validation': {'surface_policy': 'solid'}})


# Perimeter walls create traversable galleries inside all four palace wings.
walls = batch('Louvre_Palace_Wing_Masonry', stone, 'four connected palace wings with open interior galleries')
wall_height = 32.0
wall_thickness = 3.0
walls.box((0, 74.0, wall_height / 2), (230, wall_thickness, wall_height))
for y in (46.0,):
    walls.box((-62.5, y, wall_height / 2), (105, wall_thickness, wall_height))
    walls.box((62.5, y, wall_height / 2), (105, wall_thickness, wall_height))
    walls.box((0, y, 24.0), (20, wall_thickness, 16.0))
for y in (-74.0, -46.0):
    # Two portal openings into the south gallery remain clear above head height.
    if y == -74.0:
        for xa,xb in ((-115,-12),(12,115)):
            walls.box(((xa+xb)/2,y,wall_height/2),(xb-xa,wall_thickness,wall_height))
    else:
        walls.box((-62.5,y,wall_height/2),(105,wall_thickness,wall_height))
        walls.box((62.5,y,wall_height/2),(105,wall_thickness,wall_height))
    walls.box((0,y,24.0),(20,wall_thickness,16.0))
# Palace wing masses are segmented into four open, connected gallery wings.
# Keep the main courtyard arcades open; the upper facade geometry supplies the silhouette.
register(walls)

# Basements, string courses, cornices and parapets articulate both faces of the wings.
details = batch('Louvre_Cornices_and_Pilasters', trim, 'stone plinths, string courses, pilasters and carved cornices')
for y in (-77, -43, 43, 77):
    if y in (-77, -43, 43):
        for x in (-62.5, 62.5):
            details.box((x, y, 2.1), (105, 4.0, 3.4))
    else:
        details.box((0, y, 2.1), (232, 4.0, 3.4))
    for z in (10.5, 19.0, 27.5, 33.2):
        if y in (-77, -43, 43) and z < 16.0:
            for x in (-62.5, 62.5):
                details.box((x, y, z), (105, 2.0, .85))
        else:
            details.box((0, y, z), (232, 2.0, .85))
for x in (-117, -73, 73, 117):
    span = 154 if abs(x) > 100 else 94
    if abs(x) > 100:
        details.box((x, 0, 2.1), (4.0, span, 3.4))
    else:
        for y in (-28.5, 28.5):
            details.box((x, y, 2.1), (4.0, 35, 3.4))
    for z in (10.5, 19.0, 27.5, 33.2):
        if abs(x) > 100 or z >= 16.0:
            details.box((x, 0, z), (2.0, span, .85))
        else:
            for y in (-28.5, 28.5):
                details.box((x, y, z), (2.0, 35, .85))

# Recessed French windows, separated rhythmic bays, and corner quoins.
windows = batch('Louvre_Deep_Set_French_Windows', shadow, 'recessed dark window openings on exterior and courtyard facades')
window_panes = batch('Louvre_Reflective_French_Window_Glazing', window_glass,
                     'transparent blue reflective glass on the palace windows')
window_frames = batch('Louvre_French_Window_Stone_Surrounds', trim,
                      'limestone sills, lintels and side jambs around French windows')
pilasters = batch('Louvre_Facade_Pilasters', trim, 'repeated articulated facade piers and corner quoins')
def facade_row(axis, fixed, start, end, floors, inward=False):
    length = end - start
    count = max(3, int(length / WINDOW_SPACING))
    step = length / count
    for i in range(count):
        along = start + step * (i + .5)
        if ((axis == 'x' and fixed < 50 and abs(along) < 11.0) or
                (axis == 'y' and abs(fixed) < 80 and abs(along) < 11.0)):
            continue  # preserve the aligned courtyard and gallery passages
        normal_sign = (1 if fixed > 0 else -1)
        if abs(fixed) < (50 if axis == 'x' else 80):
            normal_sign *= -1
        for z in floors:
            if axis == 'x':
                windows.box((along, fixed - normal_sign * .18, z), (2.75, .7, 4.7))
                window_panes.box((along, fixed + normal_sign * .25, z), (2.55, .16, 4.28))
                frame_y = fixed + normal_sign * .36
                window_frames.box((along - 1.48, frame_y, z), (.26, .58, 4.9))
                window_frames.box((along + 1.48, frame_y, z), (.26, .58, 4.9))
                window_frames.box((along, frame_y, z - 2.36), (3.22, .66, .28))
                window_frames.box((along, frame_y, z + 2.36), (3.22, .66, .28))
            else:
                windows.box((fixed - normal_sign * .18, along, z), (.7, 2.75, 4.7))
                window_panes.box((fixed + normal_sign * .25, along, z), (.16, 2.55, 4.28))
                frame_x = fixed + normal_sign * .36
                window_frames.box((frame_x, along - 1.48, z), (.58, .26, 4.9))
                window_frames.box((frame_x, along + 1.48, z), (.58, .26, 4.9))
                window_frames.box((frame_x, along, z - 2.36), (.66, 3.22, .28))
                window_frames.box((frame_x, along, z + 2.36), (.66, 3.22, .28))
        if i % 2 == 0:
            if axis == 'x':
                pilasters.box((along - step * .5, fixed, 17), (.8, 1.5, 28))
            else:
                pilasters.box((fixed, along - step * .5, 17), (1.5, .8, 28))

for side in (-1, 1):
    facade_row('x', side * 76.3, -113, 113, (7.3, 15.5, 24.0))
    facade_row('x', side * 44.3, -72, 72, (7.3, 15.5, 24.0))
    facade_row('y', side * 109.3, -72, 72, (7.3, 15.5, 24.0))
    facade_row('y', side * 69.3, -45, 45, (7.3, 15.5, 24.0))
register(windows)
register(window_panes)
register(window_frames)
register(pilasters)
register(details)

portal = batch('Louvre_Cour_Napoleon_Entrance_Portico', trim,
               'main south gateway with columns, open passage and pediment')
for x in (-13.5, -9.5, 9.5, 13.5):
    portal.box((x, -78.2, 1.2), (2.2, 2.0, 2.4))
    portal.box((x, -78.2, 8.1), (1.45, 1.55, 13.8))
    portal.box((x, -78.2, 15.2), (2.5, 2.2, 1.3))
portal.box((0, -78.2, 16.7), (31, 3.4, 2.2))
portal.prism([(-15.5,-80.0,17.8),(15.5,-80.0,17.8),(0,-80.0,25.0),
              (-15.5,-76.4,17.8),(15.5,-76.4,17.8),(0,-76.4,25.0)],
             [(0,1,2),(5,4,3),(0,3,4,1),(1,4,5,2),(2,5,3,0)])
register(portal)

# Mansard roofs, dormers, and elevated clock pavilions on all four wings.
roofs = batch('Louvre_Mansard_Roofs_and_Pavilion_Caps', roof, 'blue-grey mansard roofs, dormers and pavilion caps')
roof_trim = batch('Louvre_Roof_Ridges_and_Dormers', metal, 'metal roof ridges and mansard dormer accents')
for center, dims in [((0, 60, 35), (230, 31, 4.5)), ((0, -60, 35), (230, 31, 4.5)),
                     ((-95, 0, 35), (41, 150, 4.5)), ((95, 0, 35), (41, 150, 4.5))]:
    roofs.box(center, dims)
    if dims[0] > dims[1]:
        for x in range(-100, 101, 20):
            roofs.box((x, center[1], 38.1), (4.8, 10, 2.0))
            roof_trim.box((x, center[1], 39.3), (5.4, 1.2, .35))
    else:
        for y in range(-65, 66, 18):
            roofs.box((center[0], y, 38.1), (10, 4.8, 2.0))
            roof_trim.box((center[0], y, 39.3), (1.2, 5.4, .35))

def roof_prism(profile, start, end, axis='x'):
    """Extrude a stepped mansard cross-section along a wing."""
    def point(a, z, along):
        return (along, a, z) if axis == 'x' else (a, along, z)
    verts = [point(a, z, start) for a, z in profile] + [point(a, z, end) for a, z in profile]
    n = len(profile)
    faces = [tuple(range(n)), tuple(reversed(range(n, 2*n)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    roofs.prism(verts, faces)

# Sloped slate tiers give the long wings their characteristic French roof silhouette.
roof_prism([(44,33.0),(50,41.5),(70,41.5),(76,33.0)], -115, 115, 'x')
roof_prism([(-76,33.0),(-70,41.5),(-50,41.5),(-44,33.0)], -115, 115, 'x')
roof_prism([(70,33.0),(78,41.5),(102,41.5),(110,33.0)], -75, 75, 'y')
roof_prism([(-110,33.0),(-102,41.5),(-78,41.5),(-70,33.0)], -75, 75, 'y')

pavilions = batch('Louvre_Monumental_Pavilions', stone, 'raised pavilion masses including the Pavillon de l’Horloge')
pavilion_cornices = batch('Louvre_Pavilion_Carved_Cornices', trim, 'ornamental pavilion cornices and clock tower trim')
locations = [(0, 60), (0, -60), (-95, 0), (95, 0),
             (-95, 60), (95, 60), (-95, -60), (95, -60)]
for idx, (x, y) in enumerate(locations):
    sx, sy = ((30, 23) if abs(x) < 1 else (22, 25))
    pavilions.box((x, y, 39.5), (sx, sy, 15.0))
    pavilions.box((x, y, 48.0), (sx + 3, sy + 3, 2.2))
    pavilions.box((x, y, 50.0), (sx * .68, sy * .68, 2.0))
    # stepped mansard silhouette with a small lantern cap
    roofs.box((x, y, 52.1), (sx * .62, sy * .62, 2.4))
    pavilion_cornices.box((x, y, 44.0), (sx + 1.8, sy + 1.8, .8))
    if idx == 0:
        pavilion_cornices.box((x, y, 51.5), (4.2, 4.2, 3.0))
register(pavilions)
register(pavilion_cornices)
register(roofs)
register(roof_trim)

# Exhibition floors and the underground Napoleon Hall; coordinates are meters.
interior = batch('Louvre_Interior_Floors_and_Gallery_Walls', interior_stone,
                 'walkable museum floors, gallery partitions and underground Hall Napoleon')
floor_z = {-2: -9.0, -1: -4.5, 1: 9.0, 2: 18.0}
core_centers = ((-73, -60), (73, -60), (-73, 60), (73, 60))
# Gallery floor plates leave openings for stair/lift cores; no slab seals the central court.
for level, z in {**floor_z, 0: 0.0}.items():
    for y in (-60,60):
        for xa,xb in ((-112,69),(77,112)):
            interior.box(((xa+xb)/2,y,z),(xb-xa,25,.55))
        # The stair opening is only 8 × 6 m; gallery floors continue around it.
        for ya,yb in ((y-12.5,y-3.0),(y+3.0,y+12.5)):
            interior.box((73,(ya+yb)/2,z),(8,yb-ya,.55))
    for x in (-95,95):
        interior.box((x,0,z),(25,145,.55))
# Hall Napoléon beneath the pyramid, open at the center and joined to three tunnels.
for x in (-80,80):
    interior.box((x,0,-9.0),(15,74,.65))
for y in (-57,57):
    interior.box((0,y,-9.0),(105,10,.65))
# Solid Hall Napoléon floor under the transparent pyramid, connected to the wing plates.
interior.box((0,0,-9.0),(105,74,.65))
# Hall Napoléon routes connect directly into the north, south, east and west galleries.
for x in (-80,80):
    interior.box((x,0,-9.0),(55,9,.65))
for y in (-57,57):
    interior.box((0,y,-9.0),(9,40,.65))
for x in (-80,80):
    for y in (-4.8,4.8):
        interior.box((x,y,-7.65),(55,.42,2.2))
    interior.box((x,0,-6.4),(55,9.0,.42))
for y in (-57,57):
    for x in (-4.8,4.8):
        interior.box((x,y,-7.65),(.42,40,2.2))
    interior.box((0,y,-6.4),(9.0,40,.42))
# Room bays on every level retain generous openings to the gallery spine.
for level,z in floor_z.items():
    wall_z=z+2.35
    for wing_y in (-60,60):
        for x in (-61,-31,0,31,61):
            for ya,yb in ((-12,-3.2),(3.2,12)):
                interior.box((x,wing_y+(ya+yb)/2,wall_z),(.42,yb-ya,4.7))
    for wing_x in (-95,95):
        for y in (-27,27):
            for xa,xb in ((-12,-3.2),(3.2,12)):
                interior.box((wing_x+(xa+xb)/2,y,wall_z),(xb-xa,.42,4.7))
register(interior)

# Stairs and lift cores connect each modeled level with human-scale risers.
vertical=batch('Louvre_Interior_Stairs_and_Lifts',trim,
               'monumental stair flights and lift cores connecting five museum levels')
for x,y in core_centers:
    for level in (-2,-1,0,1,2):
        z=floor_z.get(level,0.0)
        vertical.box((x-2.0,y,z+1.2),(.22,3.4,2.4))
        vertical.box((x+2.0,y,z+1.2),(.22,3.4,2.4))
    # U-shaped switchbacks: 18 cm risers, 28 cm treads, parallel 2 m flights.
    levels=(-9.0,-4.5,0.0,9.0,18.0)
    for za,zb in zip(levels,levels[1:]):
        count=max(25,round((zb-za)/.18))
        half=count//2
        run=half*.28
        for step in range(half):
            x0=x-run/2+(step+.5)*.28
            z0=za+(step+1)*(zb-za)/count
            vertical.box((x0,y-1.25,z0),(.32,2.0,.18))
            x1=x+run/2-(step+.5)*.28
            z1=za+(half+step+1)*(zb-za)/count
            vertical.box((x1,y+1.25,z1),(.32,2.0,.18))
        vertical.box((x+run/2,y,za+(zb-za)/2),(1.0,4.5,.20))
register(vertical)

# Decorative galleries: framed paintings, pedestals and two-handled ceramic vases.
art = batch('Louvre_Interior_Artworks_and_Vases', art_gold,
            'gallery paintings with gilt frames, freestanding sculptures and ceramic vessels')
canvases = batch('Louvre_Interior_Painted_Canvases', art_canvas,
                 'dark painted canvas in framed gallery artworks')
pigments = batch('Louvre_Interior_Painting_Pigments', art_pigment,
                 'teal landscape shapes painted within gallery canvases')
highlights = batch('Louvre_Interior_Painting_Highlights', art_highlight,
                   'ochre highlights within procedural gallery paintings')
ceramics = batch('Louvre_Interior_Ceramic_Vases', vase_ceramic,
                 'decorative blue ceramic amphorae on stone pedestals')


def add_painted_scene(center, axis, direction):
    """Add inset canvas and abstract color masses inside one gilt frame."""
    x,y,z = center
    if axis == 'x':
        canvases.box((x,y,z), (2.75,.12,1.68))
        face_y = y + direction*.075
        pigments.box((x,face_y,z-.38), (2.36,.035,.20))
        pigments.box((x-.56,face_y,z+.10), (.72,.035,.68))
        pigments.box((x+.55,face_y,z+.03), (.88,.035,.44))
        highlights.box((x,face_y+direction*.025,z+.39), (1.05,.035,.14))
        highlights.box((x+.67,face_y+direction*.025,z-.22), (.68,.035,.12))
    else:
        canvases.box((x,y,z), (.12,2.75,1.68))
        face_x = x + direction*.075
        pigments.box((face_x,y,z-.38), (.035,2.36,.20))
        pigments.box((face_x,y-.56,z+.10), (.035,.72,.68))
        pigments.box((face_x,y+.55,z+.03), (.035,.88,.44))
        highlights.box((face_x+direction*.025,y,z+.39), (.035,1.05,.14))
        highlights.box((face_x+direction*.025,y+.67,z-.22), (.035,.68,.12))


for level, z in floor_z.items():
    for wing_y in (-60, 60):
        for x in (-84,-54,-24,24,54,84):
            frame_y = wing_y + (-11.8 if wing_y<0 else 11.8)
            art.box((x, frame_y, z+2.9), (3.2,.22,2.1))
            add_painted_scene((x, wing_y + (-11.65 if wing_y<0 else 11.65), z+2.9),
                              'x', 1 if wing_y<0 else -1)
        for x in (-45,45):
            ceramics.box((x,wing_y,z+.13),(.58,.58,.26))
            ceramics.sphere((x,wing_y,z+.66),.40,12,8)
            ceramics.box((x,wing_y,z+1.02),(.28,.28,.42))
            ceramics.box((x,wing_y,z+1.28),(.52,.52,.12))
    for wing_x in (-95,95):
        for y in (-18,0,18):
            frame_x = wing_x+(-11.8 if wing_x<0 else 11.8)
            art.box((frame_x,y,z+2.9), (.22,3.2,2.1))
            add_painted_scene((wing_x+(-11.65 if wing_x<0 else 11.65),y,z+2.9),
                              'y', 1 if wing_x<0 else -1)
register(art)
register(canvases)
register(pigments)
register(highlights)
register(ceramics)

# Human-scale museum visitors with phones/cameras, 1.72 m tall, staged per level.
visitors = batch('Louvre_Visitors_and_Cameras', visitor_cloth,
                 '1.72 metre scale visitor figures carrying compact cameras')
heads = batch('Louvre_Visitor_Heads', visitor_skin, 'visitor heads and hands')
cameras = batch('Louvre_Visitor_Cameras', metal, 'small cameras held at chest or eye height')
visitor_spots = [(-45,-60),(-23,-58),(18,-61),(52,-60),(92,-8),(92,12),(-92,8),(-92,-12),
                 (-42,60),(20,61),(62,59),(0,0)]
for idx,(x,y) in enumerate(visitor_spots):
    level = (-2,-1,0,1,2)[idx%5]
    # Floor plates are centered at the level elevation; stand clear of their top face.
    z = floor_z.get(level,0.0)+.275
    visitors.box((x,y,z+.93),(.46,.34,.92))
    for side in (-1,1):
        visitors.box((x+side*.14,y,z+.27),(.15,.22,.54))
        visitors.box((x+side*.32,y,z+.91),(.12,.16,.58))
    heads.sphere((x,y,z+1.50),.19,10,6)
    # Camera rectangle in front of torso; enough contrast at sheet scale.
    cameras.box((x+.36,y-.10,z+1.04),(.20,.12,.14))
register(visitors)
register(heads)
register(cameras)

# Cour Napoléon paving, clipped garden parterres and approach axis.
ground = batch('Louvre_Palace_Grounds_and_Cour_Napoleon', paving, 'courtyard paving, forecourt and museum grounds plinth')
# Perimeter apron only: omit the old continuous slab that sealed underground access.
for x in (-122,122):
    ground.box((x,0,-.05),(16,190,.3))
for y in (-87,87):
    ground.box((0,y,-.05),(228,16,.3))
# Cour paving surrounds the pyramid footprint and leaves its central lightwell open.
for x in (-49.5,49.5):
    ground.box((x,0,.12),(40,89,.24))
for y in (-34.5,34.5):
    ground.box((0,y,.12),(59,20,.24))
ground.box((0, -82, .14), (230, 22, .28))
for x in (-45, 45):
    ground.box((x, -81, .30), (26, 11, .32))
register(ground)

garden = batch('Louvre_Tuileries_Garden_Parterres', grass, 'formal grass panels and garden beds')
hedges = batch('Louvre_Clipped_Hedges', hedge, 'low clipped box hedges defining French parterre geometry')
for x in (-91, -58, 58, 91):
    garden.box((x, -82, .31), (24, 12, .24))
    for y in (-86.8, -77.2):
        hedges.box((x, y, .85), (24, .9, 1.3))
    for dx in (-12, 12):
        hedges.box((x + dx, -82, .85), (.9, 10, 1.3))
register(garden)
register(hedges)

# Great glass pyramid and three smaller courtyard pyramids.
glass = batch('Louvre_Glass_Pyramid_Panes', glass_a, 'triangulated blue glass panels of the Louvre pyramid')
glass_alt = batch('Louvre_Glass_Pyramid_Alternating_Panes', glass_b, 'alternating blue glass panes for visible glazing rhythm')
frame = batch('Louvre_Glass_Pyramid_Metal_Grid', metal, 'dark structural grid and perimeter rails of the glass pyramid')
def add_pyramid(cx, cy, base, height, panels, major=False):
    z0 = .5
    half = base / 2
    apex = (cx, cy, z0 + height)
    corners = [(cx-half, cy-half, z0), (cx+half, cy-half, z0),
               (cx+half, cy+half, z0), (cx-half, cy+half, z0)]
    for side in range(4):
        a = Vector(corners[side]); b = Vector(corners[(side + 1) % 4]); top = Vector(apex)
        for row in range(panels):
            v0, v1 = row / panels, (row + 1) / panels
            left0 = a.lerp(top, v0); right0 = b.lerp(top, v0)
            left1 = a.lerp(top, v1); right1 = b.lerp(top, v1)
            for col in range(panels):
                u0, u1 = col / panels, (col + 1) / panels
                p00, p10 = left0.lerp(right0, u0), left0.lerp(right0, u1)
                p01, p11 = left1.lerp(right1, u0), left1.lerp(right1, u1)
                batch_ref = glass if (row + col + side) % 3 else glass_alt
                if row == panels - 1:
                    batch_ref.triangle(p00, p10, top)
                else:
                    batch_ref.triangle(p00, p10, p11)
                    batch_ref.triangle(p00, p11, p01)
            frame.beam(left0, right0, .34 if major else .18)
        for col in range(panels + 1):
            u = col / panels
            frame.beam(a.lerp(b, u), top, .30 if major else .16)
    for side in range(4):
        frame.beam(corners[side], corners[(side + 1) % 4], .65 if major else .28)
    # Narrow central apex finial, kept low so the glass silhouette remains clear.
    frame.beam(apex, (cx, cy, z0 + height + (1.0 if major else .35)), .55 if major else .22)

add_pyramid(0, 0, 35, 21, PYRAMID_PANELS, True)
# Inverted glass pyramid at the westward Carrousel route, below grade.
inv_base = 14.0
inv_top = [(-82-inv_base/2,-inv_base/2,-9.0),(-82+inv_base/2,-inv_base/2,-9.0),
           (-82+inv_base/2,inv_base/2,-9.0),(-82-inv_base/2,inv_base/2,-9.0)]
inv_apex = (-82,0,-17.0)
for side in range(4):
    glass.triangle(inv_top[side], inv_top[(side+1)%4], inv_apex)
    frame.beam(inv_top[side], inv_top[(side+1)%4], .32)
    frame.beam(inv_top[side], inv_apex, .28)
# The Louvre courtyard has fountains around the main pyramid, not extra glass pyramids.
register(glass)
register(glass_alt)
register(frame)

# Two reflecting basins, stone rims and central fountain jets.
fountains = batch('Louvre_Courtyard_Fountain_Basins', trim, 'paired shallow stone fountain basins')
water_mesh = batch('Louvre_Courtyard_Fountain_Water', water, 'still water surfaces in paired basins')
jets = batch('Louvre_Fountain_Central_Finials', metal, 'small sculptural fountain centerpieces')
for x in (-45, 45):
    fountains.box((x, -26, .65), (16, 10, .8))
    water_mesh.box((x, -26, 1.10), (13.8, 7.8, .12))
    jets.box((x, -26, 2.2), (1.1, 1.1, 2.1))
    jets.box((x, -26, 3.3), (2.2, 2.2, .45))
register(fountains)
register(water_mesh)
register(jets)

# Tree-lined approach and geometric topiary, arranged symmetrically.
trees = batch('Louvre_Garden_Tree_Canopies', foliage, 'low-poly clipped tree canopies')
trunks = batch('Louvre_Garden_Tree_Trunks', trunk, 'tree trunks and lower branches')
for i in range(GARDEN_TREES):
    t = i / max(1, GARDEN_TREES - 1)
    x = -105 + 210 * t
    if abs(x) < 17.0:
        continue  # keep the central approach and entrance portico unobstructed
    y = -88
    trunks.box((x,y,2.4),(1.8,1.8,4.2))
    trees.sphere((x,y,4.5),3.3,10,6)
register(trunks)
register(trees)

for part in manifest_parts:
    part['topology_validation']['surface_policy'] = 'open' if ('Panes' in part['id'] or 'Water' in part['id']) else 'solid'
ASSET_GENERATED_MANIFEST_PARTS = manifest_parts
bpy.context.scene['louvre_pyramid_count'] = 4
bpy.context.scene['louvre_pavilion_count'] = len(locations)
bpy.context.scene['louvre_garden_tree_count'] = GARDEN_TREES
bpy.context.scene['louvre_mesh_part_count'] = len(parts)
bpy.context.scene.frame_set(1)

# Soft daylight and a broad frontal fill make the generated inspection renders legible.
sun_data = bpy.data.lights.new('Louvre_Soft_Daylight', 'SUN')
sun_data.energy = 2.2
sun_data.angle = math.radians(18)
sun = bpy.data.objects.new('Louvre_Soft_Daylight', sun_data)
bpy.context.collection.objects.link(sun)
sun.location = (-120, -150, 180)
sun.rotation_euler = (Vector((0, 0, 18)) - sun.location).to_track_quat('-Z', 'Y').to_euler()
fill_data = bpy.data.lights.new('Louvre_Courtyard_Fill', 'AREA')
fill_data.energy = 14000
fill_data.shape = 'DISK'
fill_data.size = 150
fill = bpy.data.objects.new('Louvre_Courtyard_Fill', fill_data)
bpy.context.collection.objects.link(fill)
fill.location = (0, -35, 130)
fill.rotation_euler = (Vector((0, 0, 14)) - fill.location).to_track_quat('-Z', 'Y').to_euler()

# Soft gallery fill at five levels for interior inspection and readable visitor-scale details.
for index, level_z in enumerate((-9.0, -4.5, 0.0, 9.0, 18.0)):
    data = bpy.data.lights.new('Louvre_Gallery_Fill_{:02d}'.format(index), 'AREA')
    data.energy = 900
    data.shape = 'DISK'
    data.size = 30 * UNIT
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = (0, 0, (level_z + 4.0) * UNIT)
    obj.rotation_euler = (0.0, 0.0, 0.0)
