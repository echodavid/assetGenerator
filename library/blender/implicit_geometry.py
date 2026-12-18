"""Bounded CPU signed-distance fields for local organic mesh generation.

This is an optional geometry backend. It does not transfer UVs or materials.
It can estimate semantic vertex regions for the existing region-aware binder.
"""
import math

import bpy


def _vector3(value, label):
    try:
        raw = tuple(value)
    except TypeError:
        raise ValueError(label + ' debe contener tres números finitos')
    if (len(raw) != 3 or any(isinstance(component, bool) or
            not isinstance(component, (int, float)) or not math.isfinite(component)
            for component in raw)):
        raise ValueError(label + ' debe contener tres números finitos')
    result = tuple(float(component) for component in raw)
    if len(result) != 3 or any(not math.isfinite(component) for component in result):
        raise ValueError(label + ' debe contener tres números finitos')
    return result


def sphere(center, radius):
    """Return a signed-distance callable for a sphere (negative inside)."""
    center = _vector3(center, 'center')
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('radius debe ser positivo y finito')
    return lambda point: math.dist(point, center) - radius


def ellipsoid(center, radii):
    """Return an approximate signed-distance callable for an ellipsoid."""
    center = _vector3(center, 'center')
    radii = _vector3(radii, 'radii')
    if any(radius <= 0 for radius in radii):
        raise ValueError('radii debe ser positivo en cada eje')

    def distance(point):
        offset = tuple(point[index] - center[index] for index in range(3))
        k0 = math.sqrt(sum((offset[i] / radii[i]) ** 2 for i in range(3)))
        k1 = math.sqrt(sum((offset[i] / (radii[i] ** 2)) ** 2 for i in range(3)))
        return k0 * (k0 - 1.0) / k1 if k1 > 1e-15 else -min(radii)
    return distance


def capsule(start, end, radius):
    """Return a signed-distance callable for a round-ended segment."""
    start, end = _vector3(start, 'start'), _vector3(end, 'end')
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('radius debe ser positivo y finito')
    axis = tuple(end[i] - start[i] for i in range(3))
    length_squared = sum(component * component for component in axis)
    if length_squared <= 1e-24:
        return sphere(start, radius)

    def distance(point):
        relative = tuple(point[i] - start[i] for i in range(3))
        factor = min(1.0, max(0.0, sum(relative[i] * axis[i] for i in range(3)) / length_squared))
        nearest = tuple(start[i] + factor * axis[i] for i in range(3))
        return math.dist(point, nearest) - radius
    return distance


def torus(center, major_radius, minor_radius):
    """Return a Z-axis ring torus SDF with its center in Blender units."""
    center = _vector3(center, 'center')
    for value, label in ((major_radius, 'major_radius'), (minor_radius, 'minor_radius')):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or value <= 0):
            raise ValueError(label + ' debe ser positivo y finito')
    if minor_radius >= major_radius:
        raise ValueError('minor_radius debe ser menor que major_radius para un toro de anillo')

    def distance(point):
        x, y, z = (point[index] - center[index] for index in range(3))
        radial = math.hypot(x, y) - major_radius
        return math.hypot(radial, z) - minor_radius
    return distance


def rounded_box(center, half_extents, radius=0.0):
    """Return an SDF for an axis-aligned box with optional rounded edges."""
    center = _vector3(center, 'center')
    half_extents = _vector3(half_extents, 'half_extents')
    if any(value <= 0 for value in half_extents):
        raise ValueError('half_extents debe ser positivo en cada eje')
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius < 0:
        raise ValueError('radius debe ser no negativo y finito')
    if radius >= min(half_extents):
        raise ValueError('radius debe ser menor que el menor half_extent')

    def distance(point):
        q = [abs(point[i] - center[i]) - half_extents[i] + radius for i in range(3)]
        outside = math.sqrt(sum(max(value, 0.0) ** 2 for value in q))
        return outside + min(max(q), 0.0) - radius
    return distance


def transformed(field, translation=(0.0, 0.0, 0.0), rotation_euler=(0.0, 0.0, 0.0),
                scale=(1.0, 1.0, 1.0)):
    """Transform a field by translation, XYZ Euler radians, and positive scale.

    Non-uniform scale uses the smallest axis scale for conservative distance
    magnitudes; the resulting field is approximate near the surface.
    """
    _validate_fields((field,))
    translation = _vector3(translation, 'translation')
    rotation_euler = _vector3(rotation_euler, 'rotation_euler')
    scale = _vector3(scale, 'scale')
    if any(value <= 0 for value in scale):
        raise ValueError('scale debe ser positivo en cada eje')
    sx, sy, sz = (math.sin(value) for value in rotation_euler)
    cx, cy, cz = (math.cos(value) for value in rotation_euler)
    rotation = ((cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
                (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
                (-sy, cy * sx, cy * cx))

    def distance(point):
        relative = tuple(point[i] - translation[i] for i in range(3))
        local = tuple(sum(rotation[j][i] * relative[j] for j in range(3)) / scale[i]
                      for i in range(3))
        return field(local) * min(scale)
    return distance


def union(*fields):
    """Combine fields with a hard union."""
    _validate_fields(fields)
    return lambda point: min(field(point) for field in fields)


def intersection(*fields):
    """Combine fields with a hard intersection."""
    _validate_fields(fields)
    return lambda point: max(field(point) for field in fields)


def subtract(base, *cutters):
    """Subtract one or more fields from a base field."""
    _validate_fields((base,) + cutters)
    return lambda point: max(base(point), *(-field(point) for field in cutters))


def smooth_union(first, second, radius):
    """Smoothly blend two fields; radius is the blend width in Blender units."""
    _validate_fields((first, second))
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('radius debe ser positivo y finito')

    def distance(point):
        a, b = first(point), second(point)
        blend = max(radius - abs(a - b), 0.0) / radius
        return min(a, b) - blend * blend * radius * 0.25
    return distance


def offset(field, distance):
    """Offset a field: positive expands the solid; negative erodes it."""
    _validate_fields((field,))
    if (isinstance(distance, bool) or not isinstance(distance, (int, float)) or
            not math.isfinite(distance)):
        raise ValueError('distance debe ser finita')
    return lambda point: field(point) - distance


def vertex_regions_from_fields(mesh, region_fields, armature=None, max_distance=None):
    """Estimate per-vertex semantic regions from the nearest region SDF.

    Distances are evaluated in mesh-local coordinates. An optional armature
    makes missing deform-bone region labels a hard error. This nearest-boundary
    assignment is a starting estimate, not a substitute for weight-map review.
    """
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(region_fields, dict) or not region_fields or any(
            not isinstance(name, str) or not name or not callable(field)
            for name, field in region_fields.items()):
        raise ValueError('region_fields debe mapear nombres no vacíos a campos callable')
    if armature is not None:
        if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
            raise ValueError('armature debe ser un objeto ARMATURE')
        available_regions = {bone.get('asset_region') for bone in armature.data.bones
                             if bone.use_deform and isinstance(bone.get('asset_region'), str)}
        missing_bones = sorted(set(region_fields) - available_regions)
        if missing_bones:
            raise ValueError('Regiones SDF sin huesos deformables etiquetados: ' +
                             ', '.join(missing_bones))
    if max_distance is not None and (
            isinstance(max_distance, bool) or not isinstance(max_distance, (int, float)) or
            not math.isfinite(max_distance) or max_distance < 0):
        raise ValueError('max_distance debe ser no negativo y finito')

    labels = []
    counts = {name: 0 for name in sorted(region_fields)}
    margins = []
    for vertex in mesh.data.vertices:
        point = tuple(vertex.co)
        if any(not math.isfinite(float(component)) for component in point):
            raise ValueError('Coordenada no finita en vértice {}'.format(vertex.index))
        candidates = []
        for name, field in region_fields.items():
            distance = field(point)
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or not math.isfinite(distance):
                raise ValueError('El campo SDF regional produjo distancia no finita: ' + name)
            candidates.append((abs(float(distance)), name))
        candidates.sort()
        nearest, label = candidates[0]
        if max_distance is not None and nearest > max_distance:
            raise ValueError('Vértice {} queda fuera de toda región SDF: {:.6g}'.format(
                vertex.index, nearest))
        labels.append(label)
        counts[label] += 1
        if len(candidates) > 1:
            margins.append(candidates[1][0] - nearest)
    missing_regions = sorted(name for name, count in counts.items() if not count)
    return {'vertex_regions': labels, 'region_counts': counts,
            'missing_regions': missing_regions,
            'minimum_assignment_margin': min(margins) if margins else None,
            'assignment_method': 'nearest_absolute_region_sdf_distance'}


def bind_weights_from_sdf_regions(mesh, armature, region_fields, max_distance=None,
                                  max_influences=4, falloff=2.0, epsilon=1e-5):
    """Classify vertices from region SDFs, then run the semantic rig binder."""
    assignment = vertex_regions_from_fields(mesh, region_fields, armature=armature,
                                            max_distance=max_distance)
    if assignment['missing_regions']:
        raise ValueError('No hay vértices en las regiones SDF: ' +
                         ', '.join(assignment['missing_regions']))
    from rigging import bind_weights_by_regions
    binding = bind_weights_by_regions(
        mesh, armature, assignment['vertex_regions'],
        max_influences=max_influences, falloff=falloff, epsilon=epsilon)
    return {**binding, 'region_assignment': {
        key: value for key, value in assignment.items() if key != 'vertex_regions'}}


def _validate_fields(fields):
    if not fields or any(not callable(field) for field in fields):
        raise ValueError('se requiere al menos un campo callable')


def _orient_triangle(face, vertices, inside, outside):
    a, b, c = (vertices[index] for index in face)
    cross = ((b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]),
             (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]),
             (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    inside_center = tuple(sum(point[i] for point in inside) / len(inside) for i in range(3))
    outside_center = tuple(sum(point[i] for point in outside) / len(outside) for i in range(3))
    outward = tuple(outside_center[i] - inside_center[i] for i in range(3))
    if sum(cross[i] * outward[i] for i in range(3)) < 0:
        return (face[0], face[2], face[1])
    return face


def mesh_from_sdf(name, field, bounds, voxel_size, max_cells=150000,
                  max_vertices=250000, max_triangles=500000,
                  max_grid_nodes=300000):
    """Extract a bounded triangle mesh using marching tetrahedra.

    ``bounds`` is ``((min_x, min_y, min_z), (max_x, max_y, max_z))`` and must
    fully enclose the negative field. Cell and lattice-node budgets are checked
    before allocating samples. Vertex and triangle budgets stop extraction
    before the corresponding Python buffers grow past their limits. The
    generated surface is closed only when the field is closed and contained.
    """
    if not isinstance(name, str) or not name or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    _validate_fields((field,))
    if (isinstance(voxel_size, bool) or not isinstance(voxel_size, (int, float)) or
            not math.isfinite(voxel_size) or voxel_size <= 0):
        raise ValueError('voxel_size debe ser positivo y finito')
    if isinstance(max_cells, bool) or not isinstance(max_cells, int) or not 1 <= max_cells <= 250000:
        raise ValueError('max_cells debe estar entre 1 y 250000')
    if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
            not 4 <= max_vertices <= 500000):
        raise ValueError('max_vertices debe estar entre 4 y 500000')
    if (isinstance(max_triangles, bool) or not isinstance(max_triangles, int) or
            not 4 <= max_triangles <= 1000000):
        raise ValueError('max_triangles debe estar entre 4 y 1000000')
    if (isinstance(max_grid_nodes, bool) or not isinstance(max_grid_nodes, int) or
            not 8 <= max_grid_nodes <= 500000):
        raise ValueError('max_grid_nodes debe estar entre 8 y 500000')
    try:
        if len(bounds) != 2:
            raise ValueError('bounds requiere mínimo y máximo 3D')
        minimum, maximum = (_vector3(bounds[0], 'bounds.min'),
                            _vector3(bounds[1], 'bounds.max'))
    except (IndexError, TypeError):
        raise ValueError('bounds requiere mínimo y máximo 3D')
    extents = tuple(maximum[i] - minimum[i] for i in range(3))
    if any(extent <= 0 for extent in extents):
        raise ValueError('bounds debe tener volumen positivo')
    intervals = tuple(max(1, math.ceil(extent / voxel_size)) for extent in extents)
    cell_count = intervals[0] * intervals[1] * intervals[2]
    if cell_count > max_cells:
        raise ValueError('resolución SDF excede max_cells: {} > {}'.format(cell_count, max_cells))
    grid_node_count = math.prod(value + 1 for value in intervals)
    if grid_node_count > max_grid_nodes:
        raise ValueError('muestras de la cuadrícula SDF exceden max_grid_nodes: {} > {}'.format(
            grid_node_count, max_grid_nodes))
    spacing = tuple(extents[i] / intervals[i] for i in range(3))
    node_dims = tuple(value + 1 for value in intervals)

    def node_id(x, y, z):
        return (z * node_dims[1] + y) * node_dims[0] + x

    points = [None] * (node_dims[0] * node_dims[1] * node_dims[2])
    values = [0.0] * len(points)
    for z in range(node_dims[2]):
        pz = minimum[2] + z * spacing[2]
        for y in range(node_dims[1]):
            py = minimum[1] + y * spacing[1]
            for x in range(node_dims[0]):
                point = (minimum[0] + x * spacing[0], py, pz)
                value = field(point)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError('el campo SDF produjo una distancia no finita')
                index = node_id(x, y, z)
                points[index], values[index] = point, float(value)
                if (x in (0, intervals[0]) or y in (0, intervals[1]) or z in (0, intervals[2])) and value <= 0:
                    raise ValueError('bounds corta el interior del SDF; amplía bounds')

    corners = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
               (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
    tetrahedra = ((0, 5, 1, 6), (0, 1, 2, 6), (0, 2, 3, 6),
                  (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6))
    vertices, faces, edge_vertices = [], [], {}

    def crossing(first, second):
        first_key, second_key = first[0], second[0]
        first_value, second_value = first[1], second[1]
        if abs(first_value) <= 1e-12:
            key, point = ('node', first_key), points[first_key]
        elif abs(second_value) <= 1e-12:
            key, point = ('node', second_key), points[second_key]
        else:
            key = ('edge',) + tuple(sorted((first_key, second_key)))
            factor = first_value / (first_value - second_value)
            a, b = points[first_key], points[second_key]
            point = tuple(a[i] + factor * (b[i] - a[i]) for i in range(3))
        if key not in edge_vertices:
            if len(vertices) >= max_vertices:
                raise ValueError('extracción SDF excede max_vertices: {}'.format(max_vertices))
            edge_vertices[key] = len(vertices)
            vertices.append(point)
        return edge_vertices[key]

    def append_triangle(face, inside_positions, outside_positions):
        if len(set(face)) < 3:
            return
        a, b, c = (vertices[index] for index in face)
        ab = tuple(b[i] - a[i] for i in range(3))
        ac = tuple(c[i] - a[i] for i in range(3))
        cross = (ab[1] * ac[2] - ab[2] * ac[1],
                 ab[2] * ac[0] - ab[0] * ac[2],
                 ab[0] * ac[1] - ab[1] * ac[0])
        if sum(value * value for value in cross) <= min(spacing) ** 4 * 1e-24:
            return
        if len(faces) >= max_triangles:
            raise ValueError('extracción SDF excede max_triangles: {}'.format(max_triangles))
        faces.append(_orient_triangle(face, vertices, inside_positions, outside_positions))

    for z in range(intervals[2]):
        for y in range(intervals[1]):
            for x in range(intervals[0]):
                cube = []
                for dx, dy, dz in corners:
                    index = node_id(x + dx, y + dy, z + dz)
                    cube.append((index, values[index]))
                if all(value < 0 for _, value in cube) or all(value >= 0 for _, value in cube):
                    continue
                for tetrahedron in tetrahedra:
                    inside = [cube[index] for index in tetrahedron if cube[index][1] < 0]
                    outside = [cube[index] for index in tetrahedron if cube[index][1] >= 0]
                    if not inside or not outside:
                        continue
                    inside_positions = [points[index] for index, _ in inside]
                    outside_positions = [points[index] for index, _ in outside]
                    if len(inside) == 1:
                        face = tuple(crossing(inside[0], point) for point in outside)
                        append_triangle(face, inside_positions, outside_positions)
                    elif len(inside) == 3:
                        face = tuple(crossing(outside[0], point) for point in inside)
                        append_triangle(face, inside_positions, outside_positions)
                    else:
                        a, b = inside
                        c, d = outside
                        polygon = (crossing(a, c), crossing(a, d),
                                   crossing(b, d), crossing(b, c))
                        append_triangle((polygon[0], polygon[1], polygon[2]),
                                        inside_positions, outside_positions)
                        append_triangle((polygon[0], polygon[2], polygon[3]),
                                        inside_positions, outside_positions)
    if not vertices or not faces:
        raise ValueError('el SDF no intersecta la cuadrícula; revisa bounds y voxel_size')
    referenced_vertices = sorted({vertex_index for face in faces for vertex_index in face})
    if len(referenced_vertices) < 4:
        raise ValueError('la extracción SDF no produjo vértices suficientes para una superficie')
    unused_extraction_vertices = len(vertices) - len(referenced_vertices)
    vertex_remap = {old_index: new_index
                    for new_index, old_index in enumerate(referenced_vertices)}
    vertices = [vertices[index] for index in referenced_vertices]
    faces = [tuple(vertex_remap[index] for index in face) for face in faces]
    mesh = bpy.data.meshes.new(name + 'Mesh')
    obj = None
    try:
        mesh.from_pydata(vertices, [], faces)
        mesh.validate(clean_customdata=False)
        mesh.update()
        mesh.calc_loop_triangles()
        if not mesh.vertices or not mesh.loop_triangles:
            raise ValueError('mesh.validate eliminó toda la geometría de la extracción SDF')
        import bmesh
        cleanup_bm = bmesh.new()
        try:
            cleanup_bm.from_mesh(mesh)
            loose_vertices = [vertex for vertex in cleanup_bm.verts if not vertex.link_faces]
            post_validate_loose_vertices = len(loose_vertices)
            if loose_vertices:
                bmesh.ops.delete(cleanup_bm, geom=loose_vertices, context='VERTS')
                cleanup_bm.to_mesh(mesh)
                mesh.update()
                mesh.calc_loop_triangles()
        finally:
            cleanup_bm.free()
        if not mesh.vertices or not mesh.loop_triangles:
            raise ValueError('La limpieza de vértices SDF sueltos eliminó la superficie')
        cell_scale = min(spacing)
        relative_areas, edge_aspects = [], []
        for triangle in mesh.loop_triangles:
            a, b, c = (mesh.vertices[index].co for index in triangle.vertices)
            edges = (b - a, c - a, c - b)
            edge_lengths = [edge.length for edge in edges]
            area = edges[0].cross(edges[1]).length * 0.5
            relative_areas.append(area / (cell_scale * cell_scale))
            positive_edges = [length for length in edge_lengths if length > 1e-15]
            edge_aspects.append(max(positive_edges) / min(positive_edges)
                                if len(positive_edges) == 3 else math.inf)
        sorted_areas = sorted(relative_areas)
        p10_area = sorted_areas[int(0.10 * (len(sorted_areas) - 1))]
        min_area = sorted_areas[0]
        max_aspect = max((value for value in edge_aspects if math.isfinite(value)),
                         default=0.0)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj['implicit_backend'] = 'marching_tetrahedra_sdf_v1'
        obj['implicit_voxel_size'] = float(voxel_size)
        obj['implicit_grid_spacing'] = list(spacing)
        obj['implicit_grid_intervals'] = list(intervals)
        obj['implicit_grid_node_count'] = grid_node_count
        obj['implicit_grid_node_budget'] = max_grid_nodes
        obj['implicit_cell_count'] = cell_count
        obj['implicit_extracted_vertex_count'] = len(vertices)
        obj['implicit_extracted_triangle_count'] = len(faces)
        obj['implicit_unused_extraction_vertices_removed'] = (
            unused_extraction_vertices + post_validate_loose_vertices)
        obj['implicit_vertex_count'] = len(mesh.vertices)
        obj['implicit_triangle_count'] = len(mesh.loop_triangles)
        obj['implicit_min_triangle_area_cell_ratio'] = float(min_area)
        obj['implicit_p10_triangle_area_cell_ratio'] = float(p10_area)
        obj['implicit_tiny_triangle_count_1e-6_cell_area'] = sum(
            area <= 1e-6 for area in relative_areas)
        obj['implicit_max_edge_aspect_ratio'] = float(max_aspect)
        obj['implicit_quality_metric_basis'] = 'post_validate_triangles_relative_to_min_grid_spacing'
        from organic import mesh_geometry_sha256
        obj['implicit_geometry_sha256'] = mesh_geometry_sha256(mesh)
        return obj
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
        raise
