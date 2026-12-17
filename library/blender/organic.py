"""Operaciones orgánicas opcionales para superficies estáticas."""
import math
import bpy
import bmesh


def voxel_union(name, objects, voxel_size=0.04, max_cells=3000000):
    """Fusiona copias de mallas en espacio mundial mediante voxel remesh.

    Conserva objetos originales; devuelve una nueva malla sin materiales ni UV.
    Es para geometría estática, no conserva pesos, shape keys o rigging y no
    garantiza una topología apropiada para deformación. Limita la cuadrícula
    mediante una estimación conservadora del volumen de la caja envolvente.
    """
    objects = list(objects)
    if not isinstance(name, str) or not name or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if not objects or any(not isinstance(obj, bpy.types.Object) or obj.type != 'MESH' for obj in objects):
        raise ValueError('objects requiere mallas Blender')
    if isinstance(voxel_size, bool) or not isinstance(voxel_size, (int,float)) or not math.isfinite(voxel_size) or voxel_size <= 0:
        raise ValueError('voxel_size debe ser positivo y finito')
    if isinstance(max_cells, bool) or not isinstance(max_cells, int) or max_cells < 1:
        raise ValueError('max_cells debe ser entero positivo')
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ __import__('mathutils').Vector(corner) for obj in objects for corner in obj.bound_box]
    spans = [max(p[i] for p in corners)-min(p[i] for p in corners) for i in range(3)]
    cells = math.prod(max(1, math.ceil(span / voxel_size) + 4) for span in spans)
    if cells > max_cells:
        raise ValueError('La cuadrícula estimada excede max_cells: {} > {}'.format(cells, max_cells))
    bm = bmesh.new()
    mesh = None
    obj = None
    try:
        for source in objects:
            before = set(bm.verts)
            bm.from_mesh(source.data)
            for vert in bm.verts:
                if vert not in before:
                    vert.co = source.matrix_world @ vert.co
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
        return obj
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        if mesh is not None and mesh.users == 0:
            bpy.data.meshes.remove(mesh)
        raise
    finally:
        bm.free()
