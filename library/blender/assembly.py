"""Herramientas de ensamblaje geométrico para fuentes Blender Python.

Los puntos de conexión son objetos Empty hijos del componente. Sus coordenadas
son locales al padre. Se pueden hacer coincidir posición y, opcionalmente,
orientación; esto no crea articulaciones físicas.
"""
import math
import os
import json
import re

import bpy
from mathutils import Matrix, Vector


def _is_descendant(obj, ancestor):
    while obj is not None:
        if obj == ancestor:
            return True
        obj = obj.parent
    return False


def _require_object(obj, label, allow_none=False):
    if obj is None and allow_none:
        return
    if not isinstance(obj, bpy.types.Object):
        raise ValueError('{} debe ser un objeto Blender{}'.format(
            label, ' o None' if allow_none else ''))


def _require_anchor(obj, label):
    _require_object(obj, label)
    if obj.type != 'EMPTY':
        raise ValueError('{} debe ser un Empty'.format(label))


def _anchor_rotation(anchor_obj):
    """Lee orientación de anclaje y rechaza marcos con cizalla/singularidad."""
    basis = anchor_obj.matrix_world.to_3x3()
    axes = [basis.col[index] for index in range(3)]
    if any(axis.length <= 1e-12 for axis in axes):
        raise ValueError('No se puede alinear un anclaje con escala singular')
    axes = [axis.normalized() for axis in axes]
    if any(abs(axes[a].dot(axes[b])) > 1e-5
           for a, b in ((0, 1), (0, 2), (1, 2))):
        raise ValueError('No se puede alinear un anclaje con un marco cizallado')
    return anchor_obj.matrix_world.to_quaternion()


def anchor(parent, name, position=(0, 0, 0)):
    """Crea un punto de conexión en coordenadas locales del componente."""
    _require_object(parent, 'parent')
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if not isinstance(position, (tuple, list)) or len(position) != 3:
        raise ValueError('position debe tener tres coordenadas finitas')
    point = Vector(position)
    if not all(math.isfinite(v) for v in point):
        raise ValueError('position debe tener tres coordenadas finitas')
    if not name or bpy.data.objects.get(name) is not None:
        raise ValueError('El nombre del punto de conexión debe ser único')
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = point
    obj.empty_display_type = 'SPHERE'
    obj.empty_display_size = 0.05
    bpy.context.view_layer.update()
    return obj


def parent_keep_world(child, parent):
    """Cambia el padre conservando la transformación global del hijo."""
    _require_object(child, 'child')
    _require_object(parent, 'parent', allow_none=True)
    if parent is not None and _is_descendant(parent, child):
        raise ValueError('La relación produciría una jerarquía circular')
    bpy.context.view_layer.update()
    world = child.matrix_world.copy()
    child.parent = parent
    child.matrix_world = world
    bpy.context.view_layer.update()
    return child


def connect(child, child_anchor, target_anchor, parent=None, align_orientation=False):
    """Conecta un anclaje con otro y opcionalmente cambia la jerarquía.

    child_anchor debe pertenecer a la jerarquía del hijo; target_anchor no.
    Por defecto conserva la orientación del hijo; align_orientation rota su
    marco para coincidir con el del destino. No reemplaza restricciones físicas.
    """
    _require_object(child, 'child')
    _require_anchor(child_anchor, 'child_anchor')
    _require_anchor(target_anchor, 'target_anchor')
    _require_object(parent, 'parent', allow_none=True)
    if not isinstance(align_orientation, bool):
        raise ValueError('align_orientation debe ser booleano')
    if not _is_descendant(child_anchor, child):
        raise ValueError('El punto del hijo debe pertenecer a su jerarquía')
    if _is_descendant(target_anchor, child):
        raise ValueError('El punto de destino no puede pertenecer al hijo')
    if parent is not None and _is_descendant(parent, child):
        raise ValueError('La relación produciría una jerarquía circular')
    bpy.context.view_layer.update()
    source_matrix = child_anchor.matrix_world.copy()
    target_matrix = target_anchor.matrix_world.copy()
    original_world = child.matrix_world.copy()
    original_parent = child.parent
    try:
        if align_orientation:
            delta_rotation = (_anchor_rotation(target_anchor) @
                              _anchor_rotation(child_anchor).inverted())
            delta = delta_rotation.to_matrix().to_4x4()
            delta.translation = (target_matrix.translation -
                                 delta_rotation @ source_matrix.translation)
            child.matrix_world = delta @ child.matrix_world
        else:
            world = child.matrix_world.copy()
            world.translation += target_matrix.translation - source_matrix.translation
            child.matrix_world = world
        bpy.context.view_layer.update()
        if parent is not None:
            parent_keep_world(child, parent)
    except Exception:
        # A failed mate must not leave a half-moved or reparented component.
        child.parent = original_parent
        child.matrix_world = original_world
        bpy.context.view_layer.update()
        raise
    return child


def append_blend_asset(name, filepath, location=(0, 0, 0),
                       rotation=(0, 0, 0), scale=1.0, collection=None):
    """Append an asset BLEND and place its full object hierarchy under a root.

    The source file must be declared in the consuming asset's `dependencies`
    so its hash participates in the build state. Objects and mesh datablocks
    are appended (editable, not linked); every object gets a deterministic
    `name__source_name` prefix. The returned component list contains all
    appended objects, preserving internal parenting and world-space layout.
    `location`, Euler `rotation` (radians), and positive uniform `scale` are
    applied by the new root Empty. Drivers or constraints that refer to objects
    outside the source hierarchy are not remapped.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if bpy.data.objects.get(name) is not None:
        raise ValueError('Ya existe un objeto con nombre: ' + name)
    if not isinstance(filepath, (str, os.PathLike)):
        raise ValueError('filepath debe ser una ruta a un archivo .blend')
    filepath = os.path.abspath(os.fspath(filepath))
    if not filepath.lower().endswith('.blend') or not os.path.isfile(filepath):
        raise ValueError('filepath debe apuntar a un archivo .blend existente')
    source_manifest = None
    manifest_path = os.path.join(os.path.dirname(filepath), 'asset.json')
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, 'r', encoding='utf-8') as manifest_file:
                source_manifest = json.load(manifest_file)
        except (OSError, ValueError) as exc:
            raise ValueError('No se pudo leer el asset.json del asset ensamblado: {}'.format(exc))
        if not isinstance(source_manifest, dict) or not isinstance(source_manifest.get('id'), str):
            raise ValueError('El asset.json del asset ensamblado requiere un id válido')
    for label, values in (('location', location), ('rotation', rotation)):
        if (not isinstance(values, (tuple, list)) or len(values) != 3 or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) for value in values)):
            raise ValueError('{} debe contener tres números finitos'.format(label))
    if (isinstance(scale, bool) or not isinstance(scale, (int, float)) or
            not math.isfinite(scale) or scale <= 0):
        raise ValueError('scale debe ser positivo y finito')
    if collection is not None and not isinstance(collection, bpy.types.Collection):
        raise ValueError('collection debe ser bpy.types.Collection')
    collection = collection or bpy.context.collection

    with bpy.data.libraries.load(filepath, link=False) as (data_from, data_to):
        source_names = list(data_from.objects)
        if not source_names:
            raise ValueError('El archivo .blend no contiene objetos')
        renamed = [name + '__' + source_name for source_name in source_names]
        if len(set(renamed)) != len(renamed) or any(
                bpy.data.objects.get(item) is not None for item in renamed):
            raise ValueError('Los nombres de objetos del asset entrarían en conflicto')
        data_to.objects = source_names

    imported = [obj for obj in data_to.objects if obj is not None]
    if len(imported) != len(source_names):
        for obj in imported:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise RuntimeError('No se pudieron cargar todos los objetos del asset')
    old_names = {obj: obj.name for obj in imported}
    root = None
    try:
        for obj in imported:
            obj.name = name + '__' + old_names[obj]
            if collection not in obj.users_collection:
                collection.objects.link(obj)

        bpy.context.view_layer.update()
        original_world = {obj: obj.matrix_world.copy() for obj in imported}

        imported_set = set(imported)
        if any(obj.parent is not None and obj.parent not in imported_set
               for obj in imported):
            raise ValueError('El asset contiene objetos parentados fuera de su jerarquía')

        root = bpy.data.objects.new(name, None)
        collection.objects.link(root)
        root.location = location
        root.rotation_euler = rotation
        root.scale = (scale, scale, scale)
        for obj in imported:
            if obj.parent is None:
                obj.parent = root
                obj.matrix_parent_inverse = Matrix.Identity(4)
                obj.matrix_basis = original_world[obj]
        root['source_blend'] = os.path.basename(filepath)
        root['appended_object_count'] = len(imported)
        root['instance_location'] = [float(value) for value in location]
        root['instance_rotation'] = [float(value) for value in rotation]
        root['instance_scale'] = float(scale)
        if source_manifest is not None:
            root['source_asset'] = source_manifest['id']
            root['scene_instance_id'] = name
            source_topology = {}
            topology = source_manifest.get('topology_validation', {})
            surface_policy = topology.get('surface_policy') if isinstance(topology, dict) else None
            if surface_policy in ('solid', 'open'):
                root['surface_policy'] = surface_policy
            for part in source_manifest.get('parts', []):
                if not isinstance(part, dict) or not isinstance(part.get('id'), str):
                    continue
                policy = part.get('topology_validation', {})
                if isinstance(policy, dict) and policy.get('surface_policy') in ('solid', 'open'):
                    source_topology[name + '__' + part['id']] = policy['surface_policy']
            if source_topology:
                root['source_topology_policies'] = json.dumps(source_topology, sort_keys=True)
            root['source_approval'] = source_manifest.get('approval', 'draft')
        bpy.context.view_layer.update()
        return root, imported
    except Exception:
        for obj in imported:
            if bpy.data.objects.get(obj.name) is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
        root = root or bpy.data.objects.get(name)
        if root is not None:
            bpy.data.objects.remove(root, do_unlink=True)
        raise


def append_scene_instances(instances, assets_directory, unit_scale_m=1.0,
                           collection=None):
    """Append reusable scene assets from JSON-native transforms in metres.

    Each row requires a stable `id` and an `asset` directory name. Optional
    `location_m`, `rotation_rad`, `scale`, and `role` are applied to the root.
    Returns an id-to-(root, objects) mapping for scene-specific styling.
    """
    if not isinstance(instances, list):
        raise ValueError('scene_instances debe ser una lista')
    if (isinstance(unit_scale_m, bool) or not isinstance(unit_scale_m, (int, float)) or
            not math.isfinite(unit_scale_m) or unit_scale_m <= 0):
        raise ValueError('unit_scale_m debe ser positivo y finito')
    assets_directory = os.path.abspath(os.fspath(assets_directory))
    result = {}
    for row in instances:
        if not isinstance(row, dict):
            raise ValueError('Cada scene_instance debe ser un objeto')
        identifier = row.get('id')
        asset_id = row.get('asset')
        if (not isinstance(identifier, str) or not identifier or
                not isinstance(asset_id, str) or not asset_id):
            raise ValueError('Cada scene_instance requiere id y asset')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', asset_id):
            raise ValueError('scene_instance {}.asset debe ser un id slug'.format(identifier))
        if identifier in result:
            raise ValueError('scene_instance id duplicado: ' + identifier)
        location_m = row.get('location_m', (0, 0, 0))
        rotation = row.get('rotation_rad', (0, 0, 0))
        for label, values in (('location_m', location_m), ('rotation_rad', rotation)):
            if (not isinstance(values, (tuple, list)) or len(values) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in values)):
                raise ValueError('scene_instance {}.{} requiere tres números finitos'.format(
                    identifier, label))
        scale = row.get('scale', 1.0)
        if (isinstance(scale, bool) or not isinstance(scale, (int, float)) or
                not math.isfinite(scale) or scale <= 0):
            raise ValueError('scene_instance {}.scale debe ser positivo y finito'.format(identifier))
        role = row.get('role')
        if role is not None and (not isinstance(role, str) or not role):
            raise ValueError('scene_instance {}.role debe ser texto no vacío'.format(identifier))
        filepath = os.path.join(assets_directory, asset_id, 'model.blend')
        manifest_path = os.path.join(assets_directory, asset_id, 'asset.json')
        source_manifest = None
        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, 'r', encoding='utf-8') as manifest_file:
                    source_manifest = json.load(manifest_file)
            except (OSError, ValueError) as exc:
                raise ValueError('scene_instance {} no puede leer el manifest: {}'.format(
                    identifier, exc))
            if not isinstance(source_manifest, dict) or source_manifest.get('id') != asset_id:
                raise ValueError('scene_instance {} apunta al asset {}, manifest ausente o con ID distinto'.format(
                    identifier, asset_id))
        root, objects = append_blend_asset(
            identifier, filepath,
            location=tuple(float(value) / float(unit_scale_m) for value in location_m),
            rotation=tuple(float(value) for value in rotation),
            scale=float(scale), collection=collection)
        root['source_asset'] = asset_id
        root['scene_instance_id'] = identifier
        root['scene_instance_role'] = role or 'prop'
        root['scene_instance_location_m'] = [float(value) for value in location_m]
        root['scene_instance_rotation_rad'] = [float(value) for value in rotation]
        root['scene_instance_scale'] = float(scale)
        if source_manifest is not None:
            root['source_approval'] = source_manifest.get('approval', 'draft')
        else:
            root['source_approval'] = 'unknown'
        result[identifier] = (root, objects)
    return result


def build_scene_blocks(blocks, materials, unit_scale_m=1.0,
                       collection=None):
    """Create editable cube-based architecture from JSON blockout data in metres."""
    if not isinstance(blocks, list):
        raise ValueError('scene_blocks debe ser una lista')
    if (isinstance(unit_scale_m, bool) or not isinstance(unit_scale_m, (int, float)) or
            not math.isfinite(unit_scale_m) or unit_scale_m <= 0):
        raise ValueError('unit_scale_m debe ser positivo y finito')
    if not isinstance(materials, dict):
        raise ValueError('materials debe mapear claves a materiales Blender')
    collection = collection or bpy.context.collection
    result = {}
    scale = 1.0 / float(unit_scale_m)
    for index, row in enumerate(blocks):
        if not isinstance(row, dict):
            raise ValueError('scene_blocks[{}] debe ser un objeto'.format(index))
        identifier = row.get('id')
        material_key = row.get('material')
        if not isinstance(identifier, str) or not identifier or identifier in result:
            raise ValueError('scene_blocks requiere IDs no vacíos y únicos')
        if bpy.data.objects.get(identifier) is not None:
            raise ValueError('scene_block entra en conflicto con objeto existente: ' + identifier)
        material = materials.get(material_key)
        if not isinstance(material, bpy.types.Material):
            raise ValueError('scene_block {} usa material desconocido: {}'.format(
                identifier, material_key))
        location = row.get('location_m', (0, 0, 0))
        dimensions = row.get('size_m')
        rotation = row.get('rotation_rad', (0, 0, 0))
        for label, values in (('location_m', location), ('size_m', dimensions),
                              ('rotation_rad', rotation)):
            if (not isinstance(values, (tuple, list)) or len(values) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in values)):
                raise ValueError('scene_block {}.{} requiere tres números finitos'.format(
                    identifier, label))
        if any(value <= 0 for value in dimensions):
            raise ValueError('scene_block {}.size_m debe ser positivo'.format(identifier))
        role = row.get('role', 'architecture')
        if not isinstance(role, str) or not role:
            raise ValueError('scene_block {}.role debe ser texto no vacío'.format(identifier))
        surface_policy = row.get('surface_policy', 'solid')
        if surface_policy not in ('solid', 'open'):
            raise ValueError('scene_block {}.surface_policy debe ser solid u open'.format(identifier))
        bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(float(v) * scale for v in location))
        obj = bpy.context.object
        obj.name = identifier
        obj.dimensions = tuple(float(v) * scale for v in dimensions)
        obj.rotation_euler = tuple(float(v) for v in rotation)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.data.materials.append(material)
        obj['surface_policy'] = surface_policy
        obj['scene_block_role'] = role
        obj['scene_block_material'] = material_key
        result[identifier] = obj
    return result


def connect_at_offset(child, child_anchor, target_anchor, offset=(0, 0, 0)):
    """Coloca un anclaje a un desplazamiento local del anclaje de destino.

    El desplazamiento se expresa en el marco del destino. La orientación del
    componente se conserva; no crea una restricción persistente ni física.
    """
    _require_object(child, 'child')
    _require_anchor(child_anchor, 'child_anchor')
    _require_anchor(target_anchor, 'target_anchor')
    if not _is_descendant(child_anchor, child) or _is_descendant(target_anchor, child):
        raise ValueError('Los anclajes deben pertenecer a componentes distintos')
    if not isinstance(offset, (list, tuple)) or len(offset) != 3 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in offset):
        raise ValueError('offset debe contener tres números finitos')
    bpy.context.view_layer.update()
    destination = target_anchor.matrix_world @ Vector(offset)
    world = child.matrix_world.copy()
    world.translation += destination - child_anchor.matrix_world.translation
    child.matrix_world = world
    bpy.context.view_layer.update()
    return child
