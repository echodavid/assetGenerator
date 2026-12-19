"""Herramientas de ensamblaje geométrico para fuentes Blender Python.

Los puntos de conexión son objetos Empty hijos del componente. Sus coordenadas
son locales al padre. Se pueden hacer coincidir posición y, opcionalmente,
orientación; esto no crea articulaciones físicas.
"""
import math
import os
import json
import re
import random
import bmesh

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
    `location_m`, `rotation_rad`, `scale`, `role`, and optional
    `parent_instance` are applied to the root. Parent transforms are local to
    the referenced scene instance; the relation graph must be acyclic.
    Returns an id-to-(root, objects) mapping for scene-specific styling.
    """
    if not isinstance(instances, list):
        raise ValueError('scene_instances debe ser una lista')
    if (isinstance(unit_scale_m, bool) or not isinstance(unit_scale_m, (int, float)) or
            not math.isfinite(unit_scale_m) or unit_scale_m <= 0):
        raise ValueError('unit_scale_m debe ser positivo y finito')
    identifiers = []
    for index, row in enumerate(instances):
        if not isinstance(row, dict):
            raise ValueError('scene_instances[{}] debe ser un objeto'.format(index))
        identifier = row.get('id')
        if not isinstance(identifier, str) or not identifier:
            raise ValueError('Cada scene_instance requiere un id no vacío')
        identifiers.append(identifier)
    if len(identifiers) != len(set(identifiers)):
        raise ValueError('scene_instances requiere IDs únicos')
    instance_by_id = {row['id']: row for row in instances}
    for row in instances:
        parent_id = row.get('parent_instance')
        if parent_id is not None and (not isinstance(parent_id, str) or
                                      parent_id not in instance_by_id or
                                      parent_id == row.get('id')):
            raise ValueError('scene_instance {} tiene parent_instance inválido: {}'.format(
                row.get('id'), parent_id))
    visit_state = {}

    def visit_parent(identifier):
        state = visit_state.get(identifier, 0)
        if state == 1:
            raise ValueError('Ciclo de parent_instance en scene_instances: ' + identifier)
        if state == 2:
            return
        visit_state[identifier] = 1
        parent_id = instance_by_id[identifier].get('parent_instance')
        if parent_id is not None:
            visit_parent(parent_id)
        visit_state[identifier] = 2

    for identifier in identifiers:
        visit_parent(identifier)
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
        root['scene_instance_parent_id'] = row.get('parent_instance') or ''
        if source_manifest is not None:
            root['source_approval'] = source_manifest.get('approval', 'draft')
        else:
            root['source_approval'] = 'unknown'
        result[identifier] = (root, objects)
    for identifier, row in instance_by_id.items():
        parent_id = row.get('parent_instance')
        if parent_id is None:
            continue
        root = result[identifier][0]
        root.parent = result[parent_id][0]
        root.matrix_parent_inverse = Matrix.Identity(4)
        root.location = tuple(float(value) / float(unit_scale_m)
                              for value in row.get('location_m', (0, 0, 0)))
        root.rotation_euler = tuple(float(value)
                                    for value in row.get('rotation_rad', (0, 0, 0)))
        scale = float(row.get('scale', 1.0))
        root.scale = (scale, scale, scale)
        bpy.context.view_layer.update()
    return result


def build_scene_blocks(blocks, materials, unit_scale_m=1.0,
                       collection=None, max_triangles_per_mesh=20000):
    """Create editable cuboids or seeded faceted-rock blocks from metric scene data."""
    if not isinstance(blocks, list):
        raise ValueError('scene_blocks debe ser una lista')
    if (isinstance(unit_scale_m, bool) or not isinstance(unit_scale_m, (int, float)) or
            not math.isfinite(unit_scale_m) or unit_scale_m <= 0):
        raise ValueError('unit_scale_m debe ser positivo y finito')
    if (isinstance(max_triangles_per_mesh, bool) or
            not isinstance(max_triangles_per_mesh, int) or max_triangles_per_mesh < 1):
        raise ValueError('max_triangles_per_mesh debe ser un entero positivo')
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
        geometry = row.get('geometry', 'cuboid')
        if geometry not in ('cuboid', 'faceted_rock'):
            raise ValueError('scene_block {}.geometry no está soportado: {}'.format(identifier, geometry))
        variants = row.get('material_variants', [material_key])
        if (not isinstance(variants, list) or not variants or
                any(not isinstance(key, str) or key not in materials for key in variants)):
            raise ValueError('scene_block {}.material_variants debe referir materiales disponibles'.format(
                identifier))
        weights = row.get('material_variant_weights', [1.0] * len(variants))
        if (not isinstance(weights, list) or len(weights) != len(variants) or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) or value < 0 for value in weights) or sum(weights) <= 0):
            raise ValueError('scene_block {}.material_variant_weights inválidos'.format(identifier))
        variant_materials = [materials[key] for key in variants]
        if geometry == 'faceted_rock':
            spacing_m = row.get('facet_spacing_m', 1.15)
            depth_m = row.get('facet_depth_m', 0.12)
            edge_jitter = row.get('facet_edge_jitter', 0.28)
            seed = row.get('seed', 0)
            if (isinstance(spacing_m, bool) or not isinstance(spacing_m, (int, float)) or
                    not math.isfinite(spacing_m) or spacing_m <= 0 or
                    isinstance(depth_m, bool) or not isinstance(depth_m, (int, float)) or
                    not math.isfinite(depth_m) or depth_m < 0 or
                    isinstance(edge_jitter, bool) or not isinstance(edge_jitter, (int, float)) or
                    not math.isfinite(edge_jitter) or not 0 <= edge_jitter <= 0.45 or
                    isinstance(seed, bool) or not isinstance(seed, int)):
                raise ValueError('scene_block {} facet_spacing_m/depth_m/edge_jitter/seed inválidos'.format(identifier))
            obj = _build_faceted_rock_block(
                identifier, tuple(float(v) * scale for v in dimensions),
                float(spacing_m) * scale, float(depth_m) * scale,
                float(edge_jitter), seed, max_triangles_per_mesh,
                variant_materials, weights, collection)
            obj.location = tuple(float(v) * scale for v in location)
            obj.rotation_euler = tuple(float(v) for v in rotation)
        else:
            bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(float(v) * scale for v in location))
            obj = bpy.context.object
            obj.name = identifier
            obj.dimensions = tuple(float(v) * scale for v in dimensions)
            obj.rotation_euler = tuple(float(v) for v in rotation)
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            for variant_material in variant_materials:
                obj.data.materials.append(variant_material)
        obj['surface_policy'] = surface_policy
        obj['scene_block_role'] = role
        obj['scene_block_material'] = material_key
        obj['scene_block_geometry'] = geometry
        result[identifier] = obj
    return result


def _build_faceted_rock_block(name, dimensions, spacing, facet_depth,
                              edge_jitter, seed, max_triangles,
                              materials, material_weights, collection):
    """Build a closed triangulated rock block with seeded facets and irregular edges."""
    half = tuple(value / 2.0 for value in dimensions)
    segments = tuple(max(1, int(math.ceil(value / spacing))) for value in dimensions)
    estimated_triangles = 4 * (segments[0] * segments[1] +
                               segments[1] * segments[2] +
                               segments[2] * segments[0])
    if estimated_triangles > max_triangles:
        raise ValueError('scene_block {} facetado requiere {} triángulos; límite por malla: {}'.format(
            name, estimated_triangles, max_triangles))
    rng = random.Random(seed)
    axis_positions = []
    for axis, count in enumerate(segments):
        step = dimensions[axis] / count
        positions = []
        for index in range(count + 1):
            offset = (rng.uniform(-edge_jitter, edge_jitter) * step
                      if edge_jitter and index not in (0, count) else 0.0)
            positions.append(-half[axis] + step * index + offset)
        axis_positions.append(positions)
    vertices = []
    vertex_index = {}
    faces = []
    material_indices = []

    def vertex_id(coordinate):
        key = tuple(round(float(value), 9) for value in coordinate)
        index = vertex_index.get(key)
        if index is None:
            index = len(vertices)
            vertex_index[key] = index
            vertices.append(key)
        return index

    positive_axes = ((1, 2), (2, 0), (0, 1))
    for normal_axis in range(3):
        u_axis, v_axis = positive_axes[normal_axis]
        for sign in (-1, 1):
            u_count = segments[u_axis]
            v_count = segments[v_axis]
            grid = []
            for j in range(v_count + 1):
                row = []
                for i in range(u_count + 1):
                    coordinate = [0.0, 0.0, 0.0]
                    coordinate[u_axis] = axis_positions[u_axis][i]
                    coordinate[v_axis] = axis_positions[v_axis][j]
                    coordinate[normal_axis] = sign * half[normal_axis]
                    on_edge = i in (0, u_count) or j in (0, v_count)
                    if not on_edge and facet_depth > 0:
                        coordinate[normal_axis] -= sign * rng.uniform(0.15, 1.0) * facet_depth
                    row.append(vertex_id(coordinate))
                grid.append(row)
            for j in range(v_count):
                for i in range(u_count):
                    p00, p10 = grid[j][i], grid[j][i + 1]
                    p01, p11 = grid[j + 1][i], grid[j + 1][i + 1]
                    if rng.random() < 0.5:
                        triangles = ((p00, p10, p11), (p00, p11, p01))
                    else:
                        triangles = ((p00, p10, p01), (p10, p11, p01))
                    if sign < 0:
                        triangles = tuple(tuple(reversed(triangle)) for triangle in triangles)
                    faces.extend(triangles)
                    material_indices.extend(
                        rng.choices(range(len(materials)), weights=material_weights, k=1)[0]
                        for _ in triangles)
    mesh = bpy.data.meshes.new(name + '_faceted_mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for material in materials:
        mesh.materials.append(material)
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    for polygon, material_index in zip(mesh.polygons, material_indices):
        polygon.material_index = material_index
        polygon.use_smooth = False
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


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
