"""Utilidades iniciales de rigging y skinning para esqueletos arbitrarios."""
import math

import bpy
from mathutils import Vector


def _finite_point(value, label):
    if not isinstance(value, (list, tuple, Vector)) or len(value) != 3:
        raise ValueError(label + ' debe tener tres coordenadas')
    if any(isinstance(component, bool) or not isinstance(component, (int, float)) or
           not math.isfinite(component) for component in value):
        raise ValueError(label + ' debe contener coordenadas finitas')
    return tuple(float(component) for component in value)


def create_armature(name, bones):
    """Crea un armature desde huesos locales `{name, head, tail, parent?, deform?}`.

    Acepta jerarquías arbitrarias y conserva la selección/contexto de Blender.
    Las coordenadas son locales al objeto armature. No crea controles IK/FK.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name debe ser texto no vacío')
    if bpy.data.objects.get(name) is not None or bpy.data.armatures.get(name) is not None:
        raise ValueError('Ya existe un objeto o armature con ese nombre')
    normalized = []
    seen = set()
    for spec in bones:
        if not isinstance(spec, dict):
            raise ValueError('cada hueso debe ser un diccionario')
        bone_name = spec.get('name')
        if not isinstance(bone_name, str) or not bone_name.strip() or bone_name in seen:
            raise ValueError('los nombres de hueso deben ser únicos y no vacíos')
        head = _finite_point(spec.get('head'), 'head de ' + bone_name)
        tail = _finite_point(spec.get('tail'), 'tail de ' + bone_name)
        if (Vector(tail) - Vector(head)).length < 1e-7:
            raise ValueError('el hueso debe tener longitud positiva: ' + bone_name)
        parent = spec.get('parent')
        if parent is not None and (not isinstance(parent, str) or not parent):
            raise ValueError('parent debe ser nombre o null: ' + bone_name)
        deform = spec.get('deform', True)
        if not isinstance(deform, bool):
            raise ValueError('deform debe ser booleano: ' + bone_name)
        normalized.append({'name': bone_name, 'head': head, 'tail': tail,
                           'parent': parent, 'deform': deform})
        seen.add(bone_name)
    if not normalized:
        raise ValueError('se requiere al menos un hueso')
    by_name = {item['name']: item for item in normalized}
    for item in normalized:
        if item['parent'] is not None and item['parent'] not in by_name:
            raise ValueError('parent inexistente para ' + item['name'])
        visited = set()
        current = item
        while current['parent'] is not None:
            if current['name'] in visited:
                raise ValueError('ciclo en jerarquía de huesos: ' + item['name'])
            visited.add(current['name'])
            current = by_name[current['parent']]

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    previous_active = bpy.context.view_layer.objects.active
    previous_selected = list(bpy.context.selected_objects)
    armature_data = bpy.data.armatures.new(name)
    armature = bpy.data.objects.new(name, armature_data)
    bpy.context.collection.objects.link(armature)
    try:
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode='EDIT')
        edit_bones = {}
        for item in normalized:
            bone = armature_data.edit_bones.new(item['name'])
            bone.head = item['head']
            bone.tail = item['tail']
            bone.use_deform = item['deform']
            edit_bones[item['name']] = bone
        for item in normalized:
            if item['parent'] is not None:
                edit_bones[item['name']].parent = edit_bones[item['parent']]
        bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        if bpy.context.mode == 'EDIT_ARMATURE':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(armature, do_unlink=True)
        if armature_data.users == 0:
            bpy.data.armatures.remove(armature_data)
        raise
    armature.select_set(False)
    for obj in previous_selected:
        if obj.name in bpy.context.view_layer.objects:
            obj.select_set(True)
    bpy.context.view_layer.objects.active = previous_active
    return armature


def _point_segment_distance(point, start, end):
    segment = end - start
    length_squared = segment.length_squared
    if length_squared <= 1e-16:
        return (point - start).length
    amount = max(0.0, min(1.0, (point - start).dot(segment) / length_squared))
    return (point - (start + amount * segment)).length


def bind_weights_by_distance(mesh, armature, max_influences=4, falloff=2.0,
                             epsilon=1e-5, modifier_name='AssetGeneratorArmature'):
    """Pesa vértices por distancia a segmentos de huesos deformables.

    Los puntos se comparan en espacio local del armature. Usa pesos inversos
    suavizados, normalizados por vértice y limita influencias. No reemplaza una
    revisión de deformación ni los pesos manuales de producción.
    """
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    if isinstance(max_influences, bool) or not isinstance(max_influences, int) or not 1 <= max_influences <= 32:
        raise ValueError('max_influences debe estar entre 1 y 32')
    for label, value, lower in (('falloff', falloff, 0), ('epsilon', epsilon, 0)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= lower:
            raise ValueError(label + ' debe ser positivo y finito')
    bones = [bone for bone in armature.data.bones if bone.use_deform]
    if not bones:
        raise ValueError('el armature no tiene huesos deformables')
    inverse = armature.matrix_world.inverted_safe()
    segments = [(bone.name, inverse @ (armature.matrix_world @ bone.head_local),
                 inverse @ (armature.matrix_world @ bone.tail_local)) for bone in bones]
    groups = {}
    for bone in bones:
        old = mesh.vertex_groups.get(bone.name)
        if old is not None:
            mesh.vertex_groups.remove(old)
        groups[bone.name] = mesh.vertex_groups.new(name=bone.name)
    for group in list(mesh.vertex_groups):
        if group.name not in groups:
            mesh.vertex_groups.remove(group)
    mesh_to_armature = inverse @ mesh.matrix_world
    for vertex in mesh.data.vertices:
        point = mesh_to_armature @ vertex.co
        distances = sorted((_point_segment_distance(point, start, end), bone_name)
                           for bone_name, start, end in segments)[:max_influences]
        exact = [item for item in distances if item[0] <= epsilon]
        if exact:
            weights = [(bone_name, 1.0 / len(exact)) for _distance, bone_name in exact]
        else:
            raw = [(bone_name, 1.0 / max(distance, epsilon) ** float(falloff))
                   for distance, bone_name in distances]
            total = sum(weight for _name, weight in raw)
            weights = [(bone_name, weight / total) for bone_name, weight in raw]
        for bone_name, weight in weights:
            groups[bone_name].add([vertex.index], weight, 'REPLACE')
    modifier = next((item for item in mesh.modifiers
                     if item.type == 'ARMATURE' and item.object == armature), None)
    if modifier is None:
        modifier = mesh.modifiers.new(modifier_name, 'ARMATURE')
        modifier.object = armature
    return {'vertices': len(mesh.data.vertices), 'bones': len(bones),
            'max_influences': max_influences, 'weight_method': 'inverse_segment_distance'}


def normalize_weights(mesh, armature, epsilon=1e-8):
    """Normaliza por vértice las influencias cuyo grupo corresponde a un hueso."""
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or not math.isfinite(epsilon) or epsilon <= 0:
        raise ValueError('epsilon debe ser positivo y finito')
    bone_names = {bone.name for bone in armature.data.bones if bone.use_deform}
    groups = {group.index: group for group in mesh.vertex_groups if group.name in bone_names}
    normalized = 0
    unweighted = []
    for vertex in mesh.data.vertices:
        entries = []
        for assignment in vertex.groups:
            group = groups.get(assignment.group)
            if group is not None and math.isfinite(assignment.weight) and assignment.weight > 0:
                entries.append((group, assignment.weight))
        total = sum(weight for _group, weight in entries)
        if total <= epsilon:
            unweighted.append(vertex.index)
            continue
        for group, weight in entries:
            group.add([vertex.index], weight / total, 'REPLACE')
        normalized += 1
    return {'normalized_vertices': normalized, 'unweighted_vertices': unweighted}


def validate_skinning(mesh, armature, max_influences=4, tolerance=1e-4):
    """Informa cobertura, normalización, grupos extra e influencias excesivas."""
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    if isinstance(max_influences, bool) or not isinstance(max_influences, int) or max_influences < 1:
        raise ValueError('max_influences debe ser un entero positivo')
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError('tolerance debe ser positiva y finita')
    deform_names = {bone.name for bone in armature.data.bones if bone.use_deform}
    index_to_group = {group.index: group for group in mesh.vertex_groups}
    extra_groups = sorted(group.name for group in mesh.vertex_groups if group.name not in deform_names)
    unweighted, non_normalized, excessive, invalid = [], [], [], []
    for vertex in mesh.data.vertices:
        influences = []
        for assignment in vertex.groups:
            group = index_to_group.get(assignment.group)
            if group is None or group.name not in deform_names:
                invalid.append({'vertex': vertex.index, 'group_index': assignment.group})
            elif not math.isfinite(assignment.weight) or assignment.weight < 0:
                invalid.append({'vertex': vertex.index, 'group': group.name, 'weight': assignment.weight})
            elif assignment.weight > tolerance:
                influences.append((group.name, assignment.weight))
        total = sum(weight for _name, weight in influences)
        if not influences:
            unweighted.append(vertex.index)
        elif abs(total - 1.0) > tolerance:
            non_normalized.append({'vertex': vertex.index, 'sum': total})
        if len(influences) > max_influences:
            excessive.append({'vertex': vertex.index, 'count': len(influences)})
    modifier_present = any(modifier.type == 'ARMATURE' and modifier.object == armature
                           for modifier in mesh.modifiers)
    errors = []
    if unweighted:
        errors.append('Vértices sin pesos')
    if non_normalized:
        errors.append('Pesos no normalizados')
    if excessive:
        errors.append('Demasiadas influencias por vértice')
    if invalid or extra_groups:
        errors.append('Grupos o influencias sin hueso deformable')
    if not modifier_present:
        errors.append('Falta Armature Modifier para el armature indicado')
    return {'status': 'pass' if not errors else 'fail', 'vertices': len(mesh.data.vertices),
            'bone_count': len(deform_names), 'unweighted_vertices': unweighted,
            'non_normalized_vertices': non_normalized, 'excessive_influences': excessive,
            'invalid_assignments': invalid, 'extra_groups': extra_groups,
            'armature_modifier': modifier_present, 'errors': errors}
