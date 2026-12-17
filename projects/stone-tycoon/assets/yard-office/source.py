"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import json
from importlib import import_module
from inspect import Parameter, signature

_generator = getattr(import_module('generators'), 'architectural_module')
_signature = signature(_generator)
_kwargs = dict(PARAMETERS)
if 'name' in _signature.parameters:
    _kwargs.setdefault('name', METADATA['id'])
if 'seed' in _signature.parameters:
    _kwargs.setdefault('seed', SEED)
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
from materials import palette_material
_kwargs['wall_material'] = palette_material(
    'Yard office cream walls', 'cream', STYLE['palette'], roughness=0.78)
_kwargs['roof_material'] = palette_material(
    'Yard office charcoal roof', 'charcoal', STYLE['palette'], roughness=0.74)
_kwargs['floor_material'] = palette_material(
    'Yard office steel floor', 'steel_blue', STYLE['palette'], roughness=0.5, metallic=0.25)
_kwargs['frame_material'] = palette_material(
    'Yard office yellow frames', 'industrial_yellow', STYLE['palette'], roughness=0.58)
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
