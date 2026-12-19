"""Diagnósticos acotados para transformaciones animadas de objetos."""
import math
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def inspect_motion(joints, frames, expected_motion=0.0, max_vertices=50000,
                  anchor_pairs=None, anchor_tolerance=0.01, contacts=None,
                  expected_rotation=0.0, require_all_joints_move=False, joint_space='local'):
    """Sample joint excursions, paired anchors and declared world-space contacts.

    ``expected_motion`` is a translation excursion in Blender units; angular
    excursion has its separate ``expected_rotation`` threshold in radians.
    Joint excursions default to parent-relative transforms; anchor and contact
    measurements always use world space. Root objects use world space.
    """
    joints = list(joints)
    if joint_space not in ('local', 'world'):
        raise ValueError('joint_space debe ser local o world')
    frames = list(frames)
    if not joints or any(not isinstance(joint, bpy.types.Object) for joint in joints):
        raise ValueError('joints debe contener objetos Blender')
    if (not frames or any(isinstance(frame, bool) or not isinstance(frame, int) for frame in frames) or
            len(set(frames)) != len(frames)):
        raise ValueError('frames debe contener enteros únicos')
    if (isinstance(expected_motion, bool) or not isinstance(expected_motion, (int, float)) or
            not math.isfinite(expected_motion) or expected_motion < 0):
        raise ValueError('expected_motion debe ser una distancia finita y no negativa')
    if (isinstance(expected_rotation, bool) or not isinstance(expected_rotation, (int, float)) or
            not math.isfinite(expected_rotation) or expected_rotation < 0):
        raise ValueError('expected_rotation debe ser un ángulo finito y no negativo en radianes')
    if not isinstance(require_all_joints_move, bool):
        raise ValueError('require_all_joints_move debe ser booleano')
    if isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or max_vertices < 1:
        raise ValueError('max_vertices debe ser positivo')
    if isinstance(anchor_tolerance, bool) or not isinstance(anchor_tolerance, (int, float)) or not math.isfinite(anchor_tolerance) or anchor_tolerance < 0:
        raise ValueError('anchor_tolerance debe ser finita y no negativa')
    anchor_pairs = list(anchor_pairs or [])
    for pair in anchor_pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or any(not isinstance(obj, bpy.types.Object) for obj in pair):
            raise ValueError('anchor_pairs debe contener pares de objetos')
    contacts = list(contacts or [])
    contact_frames_by_object = {}
    sample_frames = set(frames)
    for contact in contacts:
        if not isinstance(contact, dict) or set(contact) != {
                'object', 'frames', 'surface_point', 'surface_normal',
                'position_tolerance', 'surface_tolerance'}:
            raise ValueError('contact requiere object, frames, surface_point, surface_normal y tolerancias')
        obj = contact['object']
        contact_frames = contact['frames']
        if not isinstance(obj, bpy.types.Object):
            raise ValueError('contact.object debe ser un objeto Blender')
        if (not isinstance(contact_frames, (list, tuple)) or len(contact_frames) < 2 or
                any(isinstance(frame, bool) or not isinstance(frame, int) for frame in contact_frames) or
                len(set(contact_frames)) != len(contact_frames)):
            raise ValueError('contact.frames requiere al menos dos frames enteros únicos')
        previous_frames = contact_frames_by_object.setdefault(obj.as_pointer(), set())
        if previous_frames.intersection(contact_frames):
            raise ValueError('contactos del mismo objeto no pueden solaparse en frames')
        previous_frames.update(contact_frames)
        sample_frames.update(contact_frames)
        point, normal = contact['surface_point'], contact['surface_normal']
        if (not isinstance(point, (list, tuple)) or not isinstance(normal, (list, tuple)) or
                len(point) != 3 or len(normal) != 3 or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                    for value in list(point) + list(normal))):
            raise ValueError('surface_point y surface_normal requieren tres valores finitos')
        if Vector(normal).length <= 1e-8:
            raise ValueError('surface_normal no puede ser cero')
        for field in ('position_tolerance', 'surface_tolerance'):
            value = contact[field]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(field + ' debe ser finita y no negativa')
    if len(sample_frames) > 101:
        raise ValueError('motion_check excede 101 frames de muestreo')
    sample_times = {(frame, 0.0) for frame in sample_frames}
    for contact in contacts:
        ordered = sorted(contact['frames'])
        if any(second != first + 1 for first, second in zip(ordered, ordered[1:])):
            raise ValueError('cada tramo de contacto requiere frames consecutivos')
        if any(second - first > 100 for first, second in zip(ordered, ordered[1:])):
            raise ValueError('intervalo contact.frames excede 100 frames')
        for first, second in zip(ordered, ordered[1:]):
            for half_step in range(first * 2 + 1, second * 2):
                sample_times.add((half_step // 2, 0.5))
    if len(sample_times) > 201:
        raise ValueError('motion_check excede 201 evaluaciones con subframes')
    scene = bpy.context.scene
    previous = (scene.frame_current, scene.frame_subframe)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    tracks = {joint: [] for joint in joints}
    anchors = []
    contact_samples = {id(contact): [] for contact in contacts}
    try:
        for frame, subframe in sorted(sample_times):
            scene.frame_set(frame, subframe=subframe)
            bpy.context.view_layer.update()
            evaluated_vertices = 0
            for obj in scene.objects:
                if obj.type == 'MESH':
                    evaluated = obj.evaluated_get(depsgraph)
                    mesh = evaluated.to_mesh()
                    try:
                        evaluated_vertices += len(mesh.vertices)
                    finally:
                        evaluated.to_mesh_clear()
                    if evaluated_vertices > max_vertices:
                        raise ValueError('presupuesto de muestreo excedido en frame {}: {} > {}'.format(
                            frame, evaluated_vertices, max_vertices))
            if subframe == 0.0:
                for joint in joints:
                    evaluated_joint = joint.evaluated_get(depsgraph)
                    matrix = evaluated_joint.matrix_world.copy()
                    if joint_space == 'local' and joint.parent is not None:
                        parent = joint.parent.evaluated_get(depsgraph)
                        try:
                            matrix = parent.matrix_world.inverted() @ matrix
                        except ValueError as exc:
                            raise ValueError('matriz del padre singular: ' + joint.name) from exc
                    tracks[joint].append((matrix.translation.copy(), matrix.to_quaternion().copy()))
            for first, second in anchor_pairs:
                anchors.append({'frame': frame, 'first': first.name, 'second': second.name,
                                'distance': (first.matrix_world.translation-second.matrix_world.translation).length})
            for contact in contacts:
                time = frame + subframe
                ordered = sorted(contact['frames'])
                if ordered[0] <= time <= ordered[-1]:
                    point = Vector(contact['surface_point'])
                    normal = Vector(contact['surface_normal']).normalized()
                    position = contact['object'].matrix_world.translation.copy()
                    signed_distance = (position - point).dot(normal)
                    contact_samples[id(contact)].append({'frame': time,
                        'position': tuple(position), 'surface_distance': signed_distance})
        joint_metrics = []
        for joint, samples in tracks.items():
            displacements = [(second[0]-first[0]).length for first, second in zip(samples, samples[1:])]
            rotations = [first[1].rotation_difference(second[1]).angle for first, second in zip(samples, samples[1:])]
            translation_excursion = max(((sample[0] - samples[0][0]).length for sample in samples), default=0.0)
            rotation_excursion = max((samples[0][1].rotation_difference(sample[1]).angle
                                      for sample in samples), default=0.0)
            joint_metrics.append({'joint': joint.name, 'max_translation_step': max(displacements, default=0.0),
                                  'max_rotation_step_radians': max(rotations, default=0.0),
                                  'max_translation_excursion': translation_excursion,
                                  'max_rotation_excursion_radians': rotation_excursion})
        anchor_failures = [item for item in anchors if item['distance'] > anchor_tolerance]
        contact_reports, contact_failures = [], []
        for contact in contacts:
            samples = contact_samples[id(contact)]
            if not samples:
                raise ValueError('contact no produjo muestras para ' + contact['object'].name)
            origin = Vector(samples[0]['position'])
            normal = Vector(contact['surface_normal']).normalized()
            drifts = [((Vector(sample['position']) - origin) -
                       normal * (Vector(sample['position']) - origin).dot(normal)).length
                      for sample in samples]
            max_drift = max(drifts, default=0.0)
            max_surface_error = max((abs(sample['surface_distance']) for sample in samples), default=0.0)
            report = {'object': contact['object'].name, 'frames': [sample['frame'] for sample in samples],
                      'max_tangential_drift': max_drift,
                      'max_surface_error': max_surface_error,
                      'position_tolerance': contact['position_tolerance'],
                      'surface_tolerance': contact['surface_tolerance']}
            if max_drift > contact['position_tolerance'] or max_surface_error > contact['surface_tolerance']:
                contact_failures.append(report)
            contact_reports.append(report)
        maximum_translation = max((item['max_translation_excursion'] for item in joint_metrics), default=0.0)
        maximum_rotation = max((item['max_rotation_excursion_radians'] for item in joint_metrics), default=0.0)
        errors = []
        if maximum_translation < expected_motion:
            errors.append('Excursión de traslación menor al mínimo requerido')
        if maximum_rotation < expected_rotation:
            errors.append('Excursión de rotación menor al mínimo requerido')
        joint_motion_failures = []
        if require_all_joints_move:
            joint_motion_failures = [item['joint'] for item in joint_metrics
                if not ((expected_motion > 0 and
                         item['max_translation_excursion'] >= expected_motion) or
                        (expected_rotation > 0 and
                         item['max_rotation_excursion_radians'] >= expected_rotation))]
            if joint_motion_failures:
                errors.append('Articulaciones sin excursión mínima: ' + ', '.join(joint_motion_failures))
        if anchor_failures:
            errors.append('Anclajes exceden tolerancia')
        if contact_failures:
            errors.append('Contactos exceden tolerancia de apoyo')
        return {'status': 'pass' if not errors else 'fail', 'frames': frames,
                'joint_space': joint_space, 'contacts_space': 'world',
                'maximum_translation_excursion': maximum_translation,
                'maximum_rotation_excursion_radians': maximum_rotation,
                'expected_motion': expected_motion, 'expected_rotation': expected_rotation,
                'joints': joint_metrics, 'anchors': anchors, 'anchor_failures': anchor_failures,
                'require_all_joints_move': require_all_joints_move,
                'joint_motion_failures': joint_motion_failures,
                'contacts': contact_reports, 'contact_failures': contact_failures,
                'errors': errors, 'max_evaluated_vertices': evaluated_vertices,
                'max_vertices_budget': max_vertices}
    finally:
        scene.frame_set(previous[0], subframe=previous[1])


def inspect_loop(objects, start, end, samples=9, position_tolerance=0.001, angle_tolerance=0.01, scale_tolerance=0.001):
    """Mide movimiento y cierre de transformaciones mundiales en un intervalo.

    Retorna métricas compactas por objeto y restaura el frame previo. Los
    ángulos están en radianes y las distancias en unidades Blender. No evalúa
    deformación de vértices, velocidad de cierre, colisiones ni reproducción
    en motores externos.
    """
    objects = list(objects)
    if not objects or any(not isinstance(obj, bpy.types.Object) for obj in objects):
        raise ValueError('objects requiere objetos Blender')
    if len({obj.name for obj in objects}) != len(objects):
        raise ValueError('objects contiene duplicados')
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end, samples)) or start >= end or not 2 <= samples <= 101:
        raise ValueError('frames inválidos o samples fuera de 2..101')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in (position_tolerance, angle_tolerance, scale_tolerance)):
        raise ValueError('las tolerancias deben ser finitas y no negativas')
    scene = bpy.context.scene
    prior_frame, prior_subframe = scene.frame_current, scene.frame_subframe
    transforms = {obj.name: [] for obj in objects}
    try:
        for i in range(samples):
            frame = start + (end-start) * i / (samples-1)
            base = math.floor(frame)
            scene.frame_set(base, subframe=frame-base)
            for obj in objects:
                matrix = obj.matrix_world.copy()
                transforms[obj.name].append((matrix.translation.copy(), matrix.to_quaternion().normalized(), matrix.to_scale().copy()))
    finally:
        scene.frame_set(prior_frame, subframe=prior_subframe)
    results = []
    for name, values in transforms.items():
        first_pos, first_rot, first_scale = values[0]
        last_pos, last_rot, last_scale = values[-1]
        position_gap = (last_pos-first_pos).length
        rotation_gap = first_rot.rotation_difference(last_rot).angle
        scale_gap = (last_scale-first_scale).length
        max_scale = max((scale-first_scale).length for _, _, scale in values)
        max_distance = max((pos-first_pos).length for pos, _, _ in values)
        max_angle = max(first_rot.rotation_difference(rot).angle for _, rot, _ in values)
        results.append({'object': name, 'position_gap': position_gap, 'rotation_gap_radians': rotation_gap,
                        'max_translation': max_distance, 'max_rotation_radians': max_angle,
                        'scale_gap': scale_gap, 'max_scale_change': max_scale,
                        'loop_closed': position_gap <= position_tolerance and rotation_gap <= angle_tolerance and scale_gap <= scale_tolerance})
    return {'start': start, 'end': end, 'samples': samples,
            'loop_closed': all(item['loop_closed'] for item in results), 'objects': results}


def inspect_motion_clearance(clips, pairs, samples=17, allowed_triangle_pairs=0):
    """Sample preview Actions and report world-space mesh intersections.

    Each collision pair names moving and obstacle Blender objects. A named
    non-mesh object expands to its descendant meshes, so a moving pivot can be
    checked against a static assembly. Scene frame and Action assignments are
    restored even when evaluation fails.
    """
    clips, pairs = list(clips), list(pairs)
    if not clips or not pairs:
        raise ValueError('clips y pairs deben contener al menos un elemento')
    if (isinstance(samples, bool) or not isinstance(samples, int) or
            not 2 <= samples <= 101):
        raise ValueError('samples debe estar entre 2 y 101')
    if (isinstance(allowed_triangle_pairs, bool) or
            not isinstance(allowed_triangle_pairs, int) or allowed_triangle_pairs < 0):
        raise ValueError('allowed_triangle_pairs debe ser un entero no negativo')

    def expand(names, label):
        if (not isinstance(names, (list, tuple)) or not names or
                any(not isinstance(name, str) or not name for name in names) or
                len(names) != len(set(names))):
            raise ValueError(label + ' debe contener nombres únicos')
        meshes = []
        for name in names:
            obj = bpy.data.objects.get(name)
            if obj is None:
                raise ValueError('Objeto de colisión ausente: ' + name)
            if obj.type == 'MESH':
                meshes.append(obj)
            else:
                meshes.extend(child for child in obj.children_recursive if child.type == 'MESH')
        unique = {obj.name: obj for obj in meshes}
        if not unique:
            raise ValueError(label + ' no resuelve a ninguna malla')
        return list(unique.values())

    resolved_pairs = []
    pair_ids = set()
    for pair in pairs:
        if (not isinstance(pair, dict) or set(pair) !=
                {'id', 'moving_objects', 'obstacle_objects'} or
                not isinstance(pair['id'], str) or not pair['id']):
            raise ValueError('cada collision pair requiere id, moving_objects y obstacle_objects')
        if pair['id'] in pair_ids:
            raise ValueError('collision pair ids deben ser únicos')
        pair_ids.add(pair['id'])
        moving = expand(pair['moving_objects'], pair['id'] + '.moving_objects')
        obstacles = expand(pair['obstacle_objects'], pair['id'] + '.obstacle_objects')
        if {obj.name for obj in moving}.intersection(obj.name for obj in obstacles):
            raise ValueError('moving_objects y obstacle_objects se solapan en ' + pair['id'])
        resolved_pairs.append({'id': pair['id'], 'moving': moving, 'obstacles': obstacles})

    action_restore = {}
    reports, failures = [], []
    scene = bpy.context.scene
    previous_frame = (scene.frame_current, scene.frame_subframe)
    try:
        for clip in clips:
            if (not isinstance(clip, dict) or not isinstance(clip.get('id'), str) or
                    not clip.get('id') or
                    isinstance(clip.get('start'), bool) or
                    not isinstance(clip.get('start'), int) or
                    isinstance(clip.get('end'), bool) or
                    not isinstance(clip.get('end'), int) or clip['start'] >= clip['end'] or
                    not isinstance(clip.get('actions'), dict) or not clip['actions'] or
                    any(not isinstance(object_name, str) or not object_name or
                        not isinstance(action_name, str) or not action_name
                        for object_name, action_name in clip['actions'].items())):
                raise ValueError('clip requiere id, rango y mapa de Actions')
            for obj, action, slot, had_animation_data in action_restore.values():
                if not had_animation_data:
                    obj.animation_data_clear()
                else:
                    obj.animation_data.action = action
                    if action is not None and slot is not None and hasattr(obj.animation_data, 'action_slot'):
                        obj.animation_data.action_slot = slot
            for object_name, action_name in clip['actions'].items():
                obj = bpy.data.objects.get(object_name)
                action = bpy.data.actions.get(action_name)
                if obj is None or action is None:
                    raise ValueError('Action u objeto ausente en {}: {} → {}'.format(
                        clip['id'], object_name, action_name))
                if obj.name not in action_restore:
                    had_animation_data = obj.animation_data is not None
                    animation_data = obj.animation_data_create()
                    action_restore[obj.name] = (
                        obj, animation_data.action,
                        getattr(animation_data, 'action_slot', None), had_animation_data)
                animation_data = obj.animation_data_create()
                animation_data.action = action
                if hasattr(animation_data, 'action_slot') and getattr(action, 'slots', None):
                    animation_data.action_slot = action.slots[0]
            animated_sources = set(clip['actions'])
            for pair in resolved_pairs:
                for moving in pair['moving']:
                    ancestor = moving
                    while ancestor is not None and ancestor.name not in animated_sources:
                        ancestor = ancestor.parent
                    if ancestor is None:
                        raise ValueError('el clip {} no anima la malla móvil ni sus padres: {}'.format(
                            clip['id'], moving.name))
            frame_reports = []
            for sample in range(samples):
                frame = clip['start'] + (clip['end'] - clip['start']) * sample / (samples - 1)
                whole = math.floor(frame)
                scene.frame_set(whole, subframe=frame - whole)
                bpy.context.view_layer.update()
                depsgraph = bpy.context.evaluated_depsgraph_get()
                trees = {}

                def tree_for(obj):
                    if obj.name in trees:
                        return trees[obj.name]
                    evaluated = obj.evaluated_get(depsgraph)
                    mesh = evaluated.to_mesh()
                    bm = bmesh.new()
                    try:
                        bm.from_mesh(mesh)
                        bm.transform(evaluated.matrix_world)
                        bmesh.ops.triangulate(bm, faces=list(bm.faces))
                        trees[obj.name] = BVHTree.FromBMesh(bm, epsilon=0.0)
                    finally:
                        bm.free()
                        evaluated.to_mesh_clear()
                    return trees[obj.name]

                for pair in resolved_pairs:
                    intersections = 0
                    for moving in pair['moving']:
                        for obstacle in pair['obstacles']:
                            intersections += len(tree_for(moving).overlap(tree_for(obstacle)))
                    frame_reports.append({'pair': pair['id'], 'frame': frame,
                                          'triangle_pairs': intersections})
                    if intersections > allowed_triangle_pairs:
                        failures.append({'clip': clip['id'], 'pair': pair['id'],
                                         'frame': frame, 'triangle_pairs': intersections})
            reports.append({'clip': clip['id'], 'samples': samples, 'pairs': frame_reports})
    finally:
        for obj, action, slot, had_animation_data in action_restore.values():
            if not had_animation_data:
                obj.animation_data_clear()
            else:
                animation_data = obj.animation_data
                animation_data.action = action
                if action is not None and slot is not None and hasattr(animation_data, 'action_slot'):
                    animation_data.action_slot = slot
        scene.frame_set(previous_frame[0], subframe=previous_frame[1])
    return {'status': 'pass' if not failures else 'fail', 'method': 'sampled_world_space_BVH',
            'allowed_triangle_pairs': allowed_triangle_pairs,
            'clips': reports, 'intersection_failures': failures}


def inspect_deformation(obj, start, end, samples=9, tolerance=0.001, max_vertices=100000):
    """Mide desplazamiento local de vértices evaluados y cierre del ciclo.

    Requiere topología y orden de vértices constantes; no comprueba colisiones,
    autointersecciones, velocidad de cierre ni reproducción fuera de Blender.
    """
    if not isinstance(obj, bpy.types.Object) or obj.type != 'MESH':
        raise ValueError('obj debe ser una malla')
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end, samples, max_vertices)) or start >= end or not 2 <= samples <= 101 or max_vertices < 1:
        raise ValueError('frames, samples o max_vertices inválidos')
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int,float)) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError('tolerance debe ser finita y no negativa')
    scene = bpy.context.scene
    old_frame, old_subframe = scene.frame_current, scene.frame_subframe
    reference = None
    topology = None
    maximum = 0.0
    closure = 0.0
    try:
        for i in range(samples):
            frame = start + (end-start)*i/(samples-1)
            whole = math.floor(frame)
            scene.frame_set(whole, subframe=frame-whole)
            evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = evaluated.to_mesh()
            try:
                if len(mesh.vertices) > max_vertices:
                    raise ValueError('Malla evaluada excede max_vertices')
                signature = (len(mesh.vertices), tuple(tuple(poly.vertices) for poly in mesh.polygons))
                positions = [v.co.copy() for v in mesh.vertices]
            finally:
                evaluated.to_mesh_clear()
            if reference is None:
                if not positions:
                    raise ValueError('La malla evaluada no contiene vértices')
                reference, topology = positions, signature
            elif signature != topology:
                raise ValueError('La topología evaluada cambia entre fotogramas')
            displacement = max((a-b).length for a,b in zip(positions, reference))
            maximum = max(maximum, displacement)
            if i == samples-1:
                closure = displacement
    finally:
        scene.frame_set(old_frame, subframe=old_subframe)
    return {'object':obj.name, 'start':start, 'end':end, 'samples':samples,
            'vertices':len(reference), 'max_displacement':maximum,
            'closure_error':closure, 'loop_closed':closure <= tolerance}


def inspect_rigged_deformation(mesh_obj, armature, frames, max_vertices=100000,
                               min_edge_ratio=0.05, max_edge_ratio=4.0,
                               max_displacement_ratio=4.0, min_triangle_area=1e-10):
    """Muestrea una malla con Armature Modifier en poses declaradas.

    Compara la pose inicial con las siguientes usando desplazamiento relativo al
    diámetro base, razón de longitudes de aristas, topología evaluada y áreas de
    triángulos. No detecta colisiones entre piezas ni decide si una penetración
    concreta es intencional; requiere marcos representativos elegidos por quien
    compone el asset.
    """
    if not isinstance(mesh_obj, bpy.types.Object) or mesh_obj.type != 'MESH':
        raise ValueError('mesh_obj debe ser una malla')
    if not isinstance(armature, bpy.types.Object) or armature.type != 'ARMATURE':
        raise ValueError('armature debe ser un armature')
    frames = list(frames)
    if (len(frames) < 2 or any(isinstance(frame, bool) or not isinstance(frame, int)
                               for frame in frames) or len(set(frames)) != len(frames)):
        raise ValueError('frames requiere al menos dos enteros únicos')
    if isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or max_vertices < 1:
        raise ValueError('max_vertices debe ser entero positivo')
    for label, value in (('min_edge_ratio', min_edge_ratio),
                         ('max_edge_ratio', max_edge_ratio),
                         ('max_displacement_ratio', max_displacement_ratio),
                         ('min_triangle_area', min_triangle_area)):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value)):
            raise ValueError(label + ' debe ser finito')
    if not 0 < min_edge_ratio <= 1:
        raise ValueError('min_edge_ratio debe estar en (0, 1]')
    if max_edge_ratio < 1:
        raise ValueError('max_edge_ratio debe ser al menos 1')
    if max_displacement_ratio <= 0 or min_triangle_area < 0:
        raise ValueError('los límites de desplazamiento/área son inválidos')
    if not any(mod.type == 'ARMATURE' and mod.object == armature for mod in mesh_obj.modifiers):
        raise ValueError('mesh_obj no tiene un Armature Modifier para el armature indicado')

    scene = bpy.context.scene
    old_frame, old_subframe = scene.frame_current, scene.frame_subframe
    base_positions = None
    base_edges = None
    base_signature = None
    base_diagonal = None
    reports = []
    errors = []
    try:
        for frame in frames:
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            evaluated = mesh_obj.evaluated_get(depsgraph)
            evaluated_mesh = evaluated.to_mesh()
            try:
                if len(evaluated_mesh.vertices) > max_vertices:
                    raise ValueError('Malla evaluada excede max_vertices')
                evaluated_mesh.calc_loop_triangles()
                positions = [vertex.co.copy() for vertex in evaluated_mesh.vertices]
                edges = [tuple(edge.vertices) for edge in evaluated_mesh.edges]
                triangles = [tuple(triangle.vertices) for triangle in evaluated_mesh.loop_triangles]
                signature = (len(positions), tuple(edges), tuple(triangles))
            finally:
                evaluated.to_mesh_clear()
            if not positions:
                raise ValueError('La malla evaluada no contiene vértices')
            nonfinite = [index for index, point in enumerate(positions)
                         if not all(math.isfinite(component) for component in point)]
            if nonfinite:
                errors.append('Vértices no finitos en frame {}'.format(frame))
            if base_positions is None:
                if any(not all(math.isfinite(component) for component in point)
                       for point in positions):
                    raise ValueError('La pose de referencia contiene vértices no finitos')
                base_positions, base_edges, base_signature = positions, edges, signature
                minimum = Vector(tuple(min(point[axis] for point in positions) for axis in range(3)))
                maximum = Vector(tuple(max(point[axis] for point in positions) for axis in range(3)))
                base_diagonal = max((maximum - minimum).length, 1e-12)
                degenerate = 0
                for a, b, c in triangles:
                    area = ((positions[b] - positions[a]).cross(
                            positions[c] - positions[a])).length * .5
                    if not math.isfinite(area) or area <= min_triangle_area:
                        degenerate += 1
                if degenerate:
                    errors.append('Triángulos degenerados en frame {}'.format(frame))
                reports.append({'frame': frame, 'max_displacement': 0.0,
                                'max_displacement_ratio': 0.0,
                                'max_edge_ratio': 1.0, 'min_edge_ratio': 1.0,
                                'stretched_edges': 0, 'collapsed_edges': 0,
                                'degenerate_triangles': degenerate, 'topology_matches': True})
                continue
            if signature != base_signature:
                errors.append('Topología evaluada cambia en frame {}'.format(frame))
            if len(positions) != len(base_positions):
                reports.append({'frame': frame, 'topology_matches': False})
                continue
            displacement = max((current - reference).length
                               for current, reference in zip(positions, base_positions))
            displacement_ratio = displacement / base_diagonal
            edge_ratios = []
            for first, second in base_edges:
                base_length = (base_positions[first] - base_positions[second]).length
                current_length = (positions[first] - positions[second]).length
                if base_length > 1e-12:
                    edge_ratios.append(current_length / base_length)
            min_ratio = min(edge_ratios, default=1.0)
            max_ratio = max(edge_ratios, default=1.0)
            degenerate = 0
            for a, b, c in triangles:
                area = ((positions[b] - positions[a]).cross(
                        positions[c] - positions[a])).length * .5
                if not math.isfinite(area) or area <= min_triangle_area:
                    degenerate += 1
            stretched = sum(ratio > max_edge_ratio for ratio in edge_ratios)
            collapsed = sum(ratio < min_edge_ratio for ratio in edge_ratios)
            if displacement_ratio > max_displacement_ratio:
                errors.append('Desplazamiento excesivo en frame {}'.format(frame))
            if stretched:
                errors.append('Estiramiento excesivo de aristas en frame {}'.format(frame))
            if collapsed:
                errors.append('Colapso de aristas en frame {}'.format(frame))
            if degenerate:
                errors.append('Triángulos degenerados en frame {}'.format(frame))
            reports.append({'frame': frame, 'max_displacement': displacement,
                            'max_displacement_ratio': displacement_ratio,
                            'max_edge_ratio': max_ratio, 'min_edge_ratio': min_ratio,
                            'stretched_edges': stretched, 'collapsed_edges': collapsed,
                            'degenerate_triangles': degenerate,
                            'topology_matches': signature == base_signature})
    finally:
        scene.frame_set(old_frame, subframe=old_subframe)
    return {'status': 'pass' if not errors else 'fail', 'object': mesh_obj.name,
            'armature': armature.name, 'frames': frames, 'vertices': len(base_positions or []),
            'base_diagonal': base_diagonal, 'poses': reports, 'errors': errors,
            'scope': ['vertex displacement', 'edge stretch and collapse',
                      'triangle area', 'evaluated topology signature']}
