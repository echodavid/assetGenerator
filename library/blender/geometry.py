"""Primitivas editables para scripts Blender (unidades locales, origen explícito)."""
import math
import bpy


def _positive(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(label + ' debe ser positivo y finito')


def _count(value, label, minimum=3, maximum=512):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError('{} debe ser un entero entre {} y {}'.format(label, minimum, maximum))


def _location(location):
    if len(location) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in location):
        raise ValueError('location debe contener tres números finitos')


def _unique(name):
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if bpy.data.objects.get(name) is not None:
        raise ValueError('Ya existe un objeto con nombre: ' + name)


def _segments_intersect(a, b, c, d, area_tolerance, linear_tolerance):
    def cross(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def on_segment(p, q, r):
        return (min(p[0], r[0]) - linear_tolerance <= q[0] <= max(p[0], r[0]) + linear_tolerance and
                min(p[1], r[1]) - linear_tolerance <= q[1] <= max(p[1], r[1]) + linear_tolerance)

    ab_c, ab_d = cross(a, b, c), cross(a, b, d)
    cd_a, cd_b = cross(c, d, a), cross(c, d, b)
    if ((ab_c > area_tolerance and ab_d < -area_tolerance or ab_c < -area_tolerance and ab_d > area_tolerance) and
            (cd_a > area_tolerance and cd_b < -area_tolerance or cd_a < -area_tolerance and cd_b > area_tolerance)):
        return True
    return ((abs(ab_c) <= area_tolerance and on_segment(a, c, b)) or
            (abs(ab_d) <= area_tolerance and on_segment(a, d, b)) or
            (abs(cd_a) <= area_tolerance and on_segment(c, a, d)) or
            (abs(cd_b) <= area_tolerance and on_segment(c, b, d)))


def _validated_polygon_outline(outline, label='outline'):
    """Return a simple, nondegenerate 2D polygon with counterclockwise winding."""
    try:
        points = [tuple(point) for point in outline]
    except (TypeError, ValueError):
        raise ValueError(label + ' debe ser una secuencia de puntos 2D')
    if len(points) < 3 or any(len(point) != 2 for point in points):
        raise ValueError(label + ' requiere al menos tres puntos 2D')
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
           for point in points for value in point):
        raise ValueError(label + ' requiere coordenadas finitas')
    scale = max(max(point[0] for point in points) - min(point[0] for point in points),
                max(point[1] for point in points) - min(point[1] for point in points), 1e-12)
    linear_tolerance = max(1e-12 * scale, 1e-15)
    area_tolerance = max(1e-12 * scale * scale, 1e-30)
    for index, point in enumerate(points):
        following = points[(index + 1) % len(points)]
        if math.dist(point, following) <= linear_tolerance:
            raise ValueError(label + ' contiene una arista de longitud cero')
        if any(math.dist(point, other) <= linear_tolerance for other in points[:index]):
            raise ValueError(label + ' no puede repetir vértices')
    count = len(points)
    for first_index in range(count):
        a, b = points[first_index], points[(first_index + 1) % count]
        for second_index in range(first_index + 1, count):
            if (second_index + 1) % count == first_index or (first_index + 1) % count == second_index:
                continue
            c, d = points[second_index], points[(second_index + 1) % count]
            if _segments_intersect(a, b, c, d, area_tolerance, linear_tolerance):
                raise ValueError(label + ' se auto-intersecta o se toca')
    origin_u, origin_v = points[0]
    area = sum((points[index][0] - origin_u) *
               (points[(index + 1) % count][1] - origin_v) -
               (points[(index + 1) % count][0] - origin_u) *
               (points[index][1] - origin_v) for index in range(count)) / 2
    if abs(area) <= area_tolerance:
        raise ValueError(label + ' tiene área nula')
    if area < 0:
        points.reverse()
    return points


def _bevel(obj, width, segments=2):
    if isinstance(width, bool) or not isinstance(width, (int, float)) or not math.isfinite(width) or width < 0:
        raise ValueError('bevel debe ser finito y no negativo')
    if width:
        modifier = obj.modifiers.new('Bevel', 'BEVEL')
        modifier.width = width
        modifier.segments = segments
    return obj


def box(name, dimensions, location=(0, 0, 0), bevel=0):
    """Caja centrada. Aplica escala a la malla para que dimensiones sean reales."""
    _unique(name)
    if len(dimensions) != 3:
        raise ValueError('dimensions requiere tres valores positivos')
    for value in dimensions:
        _positive(value, 'Cada dimensión')
    _location(location)
    if isinstance(bevel, bool) or not isinstance(bevel, (int, float)) or not math.isfinite(bevel) or bevel < 0:
        raise ValueError('bevel debe ser finito y no negativo')
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        modifier = obj.modifiers.new('Bevel', 'BEVEL')
        modifier.width = min(bevel, min(dimensions) / 2)
        modifier.segments = 2
    return obj


def rounded_box(name, dimensions, radius=0.08, segments=3, location=(0, 0, 0)):
    """Caja con bisel no destructivo, útil para props y módulos estilizados."""
    _positive(radius, 'radius')
    _count(segments, 'segments', 1, 32)
    obj = box(name, dimensions, location)
    modifier = obj.modifiers.new('RoundedEdges', 'BEVEL')
    modifier.width = min(radius, min(dimensions) / 2)
    modifier.segments = segments
    return obj


def cylinder(name, radius=1.0, depth=2.0, vertices=32, location=(0, 0, 0), rotation=(0, 0, 0), bevel=0):
    """Cilindro centrado en el origen local y alineado inicialmente con Z."""
    _unique(name); _positive(radius, 'radius'); _positive(depth, 'depth'); _count(vertices, 'vertices')
    _location(location)
    if len(rotation) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in rotation):
        raise ValueError('rotation debe contener tres ángulos finitos')
    if isinstance(bevel, bool) or not isinstance(bevel, (int, float)) or not math.isfinite(bevel) or bevel < 0:
        raise ValueError('bevel debe ser finito y no negativo')
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation)
    obj = bpy.context.object; obj.name = name
    return _bevel(obj, min(bevel, radius, depth / 2) if bevel else 0)


def cone(name, radius=1.0, depth=2.0, vertices=32, radius_top=0.0, location=(0, 0, 0)):
    """Cono truncado o cono (radius_top=0), con eje local Z."""
    _unique(name); _positive(radius, 'radius'); _positive(depth, 'depth'); _count(vertices, 'vertices')
    if isinstance(radius_top, bool) or not isinstance(radius_top, (int, float)) or not math.isfinite(radius_top) or radius_top < 0:
        raise ValueError('radius_top debe ser finito y no negativo')
    _location(location)
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius, radius2=radius_top, depth=depth, location=location)
    obj = bpy.context.object; obj.name = name
    return obj


def sphere(name, radius=1.0, segments=32, rings=16, location=(0, 0, 0)):
    """Esfera UV de baja/media resolución."""
    _unique(name); _positive(radius, 'radius'); _count(segments, 'segments', 3, 512); _count(rings, 'rings', 2, 256); _location(location)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=radius, location=location)
    obj = bpy.context.object
    obj.name = name
    return obj


def torus(name, major_radius=1.0, minor_radius=0.25, major_segments=48, minor_segments=12, location=(0, 0, 0)):
    """Toro centrado y situado en el plano XY; radios de la superficie."""
    _unique(name); _positive(major_radius, 'major_radius'); _positive(minor_radius, 'minor_radius')
    _count(major_segments, 'major_segments'); _count(minor_segments, 'minor_segments')
    if minor_radius >= major_radius:
        raise ValueError('minor_radius debe ser menor que major_radius')
    _location(location)
    bpy.ops.mesh.primitive_torus_add(major_segments=major_segments, minor_segments=minor_segments,
                                    major_radius=major_radius, minor_radius=minor_radius, location=location)
    obj = bpy.context.object
    obj.name = name
    return obj


def wedge(name, width=1.0, depth=1.0, height=1.0, location=(0, 0, 0)):
    """Prisma triangular con base apoyada en Z=0 y rampa ascendente sobre X."""
    _unique(name)
    for value, label in ((width, 'width'), (depth, 'depth'), (height, 'height')):
        _positive(value, label)
    _location(location)
    x, y = width / 2, depth / 2
    verts = [(-x, -y, 0), (x, -y, 0), (x, -y, height),
             (-x, y, 0), (x, y, 0), (x, y, height)]
    faces = [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (0, 2, 5, 3)]
    mesh = bpy.data.meshes.new(name + 'Mesh'); mesh.from_pydata(verts, [], faces); mesh.update()
    obj = bpy.data.objects.new(name, mesh); bpy.context.collection.objects.link(obj); obj.location = location
    return obj


def extruded_polygon(name, outline, depth, axis='Z', location=(0, 0, 0)):
    """Extruye un perfil 2D simple y cóncavo a lo largo de X, Y o Z.

    `outline` es una secuencia de puntos (u,v), sin repetir el punto final;
    la extrusión empieza en coordenada local cero y avanza `depth`. Rechaza
    perfiles auto-intersectados o con puntos degenerados. Devuelve un mesh.
    """
    _unique(name)
    _positive(depth, 'depth')
    _location(location)
    if axis not in ('X', 'Y', 'Z'):
        raise ValueError("axis debe ser 'X', 'Y' o 'Z'")
    points = _validated_polygon_outline(outline)
    count = len(points)

    def map_point(point, offset):
        u, v = point
        if axis == 'X':
            return (offset, u, v)
        if axis == 'Y':
            return (v, offset, u)
        return (u, v, offset)

    vertices = [map_point(point, 0) for point in points]
    vertices += [map_point(point, depth) for point in points]
    faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    faces += [(i, (i + 1) % count, (i + 1) % count + count, i + count)
              for i in range(count)]
    mesh = bpy.data.meshes.new(name + 'Mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    return obj


def smart_uv_unwrap(obj, uv_name='UVMap', angle_limit_degrees=66.0,
                    island_margin=0.02):
    """Create or replace an active UV map with Blender Smart UV Project.

    The operation is deterministic for fixed geometry and Blender version.
    It preserves object selection and active-object state, but only runs in
    Object Mode. Returns the resulting UV layer after checking finite,
    non-zero face UV areas. The unwrap is a packing aid, not a semantic atlas.
    """
    if not isinstance(obj, bpy.types.Object) or obj.type != 'MESH':
        raise ValueError('obj debe ser un objeto Mesh de Blender')
    if not isinstance(uv_name, str) or not uv_name.strip():
        raise ValueError('uv_name debe ser texto no vacío')
    if (isinstance(angle_limit_degrees, bool) or
            not isinstance(angle_limit_degrees, (int, float)) or
            not math.isfinite(angle_limit_degrees) or not 1 <= angle_limit_degrees <= 89):
        raise ValueError('angle_limit_degrees debe estar entre 1 y 89')
    if (isinstance(island_margin, bool) or not isinstance(island_margin, (int, float)) or
            not math.isfinite(island_margin) or not 0 <= island_margin <= 0.5):
        raise ValueError('island_margin debe estar entre 0 y 0.5')
    if bpy.context.mode != 'OBJECT':
        raise ValueError('smart_uv_unwrap requiere Object Mode')
    if obj.name not in bpy.context.view_layer.objects:
        raise ValueError('obj debe estar enlazado a la vista activa')
    if not len(obj.data.polygons):
        raise ValueError('obj debe tener al menos una cara')

    selected = list(bpy.context.selected_objects)
    active = bpy.context.view_layer.objects.active
    layer = obj.data.uv_layers.get(uv_name) or obj.data.uv_layers.new(name=uv_name)
    obj.data.uv_layers.active = layer
    try:
        for current in selected:
            current.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(angle_limit_degrees),
                                 island_margin=island_margin)
        bpy.ops.object.mode_set(mode='OBJECT')
    finally:
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        obj.select_set(False)
        for current in selected:
            if current.name in bpy.context.view_layer.objects:
                current.select_set(True)
        if active and active.name in bpy.context.view_layer.objects:
            bpy.context.view_layer.objects.active = active

    # Re-resolve after Edit Mode: Blender may replace the RNA UV-layer wrapper
    # while the mesh is edited, leaving the original Python reference stale.
    layer = obj.data.uv_layers.get(uv_name)
    if layer is None or not layer.data:
        raise RuntimeError('Smart UV Project no creó coordenadas')
    for polygon in obj.data.polygons:
        coords = [layer.data[index].uv for index in polygon.loop_indices]
        area2 = sum(coords[i].x * coords[(i + 1) % len(coords)].y -
                    coords[(i + 1) % len(coords)].x * coords[i].y
                    for i in range(len(coords)))
        if not math.isfinite(area2) or abs(area2) <= 1e-12:
            raise RuntimeError('Smart UV Project produjo una cara sin área UV: {}'.format(polygon.index))
    return layer


def material(name, color, roughness=0.6, metallic=0):
    """Material Principled básico y reutilizable por nombre."""
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if len(color) != 4 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not 0 <= x <= 1 for x in color):
        raise ValueError('color debe ser RGBA entre 0 y 1')
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not 0 <= x <= 1 for x in (roughness, metallic)):
        raise ValueError('roughness y metallic deben estar entre 0 y 1')
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = color
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    mat.diffuse_color = color
    return mat
