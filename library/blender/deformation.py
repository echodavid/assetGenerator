"""Deformaciones pequeñas y editables basadas en shape keys de Blender."""
import math
import bpy


def hem_wave(obj, amplitude=0.1, frequency=4, height=0.7, start=1, period=24):
    """Anima una onda vertical que disminuye por encima de z=height local.

    Requiere una malla y crea una shape key; no es una simulación de tela.
    El desplazamiento sigue el ángulo XY. El resultado conserva topología.
    """
    if not isinstance(obj, bpy.types.Object) or obj.type != 'MESH':
        raise ValueError('obj debe ser una malla')
    if obj.data.shape_keys is not None:
        raise ValueError('la malla ya tiene shape keys')
    if any(isinstance(x, bool) or not isinstance(x, (int,float)) or not math.isfinite(x) or x <= 0 for x in (amplitude,height)):
        raise ValueError('amplitude y height deben ser positivos y finitos')
    if isinstance(frequency, bool) or not isinstance(frequency, int) or not 1 <= frequency <= 32:
        raise ValueError('frequency debe ser entero entre 1 y 32')
    if isinstance(start, bool) or not isinstance(start, int) or start < 1 or isinstance(period, bool) or not isinstance(period, int) or period < 4 or period % 4:
        raise ValueError('start y period inválidos')
    obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name='HemWave')
    key.slider_min = -1
    for source, target in zip(obj.data.vertices, key.data):
        x,y,z = source.co
        weight = max(0.0, min(1.0, 1-z/height))
        target.co.z += amplitude * weight * math.sin(frequency * math.atan2(y,x))
    for step in range(5):
        key.value = math.sin(2*math.pi*step/4)
        key.keyframe_insert(data_path='value', frame=start + step*period//4)
    key.value = 0
    return key
