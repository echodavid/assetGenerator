"""Superficies abiertas construidas a partir de secciones editables."""
import math
import bpy


def loft(name, sections, closed_profile=False):
    """Une secciones con igual número de puntos y devuelve una malla abierta.

    Las secciones deben mantener orden y orientación coherentes. No crea tapas;
    closed_profile cierra cada sección, útil para cuerpos tubulares controlados.
    """
    if not isinstance(name, str) or not name or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    sections = [list(section) for section in sections]
    if len(sections) < 2 or not sections or len(sections[0]) < (3 if closed_profile else 2):
        raise ValueError('se requieren dos secciones con suficientes puntos')
    count = len(sections[0])
    if any(len(section) != count for section in sections):
        raise ValueError('todas las secciones deben tener igual número de puntos')
    def valid(x):
        return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x)
    if any(len(p) != 3 or any(not valid(v) for v in p) for section in sections for p in section):
        raise ValueError('cada punto debe tener tres coordenadas finitas')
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


def revolve(name, profile, segments=32, cap_start=False, cap_end=False):
    """Revoluciona perfiles (radio, altura) alrededor de Z.

    Los radios deben ser positivos; las tapas son opcionales y planas. Devuelve
    una malla con anillos regulares, apropiada para vasos, pantallas y cuerpos.
    """
    if isinstance(segments, bool) or not isinstance(segments, int) or not 3 <= segments <= 512:
        raise ValueError('segments debe ser un entero entre 3 y 512')
    profile = list(profile)
    if len(profile) < 2:
        raise ValueError('profile requiere al menos dos puntos')
    for point in profile:
        if (len(point) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in point) or point[0] <= 0):
            raise ValueError('cada punto requiere radio positivo y altura finita')
    if any(a == b for a, b in zip(profile, profile[1:])):
        raise ValueError('los puntos consecutivos deben ser distintos')
    sections = [[(r * math.cos(2 * math.pi * j / segments),
                  r * math.sin(2 * math.pi * j / segments), z)
                 for j in range(segments)] for r, z in profile]
    obj = loft(name, sections, closed_profile=True)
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


def sweep(name, points, profile, scales=None, closed_profile=True, subdivisions=1):
    """Barre un perfil 2D por una polilínea 3D con marcos transportados.

    `profile` contiene pares (x,y), `scales` un factor positivo por punto.
    El perfil queda abierto por sus extremos longitudinales. Evita cambios de
    dirección de 180 grados, que no tienen una orientación única.
    `subdivisions` interpola la trayectoria mediante Catmull-Rom; puede
    sobresalir entre puntos en curvas abruptas.
    """
    from mathutils import Vector
    points = [tuple(point) for point in points]
    profile = [tuple(point) for point in profile]
    if len(points) < 2 or len(profile) < (3 if closed_profile else 2):
        raise ValueError('se requieren dos puntos y un perfil suficiente')
    def finite(value):
        return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)
    if any(len(p) != 3 or any(not finite(v) for v in p) for p in points):
        raise ValueError('cada punto debe contener tres valores finitos')
    if any(len(p) != 2 or any(not finite(v) for v in p) for p in profile):
        raise ValueError('cada punto del perfil debe contener dos valores finitos')
    if scales is None:
        scales = [1.0] * len(points)
    else:
        scales = list(scales)
    if len(scales) != len(points) or any(not finite(v) or v <= 0 for v in scales):
        raise ValueError('scales requiere un valor positivo por punto')
    if isinstance(subdivisions, bool) or not isinstance(subdivisions, int) or not 1 <= subdivisions <= 32:
        raise ValueError('subdivisions debe estar entre 1 y 32')
    if subdivisions > 1:
        original = [Vector(p) for p in points]
        raw_directions = []
        for start, end in zip(original, original[1:]):
            delta = end - start
            if delta.length < 1e-8:
                raise ValueError('los puntos consecutivos deben ser distintos')
            raw_directions.append(delta.normalized())
        if any(a.dot(b) < -0.9999 for a, b in zip(raw_directions, raw_directions[1:])):
            raise ValueError('el recorrido no puede dar un giro de 180 grados')
        sampled, sampled_scales = [], []
        for i in range(len(original) - 1):
            a = original[max(0, i-1)]
            b, c = original[i], original[i+1]
            d = original[min(len(original)-1, i+2)]
            for step in range(subdivisions):
                t = step / subdivisions
                t2, t3 = t*t, t*t*t
                sampled.append(tuple(0.5 * ((2*b) + (-a+c)*t + (2*a-5*b+4*c-d)*t2 + (-a+3*b-3*c+d)*t3)))
                sampled_scales.append(scales[i]*(1-t) + scales[i+1]*t)
        sampled.append(tuple(original[-1]))
        sampled_scales.append(scales[-1])
        points, scales = sampled, sampled_scales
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
        if i:
            normal = tangents[i-1].rotation_difference(tangent) @ normal
            normal = (normal - tangent * normal.dot(tangent)).normalized()
        binormal = tangent.cross(normal).normalized()
        sections.append([tuple(center + scale * (x * normal + y * binormal)) for x, y in profile])
    return loft(name, sections, closed_profile=closed_profile)
