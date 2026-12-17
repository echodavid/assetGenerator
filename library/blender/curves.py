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
    data.use_fill_caps = bool(caps)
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
    curve = tube(name, points, radii, resolution, sides, smooth, caps)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(curve.evaluated_get(depsgraph), depsgraph=depsgraph)
    # La conversión de curvas puede duplicar vértices en las tapas. Soldar
    # únicamente coincidencias numéricas mantiene conectadas esas caras.
    import bmesh
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()
    obj = bpy.data.objects.new(name + '_mesh', mesh)
    bpy.context.collection.objects.link(obj)
    bpy.data.objects.remove(curve, do_unlink=True)
    obj.name = name
    return obj
