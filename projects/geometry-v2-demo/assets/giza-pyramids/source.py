"""Tres pirámides sólidas de Giza, caliza por cursos y Esfinge."""
import math
import bpy
import bmesh
from mathutils import Vector

UNIT = 1 / .28
P = globals().get('PARAMETERS', {})
PYRAMID_SCALE = float(P.get('pyramid_scale', .65))
COURSES = int(P.get('courses', 48))
BLOCKS_PER_SIDE = int(P.get('blocks_per_side', 24))
if (not math.isfinite(PYRAMID_SCALE) or not .55 <= PYRAMID_SCALE <= .75 or
        isinstance(COURSES, bool) or not isinstance(COURSES, int) or not 32 <= COURSES <= 64 or
        isinstance(BLOCKS_PER_SIDE, bool) or not isinstance(BLOCKS_PER_SIDE, int) or
        not 16 <= BLOCKS_PER_SIDE <= 32):
    raise ValueError('Parámetros fuera de rango: pyramid_scale .55-.75, courses 32-64, blocks_per_side 16-32')


def material(name, color, roughness=.86, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return mat


desert_mat = material('Giza_Desert_Sand', (.50, .39, .24))
foundation_mat = material('Giza_Pyramid_Platform_Limestone', (.59, .48, .33))
limestone = [material('Giza_Limestone_Gold', (.71, .58, .39)),
             material('Giza_Limestone_Light', (.78, .66, .47)),
             material('Giza_Limestone_Shadow', (.63, .50, .33)),
             material('Giza_Limestone_Warm', (.74, .60, .40))]
sphinx_mat = material('Giza_Sphinx_Eroded_Limestone', (.57, .39, .25))
sphinx_detail = material('Giza_Sphinx_Headcloth', (.39, .24, .15))


class MeshBatch:
    def __init__(self, name, mat):
        self.name, self.material = name, mat
        self.vertices, self.faces = [], []

    def box(self, center, axes, dimensions):
        center = Vector(center) * UNIT
        x, y, z = (Vector(axis).normalized() for axis in axes)
        width, depth, height = (dimension * UNIT for dimension in dimensions)
        base = len(self.vertices)
        for sz in (-.5, .5):
            for sy in (-.5, .5):
                for sx in (-.5, .5):
                    self.vertices.append(tuple(center + x * sx * width + y * sy * depth + z * sz * height))
        self.faces.extend(tuple(base + i for i in face) for face in (
            (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
            (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)))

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
        return obj


def make_pyramid(name, cx, cy, base_width, height, base_z):
    """Closed square pyramid shell with shared vertices through each stone course."""
    per_side = BLOCKS_PER_SIDE
    ring_size = 4 * per_side
    vertices, faces, rings = [], [], []
    half_base = base_width / 2
    for course in range(COURSES):
        fraction = course / COURSES
        half = half_base * (1 - fraction)
        z = base_z + height * fraction
        edge_points = (
            [(-half + 2 * half * i / per_side, -half) for i in range(per_side)],
            [(half, -half + 2 * half * i / per_side) for i in range(per_side)],
            [(half - 2 * half * i / per_side, half) for i in range(per_side)],
            [(-half, half - 2 * half * i / per_side) for i in range(per_side)],
        )
        ring = []
        for edge in edge_points:
            for dx, dy in edge:
                ring.append(len(vertices))
                vertices.append(((cx + dx) * UNIT, (cy + dy) * UNIT, z * UNIT))
        rings.append(ring)
    for course in range(COURSES - 1):
        lower, upper = rings[course], rings[course + 1]
        for index in range(ring_size):
            following = (index + 1) % ring_size
            faces.append((lower[index], lower[following], upper[following], upper[index]))
    apex = len(vertices)
    vertices.append((cx * UNIT, cy * UNIT, (base_z + height) * UNIT))
    for index in range(ring_size):
        faces.append((rings[-1][index], rings[-1][(index + 1) % ring_size], apex))
    faces.append(tuple(reversed(rings[0])))
    mesh = bpy.data.meshes.new(name + '_Closed_Courses_Mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update(calc_edges=True)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for mat in limestone:
        mesh.materials.append(mat)
    for polygon in mesh.polygons:
        if polygon.normal.z < -.75:
            polygon.material_index = 2
            continue
        course = min(COURSES - 1, max(0, int((polygon.center.z / UNIT - base_z) /
                                              (height / COURSES))))
        x, y = polygon.center.x / UNIT - cx, polygon.center.y / UNIT - cy
        block = int((abs(x) + abs(y)) / max(base_width / per_side, 1))
        polygon.material_index = (course + block) % len(limestone)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj['component_role'] = 'closed solid square pyramid with continuous limestone courses'
    obj['base_width_m'] = base_width
    obj['height_m'] = height
    obj['course_count'] = COURSES
    obj['blocks_per_side'] = per_side
    obj['closed_shell'] = True
    return obj


root = bpy.data.objects.new('GizaPyramidsRoot', None)
bpy.context.collection.objects.link(root)
root['entity_id'] = 'giza_pyramids'
root['component_role'] = 'three pyramids of Giza on one desert plateau'
root['scale_factor'] = PYRAMID_SCALE
root['coordinate_convention'] = 'Z up; ground at Z=0; meters converted to Roblox studs'

ground = MeshBatch('Giza_Closed_Desert_Plateau', desert_mat)
ground.box((0, -45, -.7), ((1,0,0),(0,1,0),(0,0,1)), (340, 290, 1.4))
ground_obj = ground.make('one continuous closed rectangular desert plateau')

foundation = MeshBatch('Giza_Pyramid_Foundation_Platforms', foundation_mat)
specs = [
    ('Giza_Great_Pyramid', -90, 10, 230 * PYRAMID_SCALE, 147 * PYRAMID_SCALE),
    ('Giza_Khafre_Pyramid', 90, 10, 215 * PYRAMID_SCALE, 143 * PYRAMID_SCALE),
    ('Giza_Menkaure_Pyramid', 0, -140, 102 * PYRAMID_SCALE, 65 * PYRAMID_SCALE),
]
for name, x, y, base, height in specs:
    foundation.box((x, y, .9), ((1,0,0),(0,1,0),(0,0,1)), (base + 6, base + 6, 2.4))
foundations_obj = foundation.make('three separate plinths intersect ground and pyramid bases')
pyramid_objects = [make_pyramid(name, x, y, base, height, 1.95)
                   for name, x, y, base, height in specs]

# Stone body, paws, head and nemes of the Sphinx, seated on the same ground slab.
sphinx = MeshBatch('Giza_Sphinx_Stone_Body_and_Head', sphinx_mat)
sphinx.box((-90, -96, .75), ((1,0,0),(0,1,0),(0,0,1)), (12, 48, 1.9))
sphinx.box((-90, -96, 4.0), ((1,0,0),(0,1,0),(0,0,1)), (8, 42, 6.6))
for x in (-93.2, -86.8):
    sphinx.box((x, -111, 2.5), ((1,0,0),(0,1,0),(0,0,1)), (3.6, 18, 1.6))
sphinx.box((-90, -77.5, 9.2), ((1,0,0),(0,1,0),(0,0,1)), (6.6, 7.4, 8.0))
sphinx.box((-90, -80.0, 10.2), ((1,0,0),(0,1,0),(0,0,1)), (7.3, 4.0, 5.3))
sphinx_obj = sphinx.make('eroded limestone Sphinx body, paws and head')
nemes = MeshBatch('Giza_Sphinx_Headcloth_Details', sphinx_detail)
for x in (-93.6, -86.4):
    nemes.box((x, -78, 7.7), ((1,0,0),(0,1,0),(0,0,1)), (1.0, 4.8, 7.0))
nemes.box((-90, -79.8, 13.3), ((1,0,0),(0,1,0),(0,0,1)), (7.8, 4.3, .8))
nemes_obj = nemes.make('striped nemes headcloth and brow')

parts = [ground_obj, foundations_obj] + pyramid_objects + [sphinx_obj, nemes_obj]
roles = {
    'Giza_Closed_Desert_Plateau': 'one continuous closed rectangular desert plateau',
    'Giza_Pyramid_Foundation_Platforms': 'plinths that overlap ground and pyramid bases',
    'Giza_Great_Pyramid': 'largest closed limestone pyramid',
    'Giza_Khafre_Pyramid': 'middle closed limestone pyramid',
    'Giza_Menkaure_Pyramid': 'smallest closed limestone pyramid',
    'Giza_Sphinx_Stone_Body_and_Head': 'eroded limestone Sphinx body, paws and head',
    'Giza_Sphinx_Headcloth_Details': 'striped nemes headcloth and brow',
}
manifest_parts = []
for obj in parts:
    obj.parent = root
    role = roles[obj.name]
    obj['component_role'] = role
    manifest_parts.append({'id': obj.name, 'parent': root.name, 'role': role,
                           'strategy': 'closed-masonry-assembly'})
bpy.context.scene['giza_pyramids_count'] = len(pyramid_objects)
bpy.context.scene['giza_sphinx_present'] = True
bpy.context.scene['giza_pyramid_course_count'] = COURSES
bpy.context.scene.frame_set(1)
