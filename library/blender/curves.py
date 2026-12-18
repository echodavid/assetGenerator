"""Trayectorias tubulares editables para componentes orgánicos y rígidos."""
import math
import bpy


def tube(name, points, radii, resolution=12, sides=8, smooth=True, caps=True):
    """Crea una curva 3D tubular con radio por punto, editable en Blender.

    points son coordenadas locales; radii son radios absolutos positivos.
    El objeto CURVE debe convertirse a malla antes de exportarlo si el pipeline
    de destino no convierte curvas automáticamente.
    """
    if not isinstance(name, str) or not name or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if not isinstance(smooth, bool) or not isinstance(caps, bool):
        raise ValueError('smooth y caps deben ser booleanos')
    points, radii = list(points), list(radii)
    if len(points) < 2 or len(points) != len(radii):
        raise ValueError('points y radii requieren al menos dos valores correspondientes')
    def valid(x):
        return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x)
    if any(len(p) != 3 or any(not valid(v) for v in p) for p in points):
        raise ValueError('cada punto debe tener tres coordenadas finitas')
    if any(not valid(r) or r <= 0 for r in radii):
        raise ValueError('los radios deben ser positivos y finitos')
    if any(sum((a-b)**2 for a,b in zip(p,q)) < 1e-20 for p,q in zip(points, points[1:])):
        raise ValueError('los puntos consecutivos deben ser distintos')
    if isinstance(resolution, bool) or not isinstance(resolution, int) or not 1 <= resolution <= 128:
        raise ValueError('resolution debe estar entre 1 y 128')
    if isinstance(sides, bool) or not isinstance(sides, int) or not 3 <= sides <= 128:
        raise ValueError('sides debe estar entre 3 y 128')
    data = bpy.data.curves.new(name + 'Curve', 'CURVE')
    data.dimensions = '3D'
    data.resolution_u = resolution
    data.bevel_depth = 1.0
    data.bevel_resolution = max(0, (sides - 4 + 3) // 4)
    data.use_fill_caps = caps
    spline = data.splines.new('BEZIER' if smooth else 'POLY')
    if smooth:
        spline.bezier_points.add(len(points) - 1)
        for bp, p, radius in zip(spline.bezier_points, points, radii):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = 'AUTO'
            bp.radius = radius
    else:
        spline.points.add(len(points) - 1)
        for bp, p, radius in zip(spline.points, points, radii):
            bp.co = (*p, 1)
            bp.radius = radius
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def tube_mesh(name, points, radii, resolution=12, sides=8, smooth=True, caps=True):
    """Construye el tubo y convierte su geometría evaluada a una malla exportable."""
    points, radii = list(points), list(radii)
    curve = tube(name, points, radii, resolution, sides, smooth, caps)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(curve.evaluated_get(depsgraph), depsgraph=depsgraph)
    # La conversión de curvas puede duplicar vértices en las tapas. Soldar
    # únicamente coincidencias numéricas mantiene conectadas esas caras.
    import bmesh
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        # Acotar por el radio menor evita colapsar tubos pequeños; escalar con
        # el tamaño de la curva permite soldar los duplicados de conversión.
        extent = max(max(p[i] for p in points) - min(p[i] for p in points)
                     for i in range(3))
        tolerance = min(max(extent, max(radii)) * 1e-7, min(radii) * 1e-5)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=tolerance)
        if caps:
            # Curve bevel conversion may leave one or more open boundary loops
            # at the ends even when use_fill_caps was requested. Fill those
            # loops on the converted topology instead of assuming the curve
            # evaluator emitted shared cap vertices.
            boundary_edges = [edge for edge in bm.edges if edge.is_boundary]
            if boundary_edges:
                bmesh.ops.holes_fill(bm, edges=boundary_edges, sides=0)
        if bm.faces:
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        if caps:
            remaining_boundary_edges = [edge for edge in bm.edges if edge.is_boundary]
            nonmanifold_edges = [edge for edge in bm.edges if not edge.is_manifold]
            if remaining_boundary_edges or nonmanifold_edges:
                raise ValueError('tube_mesh no pudo cerrar una superficie manifold; revisa radios, curvas o autointersecciones')
            signed_volume = bm.calc_volume(signed=True)
            if not math.isfinite(signed_volume) or abs(signed_volume) <= max(extent, max(radii)) ** 3 * 1e-12:
                raise ValueError('tube_mesh produjo volumen degenerado')
            if signed_volume < 0:
                bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        mesh.update()
    except Exception:
        bm.free()
        bm = None
        bpy.data.meshes.remove(mesh)
        bpy.data.objects.remove(curve, do_unlink=True)
        raise
    finally:
        if bm is not None:
            bm.free()
    obj = bpy.data.objects.new(name + '_mesh', mesh)
    bpy.context.collection.objects.link(obj)
    bpy.data.objects.remove(curve, do_unlink=True)
    obj.name = name
    return obj
