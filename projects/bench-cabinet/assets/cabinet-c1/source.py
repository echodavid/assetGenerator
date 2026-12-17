"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import json
from importlib import import_module
from inspect import Parameter, signature

_generator = getattr(import_module('generators'), 'tool_cabinet')
_signature = signature(_generator)
_kwargs = dict(PARAMETERS)
if 'name' in _signature.parameters:
    _kwargs.setdefault('name', METADATA['id'])
if 'seed' in _signature.parameters:
    _kwargs.setdefault('seed', SEED)
if 'palette' in _signature.parameters and 'STYLE' in globals():
    _kwargs.setdefault('palette', STYLE.get('palette', {}))
_unknown = set(_kwargs) - set(_signature.parameters)
if _unknown and not any(p.kind == Parameter.VAR_KEYWORD for p in _signature.parameters.values()):
    raise ValueError('Parámetros desconocidos para el generador: ' + ', '.join(sorted(_unknown)))
_missing = [p.name for p in _signature.parameters.values()
            if p.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD,
                          Parameter.KEYWORD_ONLY)
            and p.default is Parameter.empty and p.name not in _kwargs]
if _missing:
    raise ValueError('Faltan parámetros obligatorios del generador: ' + ', '.join(_missing))
if any(p.kind == Parameter.POSITIONAL_ONLY for p in _signature.parameters.values()):
    raise ValueError('El generador requiere argumentos posicionales; amplía source.py manualmente')
_GENERATOR_RESULT = _generator(**_kwargs)
if (isinstance(_GENERATOR_RESULT, tuple) and len(_GENERATOR_RESULT) == 2 and
        isinstance(_GENERATOR_RESULT[0], bpy.types.Object) and
        isinstance(_GENERATOR_RESULT[1], (list, tuple))):
    _root, _components = _GENERATOR_RESULT
    _objects = [_root] + [obj for obj in _components
                          if isinstance(obj, bpy.types.Object) and obj != _root]
    _rows = [{'id': _root.name, 'role': 'root'}]
    for _obj in _objects[1:]:
        _row = {'id': _obj.name}
        if _obj.parent in _objects:
            _row['parent'] = _obj.parent.name
        _rows.append(_row)
    bpy.context.scene['asset_generated_parts'] = json.dumps(_rows)

# Complete the registered carcass with a charcoal raised plinth and four feet.
from geometry import box
from materials import palette_material

_palette = STYLE['palette']
_charcoal = palette_material('Cabinet charcoal', 'charcoal', _palette,
                             roughness=0.62, metallic=0.18)
_yellow = palette_material('Cabinet safety yellow', 'industrial_yellow', _palette,
                           roughness=0.48, metallic=0.12)
_steel = palette_material('Cabinet steel hardware', 'steel_blue', _palette,
                          roughness=0.34, metallic=0.72)
_root.location.z = 0.12
for _obj in _components:
    if _obj.type != 'MESH':
        continue
    if '_door_' in _obj.name and '_pivot' not in _obj.name:
        _obj.data.materials.append(_yellow)
    elif '_handle_' in _obj.name:
        _obj.scale.x = 3.0
        _obj.data.materials.append(_steel)
    elif '_hinge_' in _obj.name:
        _obj.data.materials.append(_charcoal)
    else:
        _obj.data.materials.append(_charcoal)

_supports = []
for _x_sign in (-1, 1):
    for _y_sign in (-1, 1):
        _leg = box('cabinet-c1_leg_{}_{}'.format('left' if _x_sign < 0 else 'right',
                                                  'front' if _y_sign < 0 else 'rear'),
                   (0.08, 0.08, 0.12), bevel=0.012)
        _leg.parent = _root
        _leg.location = (_x_sign * 0.52, _y_sign * 0.22, -0.06)
        _leg.data.materials.append(_charcoal)
        _supports.append(_leg)

for _name, _size, _position in (
    ('cabinet-c1_base_front', (1.04, 0.055, 0.08), (0, -0.22, -0.04)),
    ('cabinet-c1_base_rear', (1.04, 0.055, 0.08), (0, 0.22, -0.04)),
    ('cabinet-c1_base_left', (0.055, 0.385, 0.08), (-0.52, 0, -0.04)),
    ('cabinet-c1_base_right', (0.055, 0.385, 0.08), (0.52, 0, -0.04)),
):
    _rail = box(_name, _size, bevel=0.01)
    _rail.parent = _root
    _rail.location = _position
    _rail.data.materials.append(_charcoal)
    _supports.append(_rail)

_components.extend(_supports)
_objects = [_root] + [obj for obj in _components
                      if isinstance(obj, bpy.types.Object) and obj != _root]
_rows = [{'id': _root.name, 'role': 'root'}]
for _obj in _objects[1:]:
    _row = {'id': _obj.name}
    if _obj.parent in _objects:
        _row['parent'] = _obj.parent.name
    _rows.append(_row)
bpy.context.scene['asset_generated_parts'] = json.dumps(_rows)
