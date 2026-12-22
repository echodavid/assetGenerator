"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import bmesh
import json
from importlib import import_module
from inspect import Parameter, signature

_generator = getattr(import_module('garment_generators'), 'pleated_dress_preview')
_signature = signature(_generator)
_kwargs = dict(PARAMETERS)
if 'name' in _signature.parameters:
    _kwargs.setdefault('name', METADATA['id'])
if 'seed' in _signature.parameters:
    _kwargs.setdefault('seed', SEED)
if 'design_plan' in _signature.parameters and isinstance(DESIGN_PLAN, dict):
    _kwargs.setdefault('design_plan', DESIGN_PLAN)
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
# The pleats need a matching diagonal weave to read at the dress's standard
# scale; keep this asset's finish on the authored PatternUV channel.
from materials import twill_fabric_material
_dress_mesh = next((obj for obj in _GENERATOR_RESULT[1]
                    if isinstance(obj, bpy.types.Object) and obj.type == 'MESH' and
                    obj.get('asset_export', True)), None)
if _dress_mesh is None:
    raise ValueError('pleated dress generator did not return an exportable garment mesh')
_dress_twill, _dress_twill_albedo = twill_fabric_material(
    'Pleated dress · midnight twill', seed=SEED,
    color_low='#354958', color_high='#718C99',
    resolution=256, scale=32, relief=.16, roughness=.62)
_dress_mesh.data.materials.clear()
_dress_mesh.data.materials.append(_dress_twill)
_dress_mesh['garment_finish'] = 'diagonal_twill_uv'
_root_for_finish = _GENERATOR_RESULT[0]
_root_for_finish['garment_material_finish'] = (
    'seeded UV-aligned diagonal twill; periodic albedo, roughness and tangent normal')
# Local wearer proxy for art review only; export helpers must never include it.
_review_skin = bpy.data.materials.new('Dress preview · neutral skin proxy')
_review_skin.diffuse_color = (.52, .34, .25, 1.0)
_review_skin.use_nodes = True
_review_skin.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.52, .34, .25, 1.0)
_review_skin.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .82

def _review_proxy_mesh(obj, label):
    obj.name = 'Review-only wearer · ' + label
    obj.data.materials.append(_review_skin)
    obj['asset_export'] = False
    obj['asset_export_glb'] = False
    obj['asset_export_fbx'] = False
    obj['review_body_proxy'] = True
    obj['fit_certified'] = False
    for _poly in obj.data.polygons:
        _poly.use_smooth = True
    return obj

def _review_ellipsoid(label, center, scale):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1,
                                         location=center)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return _review_proxy_mesh(obj, label)

def _review_arm(label, start, end, radius=.052):
    from mathutils import Vector
    a, b = Vector(start), Vector(end)
    direction = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=radius,
                                        depth=direction.length,
                                        location=tuple((a + b) * .5))
    obj = bpy.context.object
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(direction.normalized())
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return _review_proxy_mesh(obj, label)

_review_ellipsoid('torso', (0, 0, .56), (.22, .16, .42))
_review_arm('left arm', (-.34, 0, .91), (-.43, -.015, .57))
_review_arm('right arm', (.34, 0, .91), (.43, -.015, .57))
_review_arm('neck', (0, 0, 1.02), (0, 0, 1.20), .065)
_review_ellipsoid('head', (0, 0, 1.34), (.13, .115, .15))
if (isinstance(_GENERATOR_RESULT, tuple) and len(_GENERATOR_RESULT) == 2 and
        isinstance(_GENERATOR_RESULT[0], bpy.types.Object) and
        isinstance(_GENERATOR_RESULT[1], (list, tuple))):
    _root, _components = _GENERATOR_RESULT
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
