"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import bmesh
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
if ('material' in _signature.parameters and _kwargs.get('material') is None and
        isinstance(MATERIALS, dict) and MATERIALS):
    _palette_key = 'wood' if 'wood' in STYLE.get('palette', {}) else next(iter(STYLE.get('palette', {})), None)
    _kwargs['material'] = next((value for value in MATERIALS.values()
                                if isinstance(value, bpy.types.Material) and
                                value.get('palette_key') == _palette_key),
                               next(iter(MATERIALS.values())))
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
    from geometry import box
    timber = MATERIALS['Mine timber reinforced']
    for _part in _components:
        if _part.type == 'MESH':
            _part.data.materials.clear()
            _part.data.materials.append(timber)
    iron = MATERIALS['Reinforcement iron']
    for _side in (-1, 1):
        # Knee braces reinforce only the upper corners, leaving a 3.6 m clear walk lane.
        _brace = box('reinforced_knee_brace_' + str(_side), (0.48, 0.42, 4.35),
                     location=(_side * 6.25, 0, 11.45))
        _brace.rotation_euler[1] = _side * 0.40
        _brace.data.materials.append(iron)
        _brace.parent = _root
        _components.append(_brace)
        _plate = box('reinforced_node_plate_' + str(_side), (0.78, 0.50, 0.72),
                     location=(_side * 6.65, 0, 13.30))
        _plate.data.materials.append(iron)
        _plate.parent = _root
        _components.append(_plate)
    if isinstance(DESIGN_PLAN, dict):
        _semantic_groups = {
            'head': {'head', 'neck', 'muzzle', 'nose', 'eye', 'ear'},
            'legs': {'leg', 'paw'},
            'tail': {'tail', 'tail_base', 'tail_mid', 'tail_tip'},
        }
        _new_anchors = []
        for _design_component in DESIGN_PLAN.get('components', []):
            _component_id = _design_component.get('id') if isinstance(_design_component, dict) else None
            if not isinstance(_component_id, str) or not _component_id:
                continue
            _accepted_tags = _semantic_groups.get(_component_id, {_component_id})
            _group = [obj for obj in _components
                      if isinstance(obj, bpy.types.Object) and
                      obj.get('component') in _accepted_tags]
            if not _group:
                if (_root.type == 'EMPTY' and
                        _component_id in {'shell', 'assembly', 'root', 'structure', 'building'}):
                    _root['design_component_id'] = _component_id
                continue
            _anchor_name = '{}__design_component__{}'.format(_root.name, _component_id)
            if bpy.data.objects.get(_anchor_name) is not None:
                raise ValueError('Ya existe el Empty semántico ' + _anchor_name)
            _anchor = bpy.data.objects.new(_anchor_name, None)
            bpy.context.collection.objects.link(_anchor)
            _anchor.parent = _root
            bpy.context.view_layer.update()
            _anchor.matrix_world = _root.matrix_world.copy()
            _anchor['design_component_id'] = _component_id
            for _member in _group:
                _world = _member.matrix_world.copy()
                _member.parent = _anchor
                _member.matrix_world = _world
            _new_anchors.append(_anchor)
        _components.extend(_new_anchors)
    _objects = [_root] + [obj for obj in _components
                          if isinstance(obj, bpy.types.Object) and obj != _root]
    _rows = [{'id': _root.name, 'role': 'root'}]
    for _obj in _objects[1:]:
        _row = {'id': _obj.name}
        if _obj.parent in _objects:
            _row['parent'] = _obj.parent.name
        if _obj.type == 'MESH':
            _bm = bmesh.new()
            try:
                _bm.from_mesh(_obj.data)
                if (_bm.faces and all(edge.is_manifold for edge in _bm.edges) and
                        _bm.calc_volume(signed=True) > 1e-12):
                    _row['topology_validation'] = {'surface_policy': 'solid'}
            finally:
                _bm.free()
        _rows.append(_row)
    bpy.context.scene['asset_generated_parts'] = json.dumps(_rows)
