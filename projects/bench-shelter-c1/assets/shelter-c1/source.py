"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import json
from importlib import import_module
from inspect import Parameter, signature

_generator = getattr(import_module('generators'), 'structural_frame')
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

# Hybrid extension: palette materials, two supported roof panels, and four anchors.
from assembly import anchor
from geometry import box
from materials import palette_material

_palette = STYLE['palette']
_steel_blue = palette_material('Shelter structural steel', 'steel_blue', _palette,
                               roughness=0.42, metallic=0.62)
_charcoal = palette_material('Shelter roof charcoal', 'charcoal', _palette,
                             roughness=0.66, metallic=0.12)
_yellow = palette_material('Shelter safety yellow', 'industrial_yellow', _palette,
                           roughness=0.48, metallic=0.12)
for _beam in _components:
    _beam.data.materials.append(_steel_blue)

_crossbeam = box('shelter-c1_roof_center_beam', (0.12, 1.88, 0.12),
                 location=(0, 0, 2.78), bevel=0.015)
_crossbeam.parent = _root
_crossbeam.data.materials.append(_steel_blue)

_extras = [_crossbeam]
for _side, _x in (('left', -1.0), ('right', 1.0)):
    _panel = box('shelter-c1_roof_panel_' + _side, (2.0, 1.88, 0.08),
                 location=(_x, 0, 2.88), bevel=0.018)
    _panel.parent = _root
    _panel.data.materials.append(_charcoal)
    _extras.append(_panel)

for _x_side, _x in (('left', -1.94), ('right', 1.94)):
    for _y_side, _y in (('front', -0.94), ('rear', 0.94)):
        _plate = box('shelter-c1_base_plate_{}_{}'.format(_x_side, _y_side),
                     (0.14, 0.14, 0.06), location=(_x, _y, 0.03), bevel=0.01)
        _plate.parent = _root
        _plate.data.materials.append(_yellow)
        _extras.append(_plate)
        _point = anchor(_root, 'shelter-c1_anchor_{}_{}'.format(_x_side, _y_side),
                        (_x, _y, 0))
        _point.empty_display_type = 'CUBE'
        _point.empty_display_size = 0.08
        _extras.append(_point)

_objects = [_root] + [obj for obj in _components + _extras
                      if isinstance(obj, bpy.types.Object) and obj != _root]
_rows = [{'id': _root.name, 'role': 'root'}]
for _obj in _objects[1:]:
    _row = {'id': _obj.name}
    if _obj.parent in _objects:
        _row['parent'] = _obj.parent.name
    _rows.append(_row)
bpy.context.scene['asset_generated_parts'] = json.dumps(_rows)
