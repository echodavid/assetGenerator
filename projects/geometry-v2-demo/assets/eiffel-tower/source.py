"""Torre Eiffel estilizada, reticulada, determinista y lista para exportar."""
import math

import bpy
import bmesh
from mathutils import Vector


PARAMS = globals().get('PARAMETERS', {})
HEIGHT = float(PARAMS.get('height', 330.0))
BRACE_SPACING = float(PARAMS.get('brace_spacing', 12.0))
if (not math.isfinite(HEIGHT) or not 300 <= HEIGHT <= 340 or
        not math.isfinite(BRACE_SPACING) or not 8 <= BRACE_SPACING <= 18):
    raise ValueError('Parámetros fuera de rango: height 300-340, brace_spacing 8-18')
scale = HEIGHT / 330.0
METERS_PER_STUD = .28
scale /= METERS_PER_STUD
footprint_half = 62.5 / METERS_PER_STUD


def make_material(name, color, metallic=0.0, roughness=.65):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1.0)
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    return mat


iron = make_material('Eiffel_Painted_Iron', (.20, .125, .072), metallic=.72, roughness=.42)
iron_detail = make_material('Eiffel_Ironwork_Highlights', (.32, .205, .12), metallic=.68, roughness=.4)
deck_stone = make_material('Eiffel_Platform_Stone', (.37, .35, .31), metallic=.08, roughness=.82)
pedestal_stone = make_material('Eiffel_Foundation_Stone', (.47, .43, .36), metallic=.05, roughness=.86)


class MeshBatch:
    """Combina barras y prismas orientados en una malla semántica."""
    def __init__(self, name, material):
        self.name = name
        self.material = material
        self.vertices = []
        self.faces = []

    def box(self, center, axis_x, axis_y, axis_z, width, depth, height):
        c = Vector(center)
        x = Vector(axis_x).normalized()
        y = Vector(axis_y).normalized()
        z = Vector(axis_z).normalized()
        if min(width, depth, height) <= 0:
            raise ValueError('Las dimensiones de las barras deben ser positivas')
        base = len(self.vertices)
        for sz in (-.5, .5):
            for sy in (-.5, .5):
                for sx in (-.5, .5):
                    point = c + x * (sx * width) + y * (sy * depth) + z * (sz * height)
                    self.vertices.append(tuple(point))
        self.faces.extend(tuple(base + index for index in face) for face in (
            (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

    def beam(self, start, end, width, depth=None):
        start, end = Vector(start), Vector(end)
        delta = end - start
        length = delta.length
        if length < 1e-5:
            raise ValueError('Barra degenerada')
        axis_z = delta / length
        reference = Vector((0, 0, 1)) if abs(axis_z.z) < .94 else Vector((1, 0, 0))
        axis_x = reference.cross(axis_z).normalized()
        axis_y = axis_z.cross(axis_x).normalized()
        self.box((start + end) * .5, axis_x, axis_y, axis_z,
                 width, depth if depth is not None else width, length)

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
        obj['beam_count'] = len(self.faces) // 6
        return obj

    def make_chunks(self, role, max_beams):
        """Split a semantic beam batch into import-safe MeshParts."""
        beam_count = len(self.faces) // 6
        chunks = []
        for chunk_index, start in enumerate(range(0, beam_count, max_beams)):
            end = min(beam_count, start + max_beams)
            vertex_start, vertex_end = start * 8, end * 8
            face_start, face_end = start * 6, end * 6
            vertices = self.vertices[vertex_start:vertex_end]
            faces = [tuple(index - vertex_start for index in face)
                     for face in self.faces[face_start:face_end]]
            mesh = bpy.data.meshes.new(self.name + '_Mesh_{:02d}'.format(chunk_index + 1))
            mesh.from_pydata(vertices, [], faces)
            mesh.update(calc_edges=True)
            bm = bmesh.new()
            bm.from_mesh(mesh)
            if bm.faces:
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            bm.to_mesh(mesh)
            bm.free()
            mesh.update()
            suffix = '' if chunk_index == 0 else '_{:02d}'.format(chunk_index + 1)
            obj = bpy.data.objects.new(self.name + suffix, mesh)
            bpy.context.collection.objects.link(obj)
            mesh.materials.append(self.material)
            obj['component_role'] = role
            obj['beam_count'] = end - start
            chunks.append(obj)
        return chunks


root = bpy.data.objects.new('EiffelTowerRoot', None)
bpy.context.collection.objects.link(root)
root['entity_id'] = 'eiffel_tower'
root['component_role'] = 'complete Eiffel Tower landmark'
root['height_m'] = HEIGHT
root['footprint_m'] = footprint_half * 2
root['platform_levels_m'] = [57, 116, 276, 324]
root['coordinate_convention'] = 'Z up; ground at Z=0; center origin'

foundation = MeshBatch('Eiffel_Foundation_and_Pedestals', pedestal_stone)
foundation.box((0, 0, -.35 * scale), (1, 0, 0), (0, 1, 0), (0, 0, 1),
               footprint_half * 2, footprint_half * 2, .7 * scale)
for sx in (-1, 1):
    for sy in (-1, 1):
        foundation.box((sx * 58.5 * scale, sy * 58.5 * scale, 1.55 * scale),
                       (1, 0, 0), (0, 1, 0), (0, 0, 1),
                       8.0 * scale, 8.0 * scale, 3.1 * scale)

primary = MeshBatch('Eiffel_Main_Leg_Chords', iron)
lattice = MeshBatch('Eiffel_Repeating_Lattice_Trusses', iron_detail)
arches = MeshBatch('Eiffel_Parabolic_Base_Arches', iron)
platforms = MeshBatch('Eiffel_Observation_Platforms', deck_stone)
railings = MeshBatch('Eiffel_Platform_Railings', iron_detail)
elevators = MeshBatch('Eiffel_Elevator_Guide_Frames', iron)
summit = MeshBatch('Eiffel_Summit_and_Antenna', iron)

profile = [(0, 55), (57, 40), (116, 27), (276, 8.2), (324, 2.3), (330, .45)]
width_profile = [(0, 8.5), (57, 7.0), (116, 4.6), (276, 1.8), (324, .72), (330, .2)]


def interpolate(table, z):
    for (za, va), (zb, vb) in zip(table, table[1:]):
        if z <= zb:
            factor = max(0.0, min(1.0, (z - za) / (zb - za)))
            return va + (vb - va) * factor
    return table[-1][1]


stations = [0, 8, 16, 24, 32, 40, 48, 57, 69, 81, 93, 105, 116,
            132, 148, 164, 180, 196, 212, 228, 244, 260, 276,
            288, 300, 312, 324, 330]
stations = [value * scale for value in stations]
profile = [(z * scale, radius * scale) for z, radius in profile]
width_profile = [(z * scale, width * scale) for z, width in width_profile]
leg_sections = []
for z in stations:
    radius = interpolate(profile, z)
    width = interpolate(width_profile, z)
    leg_sections.append((z, radius, width))

# Four curved trussed legs. Each leg has four chord members and bracing on all
# four faces of its rectangular cross-section so the supports remain continuous.
for sx in (-1, 1):
    for sy in (-1, 1):
        radial = Vector((sx, sy, 0)).normalized()
        tangent = Vector((-sy, sx, 0)).normalized()
        section_points = []
        for z, radius, width in leg_sections:
            center = Vector((sx * radius, sy * radius, z))
            half_w = width * .5
            half_d = width * .43
            corners = [center + tangent * tx * half_w + radial * rd * half_d
                       for tx, rd in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            section_points.append(corners)
        for section_index, corners in enumerate(section_points):
            z, _, width = leg_sections[section_index]
            chord_width = max(.26 * scale, (1.55 - .0034 * z / scale) * scale)
            if section_index < len(section_points) - 1:
                next_corners = section_points[section_index + 1]
                for corner in range(4):
                    primary.beam(corners[corner], next_corners[corner], chord_width)
                    lattice.beam(corners[corner], corners[(corner + 1) % 4],
                                 max(.22 * scale, width * .11))
                brace_width = max(.2 * scale, (.62 - .00115 * z / scale) * scale)
                for side in range(4):
                    a, b = side, (side + 1) % 4
                    lattice.beam(corners[a], next_corners[b], brace_width)
                    lattice.beam(corners[b], next_corners[a], brace_width)
        # Close the last cross-section and keep the leg tip tied into the mast.
        last = section_points[-1]
        for corner in range(4):
            lattice.beam(last[corner], last[(corner + 1) % 4], .2 * scale)

# The global faces join the four legs into one continuous tower rather than
# four separated columns. Each bay has verticals, horizontals and crossed braces.
face_points = (
    lambda t, r, z: Vector((t * r, -r, z)),
    lambda t, r, z: Vector((r, t * r, z)),
    lambda t, r, z: Vector((-t * r, r, z)),
    lambda t, r, z: Vector((-r, -t * r, z)),
)
for (z0, r0, _), (z1, r1, _) in zip(leg_sections, leg_sections[1:]):
    if z0 < 57 * scale - 1e-5:
        continue  # leave the four iconic open arch portals below level one
    average_radius = (r0 + r1) * .5
    bays = max(2, min(10, int((2 * average_radius) / (BRACE_SPACING * scale) + .5)))
    bar_width = max(.22 * scale, (.72 - .0013 * z0 / scale) * scale)
    for get_point in face_points:
        bottom = [get_point(-1 + 2 * index / bays, r0, z0) for index in range(bays + 1)]
        top = [get_point(-1 + 2 * index / bays, r1, z1) for index in range(bays + 1)]
        for index in range(bays):
            lattice.beam(bottom[index], bottom[index + 1], bar_width)
            lattice.beam(bottom[index], top[index + 1], bar_width)
            lattice.beam(bottom[index + 1], top[index], bar_width)
        for index in range(bays + 1):
            lattice.beam(bottom[index], top[index], bar_width * .82)

# Four large shallow parabolic iron arches meet the inner faces of the legs and
# crown directly beneath the first observation platform.
arch_segments = 40
arch_side_specs = (
    (Vector((1, 0, 0)), Vector((0, -1, 0))),
    (Vector((1, 0, 0)), Vector((0, 1, 0))),
    (Vector((0, 1, 0)), Vector((-1, 0, 0))),
    (Vector((0, 1, 0)), Vector((1, 0, 0))),
)
for axis, normal in arch_side_specs:
    outer_line, inner_line = [], []
    for index in range(arch_segments + 1):
        fraction = -1 + 2 * index / arch_segments
        lateral = 54.0 * scale * fraction
        z = (12.0 + 45.0 * (1.0 - fraction * fraction)) * scale
        side_offset = 54.0 * scale
        center = axis * lateral + normal * side_offset + Vector((0, 0, z))
        offset = normal * (1.7 * scale) + Vector((0, 0, -1.2 * scale))
        outer_line.append(center + offset)
        inner_line.append(center - offset)
    for index in range(arch_segments):
        arches.beam(outer_line[index], outer_line[index + 1], 2.15 * scale, 1.7 * scale)
        arches.beam(inner_line[index], inner_line[index + 1], 2.15 * scale, 1.7 * scale)
        lattice.beam(outer_line[index], inner_line[index], .72 * scale)

# Four open ring-decks with continuous perimeter handrails and regular posts.
platform_levels = [(57, 46, 27), (116, 30, 15), (276, 12.5, 5.5), (324, 4.4, 1.3)]
for level, (height, outer, inner) in enumerate(platform_levels):
    z = height * scale
    outer *= scale
    inner *= scale
    thickness = max(.8 * scale, 1.25 * scale if level < 2 else .72 * scale)
    platforms.box((0, (outer + inner) * .5, z), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                  outer * 2, outer - inner, thickness)
    platforms.box((0, -(outer + inner) * .5, z), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                  outer * 2, outer - inner, thickness)
    platforms.box(((outer + inner) * .5, 0, z), (0, 1, 0), (1, 0, 0), (0, 0, 1),
                  inner * 2, outer - inner, thickness)
    platforms.box((-(outer + inner) * .5, 0, z), (0, 1, 0), (1, 0, 0), (0, 0, 1),
                  inner * 2, outer - inner, thickness)
    rail_z = z + 1.18 * scale
    corners = [(-outer, -outer), (outer, -outer), (outer, outer), (-outer, outer)]
    for side in range(4):
        a = Vector(corners[side])
        b = Vector(corners[(side + 1) % 4])
        direction = (b - a).normalized()
        run = (b - a).length
        posts = max(2, int(run / (4.2 * scale)) + 1)
        for index in range(posts + 1):
            p = a.lerp(b, index / posts)
            railings.beam(Vector((p.x, p.y, z + thickness * .5)),
                          Vector((p.x, p.y, rail_z)), .24 * scale)
        railings.beam(Vector((a.x, a.y, rail_z)), Vector((b.x, b.y, rail_z)), .28 * scale)
        midrail_z = z + .56 * scale
        railings.beam(Vector((a.x, a.y, midrail_z)), Vector((b.x, b.y, midrail_z)), .2 * scale)

# Two slim open elevator guide frames connect the public levels; they are
# architectural markers only and do not claim a working elevator simulation.
for center_x in (-5.5 * scale, 5.5 * scale):
    levels = [57, 69, 81, 93, 105, 116, 132, 148, 164, 180, 196, 212, 228, 244, 260, 276]
    corners = []
    for height in levels:
        half = .95 * scale
        corners.append([Vector((center_x + x * half, y * half, height * scale))
                        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for section_index in range(len(corners) - 1):
        for corner in range(4):
            elevators.beam(corners[section_index][corner], corners[section_index + 1][corner], .3 * scale)
        for side in range(4):
            a, b = side, (side + 1) % 4
            elevators.beam(corners[section_index][a], corners[section_index][b], .28 * scale)
            elevators.beam(corners[section_index][a], corners[section_index + 1][b], .22 * scale)
            elevators.beam(corners[section_index][b], corners[section_index + 1][a], .22 * scale)

# Narrow upper pyramid and broadcast mast rise continuously from level three.
mast_sections = [(276, 8.2), (288, 6.0), (300, 4.2), (312, 2.9), (324, 1.5), (330, .42)]
mast_corners = []
for height, half in mast_sections:
    half *= scale
    z = height * scale
    mast_corners.append([Vector((x * half, y * half, z))
                         for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
for section_index in range(len(mast_corners) - 1):
    low, high = mast_corners[section_index], mast_corners[section_index + 1]
    height, half = mast_sections[section_index]
    brace = max(.22 * scale, (.56 - .001 * height) * scale)
    for corner in range(4):
        summit.beam(low[corner], high[corner], max(.28 * scale, brace))
    for side in range(4):
        a, b = side, (side + 1) % 4
        lattice.beam(low[a], low[b], brace)
        lattice.beam(low[a], high[b], brace)
        lattice.beam(low[b], high[a], brace)
mast_base = mast_sections[-2][0] * scale
summit.beam((0, 0, mast_base), (0, 0, HEIGHT / METERS_PER_STUD),
            .48 * scale, .48 * scale)
for z in (326, 328, 330):
    radius = max(.16, (330 - z) * .09) * scale
    for angle_index in range(8):
        angle = 2 * math.pi * angle_index / 8
        p0 = Vector((radius * math.cos(angle), radius * math.sin(angle), z * scale))
        p1 = Vector((radius * math.cos(angle + math.pi / 4),
                     radius * math.sin(angle + math.pi / 4), z * scale))
        lattice.beam(p0, p1, .09 * scale)

objects = [
    foundation.make('stone foundation and four leg pedestals'),
    primary.make('four continuous curved main-leg chords'),
    *lattice.make_chunks('cross-braced four-face lattice and upper web', 1500),
    arches.make('four parabolic arches above the lower legs'),
    platforms.make('four open ring observation decks'),
    railings.make('perimeter handrails and evenly spaced posts'),
    elevators.make('two nonfunctional elevator guide frames'),
    summit.make('tapered summit frame and antenna mast'),
]
roles = {
    'Eiffel_Foundation_and_Pedestals': 'stone foundation and four leg pedestals',
    'Eiffel_Main_Leg_Chords': 'four continuous curved main-leg chords',
    'Eiffel_Repeating_Lattice_Trusses': 'cross-braced four-face lattice and upper web',
    'Eiffel_Parabolic_Base_Arches': 'four parabolic arches above the lower legs',
    'Eiffel_Observation_Platforms': 'four open ring observation decks',
    'Eiffel_Platform_Railings': 'perimeter handrails and evenly spaced posts',
    'Eiffel_Elevator_Guide_Frames': 'two nonfunctional elevator guide frames',
    'Eiffel_Summit_and_Antenna': 'tapered summit frame and antenna mast',
}
manifest_parts = []
for obj in objects:
    obj.parent = root
    role = roles.get(obj.name, roles['Eiffel_Repeating_Lattice_Trusses'])
    obj['component_role'] = role
    manifest_parts.append({'id': obj.name, 'parent': root.name,
                           'role': role, 'strategy': 'procedural-truss-mesh'})
bpy.context.scene['eiffel_tower_platform_count'] = len(platform_levels)
bpy.context.scene['eiffel_tower_main_leg_count'] = 4
bpy.context.scene['eiffel_tower_base_arch_count'] = 4
bpy.context.scene['eiffel_tower_height_m'] = HEIGHT
bpy.context.scene.frame_set(1)
