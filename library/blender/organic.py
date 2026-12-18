"""Operaciones orgánicas opcionales para superficies estáticas."""
import math
import json
import hashlib
import struct
import bpy
import bmesh

MAX_VOXEL_UNION_CELLS = 12_000_000


def mesh_geometry_sha256(mesh):
    """Hash mesh coordinates and polygon connectivity deterministically."""
    digest = hashlib.sha256()
    digest.update(struct.pack('<QQ', len(mesh.vertices), len(mesh.polygons)))
    for vertex in mesh.vertices:
        digest.update(struct.pack('<3d', *(float(value) for value in vertex.co)))
    for polygon in mesh.polygons:
        digest.update(struct.pack('<Q', len(polygon.vertices)))
        for index in polygon.vertices:
            digest.update(struct.pack('<Q', int(index)))
    return digest.hexdigest()


def voxel_union(name, objects, voxel_size=0.04, max_cells=3000000):
    """Fusiona copias de mallas en espacio mundial mediante voxel remesh.

    Conserva objetos originales; devuelve una nueva malla sin materiales ni UV.
    Usa mallas evaluadas (incluidos modificadores geométricos) en coordenadas
    mundiales. Rechaza datos de deformación y no garantiza topología apropiada
    para rigging. Limita la cuadrícula mediante bounds evaluados y un cap duro.
    """
    objects = list(objects)
    if not isinstance(name, str) or not name or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if (not objects or any(not isinstance(obj, bpy.types.Object) or obj.type != 'MESH'
                           for obj in objects) or
            len({obj.as_pointer() for obj in objects}) != len(objects)):
        raise ValueError('objects requiere mallas Blender')
    if any(bpy.context.scene.objects.get(obj.name) is not obj for obj in objects):
        raise ValueError('todas las fuentes deben pertenecer a la escena activa')
    for source in objects:
        if source.data.shape_keys is not None or source.vertex_groups:
            raise ValueError('voxel_union no conserva shape keys ni grupos de vértices: ' + source.name)
        if any(modifier.type == 'ARMATURE' for modifier in source.modifiers):
            raise ValueError('voxel_union no acepta Armature Modifier: ' + source.name)
    if isinstance(voxel_size, bool) or not isinstance(voxel_size, (int,float)) or not math.isfinite(voxel_size) or voxel_size <= 0:
        raise ValueError('voxel_size debe ser positivo y finito')
    if (isinstance(max_cells, bool) or not isinstance(max_cells, int) or
            not 1 <= max_cells <= MAX_VOXEL_UNION_CELLS):
        raise ValueError('max_cells debe estar entre 1 y {}'.format(MAX_VOXEL_UNION_CELLS))
    bpy.context.view_layer.update()
    from mathutils import Vector
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners, source_records = [], []
    for source in objects:
        evaluated = source.evaluated_get(depsgraph)
        evaluated_mesh = evaluated.to_mesh()
        try:
            if not evaluated_mesh.vertices or not evaluated_mesh.polygons:
                raise ValueError('La fuente no tiene superficie evaluada: ' + source.name)
            world_matrix = evaluated.matrix_world.copy()
            corners.extend(world_matrix @ vertex.co for vertex in evaluated_mesh.vertices)
            source_records.append({
                'object': source.name,
                'mesh': source.data.name,
                'evaluated_vertices': len(evaluated_mesh.vertices),
                'evaluated_polygons': len(evaluated_mesh.polygons),
                'world_matrix': [float(value) for row in world_matrix for value in row],
                'modifiers': [{'name': modifier.name, 'type': modifier.type,
                               'show_viewport': bool(modifier.show_viewport)}
                              for modifier in source.modifiers],
            })
        finally:
            evaluated.to_mesh_clear()
    spans = [max(point[axis] for point in corners) - min(point[axis] for point in corners)
             for axis in range(3)]
    bounds_min = [min(point[axis] for point in corners) for axis in range(3)]
    bounds_max = [max(point[axis] for point in corners) for axis in range(3)]
    cells = math.prod(max(1, math.ceil(span / voxel_size) + 4) for span in spans)
    if cells > max_cells:
        raise ValueError('La cuadrícula estimada excede max_cells: {} > {}'.format(cells, max_cells))
    bm = bmesh.new()
    mesh = None
    obj = None
    try:
        for source in objects:
            evaluated = source.evaluated_get(depsgraph)
            evaluated_mesh = evaluated.to_mesh()
            before = set(bm.verts)
            try:
                bm.from_mesh(evaluated_mesh)
                world_matrix = evaluated.matrix_world.copy()
                for vert in bm.verts:
                    if vert not in before:
                        vert.co = world_matrix @ vert.co
            finally:
                evaluated.to_mesh_clear()
        mesh = bpy.data.meshes.new(name + 'Mesh')
        bm.to_mesh(mesh)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        mesh.remesh_voxel_size = voxel_size
        previous_active = bpy.context.view_layer.objects.active
        selected = list(bpy.context.selected_objects)
        try:
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.voxel_remesh()
        finally:
            bpy.ops.object.select_all(action='DESELECT')
            for item in selected:
                if item.name in bpy.context.view_layer.objects:
                    item.select_set(True)
            bpy.context.view_layer.objects.active = previous_active
        quality_bm = bmesh.new()
        try:
            quality_bm.from_mesh(obj.data)
            quality_bm.verts.ensure_lookup_table()
            quality_bm.edges.ensure_lookup_table()
            quality_bm.faces.ensure_lookup_table()
            if quality_bm.faces and all(edge.is_manifold for edge in quality_bm.edges):
                bmesh.ops.recalc_face_normals(quality_bm, faces=list(quality_bm.faces))
                quality_bm.normal_update()
            boundary_edges = sum(edge.is_boundary for edge in quality_bm.edges)
            nonmanifold_edges = sum(not edge.is_manifold for edge in quality_bm.edges)
            wire_edges = sum(not edge.link_faces for edge in quality_bm.edges)
            loose_vertices = sum(not vertex.link_edges for vertex in quality_bm.verts)
            diagonal = math.sqrt(sum(span * span for span in spans))
            volume_tolerance = max(diagonal ** 3 * 1e-12, 1e-30)
            area_tolerance = max(diagonal ** 2 * 1e-14, 1e-30)
            nonfinite_vertices = sum(not all(math.isfinite(value) for value in vertex.co)
                                     for vertex in quality_bm.verts)
            degenerate_faces = sum(
                all(math.isfinite(value) for vertex in face.verts for value in vertex.co) and
                face.calc_area() <= area_tolerance for face in quality_bm.faces)
            unvisited_faces = set(quality_bm.faces)
            connected_shells = 0
            while unvisited_faces:
                connected_shells += 1
                pending = [unvisited_faces.pop()]
                while pending:
                    for edge in pending.pop().edges:
                        for neighbor in edge.link_faces:
                            if neighbor in unvisited_faces:
                                unvisited_faces.remove(neighbor)
                                pending.append(neighbor)
            signed_volume = quality_bm.calc_volume(signed=True) if quality_bm.faces else 0.0
            quality_status = ('pass' if quality_bm.faces and not boundary_edges and
                              not nonmanifold_edges and not wire_edges and not loose_vertices and
                              not nonfinite_vertices and not degenerate_faces and
                              math.isfinite(signed_volume) and signed_volume > volume_tolerance
                              else 'fail')
            quality_report = {
                'status': quality_status,
                'source_objects': source_records,
                'world_bounds': [bounds_min, bounds_max],
                'voxel_size': float(voxel_size),
                'estimated_grid_cells': int(cells),
                'output': {
                    'vertices': len(quality_bm.verts), 'edges': len(quality_bm.edges),
                    'faces': len(quality_bm.faces),
                    'boundary_edges': boundary_edges,
                    'nonmanifold_edges': nonmanifold_edges,
                    'wire_edges': wire_edges, 'loose_vertices': loose_vertices,
                    'connected_shells': connected_shells,
                    'degenerate_faces': degenerate_faces,
                    'nonfinite_vertices': nonfinite_vertices,
                    'signed_volume': float(signed_volume),
                    'volume_tolerance': float(volume_tolerance),
                    'area_tolerance': float(area_tolerance),
                },
                'limitations': [
                    'La unión voxel no conserva UV, materiales, grupos ni correspondencia por vértice',
                    'Un shell cerrado no demuestra ausencia de autointersecciones ni aptitud para deformación',
                    'estimated_grid_cells es una cota basada en bounds, no el conteo interno exacto de Blender',
                ],
            }
            if quality_status != 'pass':
                raise RuntimeError('voxel_union produjo una malla que no es shell cerrado outward: ' +
                                   json.dumps(quality_report, ensure_ascii=False))
            quality_bm.to_mesh(obj.data)
            obj.data.update()
            quality_report['output']['geometry_sha256'] = mesh_geometry_sha256(obj.data)
            quality_report['output']['object_world_matrix'] = [
                float(value) for row in obj.matrix_world for value in row]
            obj['voxel_union_report'] = json.dumps(
                quality_report, ensure_ascii=False, sort_keys=True, allow_nan=False)
            obj['voxel_union_status'] = quality_status
        finally:
            quality_bm.free()
        return obj
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if mesh is not None and mesh.users == 0:
            bpy.data.meshes.remove(mesh)
        raise
    finally:
        bm.free()
