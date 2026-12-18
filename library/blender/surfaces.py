"""Superficies abiertas construidas a partir de secciones editables."""
import math
import bisect
import json
import bpy

MAX_MESH_COORDINATE = 3.4028234663852886e38


def _finite_mesh_coordinate(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value) and abs(value) <= MAX_MESH_COORDINATE
    except OverflowError:
        return False


def _bounded_items(values, maximum, label):
    """Consume an iterable incrementally, stopping before an unbounded copy."""
    result = []
    try:
        iterator = iter(values)
    except TypeError as exc:
        raise ValueError(label + ' debe ser iterable') from exc
    for value in iterator:
        if len(result) >= maximum:
            raise ValueError(label + ' excede el máximo permitido de {}'.format(maximum))
        result.append(value)
    return result


def _prepare_sweep_profile(profile, closed_profile):
    """Reject duplicate section points and canonicalize closed winding."""
    if any(first == second for first, second in zip(profile, profile[1:])):
        raise ValueError('el perfil no puede contener puntos consecutivos duplicados')
    if not closed_profile:
        return profile
    from geometry import _validated_polygon_outline
    return _validated_polygon_outline(profile, label='profile')


def _cap_sweep_mesh(obj, profile_vertices, cap_start, cap_end):
    if not cap_start and not cap_end:
        return
    import bmesh
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        ring_count = len(obj.data.vertices) // profile_vertices
        if cap_start:
            bm.faces.new([bm.verts[index]
                          for index in reversed(range(profile_vertices))])
        if cap_end:
            start = (ring_count - 1) * profile_vertices
            bm.faces.new([bm.verts[start + index]
                          for index in range(profile_vertices)])
        bm.normal_update()
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()


def loft(name, sections, closed_profile=False, max_vertices=500000):
    """Une secciones con igual número de puntos y devuelve una malla abierta.

    Las secciones deben mantener orden y orientación coherentes. No crea tapas;
    closed_profile cierra cada sección, útil para cuerpos tubulares controlados.
    """
    if not isinstance(name, str) or not name or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
            not 4 <= max_vertices <= 1000000):
        raise ValueError('max_vertices debe estar entre 4 y 1000000')
    if not isinstance(closed_profile, bool):
        raise ValueError('closed_profile debe ser booleano')
    try:
        section_iterator = iter(sections)
        first_section_source = next(section_iterator)
    except (TypeError, StopIteration) as exc:
        raise ValueError('se requieren dos secciones con suficientes puntos') from exc
    first_section = _bounded_items(first_section_source, max_vertices // 2,
                                   'sección loft')
    if len(first_section) < (3 if closed_profile else 2):
        raise ValueError('se requieren dos secciones con suficientes puntos')
    count = len(first_section)
    if count > max_vertices // 2:
        raise ValueError('loft excede max_vertices: al menos {} > {}'.format(
            count * 2, max_vertices))
    sections = [first_section]
    vertex_count = count
    for section_source in section_iterator:
        if vertex_count + count > max_vertices:
            raise ValueError('loft excede max_vertices: más de {}'.format(max_vertices))
        section = _bounded_items(section_source, count, 'sección loft')
        if len(section) != count:
            raise ValueError('todas las secciones deben tener igual número de puntos')
        sections.append(section)
        vertex_count += count
    if any(len(p) != 3 or any(not _finite_mesh_coordinate(v) for v in p)
           for section in sections for p in section):
        raise ValueError('cada punto debe tener coordenadas finitas dentro del rango float32 de Blender')
    verts = [tuple(p) for section in sections for p in section]
    faces = []
    for i in range(len(sections)-1):
        for j in range(count if closed_profile else count-1):
            k = (j+1) % count
            faces.append((i*count+j, i*count+k, (i+1)*count+k, (i+1)*count+j))
    from mathutils import Vector
    # Fail before creating Blender objects when a face has collapsed entirely.
    for face in faces:
        a, b, c, d = (Vector(verts[index]) for index in face)
        if (b - a).cross(c - a).length + (c - a).cross(d - a).length < 1e-12:
            raise ValueError('las secciones producen una cara degenerada')
    mesh = bpy.data.meshes.new(name + 'Mesh')
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def membrane(name, leading_edge, trailing_edge, chord_segments=8,
             span_subdivisions=1, camber=0.0, camber_direction=(0.0, 0.0, 1.0),
             max_vertices=100000):
    """Build an open membrane between corresponding 3D boundary stations.

    The two edges must have the same number of stations, ordered along span.
    Chordwise subdivisions and linear span refinement produce a regular quad
    surface; ``camber`` is the peak offset in Blender units along the normalized
    ``camber_direction``. The result is a thin surface without thickness.
    """
    def finite(value):
        return _finite_mesh_coordinate(value)

    if not isinstance(name, str) or not name.strip() or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if isinstance(chord_segments, bool) or not isinstance(chord_segments, int) or not 1 <= chord_segments <= 128:
        raise ValueError('chord_segments debe estar entre 1 y 128')
    if (isinstance(span_subdivisions, bool) or not isinstance(span_subdivisions, int) or
            not 1 <= span_subdivisions <= 32):
        raise ValueError('span_subdivisions debe estar entre 1 y 32')
    if not finite(camber):
        raise ValueError('camber debe ser finito')
    if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
            not 4 <= max_vertices <= 100000):
        raise ValueError('max_vertices debe estar entre 4 y 100000')
    rings_budget = max_vertices // (chord_segments + 1)
    max_stations = ((rings_budget - 1) // span_subdivisions) + 1
    if max_stations < 2:
        raise ValueError('max_vertices no permite dos estaciones de membrana')
    leading_edge = _bounded_items(leading_edge, max_stations, 'leading_edge')
    trailing_edge = _bounded_items(trailing_edge, max_stations, 'trailing_edge')
    if len(leading_edge) < 2 or len(leading_edge) != len(trailing_edge):
        raise ValueError('leading_edge y trailing_edge requieren al menos dos estaciones coincidentes')

    def point3(point, label):
        try:
            values = tuple(_bounded_items(point, 3, label))
        except TypeError:
            raise ValueError(label + ' requiere puntos 3D finitos')
        if len(values) != 3 or any(not finite(value) for value in values):
            raise ValueError(label + ' requiere coordenadas dentro del rango float32 de Blender')
        return tuple(float(value) for value in values)

    leading_edge = [point3(point, 'leading_edge') for point in leading_edge]
    trailing_edge = [point3(point, 'trailing_edge') for point in trailing_edge]
    direction = point3(camber_direction, 'camber_direction')
    direction_length = math.sqrt(sum(value * value for value in direction))
    if direction_length <= 1e-12:
        raise ValueError('camber_direction debe tener longitud positiva')
    direction = tuple(value / direction_length for value in direction)
    if any(math.dist(first, second) <= 1e-8
           for first, second in zip(leading_edge, trailing_edge)):
        raise ValueError('cada estación de membrana requiere cuerda positiva')
    span_intervals = (len(leading_edge) - 1) * span_subdivisions
    vertex_count = (span_intervals + 1) * (chord_segments + 1)
    if vertex_count > max_vertices:
        raise ValueError('la membrana excede max_vertices: {} > {}'.format(
            vertex_count, max_vertices))

    sections = []
    for span_index in range(span_intervals + 1):
        segment = min(span_index // span_subdivisions, len(leading_edge) - 2)
        factor = (span_index - segment * span_subdivisions) / span_subdivisions
        if span_index == span_intervals:
            segment, factor = len(leading_edge) - 2, 1.0
        lead = tuple(leading_edge[segment][axis] * (1 - factor) +
                     leading_edge[segment + 1][axis] * factor for axis in range(3))
        trail = tuple(trailing_edge[segment][axis] * (1 - factor) +
                      trailing_edge[segment + 1][axis] * factor for axis in range(3))
        section = []
        for chord_index in range(chord_segments + 1):
            chord = chord_index / chord_segments
            offset = 4.0 * chord * (1.0 - chord) * float(camber)
            point = tuple(lead[axis] * (1 - chord) + trail[axis] * chord +
                          direction[axis] * offset for axis in range(3))
            if any(not _finite_mesh_coordinate(value) for value in point):
                raise ValueError('camber y bordes generan coordenadas fuera del rango float32 de Blender')
            section.append(point)
        sections.append(section)
    return loft(name, sections, closed_profile=False, max_vertices=max_vertices)


def revolve(name, profile, segments=32, cap_start=False, cap_end=False,
            max_vertices=500000):
    """Revoluciona perfiles (radio, altura) alrededor de Z.

    Los radios deben ser positivos; las tapas son opcionales y planas. Devuelve
    una malla con anillos regulares, apropiada para vasos, pantallas y cuerpos.
    """
    if isinstance(segments, bool) or not isinstance(segments, int) or not 3 <= segments <= 512:
        raise ValueError('segments debe ser un entero entre 3 y 512')
    if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
            not 4 <= max_vertices <= 1000000):
        raise ValueError('max_vertices debe estar entre 4 y 1000000')
    if not isinstance(cap_start, bool) or not isinstance(cap_end, bool):
        raise ValueError('cap_start y cap_end deben ser booleanos')
    maximum_profile_points = max_vertices // segments
    if maximum_profile_points < 2:
        raise ValueError('max_vertices no permite dos anillos de revolución')
    profile = [tuple(_bounded_items(point, 2, 'punto revolve'))
               for point in _bounded_items(profile, maximum_profile_points,
                                           'perfil revolve')]
    if len(profile) < 2:
        raise ValueError('profile requiere al menos dos puntos')
    for point in profile:
        if (len(point) != 2 or any(not _finite_mesh_coordinate(v) for v in point) or
                point[0] <= 0):
            raise ValueError('cada punto requiere radio positivo y coordenadas dentro del rango float32 de Blender')
    if any(a == b for a, b in zip(profile, profile[1:])):
        raise ValueError('los puntos consecutivos deben ser distintos')
    estimated_vertices = len(profile) * segments
    if estimated_vertices > max_vertices:
        raise ValueError('revolve excede max_vertices: {} > {}'.format(
            estimated_vertices, max_vertices))
    sections = [[(r * math.cos(2 * math.pi * j / segments),
                  r * math.sin(2 * math.pi * j / segments), z)
                 for j in range(segments)] for r, z in profile]
    obj = loft(name, sections, closed_profile=True, max_vertices=max_vertices)
    if cap_start or cap_end:
        import bmesh
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            bm.verts.ensure_lookup_table()
            if cap_start:
                bm.faces.new([bm.verts[j] for j in reversed(range(segments))])
            if cap_end:
                start = (len(profile) - 1) * segments
                bm.faces.new([bm.verts[start + j] for j in range(segments)])
            bm.to_mesh(obj.data)
        finally:
            bm.free()
        obj.data.update()
    return obj


def sweep(name, points, profile, scales=None, closed_profile=True, subdivisions=1,
          cap_start=False, cap_end=False, adaptive_error=0.01,
          max_adaptive_subdivisions=32, max_vertices=500000):
    """Barre un perfil 2D por una polilínea 3D con marcos transportados.

    `profile` contiene pares (x,y), `scales` un factor positivo por punto.
    `cap_start` y `cap_end` cierran los extremos longitudinales de perfiles
    cerrados. Evita cambios de
    dirección de 180 grados, que no tienen una orientación única.
    `subdivisions` interpola la trayectoria mediante Catmull-Rom; también
    acepta ``'adaptive'`` para refinar por error de cuerda. La refinación usa
    ``adaptive_error`` en unidades Blender y un máximo dyádico de muestras por
    tramo; puede sobresalir entre puntos en curvas abruptas.
    """
    from mathutils import Vector
    if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
            not 4 <= max_vertices <= 1000000):
        raise ValueError('max_vertices debe estar entre 4 y 1000000')
    if not isinstance(closed_profile, bool):
        raise ValueError('closed_profile debe ser booleano')
    adaptive = subdivisions == 'adaptive'
    if not adaptive and (isinstance(subdivisions, bool) or
                         not isinstance(subdivisions, int) or not 1 <= subdivisions <= 32):
        raise ValueError("subdivisions debe estar entre 1 y 32 o ser 'adaptive'")
    def finite(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        try:
            return math.isfinite(value)
        except OverflowError:
            return False
    if (not finite(adaptive_error) or adaptive_error <= 0 or
            isinstance(max_adaptive_subdivisions, bool) or
            not isinstance(max_adaptive_subdivisions, int) or
            not 1 <= max_adaptive_subdivisions <= 32 or
            max_adaptive_subdivisions & (max_adaptive_subdivisions - 1)):
        raise ValueError('adaptive_error debe ser positivo y max_adaptive_subdivisions una potencia de 2 entre 1 y 32')
    if not isinstance(cap_start, bool) or not isinstance(cap_end, bool):
        raise ValueError('cap_start y cap_end deben ser booleanos')
    if (cap_start or cap_end) and not closed_profile:
        raise ValueError('las tapas de sweep requieren closed_profile=True')
    profile_limit = min(max_vertices // 2, 4096)
    profile = [tuple(_bounded_items(point, 2, 'punto del perfil sweep'))
               for point in _bounded_items(profile, profile_limit, 'perfil sweep')]
    if len(profile) < (3 if closed_profile else 2):
        raise ValueError('se requieren dos puntos y un perfil suficiente')
    if any(len(p) != 2 or any(not _finite_mesh_coordinate(v) for v in p)
           for p in profile):
        raise ValueError('cada punto del perfil debe tener coordenadas finitas dentro del rango float32 de Blender')
    profile = _prepare_sweep_profile(profile, closed_profile)
    max_control_points = (max_vertices // len(profile) if adaptive else
                          ((max_vertices // len(profile) - 1) // subdivisions) + 1)
    if max_control_points < 2:
        raise ValueError('max_vertices no permite dos anillos de sweep')
    points = [tuple(_bounded_items(point, 3, 'punto sweep'))
              for point in _bounded_items(points, max_control_points, 'puntos sweep')]
    if len(points) < 2:
        raise ValueError('se requieren dos puntos y un perfil suficiente')
    if any(len(p) != 3 or any(not _finite_mesh_coordinate(v) for v in p)
           for p in points):
        raise ValueError('cada punto debe tener coordenadas finitas dentro del rango float32 de Blender')
    if scales is None:
        scales = [1.0] * len(points)
    else:
        scales = _bounded_items(scales, len(points), 'scales sweep')
    if (len(scales) != len(points) or
            any(not finite(v) or v <= 0 or v > MAX_MESH_COORDINATE for v in scales)):
        raise ValueError('scales requiere un valor positivo dentro del rango float32 por punto')
    profile_radius = max(math.hypot(x, y) for x, y in profile)

    def validate_ring_extent(center, scale):
        extent = scale * profile_radius
        if (not math.isfinite(extent) or extent > MAX_MESH_COORDINATE or
                any(abs(float(component)) + extent > MAX_MESH_COORDINATE
                    for component in center)):
            raise ValueError('el perfil y la escala producen coordenadas fuera del rango float32 de Blender')

    for center, scale in zip(points, scales):
        validate_ring_extent(center, scale)
    if not adaptive:
        estimated_vertices = ((len(points) - 1) * subdivisions + 1) * len(profile)
        if estimated_vertices > max_vertices:
            raise ValueError('sweep excede max_vertices: {} > {}'.format(
                estimated_vertices, max_vertices))
    if adaptive or subdivisions > 1:
        original = [Vector(p) for p in points]
        raw_directions = []
        for start, end in zip(original, original[1:]):
            delta = end - start
            if delta.length < 1e-8:
                raise ValueError('los puntos consecutivos deben ser distintos')
            raw_directions.append(delta.normalized())
        if any(a.dot(b) < -0.9999 for a, b in zip(raw_directions, raw_directions[1:])):
            raise ValueError('el recorrido no puede dar un giro de 180 grados')
        sampled, sampled_scales, sampled_parameters = [], [], []
        adaptive_span_reports = []

        def catmull_rom(segment, factor):
            a = original[max(0, segment - 1)]
            b, c = original[segment], original[segment + 1]
            d = original[min(len(original) - 1, segment + 2)]
            t2, t3 = factor * factor, factor * factor * factor
            point = 0.5 * ((2*b) + (-a+c)*factor +
                           (2*a-5*b+4*c-d)*t2 + (-a+3*b-3*c+d)*t3)
            if any(not _finite_mesh_coordinate(component) for component in point):
                raise ValueError('la interpolación Catmull-Rom sale del rango float32 de Blender')
            return point

        def scale_at(segment, factor):
            scale = scales[segment] * (1-factor) + scales[segment + 1] * factor
            if not finite(scale) or scale <= 0 or scale > MAX_MESH_COORDINATE:
                raise ValueError('la interpolación produjo una escala fuera del rango float32')
            return scale

        for i in range(len(original) - 1):
            if adaptive:
                span_report = {'control_span': i, 'leaf_segments': 0,
                               'max_sampled_deviation': 0.0, 'cap_reached': False}
                if i == 0:
                    if len(profile) > max_vertices:
                        raise ValueError('sweep excede max_vertices: {} > {}'.format(
                            len(profile), max_vertices))
                    sampled.append(tuple(catmull_rom(i, 0.0)))
                    sampled_scales.append(scale_at(i, 0.0))
                    sampled_parameters.append(0.0)

                def refine(start_t, end_t, start_point, end_point, depth):
                    chord = end_point - start_point
                    chord_length_squared = chord.length_squared
                    deviation = 0.0
                    for fraction in (0.25, 0.5, 0.75):
                        t = start_t + (end_t - start_t) * fraction
                        point = catmull_rom(i, t)
                        along = ((point - start_point).dot(chord) / chord_length_squared
                                 if chord_length_squared > 1e-20 else 0.0)
                        closest = start_point + chord * min(1.0, max(0.0, along))
                        deviation = max(deviation, (point - closest).length)
                    needs_refinement = deviation > adaptive_error
                    if needs_refinement and depth < int(math.log2(max_adaptive_subdivisions)):
                        middle_t = (start_t + end_t) * 0.5
                        middle = catmull_rom(i, middle_t)
                        refine(start_t, middle_t, start_point, middle, depth + 1)
                        refine(middle_t, end_t, middle, end_point, depth + 1)
                    else:
                        span_report['leaf_segments'] += 1
                        span_report['max_sampled_deviation'] = max(
                            span_report['max_sampled_deviation'], deviation)
                        if needs_refinement:
                            span_report['cap_reached'] = True
                        if (len(sampled) + 1) * len(profile) > max_vertices:
                            raise ValueError('sweep adaptativo excede max_vertices: máximo {}'
                                             .format(max_vertices))
                        sampled.append(tuple(end_point))
                        sampled_scales.append(scale_at(i, end_t))
                        sampled_parameters.append((i + end_t) / (len(original) - 1))

                refine(0.0, 1.0, catmull_rom(i, 0.0), catmull_rom(i, 1.0), 0)
                span_report['tolerance_met_by_samples'] = not span_report['cap_reached']
                adaptive_span_reports.append(span_report)
            else:
                for step in range(subdivisions):
                    t = step / subdivisions
                    sampled.append(tuple(catmull_rom(i, t)))
                    sampled_scales.append(scale_at(i, t))
                    sampled_parameters.append((i + t) / (len(original) - 1))
        if not adaptive:
            sampled.append(tuple(original[-1]))
            sampled_scales.append(scales[-1])
            sampled_parameters.append(1.0)
        points, scales = sampled, sampled_scales
        section_parameters = sampled_parameters
    else:
        section_parameters = [index / (len(points) - 1) for index in range(len(points))]
    centers = [Vector(p) for p in points]
    directions = []
    for a, b in zip(centers, centers[1:]):
        d = b - a
        if d.length < 1e-8:
            raise ValueError('los puntos consecutivos deben ser distintos')
        directions.append(d.normalized())
    tangents = [directions[0]]
    for a, b in zip(directions, directions[1:]):
        if a.dot(b) < -0.9999:
            raise ValueError('el recorrido no puede dar un giro de 180 grados')
        tangents.append((a + b).normalized())
    tangents.append(directions[-1])
    tangent = tangents[0]
    reference = min((Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))), key=lambda v: abs(v.dot(tangent)))
    normal = (reference - tangent * reference.dot(tangent)).normalized()
    sections = []
    for i, (center, tangent, scale) in enumerate(zip(centers, tangents, scales)):
        validate_ring_extent(center, scale)
        if i:
            normal = tangents[i-1].rotation_difference(tangent) @ normal
            normal = (normal - tangent * normal.dot(tangent)).normalized()
        binormal = tangent.cross(normal).normalized()
        section = [tuple(center + scale * (x * normal + y * binormal))
                   for x, y in profile]
        if any(not _finite_mesh_coordinate(component)
               for point in section for component in point):
            raise ValueError('el marco transportado produjo coordenadas fuera del rango float32 de Blender')
        sections.append(section)
    obj = loft(name, sections, closed_profile=closed_profile,
               max_vertices=max_vertices)
    _cap_sweep_mesh(obj, len(profile), cap_start, cap_end)
    parameter_attribute = obj.data.attributes.new(
        name='asset_sweep_parameter', type='FLOAT', domain='POINT')
    ring_size = len(profile)
    for ring_index, parameter in enumerate(section_parameters):
        for vertex_index in range(ring_index * ring_size, (ring_index + 1) * ring_size):
            parameter_attribute.data[vertex_index].value = parameter
    obj['sweep_parameter_attribute'] = 'asset_sweep_parameter'
    obj['sweep_parameter_domain'] = 'normalized_control_point_span'
    obj['sweep_profile_vertices'] = len(profile)
    obj['sweep_closed_profile'] = closed_profile
    obj['sweep_cap_start'] = cap_start
    obj['sweep_cap_end'] = cap_end
    if adaptive:
        from organic import mesh_geometry_sha256
        obj['sweep_adaptive_report'] = json.dumps({
            'algorithm': 'catmull_rom_chord_sampled_q1_q3',
            'requested_error': float(adaptive_error),
            'max_subdivisions_per_control_span': max_adaptive_subdivisions,
            'status': ('sampled_tolerance_not_met' if any(
                item['cap_reached'] for item in adaptive_span_reports) else
                'sampled_tolerance_met'),
            'guarantee': 'quarter_point_sampling_only_not_a_certified_maximum',
            'geometry_sha256': mesh_geometry_sha256(obj.data),
            'vertices': len(obj.data.vertices),
            'faces': len(obj.data.polygons),
            'spans': adaptive_span_reports,
        }, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return obj


def _triangle_quality_metrics(mesh):
    """Return scale-independent triangle quality and edge aspect metrics."""
    mesh.calc_loop_triangles()
    qualities, aspect_ratios, degenerate = [], [], 0
    for triangle in mesh.loop_triangles:
        a, b, c = (mesh.vertices[index].co for index in triangle.vertices)
        ab = tuple(float(b[axis] - a[axis]) for axis in range(3))
        ac = tuple(float(c[axis] - a[axis]) for axis in range(3))
        bc = tuple(float(c[axis] - b[axis]) for axis in range(3))
        lengths = [math.sqrt(sum(value * value for value in edge))
                   for edge in (ab, ac, bc)]
        cross = (ab[1] * ac[2] - ab[2] * ac[1],
                 ab[2] * ac[0] - ab[0] * ac[2],
                 ab[0] * ac[1] - ab[1] * ac[0])
        cross_length = math.sqrt(sum(value * value for value in cross))
        denominator = sum(length * length for length in lengths)
        if (not math.isfinite(denominator) or denominator <= 1e-30 or
                not math.isfinite(cross_length) or cross_length <= 1e-30):
            degenerate += 1
            qualities.append(0.0)
        else:
            qualities.append(max(0.0, min(1.0,
                2.0 * math.sqrt(3.0) * cross_length / denominator)))
        positive = [length for length in lengths if math.isfinite(length) and length > 1e-15]
        aspect_ratios.append(max(positive) / min(positive) if len(positive) == 3 else math.inf)

    def percentile(values, fraction):
        finite_values = sorted(value for value in values if math.isfinite(value))
        if not finite_values:
            return 0.0
        position = fraction * (len(finite_values) - 1)
        lower = int(position)
        upper = min(lower + 1, len(finite_values) - 1)
        offset = position - lower
        return finite_values[lower] * (1 - offset) + finite_values[upper] * offset

    return {'triangle_count': len(qualities), 'degenerate_triangles': degenerate,
            'quality_scale': '0_degenerate_1_equilateral',
            'minimum_quality': min(qualities) if qualities else 0.0,
            'p10_quality': percentile(qualities, 0.10),
            'median_quality': percentile(qualities, 0.50),
            'valid_edge_aspect_triangles': sum(math.isfinite(value) for value in aspect_ratios),
            'maximum_edge_aspect_ratio': max((value for value in aspect_ratios
                                              if math.isfinite(value)), default=0.0),
            'p95_edge_aspect_ratio': percentile(aspect_ratios, 0.95)}


def resample_sweep(name, source, longitudinal_segments, max_vertices=500000,
                   uv_name='UVMap', uv_margin=0.02, max_faces=500000,
                   max_loops=2000000):
    """Rebuild a library sweep with a target longitudinal section count.

    Vertices are interpolated only between corresponding profile rings using
    ``asset_sweep_parameter``. This is a pre-rig retopology operation: it
    rejects UVs, weights, shape keys and modifiers instead of silently losing
    their correspondence. A single material slot and object parent/transform
    are retained. A deterministic Smart UV map is regenerated; source UVs and
    custom attributes other than the sweep parameter are not transferred.
    """
    if not isinstance(name, str) or not name.strip() or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if not isinstance(source, bpy.types.Object) or source.type != 'MESH':
        raise ValueError('source debe ser un objeto MESH')
    if source.name not in bpy.context.scene.objects:
        raise ValueError('source debe pertenecer a la escena activa')
    if (isinstance(longitudinal_segments, bool) or
            not isinstance(longitudinal_segments, int) or
            not 1 <= longitudinal_segments <= 4096):
        raise ValueError('longitudinal_segments debe estar entre 1 y 4096')
    if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
            not 4 <= max_vertices <= 500000):
        raise ValueError('max_vertices debe estar entre 4 y 500000')
    if (isinstance(max_faces, bool) or not isinstance(max_faces, int) or
            not 1 <= max_faces <= 1000000):
        raise ValueError('max_faces debe estar entre 1 y 1000000')
    if (isinstance(max_loops, bool) or not isinstance(max_loops, int) or
            not 3 <= max_loops <= 4000000):
        raise ValueError('max_loops debe estar entre 3 y 4000000')
    if not isinstance(uv_name, str) or not uv_name.strip():
        raise ValueError('uv_name debe ser texto no vacío')
    if (isinstance(uv_margin, bool) or not isinstance(uv_margin, (int, float)) or
            not math.isfinite(uv_margin) or not 0 <= uv_margin <= 0.5):
        raise ValueError('uv_margin debe estar entre 0 y 0.5')
    profile_vertices = source.get('sweep_profile_vertices')
    parameter_name = source.get('sweep_parameter_attribute')
    parameter_domain = source.get('sweep_parameter_domain')
    closed_profile = source.get('sweep_closed_profile')
    cap_start, cap_end = source.get('sweep_cap_start'), source.get('sweep_cap_end')
    if (not isinstance(profile_vertices, int) or isinstance(profile_vertices, bool) or
            profile_vertices < (3 if closed_profile else 2) or
            parameter_name != 'asset_sweep_parameter' or
            parameter_domain != 'normalized_control_point_span' or
            not isinstance(closed_profile, bool) or
            not isinstance(cap_start, bool) or not isinstance(cap_end, bool)):
        raise ValueError('source no contiene metadatos de sweep compatibles')
    if (source.data.shape_keys is not None or source.vertex_groups or source.modifiers or
            len(source.data.uv_layers) or len(source.data.materials) > 1):
        raise ValueError('resample_sweep requiere sweep pre-rig sin UV, grupos, shape keys, modifiers ni materiales múltiples')
    if any(polygon.material_index != 0 for polygon in source.data.polygons):
        raise ValueError('resample_sweep solo conserva una asignación de material uniforme')
    target_vertices = (longitudinal_segments + 1) * profile_vertices
    if target_vertices > max_vertices:
        raise ValueError('resample_sweep excede max_vertices: {} > {}'.format(
            target_vertices, max_vertices))
    profile_edges = profile_vertices if closed_profile else profile_vertices - 1
    cap_count = int(cap_start) + int(cap_end)
    target_faces = longitudinal_segments * profile_edges + cap_count
    target_loops = longitudinal_segments * profile_edges * 4 + cap_count * profile_vertices
    if target_faces > max_faces:
        raise ValueError('resample_sweep excede max_faces: {} > {}'.format(
            target_faces, max_faces))
    if target_loops > max_loops:
        raise ValueError('resample_sweep excede max_loops: {} > {}'.format(
            target_loops, max_loops))
    attribute = source.data.attributes.get(parameter_name)
    if (attribute is None or attribute.domain != 'POINT' or
            attribute.data_type != 'FLOAT' or
            len(source.data.vertices) % profile_vertices):
        raise ValueError('source requiere atributo longitudinal FLOAT/POINT y anillos completos')
    ring_count = len(source.data.vertices) // profile_vertices
    if ring_count < 2 or len(attribute.data) != len(source.data.vertices):
        raise ValueError('source tiene una cantidad inválida de anillos/parámetros')
    source_parameters = []
    for ring in range(ring_count):
        ring_values = [attribute.data[ring * profile_vertices + index].value
                       for index in range(profile_vertices)]
        if any(not math.isfinite(value) for value in ring_values) or max(ring_values) - min(ring_values) > 1e-6:
            raise ValueError('cada anillo debe tener un parámetro longitudinal finito y uniforme')
        source_parameters.append(sum(ring_values) / profile_vertices)
    if (abs(source_parameters[0]) > 1e-6 or abs(source_parameters[-1] - 1.0) > 1e-6 or
            any(first >= second for first, second in zip(source_parameters, source_parameters[1:]))):
        raise ValueError('los parámetros de anillo deben crecer estrictamente de 0 a 1')
    if len(source.data.polygons) != (
            (ring_count - 1) * (profile_vertices if closed_profile else profile_vertices - 1) +
            int(cap_start) + int(cap_end)):
        raise ValueError('source ya no tiene la topología regular de su sweep original')

    sections = []
    for target_index in range(longitudinal_segments + 1):
        parameter = target_index / longitudinal_segments
        upper = bisect.bisect_right(source_parameters, parameter)
        lower = min(max(upper - 1, 0), ring_count - 2)
        span = source_parameters[lower + 1] - source_parameters[lower]
        factor = min(1.0, max(0.0, (parameter - source_parameters[lower]) / span))
        sections.append([
            tuple(source.data.vertices[lower * profile_vertices + profile_index].co[axis] * (1-factor) +
                  source.data.vertices[(lower + 1) * profile_vertices + profile_index].co[axis] * factor
                  for axis in range(3))
            for profile_index in range(profile_vertices)
        ])
    result = loft(name, sections, closed_profile=closed_profile)
    try:
        _cap_sweep_mesh(result, profile_vertices, cap_start, cap_end)
        for material in source.data.materials:
            result.data.materials.append(material)
        world = source.matrix_world.copy()
        result.parent = source.parent
        result.parent_type = source.parent_type
        result.parent_bone = source.parent_bone
        result.parent_vertices = source.parent_vertices
        result.matrix_parent_inverse = source.matrix_parent_inverse.copy()
        result.matrix_world = world
        result_attribute = result.data.attributes.new(
            name=parameter_name, type='FLOAT', domain='POINT')
        for ring, parameter in enumerate(index / longitudinal_segments
                                         for index in range(longitudinal_segments + 1)):
            for vertex_index in range(ring * profile_vertices,
                                      (ring + 1) * profile_vertices):
                result_attribute.data[vertex_index].value = parameter
        result['sweep_parameter_attribute'] = parameter_name
        result['sweep_parameter_domain'] = parameter_domain
        result['sweep_profile_vertices'] = profile_vertices
        result['sweep_closed_profile'] = closed_profile
        result['sweep_cap_start'] = cap_start
        result['sweep_cap_end'] = cap_end
        result['sweep_resampled_from'] = source.name
        from organic import mesh_geometry_sha256
        result['sweep_retopology_report'] = {
            'source_sections': ring_count,
            'target_sections': longitudinal_segments + 1,
            'source_vertices': len(source.data.vertices),
            'target_vertices': len(result.data.vertices),
            'target_faces': len(result.data.polygons),
            'target_loops': sum(len(polygon.vertices) for polygon in result.data.polygons),
            'face_budget': max_faces,
            'loop_budget': max_loops,
            'uvs_transferred': False,
            'uvs_regenerated': True,
            'uv_name': uv_name,
            'uv_margin': float(uv_margin),
            'weights_transferred': False,
            'mesh_quality': _triangle_quality_metrics(result.data),
            'geometry_sha256': mesh_geometry_sha256(result.data),
        }
        from geometry import smart_uv_unwrap
        smart_uv_unwrap(result, uv_name=uv_name, island_margin=uv_margin)
        return result
    except Exception:
        bpy.data.objects.remove(result, do_unlink=True)
        if result.data.users == 0:
            bpy.data.meshes.remove(result.data)
        raise
