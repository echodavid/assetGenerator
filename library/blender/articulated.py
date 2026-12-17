"""Estructuras rígidas articuladas editables para entidades arbitrarias."""
import math
import bpy
from mathutils import Vector
from assembly import parent_keep_world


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
        made.append(root)
        joints, segments = [], []
        for i, (start, end) in enumerate(zip(positions, positions[1:])):
            joint = bpy.data.objects.new(f'{name}_joint_{i}', None)
            bpy.context.collection.objects.link(joint)
            made.append(joint)
            joint.location = start
            bpy.context.view_layer.update()
            parent_keep_world(joint, joints[-1] if joints else root)
            delta = end-start
            bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=delta.length, location=(start+end)/2)
            segment = bpy.context.object
            segment.name = f'{name}_segment_{i}'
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
