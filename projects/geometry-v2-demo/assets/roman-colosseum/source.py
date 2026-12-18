"""Escena procedural editable de un anfiteatro romano ovalado para Roblox."""
import math

import bpy
import bmesh
from mathutils import Vector
from assembly import parent_keep_world
from roblox_effects import add_roblox_light, add_roblox_particles, mark_roblox_neon


P = globals().get('PARAMETERS', {})
ROWS = int(P.get('rows', 27))
BAYS = int(P.get('bays', 72))
AISLES = int(P.get('aisles', 8))
TORCHES = int(P.get('torches', 16))
if not 24 <= ROWS <= 32 or not 48 <= BAYS <= 96 or not 8 <= AISLES <= 16 or AISLES % 2 or not 8 <= TORCHES <= 24:
    raise ValueError('Parámetros fuera de rango: rows 24-32, bays 48-96, aisles pares 8-16, torches 8-24')


def material(name, color, roughness=.8, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1.0)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    if emission:
        shader.inputs['Emission Color'].default_value = (*emission, 1.0)
        shader.inputs['Emission Strength'].default_value = strength
    return mat


travertine = material('Colosseum_Travertine', (.63, .48, .31))
light_stone = material('Colosseum_Limestone', (.78, .65, .47))
arch_stone = material('Colosseum_ArchStones', (.72, .56, .36))
dark_stone = material('Colosseum_RecessedStone', (.20, .13, .09))
seat_stone = material('Colosseum_SeatStone', (.83, .70, .51))
terracotta = material('Colosseum_Terracotta', (.42, .16, .075))
sand = material('Colosseum_ArenaSand', (.48, .28, .13))
arena_mark = material('Colosseum_ArenaMarkings', (.73, .48, .23))
bronze = material('Colosseum_Bronze', (.23, .12, .045), metallic=.72, roughness=.36)
charred = material('Colosseum_CharredWood', (.075, .045, .025), roughness=.93)
fire_outer_mat = material('Colosseum_FireOrange', (1.0, .20, .025), roughness=.35,
                           emission=(1.0, .13, .012), strength=3.5)
fire_inner_mat = material('Colosseum_FireGold', (1.0, .68, .06), roughness=.3,
                          emission=(1.0, .44, .035), strength=5.0)


class MeshBatch:
    """Acumula muchos sólidos compatibles en una malla semántica por material."""
    def __init__(self, name, mat):
        self.name, self.mat = name, mat
        self.vertices, self.faces = [], []
        self.batches = []

    def flush(self):
        if self.faces:
            self.batches.append((self.vertices, self.faces))
            self.vertices, self.faces = [], []

    def reserve(self, triangle_count):
        if len(self.faces) + triangle_count > 9996:
            self.flush()

    def box(self, center, axis_x, axis_y, width, depth, height):
        self.reserve(12)
        c, x, y = Vector(center), Vector(axis_x).normalized(), Vector(axis_y).normalized()
        z = Vector((0, 0, 1))
        base = len(self.vertices)
        for dz in (-height / 2, height / 2):
            for dy in (-depth / 2, depth / 2):
                for dx in (-width / 2, width / 2):
                    self.vertices.append(tuple(c + x * dx + y * dy + z * dz))
        self.faces.extend(tuple(base + i for i in face) for face in (
            (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

    def arch_wedges(self, center, tangent, outward, spring_z, radius, thickness, depth, segments=8):
        center, tangent, outward = Vector(center), Vector(tangent), Vector(outward)
        zaxis = Vector((0, 0, 1))
        for index in range(segments):
            self.reserve(12)
            a0 = math.pi * index / segments
            a1 = math.pi * (index + 1) / segments
            outer0 = (radius * math.cos(a0), spring_z + radius * math.sin(a0))
            outer1 = (radius * math.cos(a1), spring_z + radius * math.sin(a1))
            inner_r = radius - thickness
            inner0 = (inner_r * math.cos(a0), spring_z + inner_r * math.sin(a0))
            inner1 = (inner_r * math.cos(a1), spring_z + inner_r * math.sin(a1))
            base = len(self.vertices)
            for radial_offset in (-depth / 2, depth / 2):
                for x, z in (outer0, outer1, inner1, inner0):
                    self.vertices.append(tuple(center + tangent * x + outward * radial_offset + zaxis * z))
            self.faces.extend(tuple(base + i for i in face) for face in (
                (0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
                (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))

    def make(self):
        self.flush()
        objects = []
        for index, (vertices, faces) in enumerate(self.batches):
            suffix = '' if index == 0 else '_{:02d}'.format(index + 1)
            name = self.name + suffix
            mesh = bpy.data.meshes.new(name + '_Mesh')
            mesh.from_pydata(vertices, [], faces)
            mesh.update(calc_edges=True)
            bm = bmesh.new()
            bm.from_mesh(mesh)
            if bm.faces:
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            bm.to_mesh(mesh)
            bm.free()
            mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.collection.objects.link(obj)
            obj.data.materials.append(self.mat)
            obj['component_role'] = self.name.lower().replace('colosseum_', '').replace('_', ' ')
            obj['generated_primitives'] = len(faces) // 6
            objects.append(obj)
        if len(objects) > 1:
            objects[0]['mesh_batch_count'] = len(objects)
        return objects[0]


def ellipse_point(rx, ry, angle):
    point = Vector((rx * math.cos(angle), ry * math.sin(angle), 0))
    tangent = Vector((-rx * math.sin(angle), ry * math.cos(angle), 0)).normalized()
    normal = Vector((math.cos(angle) / rx, math.sin(angle) / ry, 0)).normalized()
    return point, tangent, normal


def annular_deck(batch, outer_rx, outer_ry, inner_rx, inner_ry, z, thickness=.8, segments=144):
    """Crea una galería ovalada cerrada de poca altura."""
    bottom, top = z - thickness / 2, z + thickness / 2
    for i in range(segments):
        a0, a1 = 2 * math.pi * i / segments, 2 * math.pi * (i + 1) / segments
        points = [
            (outer_rx * math.cos(a0), outer_ry * math.sin(a0)),
            (outer_rx * math.cos(a1), outer_ry * math.sin(a1)),
            (inner_rx * math.cos(a1), inner_ry * math.sin(a1)),
            (inner_rx * math.cos(a0), inner_ry * math.sin(a0)),
        ]
        base = len(batch.vertices)
        batch.vertices.extend((x, y, zz) for zz in (bottom, top) for x, y in points)
        batch.faces.extend(tuple(base + j for j in f) for f in (
            (4, 5, 6, 7), (0, 3, 2, 1), (0, 1, 5, 4),
            (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))


def annular_wall(batch, outer_rx, outer_ry, inner_rx, inner_ry, bottom, top,
                 segments=144):
    """Paño estructural ovalado continuo con caras interior y exterior."""
    for i in range(segments):
        a0, a1 = 2 * math.pi * i / segments, 2 * math.pi * (i + 1) / segments
        points = [
            (outer_rx * math.cos(a0), outer_ry * math.sin(a0)),
            (outer_rx * math.cos(a1), outer_ry * math.sin(a1)),
            (inner_rx * math.cos(a1), inner_ry * math.sin(a1)),
            (inner_rx * math.cos(a0), inner_ry * math.sin(a0)),
        ]
        base = len(batch.vertices)
        batch.vertices.extend((x, y, z) for z in (bottom, top) for x, y in points)
        batch.faces.extend(tuple(base + j for j in f) for f in (
            (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
            (4, 5, 6, 7), (3, 2, 1, 0)))


def solid_ellipse_floor(batch, rx, ry, bottom, top, segments=160):
    """Losa ovalada maciza para dar cimentación estructural a la arena."""
    base = len(batch.vertices)
    batch.vertices.extend(((0, 0, bottom), (0, 0, top)))
    for z in (bottom, top):
        batch.vertices.extend((rx * math.cos(2 * math.pi * i / segments),
                               ry * math.sin(2 * math.pi * i / segments), z)
                              for i in range(segments))
    lower, upper = base + 2, base + 2 + segments
    for i in range(segments):
        j = (i + 1) % segments
        batch.faces.extend(((base, lower + j, lower + i),
                            (base + 1, upper + i, upper + j),
                            (lower + i, lower + j, upper + j, upper + i)))


def cut_shaft_openings(obj, centers, size=4.6):
    """Abre pasos cuadrados completos en losas macizas usando cortes booleanos."""
    obj.select_set(True)
    for x, y in centers:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, 0))
        cutter = bpy.context.object
        cutter.name = 'Temporary_Hypogeum_Shaft_Cutter'
        cutter.dimensions = (size, size, 20)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        modifier = obj.modifiers.new('Hypogeum_Access_Shaft', 'BOOLEAN')
        modifier.operation = 'DIFFERENCE'
        modifier.solver = 'EXACT'
        modifier.object = cutter
        cutter.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        bpy.data.objects.remove(cutter, do_unlink=True)
    obj.select_set(False)


def ellipse_floor(batch, rx, ry, z, segments=160):
    batch.vertices.append((0, 0, z))
    batch.vertices.extend((rx * math.cos(2 * math.pi * i / segments),
                           ry * math.sin(2 * math.pi * i / segments), z)
                          for i in range(segments))
    batch.faces.extend((0, i + 1, (i + 1) % segments + 1) for i in range(segments))


root = bpy.data.objects.new('ColosseumRoot', None)
bpy.context.collection.objects.link(root)
root['entity_id'] = 'roman_colosseum'
root['component_role'] = 'complete Roman amphitheater scene'
root['seat_rows'] = ROWS
root['radial_aisles'] = AISLES
root['facade_bays_per_level'] = BAYS
root['arena_torches'] = TORCHES

foundation = MeshBatch('Colosseum_Foundation_Slab', travertine)
solid_ellipse_floor(foundation, 39.7, 28.7, -.85, .35, segments=128)
foundation_obj = foundation.make()
shaft_centers = [(-31, 0), (31, 0)]
cut_shaft_openings(foundation_obj, shaft_centers)

arena = MeshBatch('Colosseum_Arena', sand)
solid_ellipse_floor(arena, 40, 29, .35, 1.15, segments=128)
arena_obj = arena.make()
cut_shaft_openings(arena_obj, shaft_centers)
marks = MeshBatch('Colosseum_Arena_Rings', arena_mark)
annular_deck(marks, 39.5, 28.5, 39.1, 28.1, 1.18, thickness=.06, segments=160)
annular_deck(marks, 28, 20.3, 27.6, 19.9, 1.18, thickness=.06, segments=128)
# Four straight competition markings and a small central medallion.
marks.box((0, 0, 1.22), (1, 0, 0), (0, 1, 0), 48, .22, .05)
marks.box((0, 0, 1.23), (1, 0, 0), (0, 1, 0), .22, 34, .05)
marks_obj = marks.make()

seats = MeshBatch('Colosseum_Individual_Seats', seat_stone)
aisle_steps = MeshBatch('Colosseum_Radial_Aisle_Steps', light_stone)
promenades = MeshBatch('Colosseum_Upper_Promenades', travertine)
seat_count = 0
row_gap = 1.65
aisle_angles = [2 * math.pi * i / AISLES for i in range(AISLES)]
for row in range(ROWS):
    # Two wide ring corridors divide the lower, middle and upper seating blocks.
    gallery_before = sum(1 for divider in (9, 18) if row >= divider)
    rx = 42 + row * row_gap + gallery_before * 2.7
    ry = 31 + row * 1.25 + gallery_before * 2.1
    z = 2.6 + row * 1.42 + gallery_before * .55
    if row in (9, 18):
        annular_deck(promenades, rx + 1.2, ry + 1.0, rx - 1.2, ry - 1.0,
                     z + .05, thickness=.5, segments=144)
        continue
    circumference = math.pi * (3 * (rx + ry) - math.sqrt((3 * rx + ry) * (rx + 3 * ry)))
    count = max(36, int(circumference / 2.35))
    for index in range(count):
        angle = 2 * math.pi * (index + .5 * (row % 2)) / count
        if any(abs((angle - aisle + math.pi) % (2 * math.pi) - math.pi) < 3.5 / ((rx + ry) / 2)
               for aisle in aisle_angles):
            continue
        position, tangent, normal = ellipse_point(rx, ry, angle)
        center = position + Vector((0, 0, z + .31))
        seats.box(center, tangent, normal, 2.05, 1.42, .62)
        seat_count += 1
    # Broad, low stair treads sit inside each radial opening between the seats.
    for angle in aisle_angles:
        position, radial_tangent, radial_normal = ellipse_point(rx, ry, angle)
        aisle_steps.box(position + Vector((0, 0, z + .43)), radial_normal,
                        radial_tangent, 1.55, 6.3, .86)

seat_obj = seats.make()
seat_obj['seat_count'] = seat_count
seat_obj['seat_rows'] = ROWS - 2
seat_obj['clear_aisle_count'] = AISLES
aisle_obj = aisle_steps.make()
aisle_obj['radial_aisles'] = AISLES
gallery_obj = promenades.make()
gallery_obj['gallery_levels'] = 2

# Hypogeum: a stone-floored service spine, cross-passage and twelve side chambers.
hypogeum = MeshBatch('Colosseum_Hypogeum_Passages', dark_stone)
hypogeum_roofs = MeshBatch('Colosseum_Hypogeum_Roof_Covers', travertine)
hypogeum.box((0, 0, -4.55), (1, 0, 0), (0, 1, 0), 68, 5.8, .7)
hypogeum.box((0, 0, -4.55), (0, 1, 0), (-1, 0, 0), 4.8, 42, .7)
# North/south passage walls are interrupted at regular doorways to six chambers each.
door_centers = [-25, -15, -5, 5, 15, 25]
wall_openings = [-25, -15, -5, 0, 5, 15, 25]
for side in (-1, 1):
    for left, right in zip([-34] + [x + 1.35 for x in wall_openings],
                           [x - 1.35 for x in wall_openings] + [34]):
        if right > left:
            hypogeum.box(((left + right) / 2, side * 3.05, -2.7),
                         (1, 0, 0), (0, 1, 0), right - left, .5, 3.3)
    for x in door_centers:
        hypogeum.box((x, side * 6.7, -4.25), (1, 0, 0), (0, 1, 0), 8.2, 7.0, .45)
        # Side walls, with a 2.7 m doorway facing the main passage.
        hypogeum.box((x - 4.1, side * 6.7, -2.7), (0, 1, 0), (-1, 0, 0), 7.0, .45, 3.3)
        hypogeum.box((x + 4.1, side * 6.7, -2.7), (0, 1, 0), (-1, 0, 0), 7.0, .45, 3.3)
        hypogeum.box((x, side * 10.0, -2.7), (1, 0, 0), (0, 1, 0), 8.2, .45, 3.3)
        hypogeum.box((x - 2.75, side * 3.5, -2.7), (0, 1, 0), (-1, 0, 0), 2.1, .45, 3.3)
        hypogeum.box((x + 2.75, side * 3.5, -2.7), (0, 1, 0), (-1, 0, 0), 2.1, .45, 3.3)
        hypogeum_roofs.box((x, side * 6.7, -1.0), (1, 0, 0), (0, 1, 0), 8.2, 7.0, .4)
for x in (-2.65, 2.65):
    for side in (-1, 1):
        hypogeum.box((x, side * 12.1, -2.7), (0, 1, 0), (1, 0, 0), 17.8, .5, 3.3)
hypogeum_obj = hypogeum.make()
hypogeum_obj['main_passage_length'] = 68
hypogeum_obj['side_chamber_count'] = 12
hypogeum_obj['cross_passage_count'] = 1
hypogeum_roof_obj = hypogeum_roofs.make()
hypogeum_roof_obj['covered_chambers'] = 12

# Two compact spiral stairways link the arena through square floor hatches to the hypogeum.
shaft_stairs = MeshBatch('Colosseum_Hypogeum_Shaft_Stairs', light_stone)
stair_count = 0
for center_x, center_y in shaft_centers:
    step_total = 22
    for index in range(step_total):
        angle = 2 * math.pi * index / step_total
        radial = Vector((math.cos(angle), math.sin(angle), 0))
        tangent = Vector((-math.sin(angle), math.cos(angle), 0))
        center = Vector((center_x, center_y, -4.35 + (index + .5) * 5.4 / step_total))
        shaft_stairs.box(center + radial * 1.0, tangent, radial, 1.55, .76, .2)
        stair_count += 1
stairs_obj = shaft_stairs.make()
stairs_obj['step_count'] = stair_count
stairs_obj['entry_shafts'] = len(shaft_centers)

# Facade: repeated piers, capitals, voussoirs, ring galleries and a high attic.
piers = MeshBatch('Colosseum_Arcade_Piers', travertine)
capitals = MeshBatch('Colosseum_Column_Capitals', light_stone)
arches = MeshBatch('Colosseum_Arcade_Arch_Blocks', arch_stone)
attic = MeshBatch('Colosseum_Attic_and_Parapet', travertine)
windows = MeshBatch('Colosseum_Attic_Recesses', dark_stone)
spandrels = MeshBatch('Colosseum_Continuous_Spandrel_Walls', travertine)
outer_rx, outer_ry = 98, 78
for level in range(3):
    floor_z = level * 18
    pier_height = 8.1
    spring = floor_z + pier_height
    for bay in range(BAYS):
        angle = 2 * math.pi * bay / BAYS
        point, tangent, outward = ellipse_point(outer_rx, outer_ry, angle)
        # Every bay is a genuine open arch: two piers and a segmented curved ring.
        piers.box(point + outward * .2 + Vector((0, 0, floor_z + pier_height / 2)),
                  tangent, outward, 1.45, 7.2, pier_height)
        capitals.box(point + outward * .2 + Vector((0, 0, spring - .05)),
                     tangent, outward, 2.0, 8.0, .55)
        center_angle = angle + math.pi / BAYS
        arch_center, arch_tangent, arch_normal = ellipse_point(outer_rx, outer_ry, center_angle)
        arches.arch_wedges(arch_center + arch_normal * .2, arch_tangent, arch_normal,
                           spring, 3.55, .85, 7.5, segments=8)
        # Small spring-line imposts clarify where each arch lands on its columns.
        capitals.box(point + outward * .22 + Vector((0, 0, spring + .2)),
                     tangent, outward, 1.9, 8.1, .35)
    annular_deck(piers, outer_rx + 1, outer_ry + 1,
                 outer_rx - 8.2, outer_ry - 8.2 * outer_ry / outer_rx,
                 floor_z + 17.2, thickness=1.25, segments=BAYS * 2)
    # Continuous cornice bands make the three arcaded stories read at a distance.
    annular_deck(capitals, outer_rx + .6, outer_ry + .6,
                 outer_rx - .7, outer_ry - .7, floor_z + 17.95,
                 thickness=.45, segments=BAYS * 2)
    # Masonry above the arch crown joins this arcade to the next storey.
    annular_wall(spandrels, outer_rx + .15, outer_ry + .15,
                 outer_rx - 7.9, outer_ry - 7.9 * outer_ry / outer_rx,
                 floor_z + 11.85, floor_z + 16.45, segments=BAYS)

# A continuous oval plinth visually and structurally seats the ground arcade.
annular_wall(spandrels, outer_rx + .15, outer_ry + .15,
             outer_rx - 7.9, outer_ry - 7.9 * outer_ry / outer_rx,
             -1.1, -.05, segments=BAYS)

for bay in range(BAYS):
    angle = 2 * math.pi * (bay + .5) / BAYS
    point, tangent, outward = ellipse_point(outer_rx, outer_ry, angle)
    attic.box(point + outward * .1 + Vector((0, 0, 57.5)),
              tangent, outward, 7.7, 7.8, 7.2)
    # Recessed attic panels emulate small upper windows without piercing hidden walls.
    windows.box(point + outward * 4.04 + Vector((0, 0, 57.6)),
                tangent, outward, 2.2, .16, 3.7)
    capitals.box(point + outward * .15 + Vector((0, 0, 61.2)),
                 tangent, outward, 8.2, 8.4, .8)
piers_obj = piers.make()
capitals_obj = capitals.make()
arches_obj = arches.make()
attic_obj = attic.make()
windows_obj = windows.make()
spandrel_obj = spandrels.make()
spandrel_obj['story_linking_wall_bands'] = 3

# Sixteen stone-and-bronze braziers ring the sand; the flames remain separate Neon parts.
torch_supports = MeshBatch('Colosseum_Brazier_Supports', bronze)
torch_wood = MeshBatch('Colosseum_Brazier_Charred_Cores', charred)
flames_outer = MeshBatch('Colosseum_Flames_Orange', fire_outer_mat)
flames_inner = MeshBatch('Colosseum_Flames_Gold', fire_inner_mat)
torch_positions = []
for torch_index in range(TORCHES):
    angle = 2 * math.pi * torch_index / TORCHES
    point, tangent, outward = ellipse_point(45.5, 34.0, angle)
    point.z = 1.2
    torch_positions.append(point)
    torch_supports.box(point + Vector((0, 0, .65)), tangent, outward, 2.6, 2.6, 1.3)
    torch_wood.box(point + Vector((0, 0, 2.05)), tangent, outward, .85, .85, 1.65)
    torch_supports.box(point + Vector((0, 0, 2.9)), tangent, outward, 2.2, 2.2, .38)
    # Twisted, tapered low-poly tongues make fire readable in silhouettes and renders.
    for batch, scale, offset in ((flames_outer, 1.0, 0.0), (flames_inner, .55, .12)):
        base = len(batch.vertices)
        rings = [(0.0, .67 * scale), (.48, .55 * scale),
                 (1.0, .39 * scale), (1.48, .22 * scale), (1.93, .015)]
        sides = 7
        for height, radius in rings:
            drift = .16 * math.sin(height * 1.4) + offset
            for side in range(sides):
                a = 2 * math.pi * side / sides + height * .22
                local = tangent * (drift + radius * math.cos(a)) + outward * (radius * math.sin(a))
                batch.vertices.append(tuple(point + local + Vector((0, 0, 3.08 + height))))
        for ring in range(len(rings) - 1):
            for side in range(sides):
                a = base + ring * sides + side
                b = base + ring * sides + (side + 1) % sides
                c = base + (ring + 1) * sides + (side + 1) % sides
                d = base + (ring + 1) * sides + side
                batch.faces.append((a, b, c, d))
        batch.faces.append(tuple(base + side for side in reversed(range(sides))))
        batch.faces.append(tuple(base + (len(rings) - 1) * sides + side for side in range(sides)))

arena_obj['clear_center'] = True
torch_obj = torch_supports.make()
wood_obj = torch_wood.make()
outer_flame_obj = flames_outer.make()
inner_flame_obj = flames_inner.make()
outer_flame_obj['flame_count'] = TORCHES
inner_flame_obj['flame_count'] = TORCHES
mark_roblox_neon(outer_flame_obj, '#FF6424', off_color='#421407')
mark_roblox_neon(inner_flame_obj, '#FFC83D', off_color='#49300A')

# One host mesh keeps the Roblox sidecar's lights and particles attached to stable IDs.
for torch_index, point in enumerate(torch_positions):
    position = tuple(point + Vector((0, 0, 4.0)))
    if torch_index % 1 == 0:
        add_roblox_light(torch_obj, 'arena_fire_{:02d}'.format(torch_index),
                         location=position, color='#FF8A37', brightness=3.5,
                         range_studs=48, shadows=False, profile='flicker',
                         period=1.3, seed=torch_index)
    if torch_index % 2 == 0:
        add_roblox_particles(torch_obj, 'fire_sparks_{:02d}'.format(torch_index),
                             preset='sparkle', location=position, color='#FFD070',
                             rate=2, lifetime=(.35, .8), speed=(.6, 1.8),
                             size=(.04, .12), spread_degrees=18)

# Parent every exported mesh under a single editable scene root and keep world placement.
parts = [foundation_obj, arena_obj, marks_obj, seat_obj, aisle_obj, gallery_obj,
         hypogeum_obj, hypogeum_roof_obj, piers_obj, capitals_obj, arches_obj, attic_obj, windows_obj,
         spandrel_obj, stairs_obj,
         torch_obj, wood_obj, outer_flame_obj, inner_flame_obj]
part_roles = {
    foundation_obj.name: 'load-bearing oval arena foundation slab',
    arena_obj.name: 'open central arena floor', marks_obj.name: 'arena competition markings',
    seat_obj.name: 'individual stone seating blocks', aisle_obj.name: 'clear radial access stairs',
    gallery_obj.name: 'upper circulation galleries',
    hypogeum_obj.name: 'underground passage and twelve service chambers',
    hypogeum_roof_obj.name: 'stone roof slabs over the hypogeum chambers',
    stairs_obj.name: 'two spiral arena access stairways to the hypogeum',
    piers_obj.name: 'three-level arcade supports',
    capitals_obj.name: 'capitals and continuous cornices', arches_obj.name: 'curved voussoir arch rings',
    attic_obj.name: 'upper attic facade and parapet', windows_obj.name: 'recessed attic panels',
    spandrel_obj.name: 'continuous masonry joining arcade storeys and plinth',
    torch_obj.name: 'brazier stands and light hosts', wood_obj.name: 'charred brazier cores',
    outer_flame_obj.name: 'outer orange fire mesh', inner_flame_obj.name: 'inner gold fire mesh',
}
manifest_parts = []
for obj in parts:
    batch_count = int(obj.get('mesh_batch_count', 1))
    batch_objects = [obj] + [bpy.data.objects.get(obj.name + '_{:02d}'.format(i))
                             for i in range(2, batch_count + 1)]
    for batch_obj in batch_objects:
        if batch_obj is None:
            raise RuntimeError('Falta segmento de malla declarada para ' + obj.name)
        parent_keep_world(batch_obj, root)
        manifest_parts.append({'id': batch_obj.name, 'parent': root.name,
                               'role': part_roles[obj.name], 'strategy': 'procedural-mesh',
                               'topology_validation': {'surface_policy': 'solid'}})
ASSET_GENERATED_MANIFEST_PARTS = manifest_parts
for part in manifest_parts:
    if part['id'] in ('Colosseum_Arena', 'Colosseum_Arena_Rings',
                      'Colosseum_Flames_Orange', 'Colosseum_Flames_Gold'):
        part['topology_validation']['surface_policy'] = 'open'

bpy.context.scene['roman_colosseum_seat_count'] = seat_count
bpy.context.scene['roman_colosseum_rows'] = ROWS - 2
bpy.context.scene['roman_colosseum_aisles'] = AISLES
bpy.context.scene['roman_colosseum_torches'] = TORCHES
bpy.context.scene.frame_set(1)
