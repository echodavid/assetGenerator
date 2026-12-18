"""Proxies de colisión simples y editables para piezas rígidas."""
import math

import bpy


def box_collider_from_mesh(name, source, padding=0.0, min_thickness=0.02):
    """Crea una caja cerrada que sigue el transform de una malla rígida.

    Los bounds se calculan sobre la geometría evaluada en espacio local del
    objeto fuente. El collider se parenta a la fuente, por lo que sigue sus
    transforms rígidos; no copia deformaciones de Armature/shape keys.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name debe ser texto no vacío')
    if not isinstance(source, bpy.types.Object) or source.type != 'MESH':
        raise ValueError('source debe ser una malla Blender')
    if bpy.context.scene.objects.get(source.name) is not source:
        raise ValueError('source debe pertenecer a la escena activa')
    if bpy.data.objects.get(name) is not None:
        raise ValueError('Ya existe un objeto con nombre ' + name)
    if source.data.shape_keys is not None:
        raise ValueError('El proxy AABB no representa deformaciones por shape keys')
    if any(modifier.type == 'ARMATURE' for modifier in source.modifiers):
        raise ValueError('El proxy AABB solo admite fuentes rígidas sin Armature Modifier')
    for label, value, allow_zero in (
            ('padding', padding, True), ('min_thickness', min_thickness, False)):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or value < 0 or (not allow_zero and value <= 0)):
            raise ValueError('{} debe ser finito y {}'.format(
                label, 'no negativo' if allow_zero else 'positivo'))

    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = source.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        if not mesh.vertices or not mesh.polygons:
            raise ValueError('source no tiene geometría de superficie evaluada')
        coordinates = [vertex.co.copy() for vertex in mesh.vertices]
        if any(not all(math.isfinite(component) for component in point) for point in coordinates):
            raise ValueError('source contiene vértices no finitos')
        lower = [min(point[axis] for point in coordinates) for axis in range(3)]
        upper = [max(point[axis] for point in coordinates) for axis in range(3)]
    finally:
        evaluated.to_mesh_clear()

    center = [(lower[axis] + upper[axis]) * 0.5 for axis in range(3)]
    half = [max((upper[axis] - lower[axis]) * 0.5 + padding,
                min_thickness * 0.5) for axis in range(3)]
    x0, x1 = center[0] - half[0], center[0] + half[0]
    y0, y1 = center[1] - half[1], center[1] + half[1]
    z0, z1 = center[2] - half[2], center[2] + half[2]
    vertices = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh_data = bpy.data.meshes.new(name + ' Mesh')
    mesh_data.from_pydata(vertices, [], faces)
    mesh_data.update(calc_edges=True)
    collider = bpy.data.objects.new(name, mesh_data)
    collection = source.users_collection[0] if source.users_collection else bpy.context.collection
    collection.objects.link(collider)
    collider.parent = source
    collider['roblox_collider'] = True
    collider['collision_source'] = source.name
    collider['collision_proxy'] = 'rigid_local_aabb'
    collider['collision_padding'] = float(padding)
    collider['collision_min_thickness'] = float(min_thickness)
    return collider
