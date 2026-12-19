"""Estructuras rígidas articuladas editables para entidades arbitrarias."""
import math
import bpy
from mathutils import Quaternion, Vector
from assembly import parent_keep_world
from rigging import _action_fcurves


def create_look_at_action(joint, target_world, start_frame, end_frame,
                          action_name, weight=1.0, return_to_rest=False):
    """Bake a bounded local aim transition on a rigid joint object.

    The joint's local -Y axis is treated as forward and local +Z as up. The
    target is a world-space point sampled against the parent's current pose.
    The helper creates an isolated Action and restores the object's prior
    animation assignment and transform after authoring the keys.
    """
    target_world = Vector(target_world)
    if (joint is None or not isinstance(action_name, str) or not action_name or
            action_name in bpy.data.actions):
        raise ValueError('joint y action_name únicos son obligatorios')
    if (isinstance(start_frame, bool) or not isinstance(start_frame, int) or
            isinstance(end_frame, bool) or not isinstance(end_frame, int) or
            end_frame - start_frame < 4):
        raise ValueError('el rango de aim debe contener al menos cinco frames')
    if (len(target_world) != 3 or
            any(not math.isfinite(value) or abs(value) > 1e6 for value in target_world)):
        raise ValueError('target_world debe ser un punto finito')
    if (isinstance(weight, bool) or not isinstance(weight, (int, float)) or
            not math.isfinite(weight) or not 0 < weight <= 1 or
            not isinstance(return_to_rest, bool)):
        raise ValueError('weight debe estar en (0, 1] y return_to_rest debe ser booleano')

    scene = bpy.context.scene
    original_frame = (scene.frame_current, scene.frame_subframe)
    original_mode = joint.rotation_mode
    original_euler = joint.rotation_euler.copy()
    original_quaternion = joint.rotation_quaternion.copy()
    original_axis_angle = tuple(joint.rotation_axis_angle)
    original_animation = joint.animation_data
    original_action = original_animation.action if original_animation else None
    original_slot = (getattr(original_animation, 'action_slot', None)
                     if original_animation else None)
    original_use_nla = original_animation.use_nla if original_animation else False
    original_location = joint.location.copy()
    original_scale = joint.scale.copy()
    action = bpy.data.actions.new(action_name)
    action.use_fake_user = True
    try:
        scene.frame_set(start_frame)
        bpy.context.view_layer.update()
        rest_euler = joint.rotation_euler.copy()
        rest_quaternion = joint.rotation_quaternion.copy()
        rest_axis_angle = tuple(joint.rotation_axis_angle)
        joint_origin = joint.matrix_world.translation.copy()
        parent_matrix = (joint.parent.matrix_world @ joint.matrix_parent_inverse
                         if joint.parent else joint.matrix_parent_inverse.copy())
        parent_basis = parent_matrix.to_3x3()
        if abs(parent_basis.determinant()) <= 1e-10:
            raise ValueError('el parent de {} tiene transform singular'.format(joint.name))
        direction = parent_basis.inverted() @ (target_world - joint_origin)
        if direction.length <= 1e-6:
            raise ValueError('el target coincide con la articulación {}'.format(joint.name))
        aim = direction.normalized().to_track_quat('-Y', 'Z')
        if original_mode == 'QUATERNION':
            rest = rest_quaternion.normalized()
        elif original_mode == 'AXIS_ANGLE':
            rest_axis = Vector(rest_axis_angle[1:])
            rest = (Quaternion(rest_axis.normalized(), rest_axis_angle[0])
                    if rest_axis.length > 1e-8 else Quaternion())
        else:
            rest = rest_euler.to_quaternion()
        aimed = rest.slerp(aim, float(weight)).normalized()

        joint.animation_data_create()
        animation = joint.animation_data
        if getattr(action, 'slots', None) is not None:
            slot = action.slots.new(id_type='OBJECT', name=joint.name)
            animation.action = action
            animation.action_slot = slot
        else:
            animation.action = action
        animation.use_nla = False

        approach = start_frame + max(1, round((end_frame - start_frame) * 0.3))
        hold = start_frame + max(2, round((end_frame - start_frame) * 0.72))
        quaternions = [(start_frame, rest), (approach, aimed), (hold, aimed),
                       (end_frame, rest if return_to_rest else aimed)]
        previous_euler = rest_euler.copy()
        for frame, quaternion in quaternions:
            if original_mode == 'QUATERNION':
                joint.rotation_quaternion = quaternion
                joint.keyframe_insert(data_path='rotation_quaternion', frame=frame,
                                      group=action_name)
            elif original_mode == 'AXIS_ANGLE':
                axis, angle = quaternion.to_axis_angle()
                joint.rotation_axis_angle = (angle, *tuple(axis))
                joint.keyframe_insert(data_path='rotation_axis_angle', frame=frame,
                                      group=action_name)
            else:
                euler = quaternion.to_euler(original_mode, previous_euler)
                joint.rotation_euler = euler
                joint.keyframe_insert(data_path='rotation_euler', frame=frame,
                                      group=action_name)
                previous_euler = euler.copy()
        for curve in _action_fcurves(action, animation):
            for point in curve.keyframe_points:
                point.interpolation = 'BEZIER'
                point.handle_left_type = 'AUTO_CLAMPED'
                point.handle_right_type = 'AUTO_CLAMPED'
        return action
    except Exception:
        bpy.data.actions.remove(action, do_unlink=True)
        raise
    finally:
        animation = joint.animation_data
        if animation:
            animation.action = original_action
            if original_action is not None and original_slot is not None and hasattr(animation, 'action_slot'):
                animation.action_slot = original_slot
            animation.use_nla = original_use_nla
        joint.rotation_mode = original_mode
        joint.rotation_euler = original_euler
        joint.rotation_quaternion = original_quaternion
        joint.rotation_axis_angle = original_axis_angle
        joint.location = original_location
        joint.scale = original_scale
        scene.frame_set(original_frame[0], subframe=original_frame[1])
        bpy.context.view_layer.update()


def solve_two_bone_ik(root, target, upper_length, lower_length, pole=(0, -1, 0),
                      tolerance=1e-5):
    """Solve a two-segment chain in world space with an explicit pole direction.

    Returns root, joint and reachable end positions. Targets outside the
    reachable annulus fail instead of silently changing segment lengths.
    """
    root, target, pole = (Vector(value) for value in (root, target, pole))
    for label, value in (('root', root), ('target', target), ('pole', pole)):
        if any(not math.isfinite(component) for component in value):
            raise ValueError(label + ' debe ser finito')
    for label, value in (('upper_length', upper_length), ('lower_length', lower_length),
                         ('tolerance', tolerance)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(label + ' debe ser positivo y finito')
    delta = target - root
    distance = delta.length
    shortest = abs(float(upper_length) - float(lower_length))
    longest = float(upper_length) + float(lower_length)
    if distance <= tolerance:
        raise ValueError('el objetivo coincide con la raíz y no define una dirección')
    if distance < shortest - tolerance or distance > longest + tolerance:
        raise ValueError('objetivo fuera del alcance [{:.6g}, {:.6g}]'.format(shortest, longest))
    direction = delta.normalized()
    bend = pole - direction * pole.dot(direction)
    if bend.length <= tolerance:
        raise ValueError('pole vector paralelo al eje raíz-objetivo')
    bend.normalize()
    clamped = min(longest, max(shortest, distance))
    along = (float(upper_length) ** 2 - float(lower_length) ** 2 + clamped ** 2) / (2 * clamped)
    height_squared = max(0.0, float(upper_length) ** 2 - along ** 2)
    joint = root + direction * along + bend * math.sqrt(height_squared)
    end = root + direction * clamped
    return {'root': tuple(root), 'joint': tuple(joint), 'end': tuple(end),
            'target_error': (target - end).length,
            'upper_length_error': abs((joint-root).length - upper_length),
            'lower_length_error': abs((end-joint).length - lower_length),
            'reachable': True}


def solve_fabrik(points, target, segment_lengths=None, pole=None, tolerance=1e-4,
                 max_iterations=32):
    """Solve an N-segment chain with fixed lengths and bounded FABRIK iterations."""
    points = [Vector(point) for point in points]
    target = Vector(target)
    if len(points) < 3:
        raise ValueError('FABRIK requiere al menos tres puntos')
    if any(not math.isfinite(value) for point in points + [target] for value in point):
        raise ValueError('points y target deben ser finitos')
    initial_lengths = [(second-first).length for first, second in zip(points, points[1:])]
    if any(length <= 1e-10 for length in initial_lengths):
        raise ValueError('points requiere segmentos iniciales con dirección no nula')
    lengths = list(segment_lengths) if segment_lengths is not None else [
        length for length in initial_lengths]
    if (len(lengths) != len(points)-1 or
            any(isinstance(length, bool) or not isinstance(length, (int, float)) or
                not math.isfinite(length) or length <= 0 for length in lengths)):
        raise ValueError('segment_lengths debe contener longitudes positivas por segmento')
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError('tolerance debe ser positiva y finita')
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or not 1 <= max_iterations <= 256:
        raise ValueError('max_iterations debe estar entre 1 y 256')
    origin = points[0].copy()
    total = sum(lengths)
    distance = (target-origin).length
    if distance > total + tolerance:
        direction = (target-origin).normalized()
        for index, length in enumerate(lengths):
            points[index+1] = points[index] + direction * length
        error = (points[-1]-target).length
        return {'points': [tuple(point) for point in points], 'iterations': 0,
                'target_error': error, 'converged': error <= tolerance,
                'reachable': False, 'segment_errors': [0.0] * len(lengths)}
    if distance <= tolerance:
        raise ValueError('target no puede coincidir con root')
    minimum_reach = max(0.0, max(lengths) - (total - max(lengths)))
    if distance < minimum_reach - tolerance:
        raise ValueError('objetivo dentro del radio interior inalcanzable {:.6g}'.format(minimum_reach))
    pole_direction = None
    if pole is not None:
        pole = Vector(pole)
        if any(not math.isfinite(value) for value in pole):
            raise ValueError('pole debe ser finito')
        pole_direction = pole - origin
    axis = (target-origin).normalized()
    if pole_direction is not None:
        pole_direction -= axis * pole_direction.dot(axis)
        if pole_direction.length <= tolerance:
            raise ValueError('pole debe definir una dirección perpendicular a root-target')
        pole_direction.normalize()
    iterations = 0
    error = (points[-1]-target).length
    segment_errors = [abs((second-first).length-length)
                      for first, second, length in zip(points, points[1:], lengths)]
    while (error > tolerance or max(segment_errors, default=0.0) > tolerance) and iterations < max_iterations:
        points[-1] = target.copy()
        for index in range(len(points)-2, -1, -1):
            direction = (points[index]-points[index+1]).normalized()
            points[index] = points[index+1] + direction * lengths[index]
        points[0] = origin.copy()
        for index in range(len(points)-1):
            direction = (points[index+1]-points[index]).normalized()
            points[index+1] = points[index] + direction * lengths[index]
        if pole_direction is not None:
            axis = (target-origin).normalized()
            rotation_axis = axis
            for index in range(1, len(points)-1):
                offset = points[index] - origin
                axial = axis * offset.dot(axis)
                radial = offset - axial
                if radial.length > tolerance:
                    signed_angle = math.atan2(
                        axis.dot(radial.cross(pole_direction)), radial.dot(pole_direction))
                    points[index] = origin + axial + (Quaternion(rotation_axis, signed_angle) @ radial)
        iterations += 1
        error = (points[-1]-target).length
        segment_errors = [abs((second-first).length-length)
                          for first, second, length in zip(points, points[1:], lengths)]
    converged = error <= tolerance and max(segment_errors, default=0.0) <= tolerance
    return {'points': [tuple(point) for point in points], 'iterations': iterations,
            'target_error': error, 'converged': converged,
            'reachable': True, 'segment_errors': segment_errors}


def rigid_chain(name, points, radius=0.1, vertices=12):
    """Crea segmentos cilíndricos y pivotes jerárquicos en cada punto.

    Las coordenadas se expresan en espacio mundial al crear la cadena. La pose
    se controla rotando los empties de `joints`; los hijos siguen al padre.
    Devuelve (root, joints, segments). No crea armature ni física.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    points = list(points)
    if len(points) < 2:
        raise ValueError('points requiere al menos dos puntos')
    if any(len(p) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in p) for p in points):
        raise ValueError('cada punto requiere tres números finitos')
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('radius debe ser positivo y finito')
    if isinstance(vertices, bool) or not isinstance(vertices, int) or not 3 <= vertices <= 128:
        raise ValueError('vertices debe ser un entero entre 3 y 128')
    positions = [Vector(p) for p in points]
    if any((b-a).length < 1e-8 for a,b in zip(positions, positions[1:])):
        raise ValueError('los puntos consecutivos deben ser distintos')
    names = [name] + [f'{name}_joint_{i}' for i in range(len(points)-1)] + [f'{name}_segment_{i}' for i in range(len(points)-1)]
    if any(bpy.data.objects.get(n) is not None for n in names):
        raise ValueError('Ya existe un objeto con un nombre de la cadena')
    made = []
    try:
        root = bpy.data.objects.new(name, None)
        bpy.context.collection.objects.link(root)
        root['asset_rigid_rig'] = 'rigid_chain_v1'
        made.append(root)
        joints, segments = [], []
        for i, (start, end) in enumerate(zip(positions, positions[1:])):
            joint = bpy.data.objects.new(f'{name}_joint_{i}', None)
            bpy.context.collection.objects.link(joint)
            joint['asset_rigid_joint_index'] = i
            made.append(joint)
            joint.location = start
            bpy.context.view_layer.update()
            parent_keep_world(joint, joints[-1] if joints else root)
            delta = end-start
            bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=delta.length, location=(start+end)/2)
            segment = bpy.context.object
            segment.name = f'{name}_segment_{i}'
            segment['asset_rigid_segment_index'] = i
            made.append(segment)
            segment.rotation_euler = delta.to_track_quat('Z', 'Y').to_euler()
            bpy.context.view_layer.update()
            parent_keep_world(segment, joint)
            joints.append(joint)
            segments.append(segment)
        return root, joints, segments
    except Exception:
        for obj in reversed(made):
            bpy.data.objects.remove(obj, do_unlink=True)
        raise


def oscillate_joints(joints, amplitudes, phases=None, start=1, period=24, axis='Y'):
    """Anima oscilaciones periódicas de pivotes con cuatro muestras por ciclo.

    amplitudes se expresa en radianes y phases en fracciones de ciclo.
    Las claves de inicio y fin coinciden. La
    animación es local en Blender y no garantiza reproducción en Roblox.
    """
    joints, amplitudes = list(joints), list(amplitudes)
    if phases is None:
        phases = [0.0] * len(joints)
    else:
        phases = list(phases)
    if not joints or len(joints) != len(amplitudes) or len(joints) != len(phases):
        raise ValueError('joints, amplitudes y phases deben tener igual longitud no nula')
    if any(not isinstance(joint, bpy.types.Object) for joint in joints):
        raise ValueError('cada joint debe ser un objeto Blender')
    if axis not in ('X', 'Y', 'Z'):
        raise ValueError('axis debe ser X, Y o Z')
    if isinstance(start, bool) or not isinstance(start, int) or start < 1:
        raise ValueError('start debe ser un entero positivo')
    if isinstance(period, bool) or not isinstance(period, int) or period < 4 or period % 4:
        raise ValueError('period debe ser un múltiplo de cuatro de al menos 4')
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in amplitudes + phases):
        raise ValueError('amplitudes y phases deben ser números finitos')
    index = 'XYZ'.index(axis)
    for joint, amplitude, phase in zip(joints, amplitudes, phases):
        original = joint.rotation_euler[index]
        for step in range(5):
            joint.rotation_euler[index] = original + amplitude * math.sin(2 * math.pi * (step / 4 + phase))
            joint.keyframe_insert(data_path='rotation_euler', index=index, frame=start + step * period // 4)
        joint.rotation_euler[index] = original
    return joints


def animate_limb_gait(limbs, start=1, period=24, duty_factor=0.65,
                      stride_radians=0.35, lift_radians=0.4,
                      samples_per_cycle=16, sweep_axis='Y', lift_axis='X'):
    """Key a cyclic stance/swing gait for arbitrary articulated limbs.

    Each limb record supplies ``role``, ``sweep_joint``, ``lift_joint`` and a
    normalized ``phase``. The sweep joint travels through the stance arc while
    the lift joint raises and returns during swing. This creates a reusable
    in-place pose pattern; it does not solve world-space foot locking or body
    translation, so callers should verify contact anchors for their rig. Keys
    use linear interpolation to prevent automatic Bezier overshoot between
    sampled stance/swing poses.
    """
    limbs = list(limbs)
    if not limbs or len(limbs) > 64:
        raise ValueError('limbs debe contener entre 1 y 64 extremidades')
    if isinstance(start, bool) or not isinstance(start, int) or start < 1:
        raise ValueError('start debe ser un frame entero positivo')
    if isinstance(period, bool) or not isinstance(period, int) or period < 4 or period % 4:
        raise ValueError('period debe ser múltiplo de cuatro y al menos 4')
    if isinstance(samples_per_cycle, bool) or not isinstance(samples_per_cycle, int) or not 4 <= samples_per_cycle <= 128:
        raise ValueError('samples_per_cycle debe estar entre 4 y 128')
    if (isinstance(duty_factor, bool) or not isinstance(duty_factor, (int, float)) or
            not math.isfinite(duty_factor) or not 0.05 <= duty_factor <= 0.95):
        raise ValueError('duty_factor debe estar entre 0.05 y 0.95')
    for label, value in (('stride_radians', stride_radians), ('lift_radians', lift_radians)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(label + ' debe ser finito y no negativo')
    if sweep_axis not in ('X', 'Y', 'Z') or lift_axis not in ('X', 'Y', 'Z'):
        raise ValueError('los ejes deben ser X, Y o Z')

    roles, joints = set(), set()
    normalized_limbs = []
    for limb in limbs:
        if not isinstance(limb, dict) or set(limb) != {'role', 'sweep_joint', 'lift_joint', 'phase'}:
            raise ValueError('cada extremidad requiere role, sweep_joint, lift_joint y phase')
        role = limb['role']
        sweep_joint, lift_joint, phase = limb['sweep_joint'], limb['lift_joint'], limb['phase']
        if not isinstance(role, str) or not role or role in roles:
            raise ValueError('role debe ser texto único y no vacío')
        if any(not isinstance(joint, bpy.types.Object) for joint in (sweep_joint, lift_joint)):
            raise ValueError('cada articulación debe ser un objeto Blender')
        if sweep_joint is lift_joint or sweep_joint.as_pointer() in joints or lift_joint.as_pointer() in joints:
            raise ValueError('las articulaciones del gait deben ser únicas')
        if isinstance(phase, bool) or not isinstance(phase, (int, float)) or not math.isfinite(phase) or not 0 <= phase < 1:
            raise ValueError('phase debe estar en [0, 1)')
        roles.add(role)
        joints.update((sweep_joint.as_pointer(), lift_joint.as_pointer()))
        normalized_limbs.append((role, sweep_joint, lift_joint, float(phase)))

    sweep_index, lift_index = 'XYZ'.index(sweep_axis), 'XYZ'.index(lift_axis)
    results = []
    for role, sweep_joint, lift_joint, phase_offset in normalized_limbs:
        base_sweep = sweep_joint.rotation_euler[sweep_index]
        base_lift = lift_joint.rotation_euler[lift_index]
        phases = {i / samples_per_cycle for i in range(samples_per_cycle + 1)}
        phases.add((duty_factor - phase_offset) % 1.0)
        keys = []
        keyed_frames = set()
        for cycle_phase in sorted(phases):
            phase = (cycle_phase + phase_offset) % 1.0
            frame = start + cycle_phase * period
            if phase < duty_factor:
                stance = phase / duty_factor
                sweep = stride_radians * (0.5 - stance)
                lift = 0.0
                contact = True
            else:
                swing = (phase - duty_factor) / (1.0 - duty_factor)
                sweep = stride_radians * (-0.5 + swing)
                lift = lift_radians * math.sin(math.pi * swing)
                contact = False
            sweep_joint.rotation_euler[sweep_index] = base_sweep + sweep
            lift_joint.rotation_euler[lift_index] = base_lift + lift
            frame = start + cycle_phase * period
            sweep_joint.keyframe_insert(data_path='rotation_euler', index=sweep_index, frame=frame)
            lift_joint.keyframe_insert(data_path='rotation_euler', index=lift_index, frame=frame)
            keyed_frames.add(frame)
            keys.append({'frame': frame, 'phase': phase, 'contact': contact,
                         'sweep_radians': sweep, 'lift_radians': lift})
        for joint, array_index in ((sweep_joint, sweep_index), (lift_joint, lift_index)):
            action = joint.animation_data.action if joint.animation_data else None
            if action is None:
                continue
            for curve in _action_fcurves(action, joint.animation_data):
                if curve.data_path != 'rotation_euler' or curve.array_index != array_index:
                    continue
                for point in curve.keyframe_points:
                    if any(abs(point.co.x - frame) <= 1e-5 for frame in keyed_frames):
                        point.interpolation = 'LINEAR'
        sweep_joint.rotation_euler[sweep_index] = base_sweep
        lift_joint.rotation_euler[lift_index] = base_lift
        results.append({'role': role, 'phase_offset': phase_offset, 'keys': keys,
                        'stance_keys': sum(key['contact'] for key in keys),
                        'swing_keys': sum(not key['contact'] for key in keys)})
    return {'start': start, 'end': start + period, 'period_frames': period,
            'duty_factor': float(duty_factor), 'sweep_axis': sweep_axis,
            'lift_axis': lift_axis, 'limbs': results,
            'contact_note': 'stance es una fase declarada; no prueba foot locking espacial'}


def apply_limb_gait_spec(spec, objects):
    """Resolve named Blender joints from a versioned, JSON-compatible gait spec."""
    fields = {'version', 'start_frame', 'period_frames', 'duty_factor',
              'stride_radians', 'lift_radians', 'samples_per_cycle',
              'sweep_axis', 'lift_axis', 'limbs'}
    if (not isinstance(spec, dict) or set(spec) != fields or
            isinstance(spec.get('version'), bool) or not isinstance(spec.get('version'), int) or
            spec.get('version') != 1):
        raise ValueError('GaitSpec requiere version 1 y campos exactos')
    if not isinstance(objects, dict) or not isinstance(spec['limbs'], list):
        raise ValueError('objects debe mapear nombres Blender a objetos')
    limbs = []
    for limb in spec['limbs']:
        if not isinstance(limb, dict) or set(limb) != {
                'role', 'sweep_joint', 'lift_joint', 'phase'}:
            raise ValueError('cada limb requiere role, sweep_joint, lift_joint y phase')
        if (not isinstance(limb['role'], str) or not limb['role'] or
                not isinstance(limb['sweep_joint'], str) or not limb['sweep_joint'] or
                not isinstance(limb['lift_joint'], str) or not limb['lift_joint']):
            raise ValueError('role y nombres de articulación deben ser texto no vacío')
        if limb['sweep_joint'] not in objects or limb['lift_joint'] not in objects:
            raise ValueError('GaitSpec refiere articulaciones ausentes: ' + limb['role'])
        limbs.append({'role': limb['role'], 'sweep_joint': objects[limb['sweep_joint']],
                      'lift_joint': objects[limb['lift_joint']], 'phase': limb['phase']})
    return animate_limb_gait(
        limbs, start=spec['start_frame'], period=spec['period_frames'],
        duty_factor=spec['duty_factor'], stride_radians=spec['stride_radians'],
        lift_radians=spec['lift_radians'], samples_per_cycle=spec['samples_per_cycle'],
        sweep_axis=spec['sweep_axis'], lift_axis=spec['lift_axis'])


def gait_phases_from_groups(groups):
    """Assign evenly spaced normalized phases to explicit coordinated limb groups.

    ``groups`` is an ordered list of non-empty role lists. Every role must occur
    exactly once; the returned mapping assigns phase ``group_index / group_count``.
    This supports tripod, alternating, tetrapod, or custom schedules without
    assuming a fixed limb count or naming convention.
    """
    if not isinstance(groups, (list, tuple)) or not 2 <= len(groups) <= 64:
        raise ValueError('groups debe contener entre 2 y 64 grupos de marcha')
    phases = {}
    for group_index, group in enumerate(groups):
        if not isinstance(group, (list, tuple)) or not group:
            raise ValueError('cada grupo de marcha debe tener al menos un role')
        for role in group:
            if not isinstance(role, str) or not role.strip():
                raise ValueError('los roles de marcha deben ser texto no vacío')
            if role in phases:
                raise ValueError('cada role debe pertenecer a un solo grupo: ' + role)
            phases[role] = group_index / len(groups)
    return phases


def animate_rigid_gait_ik(root, limbs, start=1, period=24, duty_factor=0.65,
                          stride=(0.0, 0.0, 0.0), lift_height=0.2,
                          up=(0.0, 0.0, 1.0), samples_per_cycle=None,
                          tolerance=1e-4, max_iterations=64,
                          create_tip_anchors=True):
    """Bake a translating rigid gait with planted stance feet and FABRIK IK.

    Limb records contain ``role``, ``joints``, ``segments``, ``phase`` and an
    optional world-space ``pole``. The rig must follow the supplied root as a
    hierarchy produced by :func:`rigid_chain`. Root translation advances by
    ``stride`` over one cycle; each stance target remains fixed in world space,
    and each swing target moves to the next foothold along a sinusoidal arc.
    All solutions are prepared before keying, so unreachable steps fail without
    partially creating the gait. Tip empties can feed ``motion_check.contacts``.
    """
    if not isinstance(root, bpy.types.Object):
        raise ValueError('root debe ser un objeto Blender')
    if not isinstance(create_tip_anchors, bool):
        raise ValueError('create_tip_anchors debe ser booleano')
    if not isinstance(limbs, (list, tuple)) or not 1 <= len(limbs) <= 64:
        raise ValueError('limbs debe contener entre 1 y 64 extremidades')
    if isinstance(start, bool) or not isinstance(start, int) or start < 1:
        raise ValueError('start debe ser un frame entero positivo')
    if isinstance(period, bool) or not isinstance(period, int) or period < 4:
        raise ValueError('period debe ser un entero de al menos 4 frames')
    if (isinstance(duty_factor, bool) or not isinstance(duty_factor, (int, float)) or
            not math.isfinite(duty_factor) or not 0.05 <= duty_factor <= 0.95):
        raise ValueError('duty_factor debe estar entre 0.05 y 0.95')
    if (isinstance(lift_height, bool) or not isinstance(lift_height, (int, float)) or
            not math.isfinite(lift_height) or lift_height < 0):
        raise ValueError('lift_height debe ser finito y no negativo')
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or
            not math.isfinite(tolerance) or tolerance <= 0):
        raise ValueError('tolerance debe ser positivo y finito')
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or not 1 <= max_iterations <= 256:
        raise ValueError('max_iterations debe estar entre 1 y 256')
    if (not isinstance(stride, (list, tuple, Vector)) or len(stride) != 3 or
            not isinstance(up, (list, tuple, Vector)) or len(up) != 3):
        raise ValueError('stride y up requieren tres coordenadas')
    stride, up = Vector(stride), Vector(up)
    if any(not math.isfinite(value) for value in tuple(stride) + tuple(up)) or up.length <= 1e-8:
        raise ValueError('stride y up deben ser finitos; up no puede ser cero')
    up.normalize()
    if stride.length <= 1e-8:
        raise ValueError('stride debe tener longitud positiva para locomoción con apoyo bloqueado')
    if abs(stride.dot(up)) > max(tolerance, stride.length * 1e-5):
        raise ValueError('stride debe quedar sobre el plano perpendicular a up')
    samples_per_cycle = period if samples_per_cycle is None else samples_per_cycle
    if (isinstance(samples_per_cycle, bool) or not isinstance(samples_per_cycle, int) or
            not 4 <= samples_per_cycle <= 512 or period % samples_per_cycle):
        raise ValueError('samples_per_cycle debe dividir period y estar entre 4 y 512')

    names, joint_ids = set(), set()
    prepared = []
    for limb in limbs:
        if not isinstance(limb, dict) or set(limb) - {'role', 'joints', 'segments', 'phase', 'pole'} or not {
                'role', 'joints', 'segments', 'phase'}.issubset(limb):
            raise ValueError('cada extremidad requiere role, joints, segments y phase')
        role = limb['role']
        joints, segments = limb['joints'], limb['segments']
        phase = limb['phase']
        if not isinstance(role, str) or not role or role in names:
            raise ValueError('role debe ser texto único y no vacío')
        if (not isinstance(joints, (list, tuple)) or len(joints) < 2 or
                not isinstance(segments, (list, tuple)) or len(segments) != len(joints) or
                any(not isinstance(obj, bpy.types.Object) for obj in list(joints) + list(segments))):
            raise ValueError('joints y segments deben ser cadenas rígidas coincidentes')
        if (isinstance(phase, bool) or not isinstance(phase, (int, float)) or
                not math.isfinite(phase) or not 0 <= phase < 1):
            raise ValueError('phase debe estar en [0, 1)')
        ancestor = joints[0].parent
        while ancestor is not None and ancestor is not root:
            ancestor = ancestor.parent
        if ancestor is not root or any(
                joints[index].parent is not joints[index-1] for index in range(1, len(joints))):
            raise ValueError('la jerarquía de joints no pertenece al root y rigid_chain')
        if any(segment.type != 'MESH' or segment.parent is not joint
               for segment, joint in zip(segments, joints)):
            raise ValueError('cada segmento debe ser hijo de su joint correspondiente')
        for obj in [*joints, *segments, root]:
            basis_matrix = obj.matrix_world.to_3x3()
            axes = [basis_matrix.col[index].length for index in range(3)]
            determinant = basis_matrix.determinant()
            if (any(not math.isfinite(scale) or abs(scale - 1.0) > 1e-4 for scale in axes) or
                    not math.isfinite(determinant) or determinant <= 0):
                raise ValueError('rigid gait requiere transforms de escala unitaria y sin shear: ' + obj.name)
            basis = [basis_matrix.col[index].normalized() for index in range(3)]
            if (any(abs(basis[a].dot(basis[b])) > 1e-4
                    for a, b in ((0, 1), (0, 2), (1, 2)))):
                raise ValueError('rigid gait requiere transforms de escala unitaria y sin shear: ' + obj.name)
        for joint in joints:
            pointer = joint.as_pointer()
            if pointer in joint_ids:
                raise ValueError('las cadenas comparten joints')
            joint_ids.add(pointer)
        rest_joint_rotations = [joint.matrix_world.to_quaternion().copy() for joint in joints]
        points = [joints[0].matrix_world.translation.copy()]
        segment_local_frames = []
        segment_lengths = []
        for joint, segment in zip(joints, segments):
            z_values = [vertex.co.z for vertex in segment.data.vertices]
            if not z_values:
                raise ValueError('segmento sin vértices: ' + segment.name)
            z_min, z_max = min(z_values), max(z_values)
            matrix = segment.matrix_world.copy()
            endpoint_a = matrix @ Vector((0, 0, z_min))
            endpoint_b = matrix @ Vector((0, 0, z_max))
            joint_position = joint.matrix_world.translation
            if (endpoint_a - joint_position).length <= (endpoint_b - joint_position).length:
                segment_start, segment_end = endpoint_a, endpoint_b
            else:
                segment_start, segment_end = endpoint_b, endpoint_a
            if (segment_start - joint_position).length > max(tolerance * 10, 1e-3):
                raise ValueError('el segmento no comienza en su joint: ' + segment.name)
            if points and (segment_start - points[-1]).length > max(tolerance * 10, 1e-3):
                raise ValueError('la cadena tiene una discontinuidad en ' + segment.name)
            points.append(segment_end.copy())
            segment_lengths.append((segment_end - segment_start).length)
            segment_local_frames.append(
                rest_joint_rotations[len(segment_local_frames)].inverted() @
                segment.matrix_world.to_quaternion())
        if any(length <= 1e-8 for length in segment_lengths):
            raise ValueError('la cadena contiene segmentos de longitud cero')
        pole = limb.get('pole')
        if pole is not None:
            if not isinstance(pole, (list, tuple, Vector)) or len(pole) != 3:
                raise ValueError('pole requiere tres coordenadas')
            pole = Vector(pole)
            if any(not math.isfinite(value) for value in pole):
                raise ValueError('pole debe ser finito')
        names.add(role)
        prepared.append({'role': role, 'joints': list(joints), 'segments': list(segments),
                         'phase': float(phase), 'pole': pole, 'points': points,
                         'lengths': segment_lengths, 'rest_joint_rotations': rest_joint_rotations,
                         'segment_local_frames': segment_local_frames})

    root_matrix = root.matrix_world.copy()
    root_position = root_matrix.translation.copy()
    frame_count = samples_per_cycle
    frames = [start + period * index // frame_count for index in range(frame_count + 1)]
    solutions = []
    for step, frame in enumerate(frames):
        amount = step / frame_count
        root_delta = stride * amount
        frame_limbs = []
        for limb in prepared:
            phase_value = amount + limb['phase']
            cycle_index = math.floor(phase_value)
            phase = phase_value - cycle_index
            target = limb['points'][-1] + stride * cycle_index
            if phase >= duty_factor:
                swing = (phase - duty_factor) / (1.0 - duty_factor)
                target += stride * swing + up * (lift_height * math.sin(math.pi * swing))
            initial_points = [point + root_delta for point in limb['points']]
            pole = limb['pole'] + root_delta if limb['pole'] is not None else None
            solved = solve_fabrik(initial_points, target, limb['lengths'], pole=pole,
                                  tolerance=tolerance, max_iterations=max_iterations)
            if (not solved['reachable'] or not solved['converged'] or
                    solved['target_error'] > tolerance or
                    max(solved['segment_errors'], default=0.0) > tolerance):
                raise ValueError('IK no alcanza el apoyo de {} en frame {} (error {:.6g})'.format(
                    limb['role'], frame, solved['target_error']))
            frame_limbs.append({'points': solved['points'], 'target': tuple(target),
                                'error': solved['target_error'], 'contact': phase < duty_factor})
        solutions.append({'frame': frame, 'amount': amount,
                          'root_position': root_position + root_delta,
                          'limbs': frame_limbs})

    anchors = []
    old_frame = (bpy.context.scene.frame_current, bpy.context.scene.frame_subframe)
    created = []
    keyed_objects = [root] + [joint for limb in prepared for joint in limb['joints']]
    original_transforms = {obj: (obj.location.copy(), obj.rotation_mode,
                                 obj.rotation_euler.copy(), obj.rotation_quaternion.copy(),
                                 obj.scale.copy()) for obj in keyed_objects}
    original_animation = {}
    for obj in keyed_objects:
        animation = obj.animation_data
        action = animation.action if animation else None
        original_animation[obj] = (action, getattr(animation, 'action_slot', None),
                                   animation.use_nla if animation else None)
    original_actions = {state[0] for state in original_animation.values() if state[0] is not None}
    actions_before = set(bpy.data.actions)
    try:
        for limb in prepared:
            if create_tip_anchors:
                name = limb['role'] + '_foot_contact'
                if bpy.data.objects.get(name) is not None:
                    raise ValueError('Ya existe el anclaje ' + name)
                anchor_obj = bpy.data.objects.new(name, None)
                bpy.context.collection.objects.link(anchor_obj)
                created.append(anchor_obj)
                anchor_obj.empty_display_type = 'SPHERE'
                anchor_obj.empty_display_size = 0.05
                anchor_obj.location = limb['points'][-1]
                bpy.context.view_layer.update()
                parent_keep_world(anchor_obj, limb['segments'][-1])
                anchors.append(anchor_obj)

        root.rotation_mode = 'QUATERNION'
        for limb in prepared:
            for joint in limb['joints']:
                joint.rotation_mode = 'QUATERNION'
        for entry in solutions:
            bpy.context.scene.frame_set(entry['frame'])
            root_matrix_at_frame = root.matrix_world.copy()
            root_matrix_at_frame.translation = entry['root_position']
            root.matrix_world = root_matrix_at_frame
            root.keyframe_insert(data_path='location', frame=entry['frame'])
            bpy.context.view_layer.update()
            for limb_index, limb in enumerate(prepared):
                points = entry['limbs'][limb_index]['points']
                for index, joint in enumerate(limb['joints']):
                    direction = (Vector(points[index+1]) - Vector(points[index])).normalized()
                    segment_world_rotation = direction.to_track_quat('Z', 'Y')
                    joint_world_rotation = segment_world_rotation @ limb['segment_local_frames'][index].inverted()
                    matrix = joint_world_rotation.to_matrix().to_4x4()
                    matrix.translation = Vector(points[index])
                    joint.matrix_world = matrix
                    joint.keyframe_insert(data_path='location', frame=entry['frame'])
                    joint.keyframe_insert(data_path='rotation_quaternion', frame=entry['frame'])
                    bpy.context.view_layer.update()
        for obj in keyed_objects:
            animation = obj.animation_data
            action = animation.action if animation else None
            if action is not None:
                if obj is not root:
                    rotation_curves = {curve.array_index: curve for curve in
                                       _action_fcurves(action, animation)
                                       if curve.data_path == 'rotation_quaternion'}
                    if set(rotation_curves) == {0, 1, 2, 3}:
                        points_by_axis = {
                            axis: {round(point.co.x): point
                                   for point in curve.keyframe_points}
                            for axis, curve in rotation_curves.items()}
                        previous_quaternion = None
                        for frame in frames:
                            key_points = [points_by_axis[axis].get(frame) for axis in range(4)]
                            if any(point is None for point in key_points):
                                continue
                            quaternion = Quaternion(tuple(point.co.y for point in key_points))
                            if (previous_quaternion is not None and
                                    previous_quaternion.dot(quaternion) < 0):
                                for point in key_points:
                                    point.co.y = -point.co.y
                                    point.handle_left.y = -point.handle_left.y
                                    point.handle_right.y = -point.handle_right.y
                                quaternion = Quaternion(tuple(-component for component in quaternion))
                            previous_quaternion = quaternion
                for curve in _action_fcurves(action, animation):
                    if curve.data_path in ('location', 'rotation_quaternion'):
                        for point in curve.keyframe_points:
                            if any(abs(point.co.x - frame) <= 1e-4 for frame in frames):
                                point.interpolation = 'LINEAR'
        bpy.context.scene.frame_set(old_frame[0], subframe=old_frame[1])
        contact_spans = {}
        for limb_index, limb in enumerate(prepared):
            spans, active = [], []
            for entry in solutions[:-1]:
                if entry['limbs'][limb_index]['contact']:
                    active.append(entry['frame'])
                elif active:
                    if len(active) >= 2:
                        spans.append(active)
                    active = []
            if len(active) >= 2:
                spans.append(active)
            contact_spans[limb['role']] = spans
        return {'start': start, 'end': start + period, 'period_frames': period,
                'root_motion': tuple(stride), 'duty_factor': float(duty_factor),
                'samples': len(frames), 'limbs': [item['role'] for item in prepared],
                'tip_anchors': [anchor.name for anchor in anchors],
                'contact_spans': contact_spans,
                'max_ik_error': max((item['error'] for entry in solutions
                    for item in entry['limbs']), default=0.0)}
    except Exception:
        for obj in created:
            bpy.data.objects.remove(obj, do_unlink=True)
        for obj, (action, slot, use_nla) in original_animation.items():
            if action is None:
                if obj.animation_data:
                    obj.animation_data.action = None
            else:
                if obj.animation_data is None:
                    obj.animation_data_create()
                obj.animation_data.action = action
                if slot is not None and hasattr(obj.animation_data, 'action_slot'):
                    obj.animation_data.action_slot = slot
                obj.animation_data.use_nla = use_nla
            location, rotation_mode, rotation_euler, rotation_quaternion, scale = original_transforms[obj]
            obj.location = location
            obj.rotation_mode = rotation_mode
            obj.rotation_euler = rotation_euler
            obj.rotation_quaternion = rotation_quaternion
            obj.scale = scale
        bpy.context.scene.frame_set(old_frame[0], subframe=old_frame[1])
        bpy.context.view_layer.update()
        for action in list(bpy.data.actions):
            if action not in actions_before and action.users == 0 and action not in original_actions:
                bpy.data.actions.remove(action)
        root.matrix_world = root_matrix
        bpy.context.scene.frame_set(old_frame[0], subframe=old_frame[1])
        raise


def apply_rigid_gait_spec(spec, objects):
    """Resolve named rigid-chain objects and bake a versioned planted-foot gait."""
    required = {'version', 'root', 'start_frame', 'period_frames', 'duty_factor',
                'stride', 'lift_height', 'limbs'}
    optional = {'up', 'samples_per_cycle', 'tolerance', 'max_iterations', 'create_tip_anchors'}
    if (not isinstance(spec, dict) or not required.issubset(spec) or
            set(spec) - required - optional or isinstance(spec.get('version'), bool) or
            not isinstance(spec.get('version'), int) or spec['version'] != 1):
        raise ValueError('RigidGaitSpec requiere version 1 y campos conocidos')
    if not isinstance(objects, dict) or not isinstance(spec['limbs'], list):
        raise ValueError('objects debe ser mapa y limbs debe ser lista')
    root_name = spec['root']
    if not isinstance(root_name, str) or root_name not in objects:
        raise ValueError('GaitSpec refiere root ausente')
    resolved = []
    for limb in spec['limbs']:
        if not isinstance(limb, dict) or set(limb) - {'role', 'joints', 'segments', 'phase', 'pole'} or not {
                'role', 'joints', 'segments', 'phase'}.issubset(limb):
            raise ValueError('cada limb requiere role, joints, segments y phase')
        joint_names, segment_names = limb['joints'], limb['segments']
        if not isinstance(joint_names, list) or not isinstance(segment_names, list):
            raise ValueError('joints y segments deben ser listas de nombres')
        missing = [name for name in joint_names + segment_names
                   if not isinstance(name, str) or name not in objects]
        if missing:
            raise ValueError('GaitSpec refiere objetos ausentes: ' + ', '.join(map(str, missing)))
        record = {'role': limb['role'], 'joints': [objects[name] for name in joint_names],
                  'segments': [objects[name] for name in segment_names], 'phase': limb['phase']}
        if 'pole' in limb:
            record['pole'] = limb['pole']
        resolved.append(record)
    options = {key: spec[key] for key in optional if key in spec}
    return animate_rigid_gait_ik(objects[root_name], resolved,
        start=spec['start_frame'], period=spec['period_frames'], duty_factor=spec['duty_factor'],
        stride=spec['stride'], lift_height=spec['lift_height'], **options)


def float_cycle(obj, amplitude=0.15, start=1, period=24, axis='Z'):
    """Anima una traslación local periódica; amplitude usa unidades Blender."""
    if not isinstance(obj, bpy.types.Object):
        raise ValueError('obj debe ser un objeto Blender')
    if isinstance(amplitude, bool) or not isinstance(amplitude, (int,float)) or not math.isfinite(amplitude) or amplitude < 0:
        raise ValueError('amplitude debe ser finita y no negativa')
    if axis not in ('X','Y','Z'):
        raise ValueError('axis debe ser X, Y o Z')
    if isinstance(start, bool) or not isinstance(start, int) or start < 1:
        raise ValueError('start debe ser un entero positivo')
    if isinstance(period, bool) or not isinstance(period, int) or period < 4 or period % 4:
        raise ValueError('period debe ser múltiplo de cuatro y al menos 4')
    index = 'XYZ'.index(axis)
    initial = obj.location[index]
    for step in range(5):
        obj.location[index] = initial + amplitude * math.sin(2 * math.pi * step / 4)
        obj.keyframe_insert(data_path='location', index=index, frame=start + step * period // 4)
    obj.location[index] = initial
    return obj
