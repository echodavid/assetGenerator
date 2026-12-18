"""Reimport static FBX and compare object identity, hierarchy, transforms and mesh data."""
import json
import math
from pathlib import Path
import sys

import bpy

request_path, report_path = (Path(value) for value in sys.argv[sys.argv.index('--') + 1:])
request = json.loads(request_path.read_text())
if not isinstance(request, dict) or not isinstance(request.get('objects'), list):
    raise ValueError('Static FBX inspection request must contain an objects array')
source_frame = request.get('source_frame')
if source_frame is not None and (isinstance(source_frame, bool) or
        not isinstance(source_frame, int) or not -100000 <= source_frame <= 100000):
    raise ValueError('source_frame must be an integer frame or null')
for tolerance_name in ('transform_tolerance', 'bounds_tolerance'):
    tolerance = request.get(tolerance_name)
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or
            not math.isfinite(tolerance) or not 0 <= tolerance <= 0.1):
        raise ValueError('{} must be finite and between zero and 0.1'.format(tolerance_name))
object_names = []
for expected in request['objects']:
    if not isinstance(expected, dict):
        raise ValueError('Static FBX expected object must be an object')
    name = expected.get('name')
    if not isinstance(name, str) or not name:
        raise ValueError('Static FBX expected object requires a name')
    if expected.get('type') not in {'MESH', 'EMPTY', 'ARMATURE'}:
        raise ValueError('Static FBX expected object has an unsupported type: ' + name)
    if ('parent' not in expected or
            (expected['parent'] is not None and not isinstance(expected['parent'], str))):
        raise ValueError('Expected parent must be a name or null: ' + name)
    skin_armature = expected.get('skin_armature')
    if skin_armature is not None and (expected['type'] != 'MESH' or
                                      not isinstance(skin_armature, str) or not skin_armature):
        raise ValueError('Expected skin_armature must name an armature for a mesh: ' + name)
    object_names.append(name)
    matrix = expected.get('matrix_world')
    if (not isinstance(matrix, list) or len(matrix) != 16 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in matrix)):
        raise ValueError('Expected world matrix must contain sixteen finite numbers: ' + name)
    if expected.get('type') == 'MESH':
        triangles = expected.get('triangles')
        material_slots = expected.get('material_slots')
        if (isinstance(triangles, bool) or not isinstance(triangles, int) or triangles < 0 or
                isinstance(material_slots, bool) or not isinstance(material_slots, int) or
                material_slots < 0 or not isinstance(expected.get('has_uv'), bool)):
            raise ValueError('Expected mesh counts and UV flag are invalid: ' + name)
        if 'bounds' not in expected:
            raise ValueError('Expected mesh bounds field is missing: ' + name)
        bounds = expected.get('bounds')
        if bounds is not None and (not isinstance(bounds, list) or len(bounds) != 2 or
                any(not isinstance(row, list) or len(row) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in row) for row in bounds)):
            raise ValueError('Expected mesh bounds must be null or two finite 3D points: ' + name)
if len(object_names) != len(set(object_names)):
    raise ValueError('Static FBX expected object names must be unique')


def compare_values(actual, expected):
    if (len(actual) != len(expected) or
            any(not math.isfinite(value) for value in actual + expected)):
        return None, None
    absolute = [abs(first-second) for first, second in zip(actual, expected)]
    normalized = [error / max(1.0, abs(second))
                  for error, second in zip(absolute, expected)]
    return max(absolute, default=0.0), max(normalized, default=0.0)


bpy.ops.wm.read_factory_settings(use_empty=True)
fbx_path = (request_path.parent / request.get('file', '')).resolve()
package_root = request_path.parent.parent.resolve()
try:
    fbx_path.relative_to(package_root)
except ValueError as exc:
    raise ValueError('Static FBX path escapes its export package') from exc
if not fbx_path.is_file():
    raise ValueError('Static FBX file is missing: ' + str(fbx_path))
bpy.ops.import_scene.fbx(filepath=str(fbx_path), use_anim=False,
                         axis_forward=request['coordinate_mapping']['forward'],
                         axis_up=request['coordinate_mapping']['up'])
mapping = request['coordinate_mapping']
expected_by_name = {item['name']: item for item in request['objects']}
errors = []
records = []
actual_asset = [obj for obj in bpy.context.scene.objects
                if obj.type in {'MESH', 'EMPTY', 'ARMATURE'}]
for name, expected in expected_by_name.items():
    obj = bpy.data.objects.get(name)
    if obj is None:
        errors.append({'code': 'FBX_OBJECT_MISSING', 'object': name})
        continue
    if obj.type != expected['type']:
        errors.append({'code': 'FBX_OBJECT_TYPE', 'object': name,
                       'expected': expected['type'], 'observed': obj.type})
    actual_parent = obj.parent.name if obj.parent else None
    allowed_parents = {expected['parent']}
    if expected.get('skin_armature'):
        allowed_parents.add(expected['skin_armature'])
    if actual_parent not in allowed_parents:
        errors.append({'code': 'FBX_PARENT_MISMATCH', 'object': name,
                       'expected': expected['parent'],
                       'allowed_skin_parent': expected.get('skin_armature'),
                       'observed': actual_parent})
    if (expected.get('skin_armature') and
            bpy.data.objects.get(expected['skin_armature']) is None):
        errors.append({'code': 'FBX_SKIN_ARMATURE_MISSING', 'object': name,
                       'armature': expected['skin_armature']})
    matrix = [float(value) for row in obj.matrix_world for value in row]
    matrix_error, matrix_normalized_error = compare_values(matrix, expected['matrix_world'])
    matrix_limit = request['transform_tolerance']
    if matrix_normalized_error is None:
        errors.append({'code': 'FBX_TRANSFORM_NONFINITE', 'object': name})
    if matrix_normalized_error is None or matrix_normalized_error > matrix_limit:
        errors.append({'code': 'FBX_TRANSFORM_MISMATCH', 'object': name,
                       'max_absolute_error': matrix_error,
                       'max_normalized_error': matrix_normalized_error,
                       'tolerance': matrix_limit})
    record = {'name': name, 'type': obj.type, 'parent': actual_parent,
              'matrix_world': [value if math.isfinite(value) else None for value in matrix],
              'matrix_max_error': matrix_error,
              'matrix_max_normalized_error': matrix_normalized_error}
    if expected['type'] == 'MESH' and obj.type == 'MESH':
        mesh = obj.data
        mesh.calc_loop_triangles()
        triangle_count = len(mesh.loop_triangles)
        if triangle_count != expected['triangles']:
            errors.append({'code': 'FBX_TRIANGLE_COUNT', 'object': name,
                           'expected': expected['triangles'], 'observed': triangle_count})
        corners = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
        corners_finite = all(math.isfinite(value) for point in corners for value in point)
        if not corners_finite:
            errors.append({'code': 'FBX_BOUNDS_NONFINITE', 'object': name})
        bounds = ([[min(point[axis] for point in corners) for axis in range(3)],
                   [max(point[axis] for point in corners) for axis in range(3)]]
                  if corners and corners_finite else None)
        expected_bounds = expected['bounds']
        if (bounds is None) != (expected_bounds is None):
            bounds_error, bounds_normalized_error = None, None
        elif bounds is None:
            bounds_error, bounds_normalized_error = 0.0, 0.0
        else:
            bounds_error, bounds_normalized_error = compare_values(
                [value for row in bounds for value in row],
                [value for row in expected_bounds for value in row])
        if bounds_normalized_error is None or bounds_normalized_error > request['bounds_tolerance']:
            errors.append({'code': 'FBX_BOUNDS_MISMATCH', 'object': name,
                           'max_absolute_error': bounds_error,
                           'max_normalized_error': bounds_normalized_error,
                           'tolerance': request['bounds_tolerance']})
        uv_layers = len(mesh.uv_layers)
        if bool(uv_layers) != expected['has_uv']:
            errors.append({'code': 'FBX_UV_PRESENCE', 'object': name,
                           'expected': expected['has_uv'], 'observed': bool(uv_layers)})
        if len(obj.material_slots) < expected['material_slots']:
            errors.append({'code': 'FBX_MATERIAL_SLOTS', 'object': name,
                           'expected_minimum': expected['material_slots'],
                           'observed': len(obj.material_slots)})
        record.update({'triangles': triangle_count, 'bounds': bounds,
                       'bounds_max_error': bounds_error,
                       'bounds_max_normalized_error': bounds_normalized_error,
                       'uv_layers': uv_layers, 'material_slots': len(obj.material_slots)})
    records.append(record)
missing = sorted(set(expected_by_name) - {record['name'] for record in records})
if len(actual_asset) != len(request['objects']) and not request.get('allow_extra_objects', False):
    errors.append({'code': 'FBX_OBJECT_COUNT', 'expected': len(request['objects']),
                   'observed': len(actual_asset), 'unexpected': sorted(
                       obj.name for obj in actual_asset if obj.name not in expected_by_name)})
report = {'schema_version': 1, 'status': 'pass' if not errors else 'fail',
          'source_frame': source_frame,
          'source_object_count': len(request['objects']),
          'imported_object_count': len(actual_asset), 'missing_objects': missing,
          'objects': records, 'errors': errors,
          'coordinate_mapping': request['coordinate_mapping'],
          'limitations': ['Round-trip is Blender FBX importer evidence, not Roblox Studio import evidence.',
                          'Material appearance and runtime collision behavior require separate destination review.']}
report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
if errors:
    raise RuntimeError('Static FBX round-trip failed: ' + json.dumps(errors, ensure_ascii=False))
