"""Utilidades iniciales de rigging y skinning para esqueletos arbitrarios."""
import json
import hashlib
import math
import re
import bisect

import bpy
from mathutils import Quaternion, Vector

MAX_LONGITUDINAL_SPANS = 1024


def _action_fcurves(action, animation_data):
    """Return curves belonging to this animation datablock's Action Slot."""
    layers = getattr(action, 'layers', None)
    if layers is None:
        return list(getattr(action, 'fcurves', ()))
    slot = getattr(animation_data, 'action_slot', None)
    if getattr(action, 'slots', None) and slot is None:
        raise ValueError('La acción requiere Action Slot para consultar sus curvas')
    curves = []
    for layer in layers:
        for strip in getattr(layer, 'strips', ()):
            if getattr(strip, 'type', None) != 'KEYFRAME':
                continue
            getter = getattr(strip, 'channelbag', None)
            if not callable(getter) or slot is None:
                continue
            channelbag = getter(slot, ensure=False)
            if channelbag is not None:
                curves.extend(channelbag.fcurves)
    return curves


def _bounded_list(values, maximum, label):
    result = []
    try:
        iterator = iter(values)
    except TypeError as exc:
        raise ValueError(label + ' debe ser iterable') from exc
    for value in iterator:
        if len(result) >= maximum:
            raise ValueError(label + ' excede el máximo permitido de {}'.format(maximum))
        result.append(value)
    return result


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _finite_point(value, label):
    if not isinstance(value, (list, tuple, Vector)) or len(value) != 3:
        raise ValueError(label + ' debe tener tres coordenadas')
    if any(isinstance(component, bool) or not isinstance(component, (int, float)) or
           not math.isfinite(component) for component in value):
        raise ValueError(label + ' debe contener coordenadas finitas')
    return tuple(float(component) for component in value)


def _validate_modifier_name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('modifier_name debe ser texto no vacío')


def _region_metadata_sha256(armature, region_names, allowed_bones):
    record = {
        'armature': armature.name,
        'bones': sorted((bone.name, bool(bone.use_deform), bone.get('asset_region'))
                        for bone in armature.data.bones),
        'region_names': region_names,
        'allowed_bones': {region: sorted(candidates)
                          for region, candidates in allowed_bones.items()},
    }
    payload = json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def create_armature(name, bones):
    """Create an armature from local `{name, head, tail, parent?, deform?, roll?, limits?}` bones.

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
        if set(spec) - {'name', 'head', 'tail', 'parent', 'deform', 'region', 'roll', 'limits'}:
            raise ValueError('campo desconocido en SkeletonSpec')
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
        if 'region' in spec and (not isinstance(spec['region'], str) or not spec['region']):
            raise ValueError('region inválida: ' + bone_name)
        roll = spec.get('roll', 0.0)
        if (isinstance(roll, bool) or not isinstance(roll, (int, float)) or
                not math.isfinite(roll)):
            raise ValueError('roll debe ser un ángulo finito en radianes: ' + bone_name)
        limits = spec.get('limits')
        if limits is not None:
            if (not isinstance(limits, dict) or
                    set(limits) - {'axis', 'min_radians', 'max_radians'} or
                    not {'min_radians', 'max_radians'}.issubset(limits) or
                    limits.get('axis', 'x') not in ('x', 'y', 'z') or
                    any(isinstance(limits[key], bool) or not isinstance(limits[key], (int, float)) or
                        not math.isfinite(limits[key]) for key in ('min_radians', 'max_radians')) or
                    limits['min_radians'] > limits['max_radians']):
                raise ValueError('límites angulares inválidos: ' + bone_name)
        normalized.append({'name': bone_name, 'head': head, 'tail': tail,
                           'parent': parent, 'deform': deform, 'roll': float(roll),
                           'region': spec.get('region'),
                           'limits': (dict(limits, axis=limits.get('axis', 'x'))
                                      if limits is not None else None)})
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
    root_bones = [item for item in normalized if item['parent'] is None]
    if len(root_bones) != 1 or root_bones[0]['deform']:
        raise ValueError('se requiere exactamente un root no deformable')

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
            bone.roll = item['roll']
            bone.use_deform = item['deform']
            edit_bones[item['name']] = bone
        for item in normalized:
            if item['parent'] is not None:
                edit_bones[item['name']].parent = edit_bones[item['parent']]
        bpy.ops.object.mode_set(mode='OBJECT')
        for item in normalized:
            if item['region'] is not None:
                armature.data.bones[item['name']]['asset_region'] = item['region']
            limits = item['limits']
            if limits is None:
                continue
            pose_bone = armature.pose.bones[item['name']]
            pose_bone.rotation_mode = 'XYZ'
            constraint = pose_bone.constraints.new('LIMIT_ROTATION')
            constraint.name = 'AssetGeneratorLimitRotation'
            constraint.owner_space = 'LOCAL'
            for axis in ('x', 'y', 'z'):
                enabled = limits['axis'] == axis
                setattr(constraint, 'use_limit_' + axis, enabled)
                if enabled:
                    setattr(constraint, 'min_' + axis, limits['min_radians'])
                    setattr(constraint, 'max_' + axis, limits['max_radians'])
    except Exception:
        if bpy.context.mode == 'EDIT_ARMATURE':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(armature, do_unlink=True)
        if armature_data.users == 0:
            bpy.data.armatures.remove(armature_data)
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj in previous_selected:
            if obj.name in bpy.context.view_layer.objects:
                obj.select_set(True)
        bpy.context.view_layer.objects.active = (
            previous_active if previous_active and
            previous_active.name in bpy.context.view_layer.objects else None)
        raise
    armature.select_set(False)
    for obj in previous_selected:
        if obj.name in bpy.context.view_layer.objects:
            obj.select_set(True)
    bpy.context.view_layer.objects.active = previous_active
    return armature


def compile_motion_actions(spec):
    """Compile deterministic semantic actions to the existing RigMotionSpec format.

    Rotational amplitudes are radians. Hover amplitude is in Blender armature units.
    This pure compiler creates no Blender objects; pass its result to build_rig_motion.
    """
    top_fields = {'version', 'mode', 'root', 'bones', 'clips'}
    if (not isinstance(spec, dict) or set(spec) != top_fields or
            spec.get('version') != 1 or isinstance(spec.get('version'), bool)):
        raise ValueError('MotionActionsSpec requiere version 1 y campos exactos')

    bones = spec['bones']
    clips = spec['clips']
    root = spec['root']
    if (not isinstance(bones, list) or not 2 <= len(bones) <= 256 or
            not isinstance(clips, list) or not 1 <= len(clips) <= 32):
        raise ValueError('MotionActionsSpec requiere 2..256 huesos y 1..32 clips')
    if not isinstance(root, str) or not root:
        raise ValueError('root debe ser texto no vacío')

    names = []
    for bone in bones:
        if not isinstance(bone, dict) or not isinstance(bone.get('name'), str) or not bone['name']:
            raise ValueError('cada bone requiere name')
        names.append(bone['name'])
    if len(names) != len(set(names)) or root not in names:
        raise ValueError('bones debe tener nombres únicos e incluir root')

    mode = spec['mode']
    if not isinstance(mode, str) or mode not in ('skinned', 'rigid', 'hybrid'):
        raise ValueError('mode debe ser skinned, rigid o hybrid')
    deform_bones = [bone for bone in bones if bone.get('deform', True)]
    if mode == 'skinned' and not deform_bones:
        raise ValueError('mode skinned requiere huesos deformables')
    if mode == 'rigid' and deform_bones:
        raise ValueError('mode rigid no admite huesos deformables')
    if mode == 'hybrid' and not deform_bones:
        raise ValueError('mode hybrid requiere huesos deformables')

    clip_fields = {'name', 'start', 'end', 'fps', 'loop', 'root_motion',
                   'sample_count', 'actions'}
    action_fields = {'type', 'bones', 'axis', 'amplitude', 'cycles',
                     'phase_radians', 'phase_step_radians', 'target'}
    supported_actions = {'bend', 'flutter', 'open_close', 'idle', 'coil', 'hover', 'look_at'}
    bones_by_name = {bone['name']: bone for bone in bones}
    compiled = []
    clip_names = set()
    for clip in clips:
        if not isinstance(clip, dict) or set(clip) != clip_fields:
            raise ValueError('cada clip requiere campos exactos de MotionActionsSpec')
        name = clip['name']
        start_frame, end_frame = clip['start'], clip['end']
        if (not isinstance(name, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or
                name in clip_names):
            raise ValueError('nombres de clip seguros y únicos requeridos')
        clip_names.add(name)
        if (isinstance(start_frame, bool) or not isinstance(start_frame, int) or
                isinstance(end_frame, bool) or not isinstance(end_frame, int) or
                end_frame <= start_frame):
            raise ValueError('rango de frames inválido en ' + name)
        sample_count = clip['sample_count']
        if (isinstance(sample_count, bool) or not isinstance(sample_count, int) or
                not 2 <= sample_count <= 256 or sample_count > end_frame - start_frame + 1):
            raise ValueError('sample_count debe ser 2..256 y caber en el rango del clip')
        fps = clip['fps']
        if (not _is_finite_number(fps) or not 0 < fps <= 120 or
                not isinstance(clip['loop'], bool) or
                clip['root_motion'] not in ('preserve', 'in_place')):
            raise ValueError('FPS, loop o root_motion inválido en ' + name)
        actions = clip['actions']
        if not isinstance(actions, list) or not 1 <= len(actions) <= 128:
            raise ValueError('actions requiere entre 1 y 128 elementos')

        normalized_actions = []
        for action in actions:
            if not isinstance(action, dict) or set(action) - action_fields:
                raise ValueError('action contiene campos adicionales o no es un objeto')
            kind = action['type']
            targets = action['bones']
            if not isinstance(kind, str) or kind not in supported_actions:
                raise ValueError('acción no soportada: ' + str(kind))
            if kind == 'look_at':
                if ('target' not in action or any(field in action for field in
                        ('axis', 'cycles', 'phase_radians', 'phase_step_radians'))):
                    raise ValueError('look_at requiere target y no admite axis, cycles ni phase_step_radians')
                target = action['target']
                if (not isinstance(target, (list, tuple)) or len(target) != 3 or
                        any(not _is_finite_number(value) or abs(value) > 1e6 for value in target)):
                    raise ValueError('look_at target debe ser un vector finito en espacio armature')
                amplitude = action.get('amplitude', 1.0)
                if not _is_finite_number(amplitude) or not 0 < amplitude <= 1:
                    raise ValueError('look_at amplitude es el peso de mezcla entre 0 y 1')
                if clip['loop']:
                    raise ValueError('look_at produce una transición no cíclica; loop debe ser false')
                axis = None
            else:
                if not {'axis', 'amplitude'}.issubset(action) or 'target' in action:
                    raise ValueError('la acción requiere axis y amplitude, sin target')
                axis = action['axis']
                amplitude = action['amplitude']
                if not isinstance(axis, str) or axis not in ('x', 'y', 'z'):
                    raise ValueError('action axis debe ser x, y o z')
            if (not isinstance(targets, list) or not 1 <= len(targets) <= len(names) or
                    any(not isinstance(target, str) or target not in names for target in targets) or
                    len(targets) != len(set(targets))):
                raise ValueError('action bones debe referir huesos únicos existentes')
            cycles = action.get('cycles', 1)
            phase = action.get('phase_radians', 0.0)
            phase_step = action.get('phase_step_radians', 0.0)
            if kind != 'look_at':
                amplitude_limit = 1000.0 if kind == 'hover' else 2 * math.pi
                if not _is_finite_number(amplitude) or not 0 <= amplitude <= amplitude_limit:
                    raise ValueError('action amplitude fuera de rango o no finita')
                if (isinstance(cycles, bool) or not isinstance(cycles, int) or not 1 <= cycles <= 32 or
                        not _is_finite_number(phase) or not _is_finite_number(phase_step) or
                        abs(phase) > 1e6 or abs(phase_step) > 2 * math.pi):
                    raise ValueError('cycles o fase inválidos')
            if kind == 'hover' and (targets != [root] or clip['root_motion'] != 'preserve'):
                raise ValueError('hover requiere solo el root y root_motion preserve')
            if kind == 'open_close' and cycles != 1:
                raise ValueError('open_close solo admite un ciclo suave por clip')
            normalized = {
                'type': kind, 'bones': targets, 'axis': axis, 'amplitude': float(amplitude),
                'cycles': cycles, 'phase_radians': float(phase),
                'phase_step_radians': float(phase_step),
            }
            if kind == 'look_at':
                normalized['target'] = tuple(float(value) for value in target)
            normalized_actions.append(normalized)

        tracks = []
        for bone_name in names:
            keys = []
            for sample in range(sample_count):
                t = sample / (sample_count - 1)
                frame = round(start_frame + t * (end_frame - start_frame))
                rotation = [0.0, 0.0, 0.0]
                translation = [0.0, 0.0, 0.0]
                for action in normalized_actions:
                    if bone_name not in action['bones']:
                        continue
                    if action['type'] == 'look_at':
                        bone = bones_by_name[bone_name]
                        head = Vector(bone['head'])
                        rest_direction = Vector(bone['tail']) - head
                        target_direction = Vector(action['target']) - head
                        if target_direction.length <= 1e-8 or rest_direction.length <= 1e-8:
                            raise ValueError('look_at requiere target distinto del head y hueso con longitud')
                        rest_direction.normalize()
                        target_direction.normalize()
                        rest_basis = Vector((0.0, 1.0, 0.0)).rotation_difference(rest_direction)
                        roll = float(bone.get('roll', 0.0))
                        rest_basis = rest_basis @ Quaternion((0.0, 1.0, 0.0), roll)
                        world_delta = rest_direction.rotation_difference(target_direction)
                        local_delta = rest_basis.inverted() @ world_delta @ rest_basis
                        blend = action['amplitude'] * (t * t * (3.0 - 2.0 * t))
                        local_rotation = Quaternion().slerp(local_delta, blend).to_euler('XYZ')
                        for component in range(3):
                            rotation[component] += local_rotation[component]
                        continue
                    index = action['bones'].index(bone_name)
                    angle = (2 * math.pi * action['cycles'] * t + action['phase_radians'] +
                             index * action['phase_step_radians'])
                    value = action['amplitude'] * math.sin(angle)
                    if action['type'] == 'open_close':
                        value = action['amplitude'] * math.sin(math.pi * t) ** 2
                    axis_index = {'x': 0, 'y': 1, 'z': 2}[action['axis']]
                    if action['type'] == 'hover':
                        translation[axis_index] += value
                    else:
                        rotation[axis_index] += value
                keys.append({'frame': frame, 'rotation': rotation, 'translation': translation})
            tracks.append({'bone': bone_name, 'keys': keys})
        compiled.append({
            'name': name, 'start': start_frame, 'end': end_frame, 'fps': float(fps),
            'loop': clip['loop'], 'root_motion': clip['root_motion'], 'tracks': tracks,
        })
    return {'version': 1, 'mode': mode, 'root': root, 'bones': bones, 'clips': compiled}


def build_rig_motion(spec, armature_name=None, coordinate_space='local'):
    """Build a Blender armature and deterministic keyframes from a small rig-motion spec."""
    if (not isinstance(spec, dict) or isinstance(spec.get('version'), bool) or
            spec.get('version') != 1):
        raise ValueError('RigMotionSpec requiere version 1')
    mode = spec.get('mode')
    if mode not in ('skinned', 'rigid', 'hybrid'):
        raise ValueError('mode debe ser skinned, rigid o hybrid')
    if coordinate_space not in ('local', 'world'):
        raise ValueError('coordinate_space debe ser local o world')
    bones = spec.get('bones')
    clips = spec.get('clips')
    if (set(spec) != {'version', 'mode', 'root', 'bones', 'clips'} or
            not isinstance(bones, list) or not 2 <= len(bones) <= 256 or
            not isinstance(clips, list) or not 1 <= len(clips) <= 32):
        raise ValueError('bones requiere root y al menos otro hueso; clips no puede estar vacío')
    if any(not isinstance(item, dict) or not isinstance(item.get('name'), str) or
           not item.get('name') for item in bones):
        raise ValueError('cada hueso requiere un nombre de texto no vacío')
    names = [item['name'] for item in bones]
    if len(names) != len(set(names)) or spec.get('root') not in names:
        raise ValueError('nombres de hueso o root inválidos')
    roots = [item for item in bones if item.get('parent') is None]
    if len(roots) != 1 or roots[0]['name'] != spec['root'] or roots[0].get('deform') is not False:
        raise ValueError('root debe ser único y no deformable')
    deform_bones = [item for item in bones if item.get('deform', True)]
    if mode == 'skinned' and not deform_bones:
        raise ValueError('mode skinned requiere al menos un hueso deformable')
    if mode == 'rigid' and deform_bones:
        raise ValueError('mode rigid requiere que todos los huesos sean no deformables')
    if mode == 'hybrid' and not deform_bones:
        raise ValueError('mode hybrid requiere huesos deformables además del root rígido')
    # Validate all clip data before creating armature/action datablocks.
    clip_fields = {'name', 'start', 'end', 'fps', 'loop', 'root_motion', 'tracks'}
    if any(not isinstance(clip, dict) or not isinstance(clip.get('name'), str)
           for clip in clips):
        raise ValueError('cada clip requiere nombre de texto')
    clip_names = [clip['name'] for clip in clips]
    if len(set(clip_names)) != len(clip_names):
        raise ValueError('clip names deben ser únicos')
    for clip in clips:
        if (not isinstance(clip, dict) or set(clip) != clip_fields or
                not isinstance(clip.get('name'), str) or
                not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', clip['name'])):
            raise ValueError('cada clip requiere campos exactos y nombre seguro')
        start, end, fps = clip['start'], clip['end'], clip['fps']
        if (isinstance(start, bool) or not isinstance(start, int) or
                isinstance(end, bool) or not isinstance(end, int) or end <= start or
                isinstance(fps, bool) or not isinstance(fps, (int, float)) or
                not math.isfinite(fps) or not 0 < fps <= 120 or
                not isinstance(clip['loop'], bool) or
                clip['root_motion'] not in ('preserve', 'in_place')):
            raise ValueError('rango, fps, loop o root_motion inválido en ' + clip['name'])
        tracks = clip['tracks']
        if not isinstance(tracks, list) or not 1 <= len(tracks) <= 256:
            raise ValueError('tracks debe tener entre 1 y 256 elementos en ' + clip['name'])
        tracked = set()
        for track in tracks:
            if not isinstance(track, dict) or set(track) != {'bone', 'keys'}:
                raise ValueError('track requiere solo bone y keys en ' + clip['name'])
            bone_name = track['bone']
            if (not isinstance(bone_name, str) or bone_name not in names or
                    bone_name in tracked):
                raise ValueError('track de hueso inválido o repetido: ' + str(bone_name))
            tracked.add(bone_name)
            keys = track['keys']
            if not isinstance(keys, list) or len(keys) < 2 or len(keys) > 256:
                raise ValueError('keys requiere entre 2 y 256 claves en ' + bone_name)
            frames = []
            bone_spec = next(item for item in bones if item['name'] == bone_name)
            limits = bone_spec.get('limits')
            rotation_kinds = set()
            for key in keys:
                if (not isinstance(key, dict) or
                        set(key) - {'frame', 'rotation', 'rotation_quaternion', 'translation', 'easing'} or
                        'frame' not in key or
                        (('rotation' in key) == ('rotation_quaternion' in key))):
                    raise ValueError('cada key requiere frame y exactamente una rotación en ' + bone_name)
                frame = key['frame']
                if isinstance(frame, bool) or not isinstance(frame, int) or not start <= frame <= end:
                    raise ValueError('keyframe fuera del clip en ' + bone_name)
                frames.append(frame)
                if 'rotation' in key:
                    rotation_kinds.add('euler')
                    rotation = _finite_point(key['rotation'], 'rotation en ' + bone_name)
                else:
                    rotation_kinds.add('quaternion')
                    raw_quaternion = key['rotation_quaternion']
                    if (not isinstance(raw_quaternion, (list, tuple)) or len(raw_quaternion) != 4 or
                            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                                not math.isfinite(value) for value in raw_quaternion)):
                        raise ValueError('rotation_quaternion debe ser [w,x,y,z] finito en ' + bone_name)
                    quaternion = Quaternion(raw_quaternion)
                    if quaternion.length <= 1e-8:
                        raise ValueError('rotation_quaternion no puede ser cero en ' + bone_name)
                    rotation = tuple(quaternion.normalized().to_euler('XYZ'))
                if limits is not None:
                    axis_index = {'x': 0, 'y': 1, 'z': 2}[limits.get('axis', 'x')]
                    if not limits['min_radians'] - 1e-6 <= rotation[axis_index] <= limits['max_radians'] + 1e-6:
                        raise ValueError('key rotation excede el límite local de ' + bone_name)
                if 'translation' in key:
                    _finite_point(key['translation'], 'translation en ' + bone_name)
                if key.get('easing', 'linear') not in ('linear', 'ease_in', 'ease_out', 'ease_in_out'):
                    raise ValueError('easing inválido en ' + clip['name'])
            if len(rotation_kinds) != 1:
                raise ValueError('una pista no puede mezclar Euler y quaternion: ' + bone_name)
            if frames != sorted(set(frames)):
                raise ValueError('keyframes deben ser únicos y ordenados en ' + bone_name)
            if frames[0] != start or frames[-1] != end:
                raise ValueError('cada track debe cubrir los extremos start/end del clip: ' + bone_name)
        missing_tracks = set(names) - tracked
        if missing_tracks:
            raise ValueError('cada clip debe declarar pistas para todo el skeleton; faltan: ' +
                             ', '.join(sorted(missing_tracks)))
    armature = create_armature(armature_name or spec['root'], bones)
    actions = []
    created_actions = []
    try:
        original_frame = bpy.context.scene.frame_current
        original_range = (bpy.context.scene.frame_start, bpy.context.scene.frame_end)
        original_fps = bpy.context.scene.render.fps
        original_fps_base = bpy.context.scene.render.fps_base
        for clip in clips:
            if (not isinstance(clip, dict) or not isinstance(clip.get('name'), str) or
                    not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', clip['name'])):
                raise ValueError('clip name inválido')
            start, end = clip.get('start'), clip.get('end')
            fps = clip.get('fps')
            if (isinstance(start, bool) or not isinstance(start, int) or
                    isinstance(end, bool) or not isinstance(end, int) or end <= start or
                    isinstance(fps, bool) or not isinstance(fps, (int, float)) or
                    not math.isfinite(fps) or not 0 < fps <= 120):
                raise ValueError('rango o fps inválido en ' + clip['name'])
            if clip.get('root_motion') not in ('preserve', 'in_place'):
                raise ValueError('root_motion inválido en ' + clip['name'])
            action = bpy.data.actions.new(clip['name'])
            created_actions.append(action)
            armature.animation_data_create()
            if hasattr(action, 'slots') and len(action.slots):
                action_slot = action.slots.new(id_type='OBJECT', name=armature.name)
                armature.animation_data.action = action
                armature.animation_data.action_slot = action_slot
            else:
                armature.animation_data.action = action
            tracked = set()
            for track in clip.get('tracks', []):
                if not isinstance(track, dict):
                    raise ValueError('track debe ser un objeto')
                bone_name = track.get('bone')
                pose_bone = armature.pose.bones.get(bone_name)
                if pose_bone is None or bone_name in tracked:
                    raise ValueError('track de hueso inválido o repetido: ' + str(bone_name))
                tracked.add(bone_name)
                keys = track.get('keys', [])
                if not isinstance(keys, list) or any(not isinstance(key, dict) for key in keys):
                    raise ValueError('keys debe ser lista de objetos')
                frames = [key.get('frame') for key in keys]
                if (len(frames) < 2 or any(isinstance(frame, bool) or not isinstance(frame, int) for frame in frames) or
                        frames != sorted(set(frames)) or frames[0] < start or frames[-1] > end):
                    raise ValueError('keyframes deben ser únicos, ordenados y estar en el clip')
                if frames[0] != start or frames[-1] != end:
                    raise ValueError('cada track debe cubrir los extremos start/end del clip: ' + str(bone_name))
                bone_spec = next(item for item in bones if item['name'] == bone_name)
                bone_limits = bone_spec.get('limits')
                if bone_limits is not None:
                    axis_index = {'x': 0, 'y': 1, 'z': 2}[bone_limits.get('axis', 'x')]
                    minimum, maximum = bone_limits['min_radians'], bone_limits['max_radians']
                    for key in keys:
                        if 'rotation_quaternion' in key:
                            key_rotation = tuple(Quaternion(key['rotation_quaternion']).normalized().to_euler('XYZ'))
                        else:
                            key_rotation = _finite_point(key.get('rotation'), 'rotation en ' + bone_name)
                        if key_rotation[axis_index] < minimum - 1e-6 or key_rotation[axis_index] > maximum + 1e-6:
                            raise ValueError('key rotation excede el límite local {} de {}'.format(
                                'xyz'[axis_index], bone_name))
                quaternion_track = 'rotation_quaternion' in keys[0]
                pose_bone.rotation_mode = 'QUATERNION' if quaternion_track else 'XYZ'
                previous_quaternion = None
                for key in keys:
                    if quaternion_track:
                        quaternion = Quaternion(key['rotation_quaternion']).normalized()
                        if previous_quaternion is not None and previous_quaternion.dot(quaternion) < 0:
                            quaternion = Quaternion(tuple(-component for component in quaternion))
                        pose_bone.rotation_quaternion = quaternion
                        previous_quaternion = quaternion.copy()
                        pose_bone.keyframe_insert(data_path='rotation_quaternion', frame=key['frame'], group=bone_name)
                    else:
                        rotation = _finite_point(key.get('rotation'), 'rotation en ' + bone_name)
                        for axis, value in enumerate(rotation):
                            pose_bone.rotation_euler[axis] = value
                        pose_bone.keyframe_insert(data_path='rotation_euler', frame=key['frame'], group=bone_name)
                    if 'translation' in key:
                        translation = _finite_point(key['translation'], 'translation en ' + bone_name)
                        if bone_name == spec['root'] and clip['root_motion'] == 'in_place':
                            translation = (0.0, 0.0, 0.0)
                        elif coordinate_space == 'world':
                            translation = tuple(armature.matrix_world.inverted_safe() @ Vector(translation))
                        pose_bone.location = translation
                        pose_bone.keyframe_insert(data_path='location', frame=key['frame'], group=bone_name)
                for curve in _action_fcurves(action, armature.animation_data):
                    for point in curve.keyframe_points:
                        mode_name = next((key.get('easing', 'linear') for key in keys
                                          if key['frame'] == round(point.co.x)), 'linear')
                        if mode_name not in ('linear', 'ease_in', 'ease_out', 'ease_in_out'):
                            raise ValueError('easing inválido en ' + clip['name'])
                        point.interpolation = 'LINEAR' if mode_name == 'linear' else 'SINE'
                        if mode_name != 'linear':
                            point.easing = {'ease_in': 'EASE_IN', 'ease_out': 'EASE_OUT',
                                            'ease_in_out': 'EASE_IN_OUT'}[mode_name]
            actions.append({'name': action.name, 'start': start, 'end': end,
                            'fps': float(fps), 'loop': bool(clip.get('loop', False)),
                            'root_motion': clip['root_motion'],
                            'tracks': len(tracked), 'action': action})
        armature.animation_data.action = actions[0]['action'] if actions else None
        if actions:
            bpy.context.scene.render.fps = round(actions[0]['fps'])
            bpy.context.scene.render.fps_base = round(bpy.context.scene.render.fps / actions[0]['fps'], 6)
            bpy.context.scene.frame_start, bpy.context.scene.frame_end = actions[0]['start'], actions[0]['end']
            bpy.context.scene.frame_set(actions[0]['start'])
        return {'armature': armature, 'clips': actions, 'mode': mode}
    except Exception:
        if 'original_frame' in locals():
            scene = bpy.context.scene
            scene.render.fps, scene.render.fps_base = original_fps, original_fps_base
            scene.frame_start, scene.frame_end = original_range
            scene.frame_set(original_frame)
        bpy.data.objects.remove(armature, do_unlink=True)
        if armature.data.users == 0:
            bpy.data.armatures.remove(armature.data)
        for action in created_actions:
            if action.users == 0:
                bpy.data.actions.remove(action)
        raise


def _point_segment_distance(point, start, end):
    segment = end - start
    length_squared = segment.length_squared
    if length_squared <= 1e-16:
        return (point - start).length
    amount = max(0.0, min(1.0, (point - start).dot(segment) / length_squared))
    return (point - (start + amount * segment)).length


def bind_weights_by_distance(mesh, armature, max_influences=4, falloff=2.0,
                             epsilon=1e-5, modifier_name='AssetGeneratorArmature',
                             vertex_regions=None, region_bones=None):
    """Pesa vértices por distancia a segmentos de huesos deformables.

    Los puntos se comparan en espacio local del armature. Usa pesos inversos
    suavizados, normalizados por vértice y limita influencias. Opcionalmente,
    vertex_regions asigna una región a cada vértice y region_bones limita los
    huesos candidatos por región. Conserva grupos que no pertenecen al rig.
    """
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    _validate_modifier_name(modifier_name)
    if isinstance(max_influences, bool) or not isinstance(max_influences, int) or not 1 <= max_influences <= 32:
        raise ValueError('max_influences debe estar entre 1 y 32')
    if (isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or
            not math.isfinite(epsilon) or epsilon <= 0):
        raise ValueError('epsilon debe ser positivo y finito')
    for label, value, lower in (('falloff', falloff, 0), ('epsilon', epsilon, 0)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= lower:
            raise ValueError(label + ' debe ser positivo y finito')
    all_deform_bones = [bone for bone in armature.data.bones if bone.use_deform]
    if not all_deform_bones:
        raise ValueError('el armature no tiene huesos deformables')
    if (vertex_regions is None) != (region_bones is None):
        raise ValueError('vertex_regions y region_bones deben declararse juntos')
    regions = None
    existing_region_attribute = None
    if vertex_regions is not None:
        regions = list(vertex_regions)
        if len(regions) != len(mesh.data.vertices) or any(not isinstance(region, str) or not region for region in regions):
            raise ValueError('vertex_regions requiere una región por vértice')
        if not isinstance(region_bones, dict):
            raise ValueError('region_bones debe ser un mapa de regiones a huesos')
        available = {bone.name for bone in all_deform_bones}
        for region in set(regions):
            candidates = region_bones.get(region)
            if (not isinstance(candidates, (list, tuple)) or not candidates or
                    any(not isinstance(candidate, str) or candidate not in available for candidate in candidates) or
                    len(set(candidates)) != len(candidates)):
                raise ValueError('huesos candidatos inválidos para región: ' + region)
        region_attribute_name = 'asset_region_' + re.sub(r'[^A-Za-z0-9_]+', '_', armature.name)
        if len(region_attribute_name) > 63:
            region_digest = hashlib.sha256(armature.name.encode('utf-8')).hexdigest()[:12]
            region_attribute_name = region_attribute_name[:50] + '_' + region_digest
        existing_region_attribute = mesh.data.attributes.get(region_attribute_name)
        if existing_region_attribute is not None and (
                existing_region_attribute.domain != 'POINT' or
                existing_region_attribute.data_type != 'INT'):
            raise ValueError('Atributo regional existente incompatible: ' + region_attribute_name)
        stable_region_ids = {region: index + 1 for index, region in enumerate(sorted(set(regions)))}
        region_names = {str(identifier): region for region, identifier in stable_region_ids.items()}
        region_values = [stable_region_ids[region] for region in regions]
        region_allowed_bones = {region: list(region_bones[region])
                                for region in sorted(set(regions))}
    armature_determinant = armature.matrix_world.to_3x3().determinant()
    if not math.isfinite(armature_determinant) or abs(armature_determinant) <= 1e-12:
        raise ValueError('la transformación del armature debe ser finita y no singular')
    inverse = armature.matrix_world.inverted()
    segments = [(bone.name, inverse @ (armature.matrix_world @ bone.head_local),
                 inverse @ (armature.matrix_world @ bone.tail_local)) for bone in all_deform_bones]
    mesh_to_armature = inverse @ mesh.matrix_world
    if any(not math.isfinite(float(value)) for row in mesh_to_armature for value in row):
        raise ValueError('la transformación de la malla al armature no es finita')
    points = []
    for vertex in mesh.data.vertices:
        point = mesh_to_armature @ vertex.co
        if any(not math.isfinite(float(value)) for value in point):
            raise ValueError('coordenada no finita en vértice {}'.format(vertex.index))
        points.append(point)
    bones = list(all_deform_bones)
    groups = {}
    for bone in bones:
        old = mesh.vertex_groups.get(bone.name)
        if old is not None:
            groups[bone.name] = old
        else:
            groups[bone.name] = mesh.vertex_groups.new(name=bone.name)
    index_groups = {group.index: group for group in groups.values()}
    assignments = [(vertex.index, assignment.group) for vertex in mesh.data.vertices
                   for assignment in vertex.groups if assignment.group in index_groups]
    planned_weights = []
    for vertex, point in zip(mesh.data.vertices, points):
        allowed = set(region_bones[regions[vertex.index]]) if regions is not None else None
        candidates = [segment for segment in segments if allowed is None or segment[0] in allowed]
        distances = sorted((_point_segment_distance(point, start, end), bone_name)
                           for bone_name, start, end in candidates)[:max_influences]
        if not distances:
            raise ValueError('La región no tiene huesos candidatos: ' + str(regions[vertex.index]))
        exact = [item for item in distances if item[0] <= epsilon]
        if exact:
            weights = [(bone_name, 1.0 / len(exact)) for _distance, bone_name in exact]
        else:
            raw = [(bone_name, 1.0 / max(distance, epsilon) ** float(falloff))
                   for distance, bone_name in distances]
            total = sum(weight for _name, weight in raw)
            weights = [(bone_name, weight / total) for bone_name, weight in raw]
        planned_weights.append((vertex.index, weights))
    try:
        for vertex_index, group_index in assignments:
            index_groups[group_index].remove([vertex_index])
        for vertex_index, weights in planned_weights:
            for bone_name, weight in weights:
                groups[bone_name].add([vertex_index], weight, 'REPLACE')
    except Exception:
        raise
    if regions is not None:
        region_attribute = existing_region_attribute
        if region_attribute is None:
            region_attribute = mesh.data.attributes.new(
                name=region_attribute_name, type='INT', domain='POINT')
        region_attribute.data.foreach_set('value', region_values)
        mesh.data[region_attribute_name + '_names'] = json.dumps(
            region_names, sort_keys=True, separators=(',', ':'))
        mesh.data[region_attribute_name + '_allowed_bones'] = json.dumps(
            region_allowed_bones, sort_keys=True, separators=(',', ':'))
        mesh.data[region_attribute_name + '_armature'] = armature.name
        mesh.data[region_attribute_name + '_sha256'] = _region_metadata_sha256(
            armature, region_names, region_allowed_bones)
    modifier = next((item for item in mesh.modifiers
                     if item.type == 'ARMATURE' and item.object == armature), None)
    if modifier is None:
        modifier = mesh.modifiers.new(modifier_name, 'ARMATURE')
        modifier.object = armature
    return {'vertices': len(mesh.data.vertices), 'bones': len(bones),
            'max_influences': max_influences,
            'weight_method': 'region_constrained_distance' if regions is not None else 'inverse_segment_distance',
            'region_attribute': region_attribute_name if regions is not None else None}


def bind_weights_by_regions(mesh, armature, vertex_regions, max_influences=4,
                            falloff=2.0, epsilon=1e-5,
                            modifier_name='AssetGeneratorArmature'):
    """Bind by distance while restricting vertices to each bone's SkeletonSpec region."""
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    region_bones = {}
    for bone in armature.data.bones:
        region = bone.get('asset_region')
        if bone.use_deform and isinstance(region, str) and region:
            region_bones.setdefault(region, []).append(bone.name)
    if not region_bones:
        raise ValueError('El armature no tiene regiones semánticas en huesos deformables')
    return bind_weights_by_distance(
        mesh, armature, max_influences=max_influences, falloff=falloff,
        epsilon=epsilon, modifier_name=modifier_name,
        vertex_regions=vertex_regions, region_bones=region_bones)


def bind_weights_by_sections(mesh, armature, section_bones, section_coordinates=None,
                             max_influences=4, transition=0.0,
                             modifier_name='AssetGeneratorArmature',
                             parameter_attribute='asset_sweep_parameter'):
    """Weight a longitudinal mesh from its per-ring parameters and bone spans.

    `section_coordinates` has one normalized value per vertex. When omitted,
    the normalized values are read from the mesh point attribute named by
    `parameter_attribute` (produced by `surfaces.sweep`). `section_bones`
    is an ordered list of `{start, end, bone}` spans in the same parameter
    domain. Adjacent spans blend over `transition` on each side of their seam.
    This avoids nearest-in-3D assignments across nearby limbs or folded tails.
    """
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    if not mesh.data.vertices:
        raise ValueError('mesh debe contener vértices para el binding longitudinal')
    _validate_modifier_name(modifier_name)
    if isinstance(max_influences, bool) or not isinstance(max_influences, int) or not 1 <= max_influences <= 32:
        raise ValueError('max_influences debe estar entre 1 y 32')
    if not _is_finite_number(transition) or transition < 0:
        raise ValueError('transition debe ser finita y no negativa')
    if section_coordinates is None:
        if not isinstance(parameter_attribute, str) or not parameter_attribute:
            raise ValueError('parameter_attribute debe ser texto no vacío')
        attribute = mesh.data.attributes.get(parameter_attribute)
        if (attribute is None or attribute.domain != 'POINT' or
                attribute.data_type != 'FLOAT'):
            raise ValueError('Falta el atributo FLOAT/POINT de parámetro longitudinal: ' +
                             parameter_attribute)
        coordinates = [item.value for item in attribute.data]
        profile_vertices = mesh.get('sweep_profile_vertices')
        closed_profile = mesh.get('sweep_closed_profile')
        if (isinstance(profile_vertices, bool) or not isinstance(profile_vertices, int) or
                profile_vertices < (3 if closed_profile is True else 2) or
                not isinstance(closed_profile, bool) or
                mesh.get('sweep_parameter_domain') != 'normalized_control_point_span' or
                len(mesh.data.vertices) % profile_vertices):
            raise ValueError('el mesh carece de metadatos de anillos sweep compatibles')
        ring_parameters = []
        for ring_start in range(0, len(coordinates), profile_vertices):
            ring = coordinates[ring_start:ring_start + profile_vertices]
            if (not ring or any(not math.isfinite(value) for value in ring) or
                    max(ring) - min(ring) > 1e-6):
                raise ValueError('cada anillo sweep debe tener un único parámetro finito')
            ring_parameters.append(sum(ring) / len(ring))
        if (not ring_parameters or abs(ring_parameters[0]) > 1e-6 or
                abs(ring_parameters[-1] - 1.0) > 1e-6 or
                any(first >= second for first, second in
                    zip(ring_parameters, ring_parameters[1:]))):
            raise ValueError('los parámetros de anillo sweep deben avanzar estrictamente de 0 a 1')
    else:
        coordinates = _bounded_list(section_coordinates, len(mesh.data.vertices),
                                    'section_coordinates')
    spans = _bounded_list(section_bones, MAX_LONGITUDINAL_SPANS, 'section_bones')
    if len(coordinates) != len(mesh.data.vertices) or not spans:
        raise ValueError('se requiere un parámetro por vértice y al menos un span')
    if any(not _is_finite_number(value) or not 0 <= value <= 1
           for value in coordinates):
        raise ValueError('section_coordinates debe contener valores entre 0 y 1')
    deform = {bone.name for bone in armature.data.bones if bone.use_deform}
    normalized = []
    for span in spans:
        if not isinstance(span, dict) or set(span) != {'start', 'end', 'bone'}:
            raise ValueError('cada span requiere start, end y bone')
        start, end, bone = span['start'], span['end'], span['bone']
        if (not _is_finite_number(start) or not _is_finite_number(end) or
                not 0 <= start < end <= 1 or
                not isinstance(bone, str) or bone not in deform):
            raise ValueError('span inválido o hueso no deformable')
        normalized.append((float(start), float(end), bone))
    normalized.sort()
    if len({span[2] for span in normalized}) != len(normalized):
        raise ValueError('cada hueso puede aparecer en un solo span longitudinal')
    if any(first[1] > second[0] for first, second in zip(normalized, normalized[1:])):
        raise ValueError('los spans no pueden solaparse')
    if normalized[0][0] > 0 or normalized[-1][1] < 1:
        raise ValueError('los spans deben cubrir [0,1]')
    if any(abs(first[1] - second[0]) > 1e-9
           for first, second in zip(normalized, normalized[1:])):
        raise ValueError('los spans deben cubrir [0,1] sin huecos')
    if transition > min(end - start for start, end, _bone in normalized) * 0.5 + 1e-12:
        raise ValueError('transition no puede exceder la mitad del span más corto')
    span_starts = [span[0] for span in normalized]
    span_ends = [span[1] for span in normalized]
    names = {span[2] for span in normalized}
    section_regions = {bone.name: bone.get('asset_region')
                       for bone in armature.data.bones
                       if bone.use_deform and isinstance(bone.get('asset_region'), str)}
    section_region_values = None
    section_region_names = None
    section_region_allowed_bones = None
    if all(section_regions.get(span[2]) for span in normalized):
        region_attribute_name = 'asset_region_' + re.sub(r'[^A-Za-z0-9_]+', '_', armature.name)
        if len(region_attribute_name) > 63:
            region_digest = hashlib.sha256(armature.name.encode('utf-8')).hexdigest()[:12]
            region_attribute_name = region_attribute_name[:50] + '_' + region_digest
        stable_region_ids = {region: index + 1
                             for index, region in enumerate(sorted({section_regions[span[2]]
                                                                    for span in normalized}))}
        existing_region_attribute = mesh.data.attributes.get(region_attribute_name)
        if existing_region_attribute is not None and (existing_region_attribute.domain != 'POINT' or
                                                       existing_region_attribute.data_type != 'INT'):
            raise ValueError('Atributo regional existente incompatible: ' + region_attribute_name)
        section_region_values = []
        for coordinate in coordinates:
            selected_index = min(bisect.bisect_left(span_ends, coordinate),
                                 len(normalized) - 1)
            selected = normalized[selected_index]
            section_region_values.append(stable_region_ids[section_regions[selected[2]]])
        section_region_names = {str(identifier): region
                                for region, identifier in stable_region_ids.items()}
        spans_by_region = {}
        for start, end, bone_name in normalized:
            region = section_regions[bone_name]
            spans_by_region.setdefault(region, []).append((start, end, bone_name))
        section_region_allowed_bones = {}
        for region, region_spans in spans_by_region.items():
            allowed_bones = set()
            for region_start, region_end, _region_bone in region_spans:
                first_intersecting = bisect.bisect_left(
                    span_ends, region_start - transition)
                after_last_intersecting = bisect.bisect_right(
                    span_starts, region_end + transition)
                allowed_bones.update(
                    bone_name for _start, _end, bone_name in
                    normalized[first_intersecting:after_last_intersecting])
            section_region_allowed_bones[region] = sorted(allowed_bones)
    else:
        region_attribute_name = None
    deform_bones = [bone for bone in armature.data.bones if bone.use_deform]
    groups = {}
    for bone in deform_bones:
        if bone.name not in names:
            continue
        group = mesh.vertex_groups.get(bone.name)
        if group is None:
            group = mesh.vertex_groups.new(name=bone.name)
        groups[bone.name] = group
    index_groups = {group.index: group for bone in deform_bones
                    if (group := mesh.vertex_groups.get(bone.name)) is not None}
    def iter_planned_weights():
        for vertex, coordinate in zip(mesh.data.vertices, coordinates):
            containing_index = min(max(bisect.bisect_right(span_starts, coordinate) - 1, 0),
                                  len(normalized) - 1)
            first_candidate = max(0, containing_index - 1)
            last_candidate = min(len(normalized), containing_index + 2)
            candidates = normalized[first_candidate:last_candidate]
            active = []
            for start, end, bone in candidates:
                weight = 1.0 if start <= coordinate <= end else 0.0
                if transition > 0:
                    if coordinate < start and start - coordinate < transition:
                        weight = 1.0 - (start - coordinate) / transition
                    elif coordinate > end and coordinate - end < transition:
                        weight = 1.0 - (coordinate - end) / transition
                if weight > 0:
                    active.append((bone, weight))
            if not active:
                nearest = min(candidates, key=lambda span: min(
                    abs(coordinate-span[0]), abs(coordinate-span[1])))
                active = [(nearest[2], 1.0)]
            if len(active) > max_influences:
                active = sorted(active, key=lambda item: (-item[1], item[0]))[:max_influences]
            total = sum(weight for _, weight in active)
            if not math.isfinite(total) or total <= 0:
                raise ValueError('pesos longitudinales sin suma positiva en vértice {}'.format(
                    vertex.index))
            yield vertex.index, [(bone, weight / total) for bone, weight in active]

    # Validate every result before changing any vertex group, while keeping
    # only one vertex's small influence list in memory at a time.
    for _vertex_index, _active in iter_planned_weights():
        pass
    for vertex in mesh.data.vertices:
        existing_groups = [assignment.group for assignment in vertex.groups
                           if assignment.group in index_groups]
        for group_index in existing_groups:
            index_groups[group_index].remove([vertex.index])
    for vertex_index, active in iter_planned_weights():
        for bone, weight in active:
            groups[bone].add([vertex_index], weight, 'REPLACE')
    if section_region_values is not None:
        region_attribute = mesh.data.attributes.get(region_attribute_name)
        if region_attribute is None:
            region_attribute = mesh.data.attributes.new(
                name=region_attribute_name, type='INT', domain='POINT')
        region_attribute.data.foreach_set('value', section_region_values)
        mesh.data[region_attribute_name + '_names'] = json.dumps(
            section_region_names, sort_keys=True, separators=(',', ':'))
        mesh.data[region_attribute_name + '_allowed_bones'] = json.dumps(
            section_region_allowed_bones, sort_keys=True, separators=(',', ':'))
        mesh.data[region_attribute_name + '_armature'] = armature.name
        mesh.data[region_attribute_name + '_sha256'] = _region_metadata_sha256(
            armature, section_region_names, section_region_allowed_bones)
    modifier = next((item for item in mesh.modifiers
                     if item.type == 'ARMATURE' and item.object == armature), None)
    if modifier is None:
        modifier = mesh.modifiers.new(modifier_name, 'ARMATURE')
        modifier.object = armature
    return {'vertices': len(mesh.data.vertices), 'spans': len(normalized),
            'bones': len(names), 'weight_method': 'longitudinal_section_parameters',
            'region_attribute': region_attribute_name,
            'coordinate_source': ('mesh_attribute' if section_coordinates is None
                                  else 'explicit')}


def normalize_weights(mesh, armature, epsilon=1e-8, max_influences=4):
    """Normaliza y limita por vértice las influencias del rig, preservando otros grupos."""
    if not isinstance(mesh, bpy.types.Object) or mesh.type != 'MESH':
        raise ValueError('mesh debe ser un objeto MESH')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un objeto ARMATURE')
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or not math.isfinite(epsilon) or epsilon <= 0:
        raise ValueError('epsilon debe ser positivo y finito')
    if isinstance(max_influences, bool) or not isinstance(max_influences, int) or not 1 <= max_influences <= 32:
        raise ValueError('max_influences debe estar entre 1 y 32')
    regional_report = validate_skinning(mesh, armature, max_influences=max_influences)
    regional_metadata_error = regional_report.get('region_validation', {}).get('metadata_error')
    if regional_metadata_error:
        raise ValueError('No se normalizan pesos con metadatos regionales inválidos: ' +
                         regional_metadata_error)
    bone_names = {bone.name for bone in armature.data.bones if bone.use_deform}
    groups = {group.index: group for group in mesh.vertex_groups if group.name in bone_names}
    normalized = 0
    unweighted = []
    pruned = 0
    assignments_by_vertex = []
    removed_assignments = []
    for vertex in mesh.data.vertices:
        entries = []
        for assignment in vertex.groups:
            group = groups.get(assignment.group)
            if group is None:
                continue
            weight = assignment.weight
            if not math.isfinite(weight) or weight < 0:
                raise ValueError('peso no finito o negativo en vértice {} / grupo {}'.format(
                    vertex.index, group.name))
            if weight > 0:
                entries.append((group, weight))
        entries.sort(key=lambda item: (-item[1], item[0].name))
        if len(entries) > max_influences:
            pruned += len(entries) - max_influences
            removed_assignments.extend((group, vertex.index)
                                       for group, _weight in entries[max_influences:])
            entries = entries[:max_influences]
        total = sum(weight for _group, weight in entries)
        if total <= epsilon:
            unweighted.append(vertex.index)
            assignments_by_vertex.append(None)
            continue
        assignments_by_vertex.append([(group, weight / total) for group, weight in entries])
    for vertex, entries in zip(mesh.data.vertices, assignments_by_vertex):
        if entries is None:
            continue
        for group, weight in entries:
            group.add([vertex.index], weight, 'REPLACE')
        normalized += 1
    for group, vertex_index in removed_assignments:
        group.remove([vertex_index])
    return {'normalized_vertices': normalized, 'unweighted_vertices': unweighted,
            'pruned_influences': pruned, 'max_influences': max_influences}


def validate_skinning(mesh, armature, max_influences=4, tolerance=1e-4,
                      allowed_auxiliary_groups=None):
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
    if allowed_auxiliary_groups is not None and (
            not isinstance(allowed_auxiliary_groups, (list, tuple, set)) or
            any(not isinstance(name, str) or not name for name in allowed_auxiliary_groups)):
        raise ValueError('allowed_auxiliary_groups debe ser una colección de nombres')
    auxiliary = set(allowed_auxiliary_groups or ())
    if (any(not isinstance(name, str) or not name for name in auxiliary) or
            auxiliary.intersection(bone.name for bone in armature.data.bones)):
        raise ValueError('Los grupos auxiliares no pueden ser huesos del armature')
    index_to_group = {group.index: group for group in mesh.vertex_groups}
    extra_groups = sorted(group.name for group in mesh.vertex_groups if group.name not in deform_names and group.name not in auxiliary)
    region_attribute = next((attribute for attribute in mesh.data.attributes
                             if attribute.domain == 'POINT' and
                             attribute.name.startswith('asset_region_') and
                             mesh.data.get(attribute.name + '_armature') == armature.name), None)
    region_leaks = []
    region_metadata_error = None
    region_names = {}
    region_allowed_bones = {}
    if region_attribute is not None:
        try:
            region_names = json.loads(mesh.data.get(region_attribute.name + '_names', '{}'))
            region_allowed_bones = json.loads(
                mesh.data.get(region_attribute.name + '_allowed_bones', '{}'))
            if (not isinstance(region_names, dict) or
                    any(not isinstance(key, str) or not isinstance(value, str) or not value
                        for key, value in region_names.items()) or
                    not isinstance(region_allowed_bones, dict) or
                    any(not isinstance(region, str) or not isinstance(candidates, list) or
                        not candidates or any(not isinstance(name, str) or not name
                                              for name in candidates)
                        for region, candidates in region_allowed_bones.items()) or
                    len(region_attribute.data) != len(mesh.data.vertices)):
                raise ValueError('mapa de regiones inválido')
            declared_regions = set(region_names.values())
            if declared_regions != set(region_allowed_bones):
                raise ValueError('los nombres de región y sus candidatos no coinciden')
            if any(not set(candidates).issubset(deform_names)
                   for candidates in region_allowed_bones.values()):
                raise ValueError('allowed_bones refiere huesos ausentes/no deformables')
            metadata_digest = mesh.data.get(region_attribute.name + '_sha256')
            if (metadata_digest is not None and metadata_digest !=
                    _region_metadata_sha256(armature, region_names, region_allowed_bones)):
                raise ValueError('SHA-256 de metadatos regionales no coincide con mesh/armature')
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            region_metadata_error = str(exc)
    unweighted, non_normalized, excessive, invalid = [], [], [], []
    for vertex in mesh.data.vertices:
        influences = []
        for assignment in vertex.groups:
            group = index_to_group.get(assignment.group)
            if group is not None and group.name in auxiliary:
                continue
            if group is None or group.name not in deform_names:
                invalid.append({'vertex': vertex.index, 'group_index': assignment.group})
            elif not math.isfinite(assignment.weight) or assignment.weight < 0:
                invalid.append({'vertex': vertex.index, 'group': group.name, 'weight': assignment.weight})
            elif assignment.weight > tolerance:
                influences.append((group.name, assignment.weight))
        if region_attribute is not None and region_metadata_error is None:
            region_id = str(region_attribute.data[vertex.index].value)
            region_name = region_names.get(region_id)
            allowed = set(region_allowed_bones.get(region_name, []))
            if region_name is None or not allowed:
                region_leaks.append({'vertex': vertex.index, 'region_id': region_id,
                                     'region': region_name, 'reason': 'region_or_bones_missing'})
            else:
                leaked = sorted(name for name, weight in influences
                                if weight > tolerance and name not in allowed)
                if leaked:
                    region_leaks.append({'vertex': vertex.index, 'region': region_name,
                                         'bones': leaked})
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
    if region_metadata_error:
        errors.append('Metadatos de regiones inválidos')
    if region_attribute is not None and region_leaks:
        errors.append('Influencias fuera de su región semántica')
    if not modifier_present:
        errors.append('Falta Armature Modifier para el armature indicado')
    return {'status': 'pass' if not errors else 'fail', 'vertices': len(mesh.data.vertices),
            'bone_count': len(deform_names), 'unweighted_vertices': unweighted,
            'non_normalized_vertices': non_normalized, 'excessive_influences': excessive,
            'invalid_assignments': invalid, 'extra_groups': extra_groups,
            'region_validation': {
                'status': ('unavailable' if region_attribute is None else
                           'fail' if region_metadata_error or region_leaks else 'pass'),
                'attribute': region_attribute.name if region_attribute is not None else None,
                'armature': armature.name if region_attribute is not None else None,
                'region_count': len(region_names), 'leaked_assignments': region_leaks,
                'metadata_error': region_metadata_error},
            'armature_modifier': modifier_present, 'errors': errors}
