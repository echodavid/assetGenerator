"""Utilities no destructivas para preparar variantes simplificadas de malla."""
import math
import bpy


def decimated_copy(name, source, ratio=0.5):
    """Crea una copia independiente con Decimate en modo Collapse.

    La copia conserva material, modifiers previos y transformación mundial;
    comparte el datablock base de malla, y mantiene Decimate editable. No cambia
    el objeto fuente. Rechaza shape keys porque la reducción puede romper su
    correspondencia topológica. Devuelve el nuevo objeto Blender.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if not isinstance(source, bpy.types.Object) or source.type != 'MESH':
        raise ValueError('source debe ser un objeto Blender de tipo MESH')
    if source.name not in bpy.context.scene.objects:
        raise ValueError('source debe pertenecer a la escena activa')
    if source.data.shape_keys is not None:
        raise ValueError('No se admiten shape keys en una copia Decimate')
    if (isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or
            not math.isfinite(ratio) or not 0 < ratio <= 1):
        raise ValueError('ratio debe ser un número finito entre 0 y 1')
    if bpy.data.objects.get(name) is not None:
        raise ValueError('Ya existe un objeto con nombre ' + name)

    bpy.context.view_layer.update()
    world_matrix = source.matrix_world.copy()
    lod = source.copy()
    lod.name = name
    # Preserve bone/vertex parenting as well as the world-space pose. Dropping
    # parent_type here silently turns rigid articulated pieces into static LODs.
    lod.parent = source.parent
    lod.parent_type = source.parent_type
    lod.parent_bone = source.parent_bone
    lod.parent_vertices = source.parent_vertices
    lod.matrix_world = world_matrix
    bpy.context.collection.objects.link(lod)
    modifier = lod.modifiers.new(name='LOD Decimate', type='DECIMATE')
    modifier.decimate_type = 'COLLAPSE'
    modifier.ratio = float(ratio)
    lod['lod_source'] = source.name
    lod['lod_ratio'] = float(ratio)
    lod['asset_lod'] = True
    return lod
