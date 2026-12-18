"""Reimport staged FBX clips in clean Blender scenes and check declared structure."""
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Quaternion, Vector

request_path, report_path = (Path(value) for value in sys.argv[sys.argv.index('--') + 1:])
request = json.loads(request_path.read_text())
results = []


def action_curves(animation_data, action):
    """Read both legacy FCurves and Blender 5 layered Action slots."""
    if getattr(action, 'layers', None) is None:
        return list(getattr(action, 'fcurves', ()))
    slot = getattr(animation_data, 'action_slot', None)
    if getattr(action, 'slots', None) and slot is None:
        raise RuntimeError('La acción FBX reimportada carece de Action Slot')
    curves = []
    for layer in action.layers:
        for strip in getattr(layer, 'strips', ()):
            if getattr(strip, 'type', None) != 'KEYFRAME':
                continue
            getter = getattr(strip, 'channelbag', None)
            if callable(getter) and slot is not None:
                channelbag = getter(slot, ensure=False)
                if channelbag is not None:
                    curves.extend(channelbag.fcurves)
    return curves


for clip in request['clips']:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    path = request_path.parent / clip['file']
    bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True)
    imported_fps = scene.render.fps / scene.render.fps_base
    expected_fps = request['fps'] / request['fps_base']
    fps_tolerance = max(1e-4, expected_fps * 1e-6)
    if abs(imported_fps - expected_fps) > fps_tolerance:
        raise RuntimeError('FBX {} no conserva FPS: esperado {:.9g}, reimportado {:.9g}'.format(
            clip['name'], expected_fps, imported_fps))
    rigs = {obj.name: obj for obj in scene.objects if obj.type == 'ARMATURE'}
    declared_rigid_animated = list(clip.get('rigid_animated', request.get('rigid_animated', [])))
    declared_rig_animated = [source['name'] for source in clip.get('rigs', request['rigs'])
                             if source.get('animated')]
    expected_animated_objects = set(declared_rig_animated) | set(declared_rigid_animated)
    # FBX bake writes evaluated transforms for descendants of animated
    # objects so the imported hierarchy preserves world-space motion. Accept
    # that bake only inside the source hierarchy declared in the request.
    hierarchy = {node.get('name'): node.get('parent')
                 for node in request.get('nodes', []) if isinstance(node, dict) and
                 isinstance(node.get('name'), str)}
    changed = True
    while changed:
        changed = False
        for node_name, parent_name in hierarchy.items():
            if node_name not in expected_animated_objects and parent_name in expected_animated_objects:
                expected_animated_objects.add(node_name)
                changed = True
    imported_action_objects = {
        obj.name for obj in scene.objects
        if obj.animation_data and (obj.animation_data.action or
                                   (obj.animation_data.use_nla and obj.animation_data.nla_tracks))
    }
    imported_objects_by_name = {obj.name: obj for obj in scene.objects}
    moving_action_objects = set()
    for object_name in imported_action_objects:
        obj = imported_objects_by_name[object_name]
        animation_data = obj.animation_data
        action = animation_data.action if animation_data else None
        if action is None:
            moving_action_objects.add(object_name)
            continue
        curves = action_curves(animation_data, action)
        if any(curve.keyframe_points and
               max(point.co.y for point in curve.keyframe_points) -
               min(point.co.y for point in curve.keyframe_points) > 1e-6
               for curve in curves):
            moving_action_objects.add(object_name)
    unexpected_animated_objects = sorted(moving_action_objects - expected_animated_objects)
    if unexpected_animated_objects:
        raise RuntimeError('FBX {} contiene movimiento horneado no declarado: {}'.format(
            clip['name'], ', '.join(unexpected_animated_objects)))
    for source in request.get('rigid_rigs', []):
        root = scene.objects.get(source['root'])
        if root is None:
            raise RuntimeError('FBX {} perdió rigid rig {}'.format(clip['name'], source['root']))
        actual_root_parent = root.parent.name if root.parent else None
        if actual_root_parent != source.get('root_parent'):
            raise RuntimeError('FBX {} cambió el parent de rigid rig {}: {}'.format(
                clip['name'], source['root'], actual_root_parent))
        for expected in source['nodes']:
            imported = scene.objects.get(expected['name'])
            if imported is None:
                raise RuntimeError('FBX {} perdió nodo rígido {}'.format(
                    clip['name'], expected['name']))
            if imported.type != expected['type']:
                raise RuntimeError('FBX {} cambió el tipo de {}: {} != {}'.format(
                    clip['name'], expected['name'], imported.type, expected['type']))
            actual_parent = imported.parent.name if imported.parent else None
            if actual_parent != expected['parent']:
                raise RuntimeError('FBX {} cambió jerarquía rígida de {}: {} != {}'.format(
                    clip['name'], expected['name'], actual_parent, expected['parent']))
        if (not source.get('joints') or not source.get('segments') or
                any(scene.objects.get(name) is None or scene.objects[name].type != 'EMPTY'
                    for name in source['joints']) or
                any(scene.objects.get(name) is None or scene.objects[name].type != 'MESH'
                    for name in source['segments'])):
            raise RuntimeError('FBX {} perdió joints o segmentos de {}'.format(
                clip['name'], source['root']))
    rigid_in_place_details = []
    if clip.get('root_motion') == 'in_place':
        animated_names = set(clip.get('rigid_animated', request.get('rigid_animated', [])))
        sample_count = min(101, max(2, int(math.ceil(clip['end'] - clip['start'])) + 1))
        frames = sorted({round(clip['start'] + (clip['end'] - clip['start']) * index /
                               (sample_count - 1)) for index in range(sample_count)})
        tolerance = clip.get('root_motion_tolerance', 0.02)
        for source in request.get('rigid_rigs', []):
            if not animated_names.intersection(node['name'] for node in source['nodes']):
                continue
            root = scene.objects.get(source['root'])
            if root is None:
                raise RuntimeError('FBX {} perdió raíz rígida {} para validar in_place'.format(
                    clip['name'], source['root']))
            scene.frame_set(frames[0])
            bpy.context.view_layer.update()
            local_start = root.matrix_local.translation.copy()
            max_local_translation = 0.0
            for frame in frames[1:]:
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                max_local_translation = max(max_local_translation,
                    (root.matrix_local.translation - local_start).length)
            if max_local_translation > tolerance:
                raise RuntimeError('FBX {} incumple root_motion=in_place en rig rígido {}: '
                                   'traslación local {:.6g} > {:.6g}'.format(
                    clip['name'], source['root'], max_local_translation, tolerance))
            rigid_in_place_details.append({'root': source['root'],
                'max_local_translation': max_local_translation,
                'tolerance': tolerance, 'sample_frames': frames,
                'samples_capped': sample_count == 101 and
                                  clip['end'] - clip['start'] + 1 > 101})
    details = []
    observed_action_ranges = []
    for source in clip.get('rigs', request['rigs']):
        rig = rigs.get(source['name'])
        if rig is None:
            raise RuntimeError('FBX {} no contiene armature {}'.format(clip['name'], source['name']))
        for bone_name, parent_name in source['bones'].items():
            bone = rig.data.bones.get(bone_name)
            if bone is None or (bone.parent.name if bone.parent else None) != parent_name:
                raise RuntimeError('FBX {} no conserva jerarquía de {}'.format(clip['name'], bone_name))
        action = rig.animation_data.action if rig.animation_data else None
        action_range = list(action.frame_range) if action else None
        if source['animated']:
            if not action_range:
                raise RuntimeError('FBX {} perdió la acción de {}'.format(clip['name'], source['name']))
            observed_action_ranges.append({'object': source['name'],
                                           'start': action_range[0], 'end': action_range[1]})
            if (abs(action_range[0] - clip['start']) > 0.1 or
                    abs(action_range[1] - clip['end']) > 0.1):
                raise RuntimeError('FBX {} no conserva el rango {}-{} de {}: {}'.format(
                    clip['name'], clip['start'], clip['end'], source['name'], action_range))
            actual_duration = action_range[1] - action_range[0]
            if abs(actual_duration - (clip['end'] - clip['start'])) > 0.1:
                raise RuntimeError('FBX {} tiene duración incorrecta: {}'.format(clip['name'], actual_duration))
        sample_bones = [bone.name for bone in rig.data.bones if bone.use_deform]
        before_pose = None
        after_pose = None
        middle_pose = None
        loop_gaps = []
        if source['animated'] and sample_bones:
            scene.frame_set(round(action_range[0]))
            before_pose = {name: rig.pose.bones[name].matrix.copy() for name in sample_bones}
            before_basis = {name: rig.pose.bones[name].matrix_basis.copy() for name in sample_bones}
            middle_frame = round((action_range[0] + action_range[1]) / 2.0)
            scene.frame_set(middle_frame)
            middle_pose = {name: rig.pose.bones[name].matrix.copy() for name in sample_bones}
            scene.frame_set(round(action_range[1]))
            after_pose = {name: rig.pose.bones[name].matrix.copy() for name in sample_bones}
            after_basis = {name: rig.pose.bones[name].matrix_basis.copy() for name in sample_bones}
            def pose_differs(first, second, name):
                return ((first[name].translation - second[name].translation).length > 1e-6 or
                        first[name].to_quaternion().rotation_difference(
                            second[name].to_quaternion()).angle > 1e-6 or
                        (first[name].to_scale() - second[name].to_scale()).length > 1e-6)
            # Looping clips can have identical start/end poses. Inspect an
            # interior sample as well before concluding that no deform bone moved.
            moved = any(pose_differs(before_pose, middle_pose, name) or
                        pose_differs(before_pose, after_pose, name)
                        for name in sample_bones)
            if not moved:
                raise RuntimeError('FBX {} no mueve huesos deformables de {}'.format(clip['name'], source['name']))
            if clip.get('loop'):
                for name in sample_bones:
                    first, last = before_basis[name], after_basis[name]
                    loop_gaps.append({'bone': name,
                        'position': (first.translation-last.translation).length,
                        'angle_radians': first.to_quaternion().rotation_difference(
                            last.to_quaternion()).angle,
                        'scale': (first.to_scale()-last.to_scale()).length})
                failed = [gap for gap in loop_gaps
                          if gap['position'] > clip['loop_position_tolerance'] or
                          gap['angle_radians'] > clip['loop_angle_tolerance'] or
                          gap['scale'] > clip['loop_scale_tolerance']]
                if failed:
                    raise RuntimeError('FBX {} no cierra la pose de huesos en {}'.format(
                        clip['name'], source['name']))
        in_place_report = None
        if clip.get('root_motion') == 'in_place' and source['animated']:
            root_bones = [bone.name for bone in rig.data.bones if bone.parent is None]
            if not root_bones:
                raise RuntimeError('FBX {} no contiene hueso raíz para validar in_place en {}'.format(
                    clip['name'], source['name']))
            sample_count = min(101, max(2, int(math.ceil(clip['end'] - clip['start'])) + 1))
            frames = sorted({round(clip['start'] + (clip['end'] - clip['start']) * index /
                                   (sample_count - 1)) for index in range(sample_count)})
            scene.frame_set(frames[0])
            bpy.context.view_layer.update()
            object_start = rig.matrix_world.translation.copy()
            basis_start = {name: rig.pose.bones[name].matrix_basis.translation.copy()
                           for name in root_bones}
            max_object_translation = 0.0
            max_root_translation = {name: 0.0 for name in root_bones}
            for frame in frames[1:]:
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                max_object_translation = max(max_object_translation,
                    (rig.matrix_world.translation - object_start).length)
                for name in root_bones:
                    displacement = (rig.pose.bones[name].matrix_basis.translation -
                                    basis_start[name]).length
                    max_root_translation[name] = max(max_root_translation[name], displacement)
            tolerance = clip.get('root_motion_tolerance', 0.02)
            if (max_object_translation > tolerance or
                    any(value > tolerance for value in max_root_translation.values())):
                raise RuntimeError('FBX {} incumple root_motion=in_place en {}: objeto {:.6g}, raíces {}'.format(
                    clip['name'], source['name'], max_object_translation,
                    json.dumps(max_root_translation, ensure_ascii=False)))
            in_place_report = {'object_max_translation': max_object_translation,
                               'root_bone_max_translation': max_root_translation,
                               'tolerance': tolerance, 'sample_frames': frames,
                               'samples_capped': sample_count == 101 and
                                                 clip['end'] - clip['start'] + 1 > 101}
        details.append({'name': rig.name, 'bones': len(rig.data.bones), 'action_range': action_range,
                        'deform_bones_moved': bool(source['animated'] and sample_bones),
                        'loop_basis_gaps': loop_gaps, 'in_place': in_place_report})
    rigid_details = []
    for object_name in clip.get('rigid_animated', request.get('rigid_animated', [])):
        obj = bpy.data.objects.get(object_name)
        if obj is None or not obj.animation_data or not obj.animation_data.action:
            raise RuntimeError('FBX {} perdió la acción rígida de {}'.format(clip['name'], object_name))
        start, end = obj.animation_data.action.frame_range
        observed_action_ranges.append({'object': object_name, 'start': start, 'end': end})
        if abs(start - clip['start']) > 0.1 or abs(end - clip['end']) > 0.1:
            raise RuntimeError('FBX {} no conserva el rango {}-{} del objeto {}: {}'.format(
                clip['name'], clip['start'], clip['end'], object_name, [start, end]))
        if abs((end - start) - (clip['end'] - clip['start'])) > 0.1:
            raise RuntimeError('FBX {} tiene duración rígida incorrecta: {}'.format(clip['name'], object_name))
        world_track, local_track = [], []
        for frame in range(int(clip['start']), int(clip['end']) + 1):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            world_track.append(obj.matrix_world.copy())
            local_track.append(obj.matrix_local.copy())
        world_positions = [matrix.translation.copy() for matrix in world_track]
        world_rotations = [matrix.to_quaternion() for matrix in world_track]
        world_scales = [matrix.to_scale() for matrix in world_track]
        translation_steps = [(second-first).length for first, second in zip(world_positions, world_positions[1:])]
        rotation_steps = [first.rotation_difference(second).angle
                          for first, second in zip(world_rotations, world_rotations[1:])]
        scale_steps = [(second-first).length for first, second in zip(world_scales, world_scales[1:])]
        max_translation_step = max(translation_steps, default=0.0)
        max_rotation_step = max(rotation_steps, default=0.0)
        max_scale_step = max(scale_steps, default=0.0)
        if max(max_translation_step, max_rotation_step, max_scale_step) <= 1e-6:
            raise RuntimeError('FBX {} no mueve el objeto rígido {}'.format(clip['name'], object_name))
        local_start, local_end = local_track[0], local_track[-1]
        local_position_gap = (local_start.translation - local_end.translation).length
        local_rotation_gap = local_start.to_quaternion().rotation_difference(
            local_end.to_quaternion()).angle
        local_scale_gap = (local_start.to_scale() - local_end.to_scale()).length
        record = {'name': object_name, 'action_range': [start, end],
                  'max_translation_step': max_translation_step,
                  'max_rotation_step_radians': max_rotation_step,
                  'max_scale_step': max_scale_step,
                  'world_displacement': (world_positions[-1] - world_positions[0]).length,
                  'local_loop_gap': {'position': local_position_gap,
                                     'angle_radians': local_rotation_gap,
                                     'scale': local_scale_gap}}
        if clip.get('loop') and object_name != clip.get('root_motion_node'):
            if (local_position_gap > clip['loop_position_tolerance'] or
                    local_rotation_gap > clip['loop_angle_tolerance'] or
                    local_scale_gap > clip['loop_scale_tolerance']):
                raise RuntimeError('FBX {} no cierra la pose local de {}'.format(clip['name'], object_name))
            record['loop_closed'] = True
        rigid_details.append(record)
    root_node = clip.get('root_motion_node')
    if root_node is not None:
        root_object = bpy.data.objects.get(root_node)
        if root_object is None:
            raise RuntimeError('FBX {} perdió el root motion node {}'.format(clip['name'], root_node))
        scene.frame_set(int(clip['start']))
        root_start = root_object.matrix_world.translation.copy()
        scene.frame_set(int(clip['end']))
        root_end = root_object.matrix_world.translation.copy()
        observed_delta = root_end - root_start
        expected_delta = Vector(clip['root_motion_delta'])
        vector_error = observed_delta - expected_delta
        delta_error = vector_error.length
        direction_alignment = (observed_delta.normalized().dot(expected_delta.normalized())
                               if observed_delta.length > 1e-8 and expected_delta.length > 1e-8
                               else None)
        direction_error = (math.acos(min(1.0, max(-1.0, direction_alignment)))
                           if direction_alignment is not None else None)
        if delta_error > clip['root_motion_tolerance']:
            raise RuntimeError('FBX {} root motion vector incorrecto en {}: '
                               'error XYZ [{:.6g}, {:.6g}, {:.6g}], magnitud {:.6g}, '
                               'ángulo {} rad'.format(
                clip['name'], root_node, vector_error.x, vector_error.y, vector_error.z,
                delta_error, '{:.6g}'.format(direction_error) if direction_error is not None
                else 'indefinido'))
        root_motion_report = {'node': root_node, 'expected_delta': list(expected_delta),
                              'observed_delta': list(observed_delta),
                              'vector_error_xyz': list(vector_error), 'error': delta_error,
                              'direction_error_radians': direction_error,
                              'direction_alignment': direction_alignment,
                              'comparison': 'full_vector; FBX axis conversion is applied on reimport',
                              'tolerance': clip['root_motion_tolerance']}
    else:
        root_motion_report = None
    skin = request.get('skinning')
    deformation_report = None
    if skin:
        mesh = bpy.data.objects.get(skin['mesh'])
        rig = rigs.get(skin['armature'])
        if mesh is None or mesh.type != 'MESH' or rig is None or not any(
                modifier.type == 'ARMATURE' and modifier.object == rig for modifier in mesh.modifiers):
            raise RuntimeError('FBX {} perdió la vinculación de skin'.format(clip['name']))
        for group in skin['weighted_groups']:
            imported_group = mesh.vertex_groups.get(group)
            if imported_group is None or not any(
                    weight.group == imported_group.index and weight.weight > 0
                    for vertex in mesh.data.vertices for weight in vertex.groups):
                raise RuntimeError('FBX {} perdió pesos para {}'.format(clip['name'], group))
        skin_rig_source = next((source for source in clip.get('rigs', request['rigs'])
                                if source['name'] == skin['armature']), None)
        if skin_rig_source and skin_rig_source.get('animated'):
            vertex_count = len(mesh.data.vertices)
            if not vertex_count:
                raise RuntimeError('FBX {} tiene malla skinned vacía {}'.format(
                    clip['name'], skin['mesh']))
            sample_limit = 4096
            weighted_group_indices = {mesh.vertex_groups[group].index
                                      for group in skin['weighted_groups']}
            weighted_indices = []
            group_vertices = {index: [] for index in weighted_group_indices}
            bounds_min = [float('inf')] * 3
            bounds_max = [float('-inf')] * 3
            for vertex in mesh.data.vertices:
                for axis, coordinate in enumerate(vertex.co):
                    bounds_min[axis] = min(bounds_min[axis], coordinate)
                    bounds_max[axis] = max(bounds_max[axis], coordinate)
                for assignment in vertex.groups:
                    if assignment.group in weighted_group_indices and assignment.weight > 0:
                        weighted_indices.append(vertex.index)
                        group_vertices[assignment.group].append(vertex.index)
            weighted_indices = sorted(set(weighted_indices))
            if not weighted_indices:
                raise RuntimeError('FBX {} no contiene vértices ponderados muestreables en {}'.format(
                    clip['name'], skin['mesh']))
            # Guarantee several deterministic samples from every declared
            # weighted bone group, even when a localized region is sparse.
            group_representatives = set()
            for indices in group_vertices.values():
                if not indices:
                    continue
                ordered = sorted(set(indices))
                quota = min(4, len(ordered))
                group_representatives.update(
                    ordered[round(index * (len(ordered) - 1) / max(quota - 1, 1))]
                    for index in range(quota))
            if len(group_representatives) >= sample_limit:
                sample_indices = sorted(group_representatives)
                sample_indices = [sample_indices[round(index * (len(sample_indices) - 1) /
                                                       (sample_limit - 1))]
                                  for index in range(sample_limit)]
            else:
                remaining = [index for index in weighted_indices
                             if index not in group_representatives]
                global_quota = sample_limit - len(group_representatives)
                global_samples = (remaining if len(remaining) <= global_quota else
                                  [remaining[round(index * (len(remaining) - 1) /
                                                    max(global_quota - 1, 1))]
                                   for index in range(global_quota)])
                sample_indices = sorted(group_representatives.union(global_samples))
            sample_count = min(9, max(2, int(clip['end'] - clip['start']) + 1))
            sample_frames = sorted({round(clip['start'] +
                (clip['end'] - clip['start']) * index / (sample_count - 1))
                for index in range(sample_count)})
            sampled_tracks = []
            depsgraph = bpy.context.evaluated_depsgraph_get()
            for frame in sample_frames:
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                evaluated = mesh.evaluated_get(depsgraph)
                evaluated_mesh = evaluated.to_mesh()
                try:
                    if len(evaluated_mesh.vertices) != vertex_count:
                        raise RuntimeError('FBX {} cambió el conteo de vértices evaluados de {}'.format(
                            clip['name'], skin['mesh']))
                    sampled_tracks.append([evaluated_mesh.vertices[index].co.copy()
                                           for index in sample_indices])
                finally:
                    evaluated.to_mesh_clear()
            frame_displacements = []
            for frame, positions in zip(sample_frames[1:], sampled_tracks[1:]):
                distances = [(position - baseline).length
                             for position, baseline in zip(positions, sampled_tracks[0])]
                frame_displacements.append({'frame': frame,
                    'max_displacement': max(distances, default=0.0),
                    'mean_displacement': (sum(distances) / len(distances) if distances else 0.0)})
            max_deformation = max((record['max_displacement']
                                   for record in frame_displacements), default=0.0)
            rest_bounds_diagonal = math.sqrt(sum((high - low) ** 2
                                                  for low, high in zip(bounds_min, bounds_max)))
            threshold = max(rest_bounds_diagonal * 1e-7, 1e-8)
            deformation_report = {'mesh': mesh.name, 'armature': skin['armature'],
                'sampled_vertices': len(sample_indices), 'total_vertices': vertex_count,
                'weighted_vertices': len(weighted_indices),
                'weighted_groups_sampled': len(group_vertices),
                'sample_frames': sample_frames, 'frame_displacements': frame_displacements,
                'max_deformation': max_deformation, 'minimum_threshold': threshold,
                'rest_bounds_diagonal': rest_bounds_diagonal,
                'coordinate_space': 'evaluated_mesh_local'}
            if max_deformation <= threshold:
                raise RuntimeError('FBX {} conserva canales y pesos pero no deforma la geometría skinned {} '
                                   '(máximo {:.6g}, mínimo {:.6g})'.format(
                    clip['name'], skin['mesh'], max_deformation, threshold))
    binding_details = []
    for binding in clip.get('action_bindings', []):
        record = dict(binding)
        if binding.get('status') != 'pending_studio_mapping' or not binding.get('path'):
            record['round_trip_status'] = 'source_channel_unresolved'
            binding_details.append(record)
            continue
        animated_object = scene.objects.get(binding['source_object'])
        action = (animated_object.animation_data.action
                  if animated_object and animated_object.animation_data else None)
        if animated_object is None or action is None:
            raise RuntimeError('FBX {} perdió el objeto/Action del binding {} / {}'.format(
                clip['name'], binding['source_object'], binding['source_action']))

        def channel_matches(data_path):
            path = binding['path']
            if path == 'rotation':
                channel_ok = 'rotation_' in data_path or data_path == 'rotation'
            elif path == 'translation':
                channel_ok = data_path == 'location' or data_path.endswith('.location')
            elif path == 'scale':
                channel_ok = data_path == 'scale' or data_path.endswith('.scale')
            elif path == 'weights':
                channel_ok = 'shape_keys' in data_path or 'key_blocks' in data_path
            else:
                channel_ok = False
            if not channel_ok:
                return False
            if binding['source_node'] == binding['source_object']:
                return True
            escaped = binding['source_node'].replace('\\', '\\\\').replace('"', '\\"')
            return ('pose.bones["' + escaped + '"]') in data_path

        matched_curves = [curve for curve in action_curves(animated_object.animation_data, action)
                          if channel_matches(curve.data_path)]
        matched_paths = sorted({curve.data_path for curve in matched_curves})
        if not matched_paths:
            raise RuntimeError('FBX {} perdió el canal {} de {} ({})'.format(
                clip['name'], binding['path'], binding['source_node'],
                binding['source_object']))
        keyed_frames = sorted({float(point.co.x) for curve in matched_curves
                               for point in curve.keyframe_points})
        if len(keyed_frames) < 2:
            raise RuntimeError('FBX {} tiene menos de dos keys para {} / {}'.format(
                clip['name'], binding['source_node'], binding['path']))
        frame_start, frame_end = keyed_frames[0], keyed_frames[-1]
        if frame_start > clip['start'] + 0.1 or frame_end < clip['end'] - 0.1:
            raise RuntimeError('FBX {} recortó el rango de {} / {}: {}-{} vs {}-{}'.format(
                clip['name'], binding['source_node'], binding['path'],
                frame_start, frame_end, clip['start'], clip['end']))
        component_frames = sorted(set(keyed_frames + [float(clip['start']), float(clip['end'])]))
        component_curves = {}
        for curve in matched_curves:
            component_curves.setdefault((curve.data_path, curve.array_index), curve)
        max_component_step = 0.0
        for first, second in zip(component_frames, component_frames[1:]):
            delta_squared = sum((curve.evaluate(second) - curve.evaluate(first)) ** 2
                                for curve in component_curves.values())
            max_component_step = max(max_component_step, delta_squared ** 0.5)
        source_metrics = binding.get('source_metrics')
        if not isinstance(source_metrics, dict):
            record['round_trip_status'] = 'not_checked'
            binding_details.append(record)
            continue
        source_range = source_metrics.get('frame_range')
        if (not isinstance(source_range, list) or len(source_range) != 2 or
                any(not isinstance(value, (int, float)) or not math.isfinite(value)
                    for value in source_range)):
            record['round_trip_status'] = 'not_checked'
            binding_details.append(record)
            continue
        tolerance = clip.get('curve_round_trip_tolerance', 1e-3)
        range_error = max(abs(frame_start - source_range[0]),
                          abs(frame_end - source_range[1]))
        source_step = source_metrics.get('max_component_step')
        step_error = (abs(max_component_step - source_step)
                      if isinstance(source_step, (int, float)) and math.isfinite(source_step)
                      else None)
        source_samples = source_metrics.get('transform_samples')
        transform_errors = []
        if isinstance(source_samples, list):
            for sample in source_samples:
                frame = sample.get('frame') if isinstance(sample, dict) else None
                expected_value = sample.get('value') if isinstance(sample, dict) else None
                if (isinstance(frame, bool) or not isinstance(frame, int) or
                        not isinstance(expected_value, list) or
                        any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                            not math.isfinite(value) for value in expected_value)):
                    continue
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                source_node = binding['source_node']
                pose_bone = (animated_object.pose.bones.get(source_node)
                             if animated_object.type == 'ARMATURE' else None)
                basis = pose_bone.matrix_basis if pose_bone else animated_object.matrix_basis
                if binding['path'] == 'rotation' and len(expected_value) == 4:
                    observed_value = basis.to_quaternion()
                    error = Quaternion(expected_value).rotation_difference(observed_value).angle
                elif binding['path'] == 'translation' and len(expected_value) == 3:
                    error = (basis.translation - Vector(expected_value)).length
                elif binding['path'] == 'scale' and len(expected_value) == 3:
                    error = (basis.to_scale() - Vector(expected_value)).length
                else:
                    continue
                transform_errors.append({'frame': frame, 'error': float(error),
                                         'value': list(observed_value) if binding['path'] == 'rotation'
                                         else list(basis.translation if binding['path'] == 'translation'
                                                   else basis.to_scale())})
        max_transform_error = (max((item['error'] for item in transform_errors), default=None))
        def semantic_step(first, second):
            if binding['path'] == 'rotation':
                return Quaternion(first).rotation_difference(Quaternion(second)).angle
            return (Vector(first) - Vector(second)).length

        expected_values = [sample['value'] for sample in source_samples
                           if isinstance(sample, dict) and isinstance(sample.get('value'), list)] \
            if isinstance(source_samples, list) else []
        observed_values = [item['value'] for item in transform_errors]
        source_semantic_step = max((semantic_step(first, second)
                                    for first, second in zip(expected_values, expected_values[1:])),
                                   default=0.0)
        imported_semantic_step = max((semantic_step(first, second)
                                      for first, second in zip(observed_values, observed_values[1:])),
                                     default=0.0)
        semantic_step_error = abs(imported_semantic_step - source_semantic_step)
        comparison_pass = (
            len(matched_curves) >= 1 and
            range_error <= tolerance and semantic_step_error <= tolerance and
            isinstance(source_samples, list) and bool(source_samples) and
            len(transform_errors) == len(source_samples) and
            max_transform_error is not None and max_transform_error <= tolerance)
        round_trip_metrics = {'curve_count': len(matched_curves),
                              'keyframe_count': len(keyed_frames),
                              'frame_range': [frame_start, frame_end],
                              'max_component_step': max_component_step,
                              'source_curve_count': source_metrics.get('curve_count'),
                              'imported_curve_count': len(matched_curves),
                              'source_frame_range': source_range,
                              'source_max_component_step': source_step,
                              'frame_range_error': range_error,
                              'max_component_step_error': step_error,
                              'source_semantic_max_step': source_semantic_step,
                              'imported_semantic_max_step': imported_semantic_step,
                              'semantic_step_error': semantic_step_error,
                              'max_transform_error': max_transform_error,
                              'transform_sample_count': len(transform_errors),
                              'tolerance': tolerance,
                              'comparison_status': 'pass' if comparison_pass else 'fail',
                              'metric_space': 'evaluated_local_transform'}
        record.update({'imported_action': action.name, 'imported_data_paths': matched_paths,
                       'round_trip_metrics': round_trip_metrics,
                       'round_trip_status': 'pass' if comparison_pass else 'comparison_failed'})
        binding_details.append(record)
    rigid_rig_details = []
    for source in request.get('rigid_rigs', []):
        animated_joints = [name for name in source['joints']
                           if scene.objects.get(name) and scene.objects[name].animation_data and
                           scene.objects[name].animation_data.action]
        rigid_rig_details.append({'root': source['root'],
                                  'joint_count': len(source['joints']),
                                  'segment_count': len(source['segments']),
                                  'hierarchy_nodes': len(source['nodes']),
                                  'animated_joints': animated_joints})
    if (clip.get('root_motion') == 'in_place' and not rigid_in_place_details and
            not any(rig.get('in_place') is not None for rig in details)):
        raise RuntimeError('FBX {} declara in_place pero no contiene una raíz de rig animada verificable'.format(
            clip['name']))
    unresolved_bindings = any(binding.get('round_trip_status') in {
        'source_channel_unresolved', 'not_checked', 'comparison_failed'} for binding in binding_details)
    checked = bool(details or rigid_details or rigid_rig_details or
                   any(binding.get('round_trip_status') == 'pass' for binding in binding_details))
    clip_status = 'pass' if checked and not unresolved_bindings else 'partial'
    results.append({'name': clip['name'], 'status': clip_status, 'rigs': details,
                    'frame_range': {'expected': [clip['start'], clip['end']],
                                    'observed_actions': observed_action_ranges,
                                    'verified': bool(observed_action_ranges)},
                    'fps': imported_fps,
                    'fps_expected': expected_fps,
                    'fps_tolerance': fps_tolerance,
                    'fps_evidence': 'reimported_scene_fps_from_fbx_global_settings',
                    'declared_animated_objects': sorted(set(declared_rig_animated) |
                                                         set(declared_rigid_animated)),
                    'source_hierarchy_parents': hierarchy,
                    'expected_animated_objects': sorted(expected_animated_objects),
                    'observed_animated_objects': sorted(moving_action_objects),
                    'imported_action_objects': sorted(imported_action_objects),
                    'unexpected_animated_objects': unexpected_animated_objects,
                    'rigid_objects': rigid_details,
                    'rigid_rigs': rigid_rig_details,
                    'rigid_in_place': rigid_in_place_details,
                    'action_bindings': binding_details,
                    'root_motion': root_motion_report,
                    'root_motion_mode': clip['root_motion'],
                    'skinned_deformation': deformation_report,
                    'loop': clip.get('loop', False), 'skinning_checked': bool(skin)})
report_path.write_text(json.dumps({'version': 1,
    'status': 'partial' if any(result['status'] == 'partial' for result in results) else 'pass',
    'clips': results,
    'limitations': ['Compara bindings de curvas por frame range, curva y máximo paso; no compara poses evaluadas completas ni fidelidad perceptual.',
                    'El chequeo de skin demuestra movimiento de vértices muestreados, no fidelidad completa de deformación contra la geometría fuente.',
                    'No comprueba reproducción o importación en Roblox.']}, indent=2) + '\n')
