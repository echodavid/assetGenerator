"""Diagnósticos acotados para transformaciones animadas de objetos."""
import math
import bpy
from mathutils import Vector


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
