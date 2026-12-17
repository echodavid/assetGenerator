"""Diagnósticos acotados para transformaciones animadas de objetos."""
import math
import bpy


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
