"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import json
import math
from importlib import import_module
from inspect import Parameter, signature

_generator = getattr(import_module('generators'), 'rolling_platform')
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

# Hybrid extension: finish the service cart with independent trays and handle.
from materials import palette_material
from geometry import box, cylinder

_palette = STYLE['palette']
_charcoal = palette_material('Cart charcoal', 'charcoal', _palette, roughness=0.55, metallic=0.12)
_steel = palette_material('Cart steel blue', 'steel_blue', _palette, roughness=0.42, metallic=0.35)
_yellow = palette_material('Cart safety yellow', 'industrial_yellow', _palette, roughness=0.48, metallic=0.08)
_tire = palette_material('Cart tire rubber', 'charcoal', _palette, roughness=0.82, metallic=0.0)
_root = bpy.data.objects.get(METADATA['id'])
_components = [obj for obj in bpy.context.scene.objects if obj.parent == _root]
for _obj in _components:
    if _obj.name.endswith('_tire'):
        _obj.data.materials.clear()
        _obj.data.materials.append(_tire)
    elif _obj.name.endswith('_rim') or _obj.name.endswith('_hub') or '_lug_' in _obj.name or '_axle_' in _obj.name:
        _obj.data.materials.clear()
        _obj.data.materials.append(_steel)
    elif _obj.type == 'MESH':
        _obj.data.materials.clear()
        _obj.data.materials.append(_charcoal if '_frame_' in _obj.name or '_crossmember_' in _obj.name else _steel)

_deck_z = PARAMETERS['wheel_radius'] * 2 + PARAMETERS['frame_height'] + PARAMETERS['deck_thickness'] / 2
_deck_top = _deck_z + PARAMETERS['deck_thickness'] / 2
_tray_thickness = 0.035
_tray_width = 0.48
_tray_length = 0.84
_tray_rim_height = 0.045
_tray_y = 0.0
_tray_levels = (_deck_top + 0.10, _deck_top + 0.30)
_extras = []
for _idx, _z in enumerate(_tray_levels):
    _base_z = _z
    _parts = [
        box('service-cart_tray_{:02d}_base'.format(_idx), (_tray_width, _tray_length, _tray_thickness), (0, _tray_y, _base_z)),
        box('service-cart_tray_{:02d}_left_lip'.format(_idx), (_tray_thickness, _tray_length, _tray_rim_height), (-_tray_width/2, _tray_y, _base_z + _tray_thickness/2 + _tray_rim_height/2)),
        box('service-cart_tray_{:02d}_right_lip'.format(_idx), (_tray_thickness, _tray_length, _tray_rim_height), (_tray_width/2, _tray_y, _base_z + _tray_thickness/2 + _tray_rim_height/2)),
        box('service-cart_tray_{:02d}_front_lip'.format(_idx), (_tray_width, _tray_thickness, _tray_rim_height), (0, -_tray_length/2, _base_z + _tray_thickness/2 + _tray_rim_height/2)),
        box('service-cart_tray_{:02d}_rear_lip'.format(_idx), (_tray_width, _tray_thickness, _tray_rim_height), (0, _tray_length/2, _base_z + _tray_thickness/2 + _tray_rim_height/2)),
    ]
    for _part in _parts:
        _part.parent = _root
        _part.data.materials.append(_yellow if _idx == 0 else _steel)
        _extras.append(_part)

# Upright posts support both trays; handle at the rear (+Y).
_post_x = 0.205
_post_bottom = _deck_top + 0.015
_post_top = _tray_levels[1] + _tray_thickness/2 + _tray_rim_height
for _side, _x in (('left', -_post_x), ('right', _post_x)):
    _post = box('service-cart_upright_' + _side, (0.045, 0.045, _post_top - _post_bottom), (_x, _tray_y, (_post_top + _post_bottom)/2))
    _post.parent = _root
    _post.data.materials.append(_charcoal)
    _extras.append(_post)
_handle_y = 0.47
_handle_z = _post_top
for _side, _x in (('left', -_post_x), ('right', _post_x)):
    _bar = cylinder('service-cart_handle_' + _side, radius=0.022, depth=0.22,
                    vertices=12, location=(_x, _handle_y, _handle_z), rotation=(math.pi/2, 0, 0))
    _bar.parent = _root
    _bar.data.materials.append(_charcoal)
    _extras.append(_bar)
_handle = cylinder('service-cart_handle_grip', radius=0.03, depth=0.46, vertices=16,
                   location=(0, _handle_y + 0.11, _handle_z), rotation=(0, 0, math.pi/2))
_handle.parent = _root
_handle.data.materials.append(_yellow)
_extras.append(_handle)

# Refresh part hierarchy after hybrid additions; these records feed validation.
_objects = [_root] + [obj for obj in bpy.context.scene.objects if obj.parent == _root]
_rows = [{'id': _root.name, 'role': 'root'}]
for _obj in _objects[1:]:
    _rows.append({'id': _obj.name, 'parent': _root.name,
                  'role': 'wheel assembly' if '_wheel_' in _obj.name else
                          'tray' if '_tray_' in _obj.name else
                          'handle' if 'handle' in _obj.name else 'cart component'})
bpy.context.scene['asset_generated_parts'] = json.dumps(_rows)
