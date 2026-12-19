"""Operaciones genéricas sobre el BLEND generado."""
import bpy
import bmesh
import copy
import hashlib
import json
import math
import platform
import re
import shutil
import subprocess
import time
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys


def _plain_id_property(value):
    """Convert Blender IDProperty groups/arrays into JSON-native values."""
    if isinstance(value, dict) or hasattr(value, 'keys'):
        return {str(key): _plain_id_property(value[key]) for key in value.keys()}
    if isinstance(value, (str, bytes)):
        return value.decode('utf-8') if isinstance(value, bytes) else value
    if hasattr(value, '__iter__'):
        return [_plain_id_property(item) for item in value]
    return value

command, *operation_args, directory = sys.argv[sys.argv.index('--') + 1:]
asset = Path(directory).resolve()
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'library' / 'blender'))
sys.path.insert(0, str(root / 'tools' / 'blender'))
from front_view import build_view_directions
from roblox_effects import export_roblox_effects
from roblox_assembly import generate_roblox_assembly
from roblox_animation import generate_animation_player
from roblox_mechanism import (generate_mechanism_config, generate_mechanism_runtime,
                              mechanism_clip_bindings)
from roblox_destruction import (generate_destruction_runtime, validate_destruction_spec,
                                generate_physical_release_runtime, validate_physical_release_spec,
                                generate_destruction_config,
                                generate_hybrid_destruction_runtime)
from surface_policy import missing_surface_policy_diagnostic
bpy.ops.wm.open_mainfile(filepath=str(asset / 'model.blend'))
meshes = [o for o in bpy.context.scene.objects
          if o.type == 'MESH' and not o.get('asset_lod', False)]
if not meshes:
    raise RuntimeError('No hay mallas')
if command == 'validate':
    vertices = export_vertices = triangles = degenerate = nonfinite = 0
    errors = []
    material_names = set()
    image_records = {}
    material_uv_users = {}
    corners = []
    topology = {'connected_components': 0, 'objects_with_multiple_components': 0,
                'boundary_edges': 0, 'nonmanifold_edges': 0, 'wire_edges': 0,
                'inconsistent_winding_edges': 0, 'zero_normals': 0,
                'nonfinite_normals': 0, 'closed_shell_components': 0,
                'outward_oriented_shells': 0, 'inward_oriented_shells': 0,
                'indeterminate_shell_orientations': 0}
    mesh_topology = []
    diagnostics = []
    sweep_adaptive_warnings = []
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def image_nodes(node_tree, visited=None):
        if visited is None:
            visited = set()
        key = node_tree.as_pointer()
        if key in visited:
            return
        visited.add(key)
        for node in node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image is not None:
                yield node.image
            elif node.type == 'GROUP' and node.node_tree is not None:
                yield from image_nodes(node.node_tree, visited)

    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        material_names.update(slot.material.name for slot in obj.material_slots if slot.material)
        for slot in obj.material_slots:
            material = slot.material
            if not material or not material.use_nodes or not material.node_tree:
                continue
            for image in image_nodes(material.node_tree):
                key = image.as_pointer()
                image_records.setdefault(key, {'name': image.name, 'source': image.source,
                                                'filepath': image.filepath,
                                                'packed': bool(image.packed_file),
                                                'materials': set(), 'map_bindings': []})['materials'].add(material.name)
            material_uv_users.setdefault(material.name, []).append({
                'object': obj.name,
                'active_uv': obj.data.uv_layers.active.name if obj.data.uv_layers.active else None})
            # Record direct image-to-Principled connections; this makes the
            # report useful without pretending to resolve arbitrary node graphs.
            for node in material.node_tree.nodes:
                if node.type != 'BSDF_PRINCIPLED':
                    continue
                for socket in node.inputs:
                    for link in socket.links:
                        source = link.from_node
                        if source.type == 'TEX_IMAGE' and source.image is not None:
                            image_records[source.image.as_pointer()]['map_bindings'].append({
                                'material': material.name, 'map': socket.name,
                                'image': source.image.name})
                        elif socket.name == 'Normal' and source.type == 'NORMAL_MAP':
                            for normal_link in source.inputs['Color'].links:
                                texture_node = normal_link.from_node
                                if texture_node.type == 'TEX_IMAGE' and texture_node.image is not None:
                                    image_records[texture_node.image.as_pointer()]['map_bindings'].append({
                                        'material': material.name,
                                        'map': 'Normal (Tangent)',
                                        'image': texture_node.image.name})
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            mesh.update()
            vertices += len(mesh.vertices)
            # Estimate the vertex splits required by interchange formats from
            # UV seams, loop normals, material boundaries, and color attributes.
            # GLB inspection later reports the authoritative exported count.
            split_vertices = set()
            active_uv = mesh.uv_layers.active
            loop_normals = getattr(mesh, 'corner_normals', None)
            color_attributes = list(mesh.color_attributes)
            for polygon in mesh.polygons:
                for loop_index in polygon.loop_indices:
                    loop = mesh.loops[loop_index]
                    uv = tuple(round(float(value), 7) for value in active_uv.data[loop_index].uv) if active_uv else None
                    normal = tuple(round(float(value), 6) for value in (
                        loop_normals[loop_index].vector if loop_normals else loop.normal))
                    colors = []
                    for attribute in color_attributes:
                        datum = attribute.data[loop_index] if attribute.domain == 'CORNER' else attribute.data[loop.vertex_index]
                        colors.append(tuple(round(float(value), 6) for value in datum.color))
                    split_vertices.add((loop.vertex_index, uv, normal, polygon.material_index, tuple(colors)))
            export_vertices += len(split_vertices)
            triangles += len(mesh.loop_triangles)
            uv_layer = mesh.uv_layers.active
            degenerate_uv_faces = 0
            if uv_layer:
                for polygon in mesh.polygons:
                    uvs = [uv_layer.data[index].uv for index in polygon.loop_indices]
                    area2 = sum(uvs[index].x * uvs[(index + 1) % len(uvs)].y -
                                uvs[(index + 1) % len(uvs)].x * uvs[index].y
                                for index in range(len(uvs)))
                    degenerate_uv_faces += not math.isfinite(area2) or abs(area2) <= 1e-12
            parents = list(range(len(mesh.vertices)))

            def find(vertex):
                while parents[vertex] != vertex:
                    parents[vertex] = parents[parents[vertex]]
                    vertex = parents[vertex]
                return vertex

            def union(first, second):
                first_root, second_root = find(first), find(second)
                if first_root != second_root:
                    parents[second_root] = first_root

            for edge in mesh.edges:
                union(*edge.vertices)
            components = len({find(index) for index in range(len(mesh.vertices))})
            incidences = {}
            zero_normals = nonfinite_normals = 0
            for polygon in mesh.polygons:
                normal = polygon.normal
                if not all(math.isfinite(value) for value in normal):
                    nonfinite_normals += 1
                elif normal.length_squared <= 1e-20:
                    zero_normals += 1
                polygon_vertices = list(polygon.vertices)
                for index, first in enumerate(polygon_vertices):
                    second = polygon_vertices[(index + 1) % len(polygon_vertices)]
                    key = (min(first, second), max(first, second))
                    direction = 1 if first < second else -1
                    incidences.setdefault(key, []).append((polygon.index, direction))
            edge_keys = {tuple(sorted(edge.vertices)) for edge in mesh.edges}
            surface_vertices = {vertex_index for polygon in mesh.polygons
                                for vertex_index in polygon.vertices}
            loose_vertices = len(mesh.vertices) - len(surface_vertices)
            boundary_edges = sum(len(entries) == 1 for entries in incidences.values())
            nonmanifold_edges = sum(len(entries) > 2 for entries in incidences.values())
            inconsistent_winding_edges = sum(
                len(entries) == 2 and entries[0][1] == entries[1][1]
                for entries in incidences.values())
            wire_edges = len(edge_keys - set(incidences))
            polygon_component = {polygon.index: find(polygon.vertices[0])
                                 for polygon in mesh.polygons if polygon.vertices}
            component_faces = {}
            for polygon_index, component in polygon_component.items():
                component_faces.setdefault(component, []).append(polygon_index)
            component_edges = {component: [] for component in component_faces}
            component_inconsistent = {component: 0 for component in component_faces}
            for edge, entries in incidences.items():
                component = find(edge[0])
                if component in component_edges:
                    component_edges[component].append(entries)
                    if len(entries) == 2 and entries[0][1] == entries[1][1]:
                        component_inconsistent[component] += 1
            component_wire_edges = {component: 0 for component in component_faces}
            for edge in edge_keys - set(incidences):
                component = find(edge[0])
                if component in component_wire_edges:
                    component_wire_edges[component] += 1
            signed_volumes = {component: 0.0 for component in component_faces}
            component_references = {}
            component_bad_triangles = {component: 0 for component in component_faces}
            component_nonfinite = {component: 0 for component in component_faces}
            bounds_points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
            finite_bounds_points = [point for point in bounds_points
                                    if all(math.isfinite(value) for value in point)]
            mesh_diagonal = ((max(point[axis] for point in finite_bounds_points) -
                              min(point[axis] for point in finite_bounds_points)
                              for axis in range(3))) if finite_bounds_points else None
            relative_area_tolerance = (max(sum(value * value for value in mesh_diagonal) * 1e-12,
                                           1e-30) if mesh_diagonal else 1e-30)
            for triangle in mesh.loop_triangles:
                component = polygon_component.get(triangle.polygon_index)
                if component is None:
                    continue
                points = [evaluated.matrix_world @ mesh.vertices[index].co
                          for index in triangle.vertices]
                if not all(math.isfinite(value) for point in points for value in point):
                    component_nonfinite[component] += 1
                    continue
                area2 = (points[1] - points[0]).cross(points[2] - points[0]).length
                if area2 <= relative_area_tolerance:
                    component_bad_triangles[component] += 1
                reference = component_references.setdefault(component, points[0].copy())
                relative = [point - reference for point in points]
                signed_volumes[component] += relative[0].dot(
                    relative[1].cross(relative[2])) / 6.0
            shells = []
            for component, face_indices in component_faces.items():
                edge_entries = component_edges[component]
                surface_closed = bool(edge_entries) and all(len(entries) == 2 for entries in edge_entries) and not component_wire_edges[component]
                volume = signed_volumes[component]
                bbox_points = [evaluated.matrix_world @ mesh.vertices[index].co
                               for face_index in face_indices
                               for index in mesh.polygons[face_index].vertices]
                bbox = [max(point[axis] for point in bbox_points) - min(point[axis] for point in bbox_points)
                        for axis in range(3)] if bbox_points else [0.0, 0.0, 0.0]
                volume_tolerance = max((math.sqrt(sum(value * value for value in bbox)) ** 3) * 1e-12,
                                       1e-30)
                if not surface_closed or component_inconsistent[component] or component_bad_triangles[component] or component_nonfinite[component]:
                    orientation = 'indeterminate'
                elif volume > volume_tolerance:
                    orientation = 'outward'
                elif volume < -volume_tolerance:
                    orientation = 'inward'
                else:
                    orientation = 'near_zero_volume'
                shells.append({'faces': len(face_indices), 'surface_closed': surface_closed,
                               'inconsistent_winding_edges': component_inconsistent[component],
                               'signed_volume': volume if math.isfinite(volume) else None,
                               'orientation': orientation})
                topology['closed_shell_components'] += surface_closed
                topology['outward_oriented_shells'] += orientation == 'outward'
                topology['inward_oriented_shells'] += orientation == 'inward'
                topology['indeterminate_shell_orientations'] += orientation in ('indeterminate', 'near_zero_volume')
            topology['connected_components'] += components
            topology['objects_with_multiple_components'] += components > 1
            topology['boundary_edges'] += boundary_edges
            topology['nonmanifold_edges'] += nonmanifold_edges
            topology['wire_edges'] += wire_edges
            topology['inconsistent_winding_edges'] += inconsistent_winding_edges
            topology['zero_normals'] += zero_normals
            topology['nonfinite_normals'] += nonfinite_normals
            topology_record = {'object': obj.name, 'connected_components': components,
                                  'vertices': len(mesh.vertices),
                                  'triangles': len(mesh.loop_triangles),
                                  'boundary_edges': boundary_edges,
                                  'nonmanifold_edges': nonmanifold_edges,
                                  'wire_edges': wire_edges,
                                  'loose_vertices': loose_vertices,
                                  'inconsistent_winding_edges': inconsistent_winding_edges,
                                  'degenerate_triangles': sum(component_bad_triangles.values()),
                                  'nonfinite_triangles': sum(component_nonfinite.values()),
                                  'relative_degenerate_area_tolerance': relative_area_tolerance,
                                  'zero_normals': zero_normals,
                                  'nonfinite_normals': nonfinite_normals,
                                  'uv_layers': len(mesh.uv_layers),
                                  'uv_faces_without_area': degenerate_uv_faces if uv_layer else None,
                                  'shells': shells}
            if obj.get('implicit_backend'):
                from organic import mesh_geometry_sha256
                implicit_quality = {
                    'backend': obj.get('implicit_backend'),
                    'voxel_size': obj.get('implicit_voxel_size'),
                    'grid_spacing': _plain_id_property(obj.get('implicit_grid_spacing')),
                    'grid_intervals': _plain_id_property(obj.get('implicit_grid_intervals')),
                    'grid_node_count': obj.get('implicit_grid_node_count'),
                    'grid_node_budget': obj.get('implicit_grid_node_budget'),
                    'cell_count': obj.get('implicit_cell_count'),
                    'extracted_vertices': obj.get('implicit_extracted_vertex_count'),
                    'extracted_triangles': obj.get('implicit_extracted_triangle_count'),
                    'removed_unused_vertices': obj.get(
                        'implicit_unused_extraction_vertices_removed'),
                    'minimum_triangle_area_cell_ratio': obj.get(
                        'implicit_min_triangle_area_cell_ratio'),
                    'p10_triangle_area_cell_ratio': obj.get(
                        'implicit_p10_triangle_area_cell_ratio'),
                    'tiny_triangles_at_1e_6_cell_area': obj.get(
                        'implicit_tiny_triangle_count_1e-6_cell_area'),
                    'maximum_edge_aspect_ratio': obj.get(
                        'implicit_max_edge_aspect_ratio'),
                    'metric_basis': obj.get('implicit_quality_metric_basis'),
                    'geometry_sha256': obj.get('implicit_geometry_sha256')}
                current_hash = mesh_geometry_sha256(obj.data)
                numeric_quality = ('voxel_size', 'minimum_triangle_area_cell_ratio',
                                   'p10_triangle_area_cell_ratio', 'maximum_edge_aspect_ratio')
                integer_quality = ('cell_count', 'extracted_vertices',
                                   'extracted_triangles', 'removed_unused_vertices',
                                   'tiny_triangles_at_1e_6_cell_area', 'grid_node_count',
                                   'grid_node_budget')
                grid_intervals = implicit_quality.get('grid_intervals')
                quality_valid = (
                    implicit_quality['backend'] == 'marching_tetrahedra_sdf_v1' and
                    all(isinstance(implicit_quality.get(key), (int, float)) and
                        not isinstance(implicit_quality.get(key), bool) and
                        math.isfinite(implicit_quality[key])
                        for key in numeric_quality) and
                    isinstance(implicit_quality.get('grid_spacing'), list) and
                    len(implicit_quality['grid_spacing']) == 3 and
                    all(isinstance(value, (int, float)) and not isinstance(value, bool) and
                        math.isfinite(value) and value > 0
                        for value in implicit_quality['grid_spacing']) and
                    isinstance(grid_intervals, list) and len(grid_intervals) == 3 and
                    all(isinstance(value, int) and not isinstance(value, bool) and value >= 1
                        for value in grid_intervals) and
                    all(isinstance(implicit_quality.get(key), int) and
                        not isinstance(implicit_quality.get(key), bool) and
                        implicit_quality[key] >= 0
                        for key in integer_quality) and
                    implicit_quality['cell_count'] == math.prod(grid_intervals) and
                    implicit_quality['grid_node_count'] ==
                    math.prod(value + 1 for value in grid_intervals) and
                    8 <= implicit_quality['grid_node_budget'] <= 500000 and
                    implicit_quality['grid_node_count'] <=
                    implicit_quality['grid_node_budget'] and
                    implicit_quality['voxel_size'] > 0 and
                    implicit_quality['geometry_sha256'] == current_hash and
                    implicit_quality['tiny_triangles_at_1e_6_cell_area'] <= len(mesh.loop_triangles) and
                    implicit_quality['metric_basis'] ==
                    'post_validate_triangles_relative_to_min_grid_spacing')
                topology_record['implicit_mesh_quality'] = implicit_quality
                if not quality_valid:
                    errors.append('Métricas SDF inválidas o stale para ' + obj.name)
                    diagnostics.append({'code': 'SDF_QUALITY_REPORT_STALE',
                                        'severity': 'error', 'object': obj.name,
                                        'current_geometry_sha256': current_hash,
                                        'reported_geometry_sha256': implicit_quality[
                                            'geometry_sha256']})
            raw_sweep_report = obj.get('sweep_retopology_report')
            if raw_sweep_report is not None:
                sweep_report = _plain_id_property(raw_sweep_report)
                from organic import mesh_geometry_sha256
                current_hash = mesh_geometry_sha256(obj.data)
                mesh_quality = sweep_report.get('mesh_quality', {})
                sweep_valid = (
                    isinstance(sweep_report, dict) and
                    sweep_report.get('target_vertices') == len(obj.data.vertices) and
                    sweep_report.get('geometry_sha256') == current_hash and
                    isinstance(mesh_quality, dict) and
                    mesh_quality.get('triangle_count') == len(mesh.loop_triangles) and
                    isinstance(mesh_quality.get('minimum_quality'), (int, float)) and
                    math.isfinite(mesh_quality['minimum_quality']) and
                    isinstance(mesh_quality.get('maximum_edge_aspect_ratio'), (int, float)) and
                    math.isfinite(mesh_quality['maximum_edge_aspect_ratio']))
                topology_record['sweep_retopology'] = sweep_report
                if not sweep_valid:
                    errors.append('Reporte de retopología de sweep inválido o stale para ' + obj.name)
                    diagnostics.append({'code': 'SWEEP_RETOPOLOGY_REPORT_STALE',
                                        'severity': 'error', 'object': obj.name,
                                        'current_geometry_sha256': current_hash,
                                        'reported_geometry_sha256': sweep_report.get(
                                            'geometry_sha256') if isinstance(sweep_report, dict) else None})
            raw_adaptive_report = obj.get('sweep_adaptive_report')
            if raw_adaptive_report is not None:
                from organic import mesh_geometry_sha256
                try:
                    adaptive_report = json.loads(raw_adaptive_report)
                except (TypeError, json.JSONDecodeError):
                    adaptive_report = None
                if not isinstance(adaptive_report, dict):
                    errors.append('Reporte adaptativo de sweep inválido para ' + obj.name)
                    diagnostics.append({'code': 'SWEEP_ADAPTIVE_REPORT_INVALID',
                                        'severity': 'error', 'object': obj.name})
                else:
                    adaptive_spans = adaptive_report.get('spans')
                    error_limit = adaptive_report.get('requested_error')
                    subdivision_limit = adaptive_report.get(
                        'max_subdivisions_per_control_span')
                    expected_status = (
                        'sampled_tolerance_not_met' if isinstance(adaptive_spans, list) and
                        any(isinstance(span, dict) and span.get('cap_reached') is True
                            for span in adaptive_spans) else 'sampled_tolerance_met')
                    adaptive_valid = (
                        adaptive_report.get('algorithm') == 'catmull_rom_chord_sampled_q1_q3' and
                        adaptive_report.get('guarantee') ==
                        'quarter_point_sampling_only_not_a_certified_maximum' and
                        adaptive_report.get('geometry_sha256') ==
                        mesh_geometry_sha256(obj.data) and
                        adaptive_report.get('vertices') == len(obj.data.vertices) and
                        adaptive_report.get('faces') == len(obj.data.polygons) and
                        isinstance(error_limit, (int, float)) and
                        not isinstance(error_limit, bool) and math.isfinite(error_limit) and
                        error_limit > 0 and isinstance(subdivision_limit, int) and
                        not isinstance(subdivision_limit, bool) and
                        1 <= subdivision_limit <= 32 and
                        subdivision_limit & (subdivision_limit - 1) == 0 and
                        isinstance(adaptive_spans, list) and adaptive_spans and
                        adaptive_report.get('status') == expected_status and
                        [span.get('control_span') for span in adaptive_spans
                         if isinstance(span, dict)] == list(range(len(adaptive_spans))) and
                        len([span for span in adaptive_spans if isinstance(span, dict)]) ==
                        len(adaptive_spans) and all(
                            isinstance(span.get('leaf_segments'), int) and
                            not isinstance(span.get('leaf_segments'), bool) and
                            1 <= span['leaf_segments'] <= subdivision_limit and
                            isinstance(span.get('max_sampled_deviation'), (int, float)) and
                            not isinstance(span.get('max_sampled_deviation'), bool) and
                            math.isfinite(span['max_sampled_deviation']) and
                            span['max_sampled_deviation'] >= 0 and
                            isinstance(span.get('cap_reached'), bool) and
                            span.get('tolerance_met_by_samples') is
                            (not span['cap_reached']) and
                            (not span['cap_reached'] or
                             span['max_sampled_deviation'] > error_limit)
                            for span in adaptive_spans))
                    topology_record['sweep_adaptive'] = adaptive_report
                    if not adaptive_valid:
                        errors.append('Reporte adaptativo de sweep inválido o stale para ' + obj.name)
                        diagnostics.append({'code': 'SWEEP_ADAPTIVE_REPORT_STALE',
                                            'severity': 'error', 'object': obj.name,
                                            'current_geometry_sha256':
                                            mesh_geometry_sha256(obj.data),
                                            'reported_geometry_sha256':
                                            adaptive_report.get('geometry_sha256')})
                    elif expected_status == 'sampled_tolerance_not_met':
                        sweep_adaptive_warnings.append({
                            'code': 'SWEEP_ADAPTIVE_TOLERANCE_CAPPED',
                            'object': obj.name,
                            'requested_error': error_limit,
                            'spans': [span['control_span'] for span in adaptive_spans
                                      if span['cap_reached']],
                            'scope': 'sampled_deviation_not_certified_maximum'})
            mesh_topology.append(topology_record)
            for vertex in mesh.vertices:
                point = evaluated.matrix_world @ vertex.co
                if all(math.isfinite(x) for x in point):
                    corners.append(point)
                else:
                    nonfinite += 1
            for tri in mesh.loop_triangles:
                a, b, c = (evaluated.matrix_world @ mesh.vertices[i].co for i in tri.vertices)
                if all(math.isfinite(v) for point in (a, b, c) for v in point):
                    degenerate += ((b - a).cross(c - a).length <= relative_area_tolerance)
        finally:
            evaluated.to_mesh_clear()
    dimensions = [max(p[i] for p in corners) - min(p[i] for p in corners) for i in range(3)] if corners else None
    textures = []
    missing_textures = []
    for record in image_records.values():
        record['materials'] = sorted(record['materials'])
        record['map_bindings'] = sorted(record['map_bindings'],
                                        key=lambda item: (item['material'], item['map']))
        image = bpy.data.images.get(record['name'])
        record['dimensions'] = list(image.size) if image else None
        record['channels'] = image.channels if image else None
        record['color_space'] = image.colorspace_settings.name if image else None
        record['material_uv_users'] = {
            name: material_uv_users.get(name, []) for name in record['materials']}
        filepath = record['filepath']
        record['resolved_files'] = []
        if record['source'] in ('FILE', 'TILED') and not record['packed']:
            resolved = bpy.path.abspath(filepath) if filepath else ''
            paths = ([resolved.replace('<UDIM>', str(tile.number))
                      for tile in bpy.data.images[record['name']].tiles]
                     if record['source'] == 'TILED' and '<UDIM>' in resolved
                     else [resolved])
            for path in paths:
                exists = Path(path).is_file()
                record['resolved_files'].append({'path': path, 'exists': exists})
                if not exists:
                    missing_textures.append({'image': record['name'], 'path': path})
        textures.append(record)
    warnings = []
    warnings.extend(
        'El sweep adaptativo alcanzó su límite de subdivisión antes de muestrear la tolerancia'
        ' en {} span(s): {}'.format(len(item['spans']), item['object'])
        for item in sweep_adaptive_warnings)
    diagnostics.extend({'severity': 'warning', **item} for item in sweep_adaptive_warnings)
    if topology['inconsistent_winding_edges']:
        warnings.append('Hay {} aristas compartidas con winding inconsistente'.format(
            topology['inconsistent_winding_edges']))
    meta_path = asset / 'asset.json'
    metadata = {}
    material_validation = []
    if meta_path.exists():
        metadata = json.loads(meta_path.read_text())
        map_socket_names = {
            'base_color': {'Base Color'},
            'roughness': {'Roughness'},
            'metallic': {'Metallic'},
            'normal': {'Normal', 'Normal (Tangent)'},
        }
        declared_specs = metadata.get('material_specs', [])
        observed_material_maps = {}
        for image_record in image_records.values():
            for binding in image_record['map_bindings']:
                for map_name, socket_names in map_socket_names.items():
                    if binding['map'] in socket_names:
                        observed_material_maps.setdefault(binding['material'], set()).add(map_name)
        for spec in declared_specs:
            material_name = spec['name']
            required_maps = spec.get('required_maps', [])
            required_uv = spec.get('require_uv', False)
            material = bpy.data.materials.get(material_name)
            users = material_uv_users.get(material_name, [])
            missing_maps = sorted(set(required_maps) -
                                  observed_material_maps.get(material_name, set()))
            missing_uv_objects = sorted({user['object'] for user in users
                                         if required_uv and not user['active_uv']})
            status = ('missing_material' if material is None else
                      'fail' if missing_maps or missing_uv_objects else
                      'unused' if not users else 'pass')
            check = {'material': material_name,
                     'required_maps': required_maps,
                     'observed_maps': sorted(observed_material_maps.get(material_name, set())),
                     'required_uv': required_uv,
                     'uv_users': users,
                     'missing_maps': missing_maps,
                     'missing_uv_objects': missing_uv_objects,
                     'status': status,
                     'map_evidence': 'direct_image_texture_to_principled_socket'}
            material_validation.append(check)
            if material is None:
                errors.append('material_specs refiere material Blender ausente: ' + material_name)
                diagnostics.append({'code': 'DECLARED_MATERIAL_MISSING', 'severity': 'error',
                                    'material': material_name})
            for map_name in missing_maps:
                errors.append('Falta el mapa requerido {} en el material {}'.format(
                    map_name, material_name))
                diagnostics.append({'code': 'REQUIRED_MATERIAL_MAP_MISSING', 'severity': 'error',
                                    'material': material_name, 'map': map_name})
            for object_name in missing_uv_objects:
                errors.append('El material {} requiere UV activa y la malla {} no tiene'.format(
                    material_name, object_name))
                diagnostics.append({'code': 'REQUIRED_MATERIAL_UV_MISSING', 'severity': 'error',
                                    'material': material_name, 'object': object_name})
            if status == 'unused':
                warnings.append('material_specs no se usa en ninguna malla exportable: ' + material_name)
        exclusions = {frozenset(pair) for pair in metadata.get('collision_exclusions', [])}
        mesh_names = {obj.name for obj in meshes}
        for pair in exclusions:
            if not pair.issubset(mesh_names):
                errors.append('collision_exclusions refiere objetos ausentes: ' + ', '.join(sorted(pair)))
        bounds = []
        objects_by_name = {}
        for obj in meshes:
            evaluated = obj.evaluated_get(depsgraph)
            objects_by_name[obj.name] = obj
            corners_world = [evaluated.matrix_world @ Vector(corner)
                             for corner in evaluated.bound_box]
            if corners_world and all(math.isfinite(value) for point in corners_world for value in point):
                bounds.append((obj.name,
                               [min(point[axis] for point in corners_world) for axis in range(3)],
                               [max(point[axis] for point in corners_world) for axis in range(3)]))
        aabb_overlaps = []
        surface_intersections = []
        volume_containment = []
        bvh_cache = {}
        samples_cache = {}

        def evaluated_bvh(obj):
            if obj.name in bvh_cache:
                return bvh_cache[obj.name]
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                bm.transform(evaluated.matrix_world)
                bmesh.ops.triangulate(bm, faces=list(bm.faces))
                tree = BVHTree.FromBMesh(bm, epsilon=0.0)
            finally:
                bm.free()
                evaluated.to_mesh_clear()
            bvh_cache[obj.name] = tree
            return tree

        def containment_samples(obj):
            if obj.name in samples_cache:
                return samples_cache[obj.name]
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                count = len(mesh.vertices)
                if count <= 16:
                    indices = range(count)
                else:
                    indices = sorted({round(index * (count - 1) / 15)
                                      for index in range(16)})
                points = [evaluated.matrix_world @ mesh.vertices[index].co
                          for index in indices]
                result = [point for point in points
                          if all(math.isfinite(value) for value in point)]
            finally:
                evaluated.to_mesh_clear()
            samples_cache[obj.name] = result
            return result

        closed_single_shell = {
            record['object'] for record in mesh_topology
            if len(record['shells']) == 1
            and record['shells'][0]['surface_closed']
            and record['shells'][0]['orientation'] == 'outward'
        }

        def inside_closed_mesh(point, tree, epsilon):
            # Three non-axis-aligned rays reduce edge/vertex grazing. Return
            # only a consensus classification; disagreement stays unknown.
            directions = [Vector((1.0, 0.371, 0.217)).normalized(),
                          Vector((0.233, 1.0, 0.419)).normalized(),
                          Vector((0.487, 0.193, 1.0)).normalized()]
            classifications = []
            for direction in directions:
                origin = point + direction * epsilon
                crossings = 0
                for _ in range(2048):
                    location, _normal, _face, distance = tree.ray_cast(
                        origin, direction, 1e12)
                    if location is None:
                        break
                    if distance <= epsilon * 2:
                        return None
                    crossings += 1
                    origin = location + direction * epsilon
                else:
                    return None
                classifications.append(crossings % 2 == 1)
            return classifications[0] if all(
                value == classifications[0] for value in classifications) else None

        for first_index, (first_name, first_min, first_max) in enumerate(bounds):
            for second_name, second_min, second_max in bounds[first_index + 1:]:
                if frozenset((first_name, second_name)) in exclusions:
                    continue
                overlap = [min(first_max[axis], second_max[axis]) -
                           max(first_min[axis], second_min[axis]) for axis in range(3)]
                tolerance = max(max(first_max[axis] - first_min[axis] for axis in range(3)),
                                max(second_max[axis] - second_min[axis] for axis in range(3)), 1.0) * 1e-9
                if all(value > tolerance for value in overlap):
                    aabb_overlaps.append({'objects': [first_name, second_name],
                                          'overlap_extents': overlap,
                                          'overlap_volume': overlap[0] * overlap[1] * overlap[2]})
                    triangle_pairs = evaluated_bvh(objects_by_name[first_name]).overlap(
                        evaluated_bvh(objects_by_name[second_name]))
                    if triangle_pairs:
                        surface_intersections.append({'objects': [first_name, second_name],
                                                      'overlapping_triangle_pairs': len(triangle_pairs)})
                    elif first_name in closed_single_shell and second_name in closed_single_shell:
                        for contained_name, container_name in (
                                (first_name, second_name), (second_name, first_name)):
                            sample_points = containment_samples(objects_by_name[contained_name])
                            if not sample_points:
                                continue
                            container_bvh = evaluated_bvh(objects_by_name[container_name])
                            container_bounds = next(
                                (low, high) for name, low, high in bounds
                                if name == container_name)
                            ray_epsilon = max(
                                max(container_bounds[1][axis] - container_bounds[0][axis]
                                    for axis in range(3)) * 1e-6, 1e-9)
                            states = [inside_closed_mesh(point, container_bvh, ray_epsilon)
                                      for point in sample_points]
                            if all(state is True for state in states):
                                volume_containment.append({
                                    'contained_object': contained_name,
                                    'container_object': container_name,
                                    'sampled_vertices': len(states),
                                    'method': 'closed_outward_shell_vertex_sampling',
                                })
        clearance_checks = []
        region_ids = set()
        bounds_by_name = {name: (low, high) for name, low, high in bounds}
        for region in metadata.get('clearance_regions', []):
            if not isinstance(region, dict):
                errors.append('Cada clearance_region debe ser un objeto')
                continue
            identifier = region.get('id')
            center = region.get('center')
            size = region.get('size')
            checked_objects = region.get('check_objects')
            if (not isinstance(identifier, str) or not identifier or identifier in region_ids or
                    not isinstance(center, list) or len(center) != 3 or
                    not isinstance(size, list) or len(size) != 3 or
                    not isinstance(checked_objects, list) or not checked_objects):
                errors.append('clearance_region requiere id único, center, size y check_objects')
                continue
            region_ids.add(identifier)
            low = [center[axis] - size[axis] / 2 for axis in range(3)]
            high = [center[axis] + size[axis] / 2 for axis in range(3)]
            blockers = []
            missing_objects = []
            for object_name in checked_objects:
                if object_name not in bounds_by_name:
                    missing_objects.append(object_name)
                    continue
                object_low, object_high = bounds_by_name[object_name]
                overlap = [min(high[axis], object_high[axis]) -
                           max(low[axis], object_low[axis]) for axis in range(3)]
                tolerance = max(max(size), 1.0) * 1e-9
                if all(value > tolerance for value in overlap):
                    blockers.append({'object': object_name, 'overlap_extents': overlap})
            if missing_objects:
                errors.append('clearance_region {} refiere meshes ausentes: {}'.format(
                    identifier, ', '.join(missing_objects)))
            if blockers:
                errors.append('clearance_region {} bloqueada por {}'.format(
                    identifier, ', '.join(item['object'] for item in blockers)))
            clearance_checks.append({'id': identifier, 'center': center, 'size': size,
                                     'method': 'conservative AABB overlap',
                                     'blocking_objects': blockers,
                                     'missing_objects': missing_objects})
        unit_scale = metadata.get('unit_scale_m', 1.0)
        if isinstance(unit_scale, bool) or not isinstance(unit_scale, (int, float)) or not math.isfinite(unit_scale) or unit_scale <= 0:
            raise ValueError('unit_scale_m debe ser un número positivo y finito')
        dimensions_physical = [float(value) * float(unit_scale) for value in dimensions] if dimensions else None
        target = metadata.get('dimensions_m')
        dimensions_scale = metadata.get('dimensions_scale')
        if dimensions_scale is not None:
            parameters = metadata.get('parameters', {})
            parameter = dimensions_scale.get('parameter') if isinstance(dimensions_scale, dict) else None
            reference = dimensions_scale.get('reference_value') if isinstance(dimensions_scale, dict) else None
            value = parameters.get(parameter) if isinstance(parameters, dict) else None
            if (target is None or not isinstance(target, list) or len(target) != 3 or
                    not isinstance(parameter, str) or not parameter or
                    isinstance(reference, bool) or not isinstance(reference, (int, float)) or
                    not math.isfinite(reference) or reference <= 0 or
                    isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) or value <= 0):
                raise ValueError('dimensions_scale requiere dimensions_m y un parámetro/referencia positivos')
            target = [component * value / reference for component in target]
        require_dimensions_match = metadata.get('require_dimensions_match', False)
        if not isinstance(require_dimensions_match, bool):
            raise ValueError('require_dimensions_match debe ser booleano')
        dimension_tolerance = metadata.get('dimension_tolerance', 0.05)
        if (isinstance(dimension_tolerance, bool) or
                not isinstance(dimension_tolerance, (int, float)) or
                not math.isfinite(dimension_tolerance) or not 0 <= dimension_tolerance <= 0.5):
            raise ValueError('dimension_tolerance debe estar entre 0 y 0.5')
        dimension_check = {'status': 'not_requested', 'target_m': target,
                           'tolerance_ratio': dimension_tolerance}
        if target is not None:
            if not isinstance(target, list) or len(target) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in target):
                raise ValueError('dimensions_m debe contener tres números positivos')
            if dimensions_physical:
                axis_errors = [abs(actual - expected) for actual, expected in
                               zip(dimensions_physical, target)]
                axis_tolerances = [max(expected * dimension_tolerance, 0.001)
                                   for expected in target]
                passed = all(error <= tolerance for error, tolerance in
                             zip(axis_errors, axis_tolerances))
                dimension_check.update({
                    'status': 'pass' if passed else 'out_of_tolerance',
                    'observed_m': dimensions_physical,
                    'absolute_error_m': axis_errors,
                    'allowed_error_m': axis_tolerances,
                    'axes': ['X', 'Y', 'Z']})
                if not passed:
                    message = ('Las dimensiones físicas exceden la tolerancia declarada: ' +
                               json.dumps({'observed_m': dimensions_physical,
                                           'target_m': target,
                                           'allowed_error_m': axis_tolerances}))
                    if require_dimensions_match:
                        errors.append(message)
                    else:
                        warnings.append(message)
            else:
                dimension_check['status'] = 'unavailable'
                if require_dimensions_match:
                    errors.append('Se requieren dimensiones, pero no se pudo medir el asset')
                else:
                    warnings.append('Se declararon dimensiones objetivo, pero no se pudo medir el asset')
        elif require_dimensions_match:
            errors.append('require_dimensions_match requiere dimensions_m')
    manifest_parts = metadata.get('parts', [])
    if not isinstance(manifest_parts, list):
        errors.append('parts debe ser una lista')
        manifest_parts = []
    generated_parts = []
    generated_manifest_payload = bpy.context.scene.get('asset_generated_manifest_parts')
    if generated_manifest_payload:
        try:
            generated_manifest_parts = json.loads(generated_manifest_payload)
            if not isinstance(generated_manifest_parts, list):
                raise ValueError('esperaba lista')
            # Generated component graphs may intentionally group descendant
            # meshes under logical Empty roots. Validate their descendants by
            # inherited policy; only a component that names a mesh directly
            # requires a same-named topology row.
            manifest_parts = generated_manifest_parts
        except (TypeError, ValueError):
            errors.append('asset_generated_manifest_parts del BLEND debe contener una lista JSON válida')
    generated_payload = bpy.context.scene.get('asset_generated_parts')
    if generated_payload:
        try:
            generated_parts = json.loads(generated_payload)
            if not isinstance(generated_parts, list):
                raise ValueError('esperaba lista')
        except (TypeError, ValueError):
            errors.append('asset_generated_parts del BLEND debe contener una lista JSON válida')
            generated_parts = []
    mapped_ids = {part.get('id') for part in manifest_parts if isinstance(part, dict)}
    # El manifest manual prevalece; los wrappers de biblioteca declaran
    # automáticamente componentes cuando el generador devuelve (raíz, piezas).
    parts = manifest_parts if manifest_parts else generated_parts
    if metadata.get('rig_mode') in ('rigid', 'hybrid'):
        declared_ids = {part.get('id') for part in manifest_parts if isinstance(part, dict)}
        roots = [part.get('id') for part in manifest_parts
                 if isinstance(part, dict) and part.get('role') == 'root']
        if len(roots) != 1:
            errors.append('Un rig Roblox rígido requiere exactamente un componente parts[].role=root')
        for joint in metadata.get('roblox_joints', []):
            if isinstance(joint, dict):
                for endpoint in ('part0', 'part1'):
                    if joint.get(endpoint) not in declared_ids:
                        errors.append('El endpoint {} del joint {} debe declarar un componente parts'.format(
                            endpoint, joint.get('id')))

    def _parent_chain(obj):
        parent = obj.parent
        while parent is not None:
            yield parent
            parent = parent.parent

    design_plan_check = None
    design_plan = metadata.get('design_plan')
    if design_plan:
        component_objects = {}
        component_results = []
        for component in design_plan.get('components', []):
            component_id = component['id']
            requested_object = component.get('object')
            object_name = requested_object or component_id
            obj = bpy.context.scene.objects.get(object_name)
            if obj is None and not requested_object:
                semantic_matches = sorted(
                    (candidate for candidate in bpy.context.scene.objects
                     if candidate.get('design_component_id') == component_id),
                    key=lambda candidate: candidate.name)
                if len(semantic_matches) == 1:
                    obj = semantic_matches[0]
                    object_name = obj.name
                elif len(semantic_matches) > 1:
                    errors.append('Mapping semántico ambiguo del design_plan: ' + component_id)
                    component_objects[component_id] = None
                    component_results.append({'id': component_id, 'object': object_name,
                        'required': component.get('required', True), 'status': 'ambiguous_semantic_mapping',
                        'candidates': [candidate.name for candidate in semantic_matches]})
                    continue
            if obj is None:
                component_objects[component_id] = None
                required_component = component.get('required', True)
                if requested_object:
                    errors.append('Mapping explícito del design_plan apunta a objeto ausente: {} ({})'.format(
                        component_id, requested_object))
                    status = 'explicit_mapping_missing'
                elif required_component:
                    errors.append('Componente requerido del design_plan sin objeto Blender equivalente: ' +
                                  component_id)
                    status = 'required_mapping_missing'
                else:
                    warnings.append('Componente opcional del design_plan sin objeto Blender equivalente: ' +
                                    component_id)
                    status = 'unmapped'
                component_result = {'id': component_id, 'object': object_name,
                                    'required': required_component, 'status': status}
                if component.get('transform'):
                    errors.append('Componente {} declara transform esperado pero no tiene objeto mapeado'.format(
                        component_id))
                    component_result['transform_status'] = 'unmapped'
                component_results.append(component_result)
                continue
            component_objects[component_id] = obj.name
            component_result = {'id': component_id, 'object': obj.name,
                                'required': component.get('required', True),
                                'object_type': obj.type,
                                'mapping': 'explicit' if requested_object else 'matched_by_id',
                                'status': 'mapped'}
            expected_transform = component.get('transform', {})
            if expected_transform:
                from mathutils import Euler
                location, rotation, scale = obj.matrix_world.decompose()
                unit_scale_m = float(metadata.get('unit_scale_m', 1.0))
                observed_transform = {
                    'position_m': [float(value) * unit_scale_m for value in location],
                    'rotation_euler_degrees': [math.degrees(value)
                                               for value in rotation.to_euler('XYZ')],
                    'scale': [float(value) for value in scale],
                }
                transform_check = {'expected': expected_transform,
                                   'observed': observed_transform, 'checks': {}}
                observed_finite = all(math.isfinite(value)
                                      for values in observed_transform.values()
                                      for value in values)
                transform_pass = observed_finite
                if not observed_finite:
                    transform_check['status'] = 'fail'
                    transform_check['error'] = 'Transform mundial contiene valores no finitos'
                    errors.append('Transform mundial no finito para el componente {}'.format(
                        component_id))
                if observed_finite and 'position_m' in expected_transform:
                    error = math.sqrt(sum(
                        (observed_transform['position_m'][axis] -
                         expected_transform['position_m'][axis]) ** 2
                        for axis in range(3)))
                    tolerance = expected_transform.get('position_tolerance_m', 0.005)
                    passed = math.isfinite(error) and error <= tolerance
                    transform_check['checks']['position'] = {
                        'error_m': error, 'tolerance_m': tolerance,
                        'status': 'pass' if passed else 'fail'}
                    transform_pass = transform_pass and passed
                if observed_finite and 'rotation_euler_degrees' in expected_transform:
                    expected_rotation = Euler(tuple(math.radians(value) for value in
                                                     expected_transform['rotation_euler_degrees']),
                                              'XYZ').to_quaternion()
                    angle_error = math.degrees(rotation.rotation_difference(expected_rotation).angle)
                    tolerance = expected_transform.get('rotation_tolerance_degrees', 1.0)
                    passed = math.isfinite(angle_error) and angle_error <= tolerance
                    transform_check['checks']['rotation'] = {
                        'error_degrees': angle_error, 'tolerance_degrees': tolerance,
                        'status': 'pass' if passed else 'fail'}
                    transform_pass = transform_pass and passed
                if observed_finite and 'scale' in expected_transform:
                    relative_errors = [
                        abs(observed_transform['scale'][axis] - expected_transform['scale'][axis]) /
                        max(abs(expected_transform['scale'][axis]), 1e-12)
                        for axis in range(3)]
                    tolerance = expected_transform.get('scale_tolerance_ratio', 0.01)
                    passed = all(math.isfinite(value) and value <= tolerance
                                 for value in relative_errors)
                    transform_check['checks']['scale'] = {
                        'relative_error_by_axis': relative_errors,
                        'tolerance_ratio': tolerance, 'status': 'pass' if passed else 'fail'}
                    transform_pass = transform_pass and passed
                component_result['transform_check'] = transform_check
                component_result['transform_status'] = 'pass' if transform_pass else 'fail'
                if not transform_pass:
                    errors.append('Transform del componente {} fuera de tolerancia'.format(component_id))
            component_results.append(component_result)
        relation_results = []
        def resolve_plan_endpoint(reference, component_id):
            base_object = component_objects.get(component_id)
            if not base_object:
                return None
            # A dotted endpoint may identify an Empty/socket nested in the mapped
            # component hierarchy. Resolve the full Blender object name first.
            candidate = bpy.context.scene.objects.get(reference)
            if candidate is None:
                return base_object
            mapped_root = bpy.context.scene.objects.get(base_object)
            if candidate == mapped_root or any(
                    ancestor == mapped_root for ancestor in _parent_chain(candidate)):
                return candidate.name
            return None

        def sample_anchor_pair(source_anchor, target_anchor, parameters, default_frames=None):
            position_tolerance = parameters.get('position_tolerance', 0.001)
            orientation_tolerance = parameters.get('orientation_tolerance_degrees', 1.0)
            sample_frames = parameters.get('frames') or default_frames or [bpy.context.scene.frame_current]
            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            samples = []
            try:
                for frame in sample_frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    position_error = (source_anchor.matrix_world.translation -
                                      target_anchor.matrix_world.translation).length
                    orientation_error = math.degrees(
                        source_anchor.matrix_world.to_quaternion().rotation_difference(
                            target_anchor.matrix_world.to_quaternion()).angle)
                    finite_errors = math.isfinite(position_error) and math.isfinite(orientation_error)
                    samples.append({
                        'frame': frame,
                        'position_error': float(position_error) if finite_errors else None,
                        'orientation_error_degrees': float(orientation_error) if finite_errors else None,
                        'finite': finite_errors,
                        'pass': (finite_errors and position_error <= position_tolerance and
                                 orientation_error <= orientation_tolerance)})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            position_values = [row['position_error'] for row in samples
                               if row['position_error'] is not None]
            orientation_values = [row['orientation_error_degrees'] for row in samples
                                  if row['orientation_error_degrees'] is not None]
            return {
                'anchor_samples': samples, 'sampled_frames': sample_frames,
                'max_position_error': (max(position_values)
                                      if len(position_values) == len(samples) else None),
                'position_tolerance': position_tolerance,
                'max_orientation_error_degrees': (max(orientation_values)
                                                  if len(orientation_values) == len(samples) else None),
                'orientation_tolerance_degrees': orientation_tolerance,
                'anchors_aligned': bool(samples) and all(row['pass'] for row in samples)}

        def sample_joint_relation(source_anchor, target_anchor, parameters, relation_type):
            """Check pivot preservation (hinge), axial translation (slide), or axial rotation."""
            frames = parameters.get('frames') or []
            axis_values = parameters.get('axis')
            min_motion = parameters.get('min_motion')
            max_motion = parameters.get('max_motion')
            position_tolerance = parameters.get('position_tolerance', 0.001)
            orientation_tolerance = parameters.get('orientation_tolerance_degrees', 1.0)
            if (not isinstance(axis_values, (list, tuple)) or len(axis_values) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in axis_values)):
                raise ValueError('{} requiere axis finito en espacio local de anchor_to'.format(relation_type))
            axis_local = Vector(axis_values)
            if axis_local.length <= 1e-12:
                raise ValueError('{} axis no puede ser cero'.format(relation_type))
            axis_local.normalize()
            if (len(frames) < 2 or isinstance(min_motion, bool) or
                    not isinstance(min_motion, (int, float)) or
                    not math.isfinite(min_motion) or min_motion <= 0):
                raise ValueError('{} requiere frames y min_motion positivo'.format(relation_type))
            if (max_motion is not None and (isinstance(max_motion, bool) or
                    not isinstance(max_motion, (int, float)) or not math.isfinite(max_motion) or
                    max_motion < min_motion)):
                raise ValueError('{} max_motion debe ser finito y >= min_motion'.format(relation_type))
            for name, value in (('position_tolerance', position_tolerance),
                                ('orientation_tolerance_degrees', orientation_tolerance)):
                if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or value < 0):
                    raise ValueError('{} {} debe ser no negativo y finito'.format(relation_type, name))

            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            baseline_position = None
            baseline_rotation = None
            previous_rotation = None
            accumulated_rotation_degrees = 0.0
            samples = []
            try:
                for frame in frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    target_matrix = target_anchor.matrix_world
                    target_rotation = target_matrix.to_quaternion()
                    relative_position = target_rotation.inverted() @ (
                        source_anchor.matrix_world.translation - target_matrix.translation)
                    relative_rotation = target_rotation.inverted() @ source_anchor.matrix_world.to_quaternion()
                    if baseline_position is None:
                        baseline_position = relative_position.copy()
                        baseline_rotation = relative_rotation.copy()
                        previous_rotation = relative_rotation.copy()
                        pivot_error = float(relative_position.length)
                        samples.append({'frame': frame, 'motion': 0.0,
                                       'axis_error_degrees': 0.0,
                                       'pivot_error': pivot_error,
                                       'pass': (relation_type == 'slide' or
                                                pivot_error <= position_tolerance)})
                        continue
                    if relation_type == 'slide':
                        delta = relative_position - baseline_position
                        motion = float(delta.dot(axis_local))
                        transverse = float((delta - axis_local * motion).length)
                        orientation_delta = math.degrees(
                            baseline_rotation.rotation_difference(relative_rotation).angle)
                        passed = (transverse <= position_tolerance and
                                  orientation_delta <= orientation_tolerance)
                        samples.append({'frame': frame, 'motion': motion,
                            'absolute_motion': abs(motion), 'transverse_error': transverse,
                            'orientation_change_degrees': orientation_delta,
                            'pass': passed})
                    else:
                        quaternion_delta = relative_rotation @ previous_rotation.inverted()
                        rotation_axis, angle = quaternion_delta.to_axis_angle()
                        step_degrees = math.degrees(angle)
                        axis_dot = rotation_axis.normalized().dot(axis_local) if step_degrees > 1e-8 else 1.0
                        signed_step_degrees = step_degrees * (1.0 if axis_dot >= 0 else -1.0)
                        accumulated_rotation_degrees += signed_step_degrees
                        motion = accumulated_rotation_degrees
                        previous_rotation = relative_rotation.copy()
                        axis_error = (0.0 if step_degrees <= 1e-8 else
                            math.degrees(math.acos(max(-1.0, min(1.0,
                                abs(axis_dot))))))
                        pivot_error = float(relative_position.length)
                        passed = pivot_error <= position_tolerance and axis_error <= orientation_tolerance
                        samples.append({'frame': frame, 'motion': motion,
                            'absolute_motion': abs(motion), 'axis_error_degrees': axis_error,
                            'pivot_error': pivot_error, 'pass': passed})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            movement = [row['absolute_motion'] for row in samples[1:]
                        if row.get('absolute_motion') is not None]
            if len(movement) != len(samples) - 1:
                motion_bounds_pass = False
            else:
                observed = max(movement, default=0.0)
                motion_bounds_pass = (observed >= min_motion and
                    (max_motion is None or all(value <= max_motion for value in movement)))
            return {'status': 'pass' if samples and all(row['pass'] for row in samples)
                    and motion_bounds_pass else 'fail',
                    'relation': relation_type, 'axis_local_to_anchor_to': list(axis_local),
                    'samples': samples, 'sampled_frames': frames,
                    'minimum_motion': min_motion, 'maximum_motion': max_motion,
                    'position_tolerance': position_tolerance,
                    'orientation_tolerance_degrees': orientation_tolerance,
                    'motion_units': 'degrees' if relation_type in ('hinge', 'rotate') else 'blender_units',
                    'observed_maximum_motion': max(movement) if movement else 0.0,
                    'motion_bounds_pass': motion_bounds_pass,
                    'method': ('relative_anchor_transform_and_declared_local_axis_with_unwrapped_rotation'
                               if relation_type in ('hinge', 'rotate') else
                               'relative_anchor_transform_and_declared_local_axis')}

        def component_surface(root_object, max_samples, max_triangles, max_vertices=None):
            surface_objects = sorted((candidate for candidate in bpy.context.scene.objects
                if candidate.type == 'MESH' and
                (candidate == root_object or any(parent == root_object
                                                  for parent in _parent_chain(candidate)))),
                key=lambda candidate: candidate.name)
            world_vertices, triangles, query_points = [], [], []
            depsgraph = bpy.context.evaluated_depsgraph_get()
            for source in surface_objects:
                evaluated = source.evaluated_get(depsgraph)
                evaluated_mesh = evaluated.to_mesh()
                try:
                    evaluated_mesh.calc_loop_triangles()
                    if len(triangles) + len(evaluated_mesh.loop_triangles) > max_triangles:
                        raise ValueError('surface_contact_triangle_budget_exceeded')
                    source_triangles = [tuple(triangle.vertices)
                                        for triangle in evaluated_mesh.loop_triangles]
                    used_vertices = sorted({index for triangle in source_triangles
                                            for index in triangle})
                    if (max_vertices is not None and
                            len(world_vertices) + len(used_vertices) > max_vertices):
                        raise ValueError('surface_contact_vertex_budget_exceeded')
                    index_map = {}
                    for source_index in used_vertices:
                        point = evaluated.matrix_world @ evaluated_mesh.vertices[source_index].co
                        if any(not math.isfinite(value) for value in point):
                            raise ValueError('surface_contact_nonfinite_vertices')
                        index_map[source_index] = len(world_vertices)
                        world_vertices.append(tuple(point))
                        query_points.append(tuple(point))
                    for triangle in source_triangles:
                        world_triangle = tuple(index_map[index] for index in triangle)
                        triangles.append(world_triangle)
                        query_points.append(tuple(
                            sum(world_vertices[index][axis] for index in world_triangle) / 3.0
                            for axis in range(3)))
                finally:
                    evaluated.to_mesh_clear()
            if not triangles:
                raise ValueError('surface_contact_mesh_has_no_triangles')
            if len(query_points) > max_samples:
                stride = len(query_points) / float(max_samples)
                query_points = [query_points[int(index * stride)] for index in range(max_samples)]
            tree = BVHTree.FromPolygons(world_vertices, triangles, all_triangles=True)
            if tree is None:
                raise ValueError('surface_contact_bvh_unavailable')
            edge_lengths = [
                (Vector(world_vertices[first]) - Vector(world_vertices[second])).length
                for triangle in triangles
                for first, second in ((triangle[0], triangle[1]),
                                      (triangle[1], triangle[2]),
                                      (triangle[2], triangle[0]))]
            maximum_edge_length = max(edge_lengths, default=0.0)
            return tree, query_points, len(triangles), world_vertices, triangles, maximum_edge_length

        def sampled_surface_distance(first_surface, second_surface):
            first_tree, first_points = first_surface[0], first_surface[1]
            second_tree, second_points = second_surface[0], second_surface[1]
            distances = []
            for point in first_points:
                nearest = second_tree.find_nearest(Vector(point))
                if nearest is not None and nearest[3] is not None:
                    distances.append(float(nearest[3]))
            for point in second_points:
                nearest = first_tree.find_nearest(Vector(point))
                if nearest is not None and nearest[3] is not None:
                    distances.append(float(nearest[3]))
            return min(distances) if distances else None

        def nearest_distance(tree, point):
            nearest = tree.find_nearest(Vector(point))
            if nearest is None or nearest[3] is None:
                return None
            distance = float(nearest[3])
            return distance if math.isfinite(distance) else None

        def sample_surface_contact(first_object, second_object, parameters):
            distance_tolerance = parameters.get('distance_tolerance', 0.01)
            max_samples = parameters.get('max_samples', 1024)
            max_triangles = parameters.get('max_triangles', 50000)
            sample_frames = parameters.get('frames') or [bpy.context.scene.frame_current]
            if (isinstance(distance_tolerance, bool) or
                    not isinstance(distance_tolerance, (int, float)) or
                    not math.isfinite(distance_tolerance) or distance_tolerance < 0):
                raise ValueError('contact distance_tolerance debe ser no negativo y finito')
            if isinstance(max_samples, bool) or not isinstance(max_samples, int) or not 16 <= max_samples <= 4096:
                raise ValueError('contact max_samples debe estar entre 16 y 4096')
            if isinstance(max_triangles, bool) or not isinstance(max_triangles, int) or not 1 <= max_triangles <= 250000:
                raise ValueError('contact max_triangles debe estar entre 1 y 250000')
            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            samples = []
            try:
                for frame in sample_frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    first_surface = component_surface(
                        first_object, max_samples, max_triangles)
                    second_surface = component_surface(
                        second_object, max_samples, max_triangles)
                    minimum_distance = sampled_surface_distance(first_surface, second_surface)
                    samples.append({'frame': frame,
                                    'minimum_sampled_surface_distance': minimum_distance,
                                    'distance_tolerance': distance_tolerance,
                                    'first_triangles': first_surface[2],
                                    'second_triangles': second_surface[2],
                                    'first_query_samples': len(first_surface[1]),
                                    'second_query_samples': len(second_surface[1]),
                                    'pass': (minimum_distance is not None and
                                             math.isfinite(minimum_distance) and
                                             minimum_distance <= distance_tolerance)})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            observed = [row['minimum_sampled_surface_distance'] for row in samples
                        if row['minimum_sampled_surface_distance'] is not None]
            return {'status': 'pass' if samples and all(row['pass'] for row in samples) else 'fail',
                    'frames': samples,
                    'sampled_frames': sample_frames,
                    'maximum_minimum_distance': max(observed) if len(observed) == len(samples) else None,
                    'distance_tolerance': distance_tolerance,
                    'query_sample_budget_per_component': max_samples,
                    'triangle_budget_per_component': max_triangles,
                    'penetration_checked': False,
                    'method': 'bidirectional_sampled_points_to_evaluated_surface_bvh'}

        def sample_surface_symmetry(first_object, second_object, parameters):
            """Compare two component surfaces after reflection across an explicit world plane."""
            plane_point_values = parameters.get('plane_point')
            plane_normal_values = parameters.get('plane_normal')
            distance_tolerance = parameters.get('distance_tolerance')
            max_samples = parameters.get('max_samples', 1024)
            max_triangles = parameters.get('max_triangles', 50000)
            sample_frames = parameters.get('frames') or [bpy.context.scene.frame_current]
            if (not isinstance(plane_point_values, (list, tuple)) or len(plane_point_values) != 3 or
                    not isinstance(plane_normal_values, (list, tuple)) or len(plane_normal_values) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in plane_point_values + plane_normal_values)):
                raise ValueError('symmetry requiere plane_point y plane_normal finitos')
            plane_point = Vector(plane_point_values)
            plane_normal = Vector(plane_normal_values)
            if plane_normal.length <= 1e-12:
                raise ValueError('symmetry plane_normal no puede ser cero')
            plane_normal.normalize()
            if (isinstance(distance_tolerance, bool) or
                    not isinstance(distance_tolerance, (int, float)) or
                    not math.isfinite(distance_tolerance) or distance_tolerance < 0):
                raise ValueError('symmetry distance_tolerance debe ser no negativo y finito')
            if isinstance(max_samples, bool) or not isinstance(max_samples, int) or not 16 <= max_samples <= 4096:
                raise ValueError('symmetry max_samples debe estar entre 16 y 4096')
            if isinstance(max_triangles, bool) or not isinstance(max_triangles, int) or not 1 <= max_triangles <= 250000:
                raise ValueError('symmetry max_triangles debe estar entre 1 y 250000')

            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            frame_results = []
            try:
                for frame in sample_frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    first = component_surface(first_object, max_samples, max_triangles)
                    second = component_surface(second_object, max_samples, max_triangles)

                    def reflected_distances(source, target):
                        distances = []
                        for point_values in source[1]:
                            point = Vector(point_values)
                            reflected = point - 2.0 * (point - plane_point).dot(plane_normal) * plane_normal
                            distance = nearest_distance(target[0], reflected)
                            if distance is None:
                                return None
                            distances.append(distance)
                        return distances if distances else None

                    first_to_second = reflected_distances(first, second)
                    second_to_first = reflected_distances(second, first)
                    complete = first_to_second is not None and second_to_first is not None
                    all_distances = (first_to_second or []) + (second_to_first or [])
                    first_max = max(first_to_second) if first_to_second else None
                    second_max = max(second_to_first) if second_to_first else None
                    frame_results.append({
                        'frame': frame,
                        'first_to_reflected_second_max_distance': first_max,
                        'reflected_second_to_first_max_distance': second_max,
                        'first_query_samples': len(first_to_second or []),
                        'second_query_samples': len(second_to_first or []),
                        'first_triangles': first[2], 'second_triangles': second[2],
                        'distance_tolerance': distance_tolerance,
                        'pass': complete and max(all_distances) <= distance_tolerance})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            return {'status': 'pass' if frame_results and all(row['pass'] for row in frame_results) else 'fail',
                    'frames': frame_results, 'sampled_frames': sample_frames,
                    'plane_point': list(plane_point), 'plane_normal': list(plane_normal),
                    'distance_tolerance': distance_tolerance,
                    'query_sample_budget_per_component': max_samples,
                    'triangle_budget_per_component': max_triangles,
                    'method': 'bidirectional_reflected_surface_samples_to_evaluated_bvh'}

        def sample_surface_separation(first_object, second_object, parameters):
            minimum_distance = parameters.get('minimum_distance')
            max_surface_vertices = parameters.get('max_surface_vertices', 4096)
            max_triangles = parameters.get('max_triangles', 50000)
            sample_frames = parameters.get('frames') or [bpy.context.scene.frame_current]
            if (isinstance(minimum_distance, bool) or
                    not isinstance(minimum_distance, (int, float)) or
                    not math.isfinite(minimum_distance) or minimum_distance <= 0):
                raise ValueError('separation minimum_distance debe ser positivo y finito')
            if (isinstance(max_surface_vertices, bool) or
                    not isinstance(max_surface_vertices, int) or
                    not 16 <= max_surface_vertices <= 10000):
                raise ValueError('separation max_surface_vertices debe estar entre 16 y 10000')
            if isinstance(max_triangles, bool) or not isinstance(max_triangles, int) or not 1 <= max_triangles <= 250000:
                raise ValueError('separation max_triangles debe estar entre 1 y 250000')
            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            samples = []
            try:
                for frame in sample_frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    first = component_surface(first_object, max_surface_vertices, max_triangles,
                                              max_vertices=max_surface_vertices)
                    second = component_surface(second_object, max_surface_vertices, max_triangles,
                                               max_vertices=max_surface_vertices)
                    if len(first[3]) > max_surface_vertices or len(second[3]) > max_surface_vertices:
                        raise ValueError('separation_surface_vertex_budget_exceeded')
                    first_distances = [nearest_distance(second[0], point) for point in first[3]]
                    second_distances = [nearest_distance(first[0], point) for point in second[3]]
                    first_distances = [value for value in first_distances if value is not None]
                    second_distances = [value for value in second_distances if value is not None]
                    if not first_distances or not second_distances:
                        raise ValueError('separation_surface_distance_unavailable')
                    sampled_minimum = min(min(first_distances), min(second_distances))
                    first_lower = max(0.0, min(first_distances) - first[5])
                    second_lower = max(0.0, min(second_distances) - second[5])
                    certified_lower_bound = max(first_lower, second_lower)
                    samples.append({'frame': frame,
                                    'sampled_minimum_vertex_distance': sampled_minimum,
                                    'conservative_lower_bound': certified_lower_bound,
                                    'minimum_distance': minimum_distance,
                                    'first_vertices': len(first[3]),
                                    'second_vertices': len(second[3]),
                                    'first_max_edge_length': first[5],
                                    'second_max_edge_length': second[5],
                                    'pass': certified_lower_bound >= minimum_distance})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            return {'status': 'pass' if samples and all(row['pass'] for row in samples) else 'fail',
                    'frames': samples, 'sampled_frames': sample_frames,
                    'minimum_distance': minimum_distance,
                    'vertex_budget_per_component': max_surface_vertices,
                    'triangle_budget_per_component': max_triangles,
                    'method': 'vertex_to_bvh_distance_with_max_edge_conservative_bound',
                    'penetration_checked': True,
                    'penetration_method': 'intersections imply zero conservative lower bound'}

        def sample_surface_support(first_object, second_object, parameters):
            plane_point_values = parameters.get('plane_point')
            plane_normal_values = parameters.get('plane_normal')
            distance_tolerance = parameters.get('distance_tolerance')
            max_angle_degrees = parameters.get('max_angle_degrees', 15.0)
            max_samples = parameters.get('max_samples', 1024)
            max_triangles = parameters.get('max_triangles', 50000)
            sample_frames = parameters.get('frames') or [bpy.context.scene.frame_current]
            if (not isinstance(plane_point_values, list) or len(plane_point_values) != 3 or
                    not isinstance(plane_normal_values, list) or len(plane_normal_values) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in plane_point_values + plane_normal_values)):
                raise ValueError('support requiere plane_point y plane_normal finitos')
            plane_point = Vector(plane_point_values)
            plane_normal = Vector(plane_normal_values)
            normal_length = plane_normal.length
            if not math.isfinite(normal_length) or normal_length <= 1e-12:
                raise ValueError('support plane_normal no puede ser cero')
            plane_normal.normalize()
            if (isinstance(distance_tolerance, bool) or
                    not isinstance(distance_tolerance, (int, float)) or
                    not math.isfinite(distance_tolerance) or distance_tolerance < 0):
                raise ValueError('support distance_tolerance debe ser no negativo y finito')
            if (isinstance(max_angle_degrees, bool) or
                    not isinstance(max_angle_degrees, (int, float)) or
                    not math.isfinite(max_angle_degrees) or not 0 <= max_angle_degrees <= 90):
                raise ValueError('support max_angle_degrees debe estar entre 0 y 90')
            if isinstance(max_samples, bool) or not isinstance(max_samples, int) or not 16 <= max_samples <= 4096:
                raise ValueError('support max_samples debe estar entre 16 y 4096')
            if isinstance(max_triangles, bool) or not isinstance(max_triangles, int) or not 1 <= max_triangles <= 250000:
                raise ValueError('support max_triangles debe estar entre 1 y 250000')
            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            samples = []
            try:
                for frame in sample_frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    first = component_surface(first_object, max_samples, max_triangles)
                    second = component_surface(second_object, max_samples, max_triangles)
                    first_signed = [(Vector(point) - plane_point).dot(plane_normal)
                                    for point in first[3]]
                    second_absolute = [abs((Vector(point) - plane_point).dot(plane_normal))
                                       for point in second[3]]
                    near_plane_triangles = []
                    for triangle in first[4]:
                        a, b, c = (Vector(first[3][index]) for index in triangle)
                        center = (a + b + c) / 3.0
                        if abs((center - plane_point).dot(plane_normal)) <= distance_tolerance * 2 + 1e-8:
                            face_normal = (b - a).cross(c - a)
                            if face_normal.length > 1e-12:
                                alignment = min(1.0, abs(face_normal.normalized().dot(plane_normal)))
                                near_plane_triangles.append(math.degrees(math.acos(alignment)))
                    contact_distance = sampled_surface_distance(first, second)
                    min_body_height = min(first_signed)
                    max_penetration = max(0.0, -min_body_height)
                    touch_distance = min(abs(value) for value in first_signed)
                    target_plane_distance = min(second_absolute)
                    surface_angle = min(near_plane_triangles) if near_plane_triangles else None
                    passed = (contact_distance is not None and contact_distance <= distance_tolerance and
                              min_body_height >= -distance_tolerance and
                              touch_distance <= distance_tolerance and
                              target_plane_distance <= distance_tolerance and
                              surface_angle is not None and surface_angle <= max_angle_degrees)
                    samples.append({'frame': frame,
                                    'contact_surface_distance': contact_distance,
                                    'distance_tolerance': distance_tolerance,
                                    'minimum_body_signed_plane_distance': min_body_height,
                                    'maximum_plane_penetration': max_penetration,
                                    'body_touch_distance': touch_distance,
                                    'support_surface_plane_distance': target_plane_distance,
                                    'best_contact_surface_angle_degrees': surface_angle,
                                    'max_angle_degrees': max_angle_degrees,
                                    'pass': passed})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            return {'status': 'pass' if samples and all(row['pass'] for row in samples) else 'fail',
                    'frames': samples, 'sampled_frames': sample_frames,
                    'plane_point_world': list(plane_point),
                    'plane_normal_world': list(plane_normal),
                    'distance_tolerance': distance_tolerance,
                    'method': 'declared_plane_plus_sampled_surface_contact',
                    'penetration_checked': True}

        def verify_surface_containment(contained_object, container_object, parameters):
            max_samples = parameters.get('max_samples', 512)
            max_triangles = parameters.get('max_triangles', 50000)
            sample_frames = parameters.get('frames') or [bpy.context.scene.frame_current]
            if isinstance(max_samples, bool) or not isinstance(max_samples, int) or not 16 <= max_samples <= 4096:
                raise ValueError('containment max_samples debe estar entre 16 y 4096')
            if isinstance(max_triangles, bool) or not isinstance(max_triangles, int) or not 1 <= max_triangles <= 250000:
                raise ValueError('containment max_triangles debe estar entre 1 y 250000')
            if contained_object.type != 'MESH' or container_object.type != 'MESH':
                raise ValueError('containment requiere endpoints directos de tipo MESH')
            for endpoint in (contained_object, container_object):
                child_meshes = [candidate.name for candidate in bpy.context.scene.objects
                                if candidate != endpoint and candidate.type == 'MESH' and
                                any(parent == endpoint for parent in _parent_chain(candidate))]
                if child_meshes:
                    raise ValueError('containment no admite Mesh children en el endpoint: ' +
                                     endpoint.name)

            def evaluated_shell_state(obj):
                evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
                mesh = evaluated.to_mesh()
                try:
                    mesh.calc_loop_triangles()
                    points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
                    if (not points or any(not math.isfinite(value) for point in points
                                          for value in point) or not mesh.loop_triangles):
                        return {'closed_outward_single_shell': False,
                                'reason': 'empty_or_nonfinite_evaluated_surface'}
                    edge_incidence = {}
                    triangle_neighbors = [[] for _ in mesh.loop_triangles]
                    volume = 0.0
                    bounds_low = [min(point[axis] for point in points) for axis in range(3)]
                    bounds_high = [max(point[axis] for point in points) for axis in range(3)]
                    reference = Vector(tuple((bounds_low[axis] + bounds_high[axis]) * 0.5
                                             for axis in range(3)))
                    for triangle_index, triangle in enumerate(mesh.loop_triangles):
                        indices = tuple(triangle.vertices)
                        a, b, c = (Vector(points[index]) - reference for index in indices)
                        volume += a.dot(b.cross(c)) / 6.0
                        for first, second in ((indices[0], indices[1]),
                                              (indices[1], indices[2]),
                                              (indices[2], indices[0])):
                            key = (min(first, second), max(first, second))
                            direction = 1 if first < second else -1
                            edge_incidence.setdefault(key, []).append((triangle_index, direction))
                    for entries in edge_incidence.values():
                        if len(entries) == 2:
                            first, second = entries[0][0], entries[1][0]
                            triangle_neighbors[first].append(second)
                            triangle_neighbors[second].append(first)
                    unvisited = set(range(len(mesh.loop_triangles)))
                    shell_count = 0
                    while unvisited:
                        shell_count += 1
                        pending = [unvisited.pop()]
                        while pending:
                            for neighbor in triangle_neighbors[pending.pop()]:
                                if neighbor in unvisited:
                                    unvisited.remove(neighbor)
                                    pending.append(neighbor)
                    closed = bool(edge_incidence) and all(
                        len(entries) == 2 and entries[0][1] != entries[1][1]
                        for entries in edge_incidence.values())
                    diagonal = math.sqrt(sum((bounds_high[axis] - bounds_low[axis]) ** 2
                                             for axis in range(3)))
                    volume_tolerance = max(diagonal ** 3 * 1e-12, 1e-30)
                    outward = math.isfinite(volume) and volume > volume_tolerance
                    valid = closed and shell_count == 1 and outward
                    return {'closed_outward_single_shell': valid,
                            'closed': closed, 'shell_count': shell_count,
                            'signed_volume_world': volume if math.isfinite(volume) else None,
                            'volume_tolerance': volume_tolerance}
                finally:
                    evaluated.to_mesh_clear()

            scene = bpy.context.scene
            previous_frame = (scene.frame_current, scene.frame_subframe)
            frame_results = []
            try:
                for frame in sample_frames:
                    scene.frame_set(frame)
                    bpy.context.view_layer.update()
                    contained_shell = evaluated_shell_state(contained_object)
                    container_shell = evaluated_shell_state(container_object)
                    if (not contained_shell['closed_outward_single_shell'] or
                            not container_shell['closed_outward_single_shell']):
                        frame_results.append({'frame': frame, 'status': 'fail',
                            'reason': 'endpoint_not_single_closed_outward_shell',
                            'contained_shell': contained_shell,
                            'container_shell': container_shell})
                        continue
                    contained = component_surface(contained_object, max_samples, max_triangles)
                    container = component_surface(container_object, max_samples, max_triangles)
                    intersection_candidates = contained[0].overlap(container[0])
                    if intersection_candidates:
                        frame_results.append({'frame': frame, 'status': 'fail',
                            'reason': 'surface_intersection_candidates',
                            'candidate_triangle_pairs': len(intersection_candidates),
                            'contained_triangles': contained[2],
                            'container_triangles': container[2]})
                        continue
                    low = [min(point[axis] for point in container[3]) for axis in range(3)]
                    high = [max(point[axis] for point in container[3]) for axis in range(3)]
                    epsilon = max(math.sqrt(sum((high[axis] - low[axis]) ** 2
                                                for axis in range(3))) * 1e-6, 1e-9)
                    states = [inside_closed_mesh(Vector(point), container[0], epsilon)
                              for point in contained[1]]
                    inside_count = sum(state is True for state in states)
                    outside_count = sum(state is False for state in states)
                    ambiguous_count = sum(state is None for state in states)
                    frame_results.append({'frame': frame,
                        'status': 'pass' if states and inside_count == len(states) else 'fail',
                        'sampled_points': len(states), 'inside_points': inside_count,
                        'outside_points': outside_count, 'ambiguous_points': ambiguous_count,
                        'ray_epsilon_world': epsilon,
                        'contained_triangles': contained[2],
                        'container_triangles': container[2],
                        'surface_intersection_candidate_pairs': 0,
                        'contained_shell': contained_shell,
                        'container_shell': container_shell})
            finally:
                scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                bpy.context.view_layer.update()
            return {'status': 'pass' if frame_results and all(row['status'] == 'pass'
                                                               for row in frame_results) else 'fail',
                    'frames': frame_results, 'sampled_frames': sample_frames,
                    'ray_directions': 3,
                    'method': 'evaluated_closed_shell_bvh_and_three_ray_consensus_per_frame',
                    'penetration_checked': True,
                    'scope': 'declared_frames_single_mesh_single_shell'}

        for relation in design_plan.get('relations', []):
            from_id = relation['from'].split('.', 1)[0]
            to_id = relation['to'].split('.', 1)[0]
            from_object = resolve_plan_endpoint(relation['from'], from_id)
            to_object = resolve_plan_endpoint(relation['to'], to_id)
            result = {
                'type': relation['type'], 'from': relation['from'], 'to': relation['to'],
                'required': relation.get('required', False),
                'from_object': from_object, 'to_object': to_object,
                'mapping_status': ('endpoints_mapped' if from_object and to_object
                                   else 'endpoint_mapping_pending'),
                'verification_status': 'not_implemented'}
            if from_object and to_object and relation['type'] in ('attach', 'align', 'socket'):
                child = bpy.context.scene.objects.get(from_object)
                parent = bpy.context.scene.objects.get(to_object)
                attached = child is not None and parent is not None and any(
                    ancestor == parent for ancestor in _parent_chain(child))
                attachment_evidence = {}
                attachment_valid = True
                if relation['type'] == 'attach':
                    attachment_evidence['attachment_hierarchy'] = (
                        'descendant' if attached else 'not_descendant')
                    attachment_valid = attached
                parameters = relation.get('parameters', {})
                if parameters.get('anchor_from') and parameters.get('anchor_to'):
                    source_anchor = bpy.context.scene.objects.get(parameters['anchor_from'])
                    target_anchor = bpy.context.scene.objects.get(parameters['anchor_to'])
                    anchors_belong = bool(
                        source_anchor and source_anchor.type == 'EMPTY' and child and
                        (source_anchor == child or any(ancestor == child for ancestor in _parent_chain(source_anchor))) and
                        target_anchor and target_anchor.type == 'EMPTY' and parent and
                        (target_anchor == parent or any(ancestor == parent for ancestor in _parent_chain(target_anchor)))
                        and (relation['type'] != 'attach' or attached))
                    attachment_evidence.update({
                        'anchor_from': parameters['anchor_from'],
                        'anchor_to': parameters['anchor_to'],
                        'anchors_belong_to_components': anchors_belong})
                    if anchors_belong:
                        attachment_evidence.update(sample_anchor_pair(
                            source_anchor, target_anchor, parameters))
                        attachment_valid = attachment_valid and attachment_evidence['anchors_aligned']
                    else:
                        attachment_valid = False
                elif relation['type'] in ('align', 'socket'):
                    attachment_valid = False
                result.update(attachment_evidence)
                result['verification_status'] = 'pass' if attachment_valid else 'fail'
                if not attachment_valid:
                    message = 'Relación {} del design_plan incumplida: {} -> {}'.format(
                        relation['type'],
                        relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif from_object and to_object and relation['type'] in ('hinge', 'slide', 'rotate'):
                parameters = relation.get('parameters', {})
                moving = bpy.context.scene.objects.get(from_object)
                fixed = bpy.context.scene.objects.get(to_object)
                source_anchor = bpy.data.objects.get(parameters.get('anchor_from', ''))
                target_anchor = bpy.data.objects.get(parameters.get('anchor_to', ''))
                valid_anchors = bool(
                    moving and fixed and source_anchor and source_anchor.type == 'EMPTY' and
                    target_anchor and target_anchor.type == 'EMPTY' and
                    (source_anchor == moving or any(parent == moving
                                                    for parent in _parent_chain(source_anchor))) and
                    (target_anchor == fixed or any(parent == fixed
                                                   for parent in _parent_chain(target_anchor))))
                result.update({'anchor_from': parameters.get('anchor_from'),
                               'anchor_to': parameters.get('anchor_to'),
                               'anchors_belong_to_components': valid_anchors})
                try:
                    if not valid_anchors:
                        raise ValueError('{} requiere anchors Empty dentro de sus componentes'.format(
                            relation['type']))
                    result['joint_motion'] = sample_joint_relation(
                        source_anchor, target_anchor, parameters, relation['type'])
                    result['verification_status'] = result['joint_motion']['status']
                except (TypeError, ValueError, RuntimeError) as exc:
                    result['joint_motion'] = {'status': 'fail', 'error': str(exc)}
                    result['verification_status'] = 'fail'
                if result['verification_status'] != 'pass':
                    message = 'Relación {} no conserva su eje/pivote o movimiento: {} -> {}'.format(
                        relation['type'], relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif from_object and to_object and relation['type'] == 'follow_deformation':
                follower = bpy.context.scene.objects.get(from_object)
                driver = bpy.context.scene.objects.get(to_object)
                def weighted_deform_groups(obj, armature_name):
                    if obj is None or obj.type != 'MESH':
                        return set(), 0
                    armature = bpy.data.objects.get(armature_name)
                    if armature is None or armature.type != 'ARMATURE':
                        return set(), 0
                    deform_bones = {bone.name for bone in armature.data.bones if bone.use_deform}
                    group_by_index = {group.index: group.name for group in obj.vertex_groups}
                    weighted_groups = set()
                    weighted_vertices = set()
                    for vertex in obj.data.vertices:
                        for assignment in vertex.groups:
                            group_name = group_by_index.get(assignment.group)
                            if (assignment.weight > 0 and group_name in deform_bones):
                                weighted_groups.add(group_name)
                                weighted_vertices.add(vertex.index)
                    return weighted_groups, len(weighted_vertices)
                follower_modifiers = (follower.modifiers if follower and follower.type == 'MESH'
                                      else [])
                driver_modifiers = (driver.modifiers if driver and driver.type == 'MESH'
                                    else [])
                follower_targets = {modifier.object.name for modifier in follower_modifiers
                                    if modifier.type == 'ARMATURE' and modifier.object is not None}
                driver_targets = {modifier.object.name for modifier in driver_modifiers
                                  if modifier.type == 'ARMATURE' and modifier.object is not None}
                shared_armatures = sorted(follower_targets & driver_targets)
                deformation_evidence = []
                for armature_name in shared_armatures:
                    follower_groups, follower_vertices = weighted_deform_groups(follower, armature_name)
                    driver_groups, driver_vertices = weighted_deform_groups(driver, armature_name)
                    deformation_evidence.append({
                        'armature': armature_name,
                        'follower_weighted_deform_groups': sorted(follower_groups),
                        'driver_weighted_deform_groups': sorted(driver_groups),
                        'follower_weighted_vertices': follower_vertices,
                        'driver_weighted_vertices': driver_vertices})
                shared_weighted_groups = sorted(set.union(*[
                    set(item['follower_weighted_deform_groups']) &
                    set(item['driver_weighted_deform_groups'])
                    for item in deformation_evidence]) if deformation_evidence else set())
                parameters = relation.get('parameters', {})
                sample_frames = parameters.get('frames', [])
                min_displacement = parameters.get('min_displacement', 1e-4)
                max_vertices = parameters.get('max_vertices', 1024)

                def sampled_deformation(obj, group_names):
                    if obj is None or obj.type != 'MESH' or not sample_frames:
                        return {'status': 'not_sampled', 'max_displacement': None,
                                'sampled_vertices': 0}
                    group_indices = {group.index for group in obj.vertex_groups
                                     if group.name in group_names}
                    indices = [vertex.index for vertex in obj.data.vertices
                               if any(assignment.group in group_indices and assignment.weight > 0
                                      for assignment in vertex.groups)]
                    if not indices:
                        return {'status': 'no_weighted_vertices', 'max_displacement': 0.0,
                                'sampled_vertices': 0}
                    if len(indices) > max_vertices:
                        stride = len(indices) / float(max_vertices)
                        indices = [indices[int(index * stride)] for index in range(max_vertices)]
                    scene = bpy.context.scene
                    previous_frame = (scene.frame_current, scene.frame_subframe)
                    baseline = None
                    max_delta = 0.0
                    try:
                        for frame in sample_frames:
                            scene.frame_set(frame)
                            bpy.context.view_layer.update()
                            evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
                            mesh = evaluated.to_mesh()
                            try:
                                if max(indices) >= len(mesh.vertices):
                                    return {'status': 'topology_changed',
                                            'max_displacement': None,
                                            'sampled_vertices': 0}
                                # Use evaluated mesh-local positions: object or parent
                                # motion alone must not count as skin deformation.
                                points = [mesh.vertices[index].co.copy() for index in indices]
                            finally:
                                evaluated.to_mesh_clear()
                            if any(not math.isfinite(component)
                                   for point in points for component in point):
                                return {'status': 'nonfinite_position',
                                        'max_displacement': None,
                                        'sampled_vertices': len(indices)}
                            if baseline is None:
                                baseline = points
                            else:
                                deltas = [(point - original).length
                                          for point, original in zip(points, baseline)]
                                if any(not math.isfinite(delta) for delta in deltas):
                                    return {'status': 'nonfinite_displacement',
                                            'max_displacement': None,
                                            'sampled_vertices': len(indices),
                                            'frames': sample_frames}
                                max_delta = max(max_delta, max(deltas))
                    finally:
                        scene.frame_set(previous_frame[0], subframe=previous_frame[1])
                        bpy.context.view_layer.update()
                    return {'status': 'pass' if max_delta >= min_displacement else 'no_motion',
                            'max_displacement': max_delta,
                            'sampled_vertices': len(indices),
                            'frames': sample_frames}

                if shared_weighted_groups and sample_frames:
                    follower_motion = sampled_deformation(follower, shared_weighted_groups)
                    driver_motion = sampled_deformation(driver, shared_weighted_groups)
                    follows = (follower_motion['status'] == 'pass' and
                               driver_motion['status'] == 'pass')
                    result['sampled_deformation'] = {
                        'shared_weighted_deform_groups': shared_weighted_groups,
                        'minimum_displacement': min_displacement,
                        'follower': follower_motion, 'driver': driver_motion}
                    result['verification_status'] = 'pass' if follows else 'fail'
                else:
                    follows = False
                    result['verification_status'] = 'pending_motion_samples'
                result.update({
                    'shared_armature_targets': shared_armatures,
                    'deformation_evidence': deformation_evidence,
                    'shared_weighted_deform_groups': shared_weighted_groups})
                if not follows:
                    if relation.get('required', False):
                        message = ('Relación follow_deformation sin evidencia de deformación animada compartida '
                                   'entre {} y {}; declara parameters.frames con el movimiento esperado'
                                   .format(relation['from'], relation['to']))
                        errors.append(message)
                    else:
                        warnings.append('Relación follow_deformation sin evidencia de deformación animada: {} -> {}'.format(
                            relation['from'], relation['to']))
            elif from_object and to_object and relation['type'] == 'contact':
                parameters = relation.get('parameters', {})
                first_object = bpy.context.scene.objects.get(from_object)
                second_object = bpy.context.scene.objects.get(to_object)
                try:
                    if first_object is None or second_object is None:
                        raise ValueError('contact endpoints no existen en la escena')
                    result['surface_contact'] = sample_surface_contact(
                        first_object, second_object, parameters)
                    result['verification_status'] = result['surface_contact']['status']
                except (TypeError, ValueError, RuntimeError) as exc:
                    result['surface_contact'] = {'status': 'fail', 'error': str(exc),
                                                 'penetration_checked': False}
                    result['verification_status'] = 'fail'
                if result['verification_status'] != 'pass':
                    message = 'Relación contact sin contacto superficial dentro de tolerancia: {} -> {}'.format(
                        relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif from_object and to_object and relation['type'] == 'symmetry':
                parameters = relation.get('parameters', {})
                first_object = bpy.context.scene.objects.get(from_object)
                second_object = bpy.context.scene.objects.get(to_object)
                try:
                    if first_object is None or second_object is None:
                        raise ValueError('symmetry endpoints no existen en la escena')
                    result['surface_symmetry'] = sample_surface_symmetry(
                        first_object, second_object, parameters)
                    result['verification_status'] = result['surface_symmetry']['status']
                except (TypeError, ValueError, RuntimeError) as exc:
                    result['surface_symmetry'] = {'status': 'fail', 'error': str(exc)}
                    result['verification_status'] = 'fail'
                if result['verification_status'] != 'pass':
                    message = 'Relación symmetry no coincide con la reflexión del plano declarado: {} -> {}'.format(
                        relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif from_object and to_object and relation['type'] == 'separation':
                parameters = relation.get('parameters', {})
                first_object = bpy.context.scene.objects.get(from_object)
                second_object = bpy.context.scene.objects.get(to_object)
                try:
                    if first_object is None or second_object is None:
                        raise ValueError('separation endpoints no existen en la escena')
                    result['surface_separation'] = sample_surface_separation(
                        first_object, second_object, parameters)
                    result['verification_status'] = result['surface_separation']['status']
                except (TypeError, ValueError, RuntimeError) as exc:
                    result['surface_separation'] = {'status': 'fail', 'error': str(exc)}
                    result['verification_status'] = 'fail'
                if result['verification_status'] != 'pass':
                    message = 'Relación separation no alcanza la distancia mínima certificada: {} -> {}'.format(
                        relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif from_object and to_object and relation['type'] == 'support':
                parameters = relation.get('parameters', {})
                first_object = bpy.context.scene.objects.get(from_object)
                second_object = bpy.context.scene.objects.get(to_object)
                try:
                    if first_object is None or second_object is None:
                        raise ValueError('support endpoints no existen en la escena')
                    result['surface_support'] = sample_surface_support(
                        first_object, second_object, parameters)
                    result['verification_status'] = result['surface_support']['status']
                except (TypeError, ValueError, RuntimeError) as exc:
                    result['surface_support'] = {'status': 'fail', 'error': str(exc)}
                    result['verification_status'] = 'fail'
                if result['verification_status'] != 'pass':
                    message = 'Relación support no cumple plano/contacto declarado: {} -> {}'.format(
                        relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif from_object and to_object and relation['type'] == 'containment':
                parameters = relation.get('parameters', {})
                contained_object = bpy.context.scene.objects.get(from_object)
                container_object = bpy.context.scene.objects.get(to_object)
                try:
                    if contained_object is None or container_object is None:
                        raise ValueError('containment endpoints no existen en la escena')
                    result['surface_containment'] = verify_surface_containment(
                        contained_object, container_object, parameters)
                    result['verification_status'] = result['surface_containment']['status']
                except (TypeError, ValueError, RuntimeError) as exc:
                    result['surface_containment'] = {'status': 'fail', 'error': str(exc)}
                    result['verification_status'] = 'fail'
                if result['verification_status'] != 'pass':
                    message = 'Relación containment no pudo probar inclusión completa: {} dentro de {}'.format(
                        relation['from'], relation['to'])
                    (errors if relation.get('required', False) else warnings).append(message)
            elif relation.get('required', False) and (not from_object or not to_object):
                errors.append('Relación requerida del design_plan sin mapping de endpoints: {} -> {}'.format(
                    relation['from'], relation['to']))
            elif relation.get('required', False) and result['verification_status'] == 'not_implemented':
                errors.append('La relación requerida del design_plan aún no tiene verificador: {} -> {}'.format(
                    relation['from'], relation['to']))
            if result['verification_status'] == 'pass':
                result['gate_status'] = 'pass'
            elif relation.get('required', False):
                result['gate_status'] = 'blocking_failure'
            else:
                result['gate_status'] = 'diagnostic_only'
            relation_results.append(result)
        required_relation_failures = [row for row in relation_results
                                      if row['required'] and row['verification_status'] != 'pass']
        transformed_components = [row for row in component_results
                                  if row.get('transform_status') is not None]
        failed_component_transforms = [row for row in transformed_components
                                       if row.get('transform_status') != 'pass']
        design_plan_check = {
            'status': ('mapped' if all(row['status'] == 'mapped'
                                       for row in component_results) else 'partial_mapping'),
            'component_transforms_status': (
                'not_declared' if not transformed_components else
                'fail' if failed_component_transforms else 'pass'),
            'failed_component_transforms': failed_component_transforms,
            'required_components_status': (
                'fail' if any(row.get('required') and row['status'] != 'mapped'
                              for row in component_results) else 'pass'),
            'required_component_failures': [
                row for row in component_results
                if row.get('required') and row['status'] != 'mapped'],
            'required_relations_status': ('fail' if required_relation_failures else
                                          'pass' if any(row['required'] for row in relation_results)
                                          else 'not_required'),
            'required_relation_failures': required_relation_failures,
            'components': component_results,
            'relations': relation_results,
            'relations_verified': (bool(relation_results) and all(
                row['verification_status'] == 'pass' for row in relation_results)
                if relation_results and all(row['verification_status'] != 'not_implemented'
                                             for row in relation_results)
                else False if relation_results else None),
            'limitation': ('attach comprueba descendencia, align compara anchors, follow_deformation mide deformación '
                           'compartida y contact aproxima distancia entre superficies con muestras/BVH; contact no '
                           'prueba penetración. separation usa una cota inferior conservadora por vértices/arista máxima; '
                           'support evalúa un plano declarado, pero no estabilidad física. symmetry compara '
                           'muestras reflejadas contra superficies evaluadas y puede rechazar diferencias entre '
                           'mallas por el muestreo acotado. containment exige shells únicos cerrados/outward y rayos '
                           'concordantes. hinge/rotate/slide solo verifican transforms observados y eje declarado; '
                           'no crean constraints ni certifican dinámica física. Otras relaciones de mecanismo '
                           'requieren verificadores específicos.')}
    identifiers = set()
    declared_pivots = 0
    pivot_metrics = []
    connection_metrics = []

    for part in parts:
        if not isinstance(part, dict) or not isinstance(part.get('id'), str) or not part['id']:
            errors.append('Cada componente debe tener un id no vacío')
            continue
        identifier = part['id']
        if identifier in identifiers:
            errors.append('Componente duplicado: ' + identifier)
            continue
        identifiers.add(identifier)
        obj = bpy.context.scene.objects.get(identifier)
        if obj is None:
            errors.append('Componente ausente: ' + identifier)
            continue
        pivot_name = part.get('pivot')
        if pivot_name is not None:
            pivot = bpy.context.scene.objects.get(pivot_name)
            if pivot is None:
                errors.append('Pivote ausente: {} ({})'.format(identifier, pivot_name))
            elif pivot.type != 'EMPTY':
                errors.append('El pivote debe ser un Empty: ' + pivot_name)
            elif pivot.parent != obj:
                errors.append('El pivote {} debe ser hijo directo de {}'.format(pivot_name, identifier))
            else:
                declared_pivots += 1
                local_position = pivot.matrix_local.translation.copy()
                local_axis = pivot.matrix_local.to_3x3() @ Vector((0, 0, 1))
                axis_length = local_axis.length
                if axis_length > 1e-12:
                    local_axis.normalize()
                metric = {'part': identifier, 'pivot': pivot_name,
                          'position_local': [float(value) for value in local_position],
                          'axis_z_local': [float(value) for value in local_axis]}
                expected = part.get('pivot_validation', {})
                if 'position_local' in expected:
                    delta = (local_position - Vector(expected['position_local'])).length
                    metric['position_error'] = float(delta)
                    if delta > expected.get('position_tolerance', 0.001):
                        errors.append('Posición del pivote {} fuera de tolerancia: {:.6g} > {:.6g}'.format(
                            pivot_name, delta, expected.get('position_tolerance', 0.001)))
                if 'axis_local' in expected:
                    if axis_length <= 1e-12:
                        errors.append('Eje local +Z inválido en pivote: ' + pivot_name)
                    else:
                        expected_axis = Vector(expected['axis_local']).normalized()
                        cosine = max(-1.0, min(1.0, local_axis.dot(expected_axis)))
                        angle = math.degrees(math.acos(cosine))
                        metric['axis_error_degrees'] = float(angle)
                        tolerance = expected.get('axis_tolerance_degrees', 1.0)
                        if angle > tolerance:
                            errors.append('Eje local +Z del pivote {} fuera de tolerancia: {:.6g}° > {:.6g}°'.format(
                                pivot_name, angle, tolerance))
                pivot_metrics.append(metric)
        connection_check = part.get('connection_validation')
        if connection_check is not None:
            anchor_name = connection_check.get('anchor')
            target_name = connection_check.get('target')
            connection_anchor = bpy.context.scene.objects.get(anchor_name)
            target_anchor = bpy.context.scene.objects.get(target_name)
            if connection_anchor is None or connection_anchor.type != 'EMPTY':
                errors.append('Anclaje de conexión ausente o no Empty: {} ({})'.format(identifier, anchor_name))
            elif not any(parent == obj for parent in _parent_chain(connection_anchor)):
                errors.append('El anclaje {} debe pertenecer a la jerarquía de {}'.format(anchor_name, identifier))
            if target_anchor is None or target_anchor.type != 'EMPTY':
                errors.append('Destino de conexión ausente o no Empty: {} ({})'.format(identifier, target_name))
            if (connection_anchor is not None and connection_anchor.type == 'EMPTY' and
                    target_anchor is not None and target_anchor.type == 'EMPTY' and
                    any(parent == obj for parent in _parent_chain(connection_anchor))):
                position_error = (connection_anchor.matrix_world.translation -
                                  target_anchor.matrix_world.translation).length
                orientation_error = math.degrees(connection_anchor.matrix_world.to_quaternion().rotation_difference(
                    target_anchor.matrix_world.to_quaternion()).angle)
                position_tolerance = connection_check.get('position_tolerance', 0.001)
                orientation_tolerance = connection_check.get('orientation_tolerance_degrees', 1.0)
                connection_metrics.append({
                    'part': identifier, 'anchor': anchor_name, 'target': target_name,
                    'position_error': float(position_error),
                    'orientation_error_degrees': float(orientation_error),
                    'position_tolerance': position_tolerance,
                    'orientation_tolerance_degrees': orientation_tolerance})
                if position_error > position_tolerance:
                    errors.append('Conexión {} → {} fuera de tolerancia de posición: {:.6g} > {:.6g}'.format(
                        anchor_name, target_name, position_error, position_tolerance))
                if orientation_error > orientation_tolerance:
                    errors.append('Conexión {} → {} fuera de tolerancia de orientación: {:.6g}° > {:.6g}°'.format(
                        anchor_name, target_name, orientation_error, orientation_tolerance))
        if 'parent' in part and part['parent'] is None and part.get('role') == 'root':
            if obj.parent is not None:
                errors.append('El componente raíz tiene parent sin root_container explícito: ' + identifier)
        elif 'parent' in part:
            expected = part['parent']
            if not isinstance(expected, str) or not expected:
                errors.append('Parent inválido: ' + identifier)
            elif obj.parent is None or obj.parent.name != expected:
                errors.append('Jerarquía incorrecta: ' + identifier + ' requiere parent ' + expected)
        elif part.get('role') == 'root':
            wrapper_name = part.get('root_container')
            if wrapper_name is not None:
                wrapper = bpy.context.scene.objects.get(wrapper_name)
                if (wrapper is None or wrapper.type != 'EMPTY' or obj.parent != wrapper or
                        wrapper.parent is not None):
                    errors.append('El root_container debe ser un Empty superior que contenga el root: ' + identifier)
            elif obj.parent is not None:
                errors.append('El componente raíz tiene parent sin root_container explícito: ' + identifier)
    topology_by_name = {item['object']: item for item in mesh_topology}
    topology_policies = {
        part['id']: part.get('topology_validation', {})
        for part in (manifest_parts or parts) if isinstance(part, dict) and
        isinstance(part.get('topology_validation'), dict)}
    for obj in bpy.context.scene.objects:
        surface_policy = obj.get('surface_policy')
        if surface_policy in ('solid', 'open'):
            topology_policies[obj.name] = {'surface_policy': surface_policy}
        encoded_policies = obj.get('source_topology_policies')
        if isinstance(encoded_policies, str):
            try:
                for object_name, policy in json.loads(encoded_policies).items():
                    if policy in ('solid', 'open'):
                        topology_policies[object_name] = {'surface_policy': policy}
            except (ValueError, AttributeError):
                errors.append('source_topology_policies inválido en ' + obj.name)
    part_ids = {part.get('id') for part in manifest_parts if isinstance(part, dict)}
    declared_closed_meshes = set()
    declared_open_meshes = set()
    resolved_topology_policies = {}
    for metric in mesh_topology:
        mesh_object = bpy.context.scene.objects.get(metric['object'])
        current = mesh_object
        policy = {}
        visited_ancestors = set()
        while current is not None and current.as_pointer() not in visited_ancestors:
            visited_ancestors.add(current.as_pointer())
            candidate = topology_policies.get(current.name)
            if isinstance(candidate, dict) and candidate.get('surface_policy') in ('solid', 'open'):
                policy = candidate
                break
            current = current.parent
        if not policy:
            semantic = mesh_object.get('component') if mesh_object else None
            if isinstance(semantic, str):
                policy = topology_policies.get(semantic, {})
        if not policy and mesh_object is not None:
            for ancestor in _parent_chain(mesh_object):
                semantic = ancestor.get('scene_role') or ancestor.get('component_role')
                if semantic == 'tree' or semantic == 'duck' or semantic == 'flower_patch':
                    policy = {'surface_policy': 'solid'}
                    break
        if policy.get('surface_policy') == 'solid':
            declared_closed_meshes.add(metric['object'])
        elif policy.get('surface_policy') == 'open':
            declared_open_meshes.add(metric['object'])
        resolved_topology_policies[metric['object']] = policy
        metric['surface_policy'] = (
            'solid' if metric['object'] in declared_closed_meshes else
            'open' if metric['object'] in declared_open_meshes else 'unclassified')
        # A generated component row is useful hierarchy metadata, but it is not
        # an explicit topology declaration. Keep legacy/procedural assets
        # diagnosable while requiring a policy once the author maps the mesh in
        # asset.json; built-in generators annotate closed solids automatically.
        diagnostic = missing_surface_policy_diagnostic(
            metadata.get('target'), metric['object'], metric['surface_policy'], part_ids)
        if diagnostic:
            diagnostics.append(diagnostic)
            if diagnostic['severity'] == 'error':
                errors.append('La malla Roblox requiere topology_validation.surface_policy solid/open: ' +
                              metric['object'])
            else:
                warnings.append('Superficie Roblox sin clasificar: {}; falta mapping explícito de topología.'.format(
                    metric['object']))
        for shell_index, shell in enumerate(metric.get('shells', [])):
            orientation = shell.get('orientation')
            if (orientation not in ('inward', 'near_zero_volume', 'indeterminate') or
                    metric['object'] in declared_open_meshes):
                continue
            blocking = metric['object'] in declared_closed_meshes
            code = {'inward': 'MESH_SHELL_INWARD',
                    'near_zero_volume': 'MESH_SHELL_ZERO_VOLUME',
                    'indeterminate': 'MESH_SHELL_ORIENTATION_INDETERMINATE'}[orientation]
            diagnostic = {'code': code, 'severity': 'error' if blocking else 'warning',
                          'object': metric['object'], 'shell_index': shell_index,
                          'orientation': orientation,
                          'policy': ('declared_solid_component' if blocking else
                                     'declared_open_surface' if metric['object'] in declared_open_meshes else
                                     'unclassified_surface'),
                          'suggestion': ('Corregir winding/volumen del shell sólido declarado.'
                                         if blocking else
                                         'Revisar la orientación; usa surface_policy=open para documentar una superficie intencionalmente abierta, o solid si debe cerrar.')}
            diagnostics.append(diagnostic)
            if not blocking:
                warnings.append('{}: shell {} con orientación {} (política {}).'.format(
                    metric['object'], shell_index, orientation, metric['surface_policy']))
    collision_mesh_names = metadata.get('collision_meshes', [])
    if (not isinstance(collision_mesh_names, list) or
            any(not isinstance(item, str) or not item.strip() for item in collision_mesh_names) or
            len(set(collision_mesh_names)) != len(collision_mesh_names)):
        errors.append('collision_meshes debe ser una lista de nombres únicos no vacíos')
        diagnostics.append({'code': 'COLLIDER_DECLARATION_INVALID', 'severity': 'error',
                            'suggestion': 'Corregir la lista collision_meshes en asset.json.'})
        collision_mesh_names = []
    for collider_name in collision_mesh_names:
        collider_topology = topology_by_name.get(collider_name)
        if collider_topology is None:
            errors.append('Collider declarado no corresponde a una malla generada: ' + collider_name)
            diagnostics.append({'code': 'COLLIDER_MESH_MISSING', 'severity': 'error',
                                'object': collider_name,
                                'suggestion': 'Generar la malla collider o corregir el id declarado.'})
        elif (collider_topology['boundary_edges'] or collider_topology['nonmanifold_edges'] or
              collider_topology['wire_edges'] or collider_topology['loose_vertices']):
            errors.append('Collider declarado no es una superficie cerrada manifold: ' + collider_name)
            diagnostics.append({'code': 'COLLIDER_NOT_CLOSED_MANIFOLD', 'severity': 'error',
                                'object': collider_name,
                                'boundary_edges': collider_topology['boundary_edges'],
                                'nonmanifold_edges': collider_topology['nonmanifold_edges'],
                                'wire_edges': collider_topology['wire_edges'],
                                'loose_vertices': collider_topology['loose_vertices'],
                                'suggestion': 'Cerrar/simplificar la geometría o usar primitives compuestas.'})
        elif (not collider_topology.get('shells') or
              any(not shell['surface_closed'] or shell['orientation'] != 'outward'
                  for shell in collider_topology['shells'])):
            errors.append('Collider declarado requiere shells cerrados con volumen y orientación outward: ' +
                          collider_name)
            diagnostics.append({'code': 'COLLIDER_SHELL_VOLUME_ORIENTATION_INVALID', 'severity': 'error',
                                'object': collider_name,
                                'shells': collider_topology.get('shells', []),
                                'suggestion': 'Revisar volumen y winding de cada shell o usar primitives compuestas.'})
    for part in parts:
        expected = part.get('topology_validation')
        if not expected:
            continue
        requires_solid = (expected.get('closed') is True or
                          expected.get('surface_policy') == 'solid')
        component_obj = bpy.context.scene.objects.get(part['id'])
        metric = topology_by_name.get(part['id'])
        if metric is None and component_obj is not None and component_obj.type == 'EMPTY':
            descendants = [row for row in mesh_topology
                           if (bpy.context.scene.objects.get(row['object']) is not None and
                               any(parent == component_obj for parent in
                                   _parent_chain(bpy.context.scene.objects[row['object']]))) ]
            if descendants:
                continue
        if metric is None:
            errors.append('No hay topología de malla para ' + part['id'])
            continue
        if requires_solid and (metric['boundary_edges'] or metric['nonmanifold_edges'] or
                                       metric['wire_edges'] or metric['loose_vertices'] or
                                       metric.get('degenerate_triangles', 0) or
                                       metric.get('nonfinite_triangles', 0)):
            errors.append('Superficie no cerrada o no manifold: ' + part['id'])
        if requires_solid and (not metric['shells'] or
                any(not shell['surface_closed'] or shell['orientation'] != 'outward'
                    for shell in metric['shells'])):
            errors.append('Orientación o volumen inválido en sólido declarado: ' + part['id'])
        if metric['connected_components'] > expected.get('max_components', metric['connected_components']):
            errors.append('Demasiados componentes en ' + part['id'])
            diagnostics.append({'code': 'MESH_COMPONENTS_EXCEEDED', 'severity': 'error',
                                'object': part['id'], 'metric': 'connected_components',
                                'observed': metric['connected_components'],
                                'limit': expected['max_components'],
                                'policy': 'declared_component_threshold',
                                'suggestion': 'Unir o separar semánticamente las islas según el componente esperado.'})
    for key, count in (('max_triangles', triangles), ('max_vertices', export_vertices), ('max_objects', len(meshes))):
        budget = metadata.get(key)
        if budget is not None:
            if isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0:
                errors.append('{} debe ser un entero positivo'.format(key))
            elif count > budget:
                errors.append('Presupuesto {} excedido: {} > {}'.format(key, count, budget))
                diagnostics.append({'code': 'ASSET_BUDGET_EXCEEDED', 'severity': 'error',
                                    'metric': key, 'observed': count, 'limit': budget,
                                    'scope': 'asset', 'category': metadata.get('category'),
                                    'suggestion': 'Reducir geometría o ajustar explícitamente el preset del destino.'})
    mesh_part_budget = metadata.get('max_mesh_parts')
    mesh_part_proxy = {
        'configured_limit': mesh_part_budget,
        'observed_blender_mesh_objects': len(meshes),
        'count_basis': 'blender_mesh_objects_proxy',
        'status': 'not_configured',
        'verification': ('pending_glb_and_studio_import'
                         if metadata.get('target') == 'roblox' else 'not_applicable'),
    }
    if mesh_part_budget is not None:
        if (isinstance(mesh_part_budget, bool) or not isinstance(mesh_part_budget, int) or
                mesh_part_budget <= 0):
            errors.append('max_mesh_parts debe ser un entero positivo')
            mesh_part_proxy['status'] = 'invalid_configuration'
            diagnostics.append({'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
                                'metric': 'max_mesh_parts', 'configured': mesh_part_budget,
                                'count_basis': mesh_part_proxy['count_basis'],
                                'suggestion': 'Configurar max_mesh_parts como entero positivo.'})
        else:
            exceeded = len(meshes) > mesh_part_budget
            mesh_part_proxy['status'] = (
                ('proxy_exceeds_budget_pending_glb_and_studio'
                 if metadata.get('target') == 'roblox' else 'proxy_exceeds_budget')
                if exceeded else
                ('proxy_within_budget_pending_glb_and_studio'
                 if metadata.get('target') == 'roblox' else 'proxy_within_budget_not_applicable'))
            if exceeded:
                diagnostic = {
                    'code': 'PROJECT_MESHPART_PROXY_OVER_BUDGET',
                    'severity': 'warning' if metadata.get('target') == 'roblox' else 'error',
                    'metric': 'blender_mesh_objects', 'observed': len(meshes),
                    'limit': mesh_part_budget, 'scope': 'project_profile',
                    'policy': 'blender_mesh_objects_proxy_pending_glb_studio_import',
                    'suggestion': 'Reducir mallas exportables o revisar el presupuesto; confirma el conteo en GLB y Studio.',
                }
                diagnostics.append(diagnostic)
                warnings.append('El proxy Blender de MeshParts excede el presupuesto: {} > {}; '
                                'el conteo de importación aún requiere GLB/Studio.'.format(
                                    len(meshes), mesh_part_budget))
                if metadata.get('target') != 'roblox':
                    errors.append('Presupuesto max_mesh_parts excedido por proxy Blender: {} > {}'.format(
                        len(meshes), mesh_part_budget))
    # Project per-mesh limits apply to all targets; Roblox's platform ceiling
    # additionally caps them and cannot be relaxed by a project override.
    configured_per_mesh_limit = metadata.get('max_triangles_per_mesh')
    platform_per_mesh_limit = 20000 if metadata.get('target') == 'roblox' else None
    per_mesh_limit = configured_per_mesh_limit
    if configured_per_mesh_limit is not None:
        if (isinstance(configured_per_mesh_limit, bool) or
                not isinstance(configured_per_mesh_limit, int) or configured_per_mesh_limit <= 0):
            errors.append('max_triangles_per_mesh debe ser un entero positivo')
        else:
            per_mesh_limit = configured_per_mesh_limit
    if platform_per_mesh_limit is not None:
        per_mesh_limit = (min(per_mesh_limit, platform_per_mesh_limit)
                          if per_mesh_limit is not None else platform_per_mesh_limit)
    if per_mesh_limit is not None:
        for metric in mesh_topology:
            if metric['triangles'] > per_mesh_limit:
                code = ('ROBLOX_MESH_TRIANGLE_LIMIT'
                        if metadata.get('target') == 'roblox' and per_mesh_limit == 20000
                        else 'MESH_TRIANGLE_BUDGET_EXCEEDED')
                diagnostics.append({'code': code, 'severity': 'error',
                                    'object': metric['object'],
                                    'observed': metric['triangles'], 'limit': per_mesh_limit,
                                    'policy': ('roblox_general_mesh' if code == 'ROBLOX_MESH_TRIANGLE_LIMIT'
                                               else 'project_profile_per_mesh_budget'),
                                    'suggestion': 'Reducir o dividir la malla y validar las piezas resultantes.'})
                errors.append('Límite de triángulos por malla excedido: {}: {} > {}'.format(
                    metric['object'], metric['triangles'], per_mesh_limit))
    for metric in mesh_topology:
        for field, code in (('boundary_edges', 'MESH_BOUNDARY_EDGES'),
                            ('nonmanifold_edges', 'MESH_NONMANIFOLD_EDGES'),
                            ('wire_edges', 'MESH_WIRE_EDGES'),
                            ('loose_vertices', 'MESH_LOOSE_VERTICES'),
                            ('inconsistent_winding_edges', 'MESH_INCONSISTENT_WINDING'),
                            ('degenerate_triangles', 'MESH_DEGENERATE_TRIANGLES'),
                            ('nonfinite_triangles', 'MESH_NONFINITE_TRIANGLES')):
            value = metric.get(field, 0)
            if value:
                policy = resolved_topology_policies.get(metric['object'], {})
                threshold_key = 'max_' + field
                threshold = policy.get(threshold_key)
                requires_solid = (policy.get('closed') is True or
                                  policy.get('surface_policy') == 'solid')
                closed_violation = requires_solid and field in {
                    'boundary_edges', 'nonmanifold_edges', 'wire_edges', 'loose_vertices',
                    'inconsistent_winding_edges', 'degenerate_triangles', 'nonfinite_triangles'}
                threshold_violation = threshold is not None and value > threshold
                blocking = closed_violation or threshold_violation
                effective_limit = 0 if closed_violation else threshold
                diagnostic_policy = ('declared_open_surface' if
                                     metric['object'] in declared_open_meshes and
                                     field == 'boundary_edges' and not blocking else
                                     'declared_solid_component' if closed_violation else
                                     'declared_component_threshold' if threshold_violation else
                                     'unclassified_surface')
                diagnostics.append({'code': ('MESH_TOPOLOGY_THRESHOLD_EXCEEDED'
                                             if blocking else code),
                                    'severity': ('error' if blocking else
                                                 'info' if metric['object'] in declared_open_meshes and
                                                 field == 'boundary_edges' else 'warning'),
                                    'object': metric['object'], 'metric': field,
                                    'observed': value,
                                    **({'limit': effective_limit} if blocking else {}),
                                    'policy': diagnostic_policy,
                                    'suggestion': 'Declarar superficie abierta intencional o corregir la topología.'})
                if blocking:
                    errors.append('{} excede la política topológica de {}: {} > {}'.format(
                        field, metric['object'], value, effective_limit))
    if not vertices or not triangles:
        errors.append('No hay geometría triangulable')
    if nonfinite:
        errors.append('Hay coordenadas no finitas')
    if degenerate:
        errors.append('Hay triángulos degenerados en coordenadas globales')
    for missing in missing_textures:
        errors.append('Imagen de textura ausente: {} ({})'.format(missing['image'], missing['path']))
    animation_report = None
    animation = metadata.get('animation_check')
    if animation:
        from animation_validation import inspect_loop
        missing = [name for name in animation['objects'] if bpy.data.objects.get(name) is None]
        if missing:
            errors.append('Objetos de animación ausentes: ' + ', '.join(missing))
        else:
            animation_report = inspect_loop([bpy.data.objects[name] for name in animation['objects']],
                animation['start'], animation['end'], samples=animation.get('samples', 9),
                position_tolerance=animation.get('position_tolerance', 0.001),
                angle_tolerance=animation.get('angle_tolerance', 0.01),
                scale_tolerance=animation.get('scale_tolerance', 0.001))
            if animation.get('require_closed', True) and not animation_report['loop_closed']:
                errors.append('La animación no cierra dentro de las tolerancias')
            for item in animation_report['objects']:
                if item['max_rotation_radians'] < animation.get('min_rotation', 0):
                    errors.append('Rotación insuficiente en ' + item['object'])
                if item['max_translation'] < animation.get('min_translation', 0):
                    errors.append('Traslación insuficiente en ' + item['object'])
    deformation_report = None
    deformation = metadata.get('deformation_check')
    if deformation:
        from animation_validation import inspect_deformation
        obj = bpy.data.objects.get(deformation['object'])
        if obj is None or obj.type != 'MESH':
            errors.append('Malla de deformación ausente: ' + deformation['object'])
        else:
            try:
                deformation_report = inspect_deformation(obj, deformation['start'], deformation['end'],
                    samples=deformation.get('samples', 9), tolerance=deformation.get('tolerance', 0.001))
                if deformation.get('require_closed', True) and not deformation_report['loop_closed']:
                    errors.append('La deformación no cierra dentro de la tolerancia')
                if deformation_report['max_displacement'] < deformation.get('min_displacement', 0):
                    errors.append('Deformación insuficiente en ' + obj.name)
            except ValueError as exc:
                errors.append('Validación de deformación: ' + str(exc))
    motion_report = None
    motion = metadata.get('motion_check')
    if motion:
        from animation_validation import inspect_motion
        joints = [bpy.data.objects.get(name) for name in motion['joints']]
        anchors = [(bpy.data.objects.get(pair[0]), bpy.data.objects.get(pair[1]))
                   for pair in motion.get('anchor_pairs', [])]
        contacts = []
        for contact in motion.get('contacts', []):
            obj = bpy.data.objects.get(contact['object'])
            if obj is not None:
                resolved_contact = {**contact, 'object': obj}
                point_scale = resolved_contact.pop('surface_point_scale', None)
                if point_scale is not None:
                    parameters = metadata.get('parameters', {})
                    parameter = point_scale['parameter']
                    resolved_contact['surface_point'] = [
                        component * parameters[parameter] / point_scale['reference_value']
                        for component in contact['surface_point']]
                contacts.append(resolved_contact)
        if (any(item is None for item in joints) or
                any(first is None or second is None for first, second in anchors) or
                len(contacts) != len(motion.get('contacts', []))):
            errors.append('motion_check refiere objetos ausentes')
        else:
            try:
                motion_report = inspect_motion(
                    joints, motion['frames'], expected_motion=motion.get('expected_motion', 0),
                    max_vertices=motion.get('max_vertices', 50000), anchor_pairs=anchors,
                    anchor_tolerance=motion.get('anchor_tolerance', 0.01), contacts=contacts,
                    expected_rotation=motion.get('expected_rotation', 0),
                    require_all_joints_move=motion.get('require_all_joints_move', False),
                    joint_space=motion.get('joint_space', 'local'))
                if motion_report['status'] != 'pass':
                    errors.extend('Movimiento: ' + error for error in motion_report['errors'])
            except ValueError as exc:
                errors.append('Validación de movimiento: ' + str(exc))
    motion_clearance_report = None
    motion_clearance = metadata.get('motion_clearance_check')
    if motion_clearance:
        from animation_validation import inspect_motion_clearance
        preview_clips = {clip.get('id'): clip
                         for clip in metadata.get('motion_preview', {}).get('clips', [])
                         if isinstance(clip, dict)}
        missing_clips = sorted(set(motion_clearance['clips']) - set(preview_clips))
        if missing_clips:
            errors.append('motion_clearance_check refiere clips de preview ausentes: ' +
                          ', '.join(missing_clips))
        else:
            try:
                motion_clearance_report = inspect_motion_clearance(
                    [preview_clips[clip_id] for clip_id in motion_clearance['clips']],
                    motion_clearance['pairs'],
                    samples=motion_clearance.get('samples', 17),
                    allowed_triangle_pairs=motion_clearance.get('allowed_triangle_pairs', 0))
                if motion_clearance_report['status'] != 'pass':
                    errors.extend('Clearance animado: {} {} frame {}'.format(
                        item['clip'], item['pair'], item['frame'])
                        for item in motion_clearance_report['intersection_failures'])
            except ValueError as exc:
                errors.append('Validación de clearance animado: ' + str(exc))
    skinning_report = None
    skinning = metadata.get('skinning_check')
    if skinning:
        from rigging import validate_skinning
        skin_mesh = bpy.data.objects.get(skinning['mesh'])
        armature = bpy.data.objects.get(skinning['armature'])
        if skin_mesh is None or skin_mesh.type != 'MESH':
            errors.append('Malla de skinning ausente o inválida: ' + skinning['mesh'])
        if armature is None or armature.type != 'ARMATURE':
            errors.append('Armature de skinning ausente o inválido: ' + skinning['armature'])
        if skin_mesh is not None and skin_mesh.type == 'MESH' and armature is not None and armature.type == 'ARMATURE':
            skinning_report = validate_skinning(skin_mesh, armature,
                max_influences=skinning.get('max_influences', 4),
                tolerance=skinning.get('tolerance', 1e-4),
                allowed_auxiliary_groups=skinning.get('allowed_auxiliary_groups'))
            if metadata.get('target') == 'roblox':
                root_bones = [bone for bone in armature.data.bones if bone.parent is None]
                root = root_bones[0] if len(root_bones) == 1 else None
                root_group = (skin_mesh.vertex_groups.get(root.name) if root else None)
                root_vertices = set()
                if root_group is not None:
                    for vertex in skin_mesh.data.vertices:
                        if any(assignment.group == root_group.index and
                               assignment.weight > skinning.get('tolerance', 1e-4)
                               for assignment in vertex.groups):
                            root_vertices.add(vertex.index)
                root_position = ([float(value) for value in root.head_local]
                                 if root else None)
                root_position_error = (root.head_local.length if root else None)
                root_check = {
                    'status': ('pass' if root is not None and not root.use_deform and
                               root_position_error <= 1e-4 and not root_vertices else 'fail'),
                    'root_count': len(root_bones),
                    'name': root.name if root else None,
                    'deform': root.use_deform if root else None,
                    'head_local': root_position,
                    'origin_error': float(root_position_error) if root else None,
                    'origin_tolerance': 1e-4,
                    'weighted_vertices': len(root_vertices),
                    'verification': 'blender_armature_and_vertex_groups'}
                skinning_report['roblox_root_check'] = root_check
                if root_check['status'] != 'pass':
                    skinning_report['status'] = 'fail'
                    skinning_report['errors'].append(
                        'El rig Roblox requiere un root único, no deformable, en origen y sin pesos')
                    errors.append('El root del skinning no cumple el contrato Roblox')
            regional_required = bool(skinning.get('require_region_validation', False))
            regional_evidence = skinning_report.get('region_validation', {})
            if regional_required and regional_evidence.get('status') != 'pass':
                skinning_report['status'] = 'fail'
                skinning_report['errors'].append(
                    'La validación regional de influencias es requerida y no pasó')
            if skinning_report['status'] != 'pass':
                errors.extend('Skinning {}: {}'.format(skinning['mesh'], error)
                              for error in skinning_report['errors'])
            pose_check = skinning.get('pose_check')
            if pose_check:
                from animation_validation import inspect_rigged_deformation
                try:
                    pose_report = inspect_rigged_deformation(
                        skin_mesh, armature, pose_check['frames'],
                        max_vertices=pose_check.get('max_vertices', 100000),
                        min_edge_ratio=pose_check.get('min_edge_ratio', 0.05),
                        max_edge_ratio=pose_check.get('max_edge_ratio', 4.0),
                        max_displacement_ratio=pose_check.get('max_displacement_ratio', 4.0),
                        min_triangle_area=pose_check.get('min_triangle_area', 1e-10))
                except ValueError as exc:
                    pose_report = {'status': 'fail', 'errors': [str(exc)]}
                skinning_report['pose_check'] = pose_report
                if pose_report['status'] != 'pass':
                    errors.extend('Pose {}: {}'.format(skinning['mesh'], error)
                                  for error in pose_report['errors'])
    armature_objects = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
    blender_bone_count = sum(len(obj.data.bones) for obj in armature_objects)
    configured_bones = metadata.get('max_bones')
    bone_budget_check = {
        'configured_limit': configured_bones,
        'observed_blender_bones': blender_bone_count,
        'armatures': [{'object': obj.name, 'bones': len(obj.data.bones)}
                      for obj in armature_objects],
        'count_basis': 'sum_armature_object_bone_datablocks_pre_export',
        'status': 'not_configured' if configured_bones is None else 'within_budget',
        'verification': 'blender_source_preflight;glb_inspection_is_authoritative_for_export',
    }
    if configured_bones is not None:
        if (isinstance(configured_bones, bool) or not isinstance(configured_bones, int) or
                configured_bones <= 0):
            bone_budget_check['status'] = 'invalid_configuration'
            errors.append('max_bones debe ser un entero positivo')
            diagnostics.append({'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
                                'metric': 'max_bones', 'configured': configured_bones})
        elif blender_bone_count > configured_bones:
            bone_budget_check['status'] = 'source_estimate_exceeds_budget'
            warnings.append('El conteo fuente de huesos Blender supera max_bones; el conteo GLB decidirá el presupuesto exportado.')
            diagnostics.append({'code': 'PROJECT_BONE_SOURCE_ESTIMATE_OVER_BUDGET', 'severity': 'warning',
                                'metric': 'blender_bone_count', 'observed': blender_bone_count,
                                'limit': configured_bones, 'scope': 'project_profile',
                                'count_basis': bone_budget_check['count_basis'],
                                'policy': 'diagnostic_only_glb_joint_nodes_are_authoritative'})
    geometry_generation_reports = []
    from organic import mesh_geometry_sha256
    for obj in meshes:
        raw_geometry_report = obj.get('voxel_union_report')
        if raw_geometry_report is None:
            continue
        try:
            geometry_report = json.loads(raw_geometry_report)
        except (TypeError, json.JSONDecodeError) as exc:
            errors.append('Reporte voxel_union inválido en {}: {}'.format(obj.name, exc))
            diagnostics.append({'code': 'GEOMETRY_GENERATION_REPORT_INVALID',
                                'severity': 'error', 'object': obj.name,
                                'message': str(exc)})
            continue
        if not isinstance(geometry_report, dict):
            errors.append('Reporte voxel_union debe ser objeto JSON en ' + obj.name)
            diagnostics.append({'code': 'GEOMETRY_GENERATION_REPORT_INVALID',
                                'severity': 'error', 'object': obj.name,
                                'message': 'El reporte debe ser objeto JSON'})
            continue
        output_metrics = geometry_report.get('output')
        current_geometry_sha256 = mesh_geometry_sha256(obj.data)
        current_world_matrix = [float(value) for row in obj.matrix_world for value in row]
        if (geometry_report.get('status') != 'pass' or
                not isinstance(output_metrics, dict) or
                output_metrics.get('vertices') != len(obj.data.vertices) or
                output_metrics.get('faces') != len(obj.data.polygons) or
                output_metrics.get('geometry_sha256') != current_geometry_sha256 or
                output_metrics.get('object_world_matrix') != current_world_matrix):
            errors.append('El reporte voxel_union contradice la malla actual: ' + obj.name)
            diagnostics.append({'code': 'GEOMETRY_GENERATION_REPORT_STALE',
                                'severity': 'error', 'object': obj.name,
                                'report_status': geometry_report.get('status'),
                                'reported_vertices': (output_metrics.get('vertices')
                                                      if isinstance(output_metrics, dict) else None),
                                'observed_vertices': len(obj.data.vertices),
                                'reported_faces': (output_metrics.get('faces')
                                                   if isinstance(output_metrics, dict) else None),
                                'observed_faces': len(obj.data.polygons),
                                'reported_geometry_sha256': (output_metrics.get('geometry_sha256')
                                                              if isinstance(output_metrics, dict) else None),
                                'observed_geometry_sha256': current_geometry_sha256,
                                'reported_world_matrix': (output_metrics.get('object_world_matrix')
                                                          if isinstance(output_metrics, dict) else None),
                                'observed_world_matrix': current_world_matrix})
        geometry_generation_reports.append({
            'object': obj.name,
            'report': geometry_report,
            'current_mesh': {'vertices': len(obj.data.vertices),
                             'faces': len(obj.data.polygons),
                             'geometry_sha256': current_geometry_sha256,
                             'object_world_matrix': current_world_matrix},
        })
    report = {'status': 'pass' if not errors else 'fail', 'target': metadata.get('target', 'custom'), 'category': metadata.get('category'), 'subprofile': metadata.get('subprofile'), 'budget_basis': metadata.get('target_budget_basis', 'asset_metadata'), 'budgets': {key: metadata[key] for key in ('max_triangles', 'max_vertices', 'max_objects', 'max_mesh_parts', 'max_bones', 'max_triangles_per_mesh') if key in metadata}, 'bone_budget_check': bone_budget_check, 'mesh_part_budget_proxy': mesh_part_proxy, 'objects': len(meshes), 'materials': len(material_names), 'material_validation': material_validation, 'textures': textures, 'missing_textures': missing_textures, 'scene_objects': len(bpy.context.scene.objects), 'declared_parts': len(manifest_parts), 'generated_parts': len(generated_parts), 'validated_parts': len(parts), 'component_graph': [{'id': part.get('id'), 'parent': part.get('parent'), 'role': part.get('role')} for part in parts if isinstance(part, dict)], 'declared_pivots': declared_pivots, 'pivot_metrics': pivot_metrics, 'connection_metrics': connection_metrics, 'clearance_checks': clearance_checks if metadata else [], 'animation_check': animation_report, 'motion_check': motion_report, 'motion_clearance_check': motion_clearance_report, 'deformation_check': deformation_report, 'skinning_check': skinning_report, 'errors': errors, 'vertices': vertices, 'export_vertex_estimate': export_vertices, 'triangles': triangles, 'dimensions': dimensions_physical, 'dimension_check': dimension_check, 'nonfinite_vertices': nonfinite, 'degenerate_triangles': degenerate, 'topology': topology, 'mesh_topology': mesh_topology, 'aabb_overlap_candidates': aabb_overlaps, 'surface_intersection_candidates': surface_intersections, 'volume_containment_candidates': volume_containment, 'warnings': warnings, 'visual_review': 'not assessed', 'limitations': ['El conteo export_vertex_estimate aproxima splits por UV, normales, materiales y colores; GLB post-export es autoritativo', 'El conteo Blender de MeshParts es solo proxy; GLB y la importación Studio verifican cardinalidad', 'La topología solo bloquea según las políticas declaradas por componente; sin ellas, bordes abiertos y otros defectos son diagnósticos', 'Los candidatos AABB pueden ser falsos positivos; BVH informa cruces de superficie y el muestreo de rayos detecta contención completa entre mallas de un único shell cerrado, outward y sin cruces. La contención parcial, cavidades, shells múltiples y contactos coplanares degenerados pueden quedar sin clasificar', 'clearance_regions usa AABB conservadora: puede rechazar falsos positivos en mallas rotadas o cóncavas; declara check_objects como candidatos relevantes y deja margen de tolerancia geométrica', 'motion_clearance_check muestrea intersecciones de superficie BVH en los frames elegidos; no calcula colisión continua entre samples ni simula tolerancias físicas del motor', 'Los componentes automáticos aplican solo a fuentes generadas cuyo callable devuelve (objeto_raíz, lista_de_objetos); el manifest parts manual prevalece', 'UV sin área se reportan por malla pero no fallan; la necesidad de UV depende del flujo de material/destino', 'La inspección de mapas solo reconoce conexiones directas de Image Texture a sockets Principled; no hornea mapas, resuelve UV indirectas, evalúa nodos arbitrarios ni comprueba texel density o atlas', 'Las comprobaciones declaradas de pivote y conexión miden geometría; no prueban simulación de juntas ni requisitos específicos del destino']}
    report['geometry_generation_reports'] = geometry_generation_reports
    if design_plan_check is not None:
        report['design_plan_check'] = design_plan_check
    scene_instances = []
    scene_instance_unit_scale = float(metadata.get('unit_scale_m', 1.0))
    for obj in bpy.context.scene.objects:
        source_asset = obj.get('source_asset')
        if not isinstance(source_asset, str):
            continue
        scene_instances.append({
            'id': obj.get('scene_instance_id', obj.name),
            'asset': source_asset,
            'role': obj.get('scene_instance_role', 'prop'),
            'approval': obj.get('source_approval', 'unknown'),
            'location_m': [float(value) * scene_instance_unit_scale
                           for value in obj.location],
            'rotation_rad': [float(value) for value in obj.rotation_euler],
            'scale': float(obj.scale[0]),
            'parent_instance': (obj.parent.get('scene_instance_id')
                                if obj.parent is not None else None),
            'objects': int(obj.get('appended_object_count', 0)),
        })
    scene_instances.sort(key=lambda item: (item['asset'], item['id']))
    report['scene_instances'] = scene_instances
    if scene_instances:
        declared_instances = metadata.get('scene_instances', [])
        observed_counts = {}
        for instance in scene_instances:
            observed_counts[instance['asset']] = observed_counts.get(instance['asset'], 0) + 1
        declared_counts = {}
        declared_by_id = {}
        for item in declared_instances:
            if isinstance(item, dict) and isinstance(item.get('asset'), str):
                declared_counts[item['asset']] = declared_counts.get(item['asset'], 0) + item.get('count', 1)
                if isinstance(item.get('id'), str):
                    declared_by_id[item['id']] = item
        observed_by_id = {item['id']: item for item in scene_instances}
        transform_mismatches = []
        if declared_by_id:
            if set(declared_by_id) != set(observed_by_id):
                transform_mismatches.append({'kind': 'instance_ids',
                    'missing': sorted(set(declared_by_id) - set(observed_by_id)),
                    'unexpected': sorted(set(observed_by_id) - set(declared_by_id))})
            for identifier in sorted(set(declared_by_id) & set(observed_by_id)):
                expected = declared_by_id[identifier]
                observed = observed_by_id[identifier]
                expected_location = expected.get('location_m', [0, 0, 0])
                expected_rotation = expected.get('rotation_rad', [0, 0, 0])
                expected_scale = expected.get('scale', 1.0)
                matches = (expected.get('asset') == observed['asset'] and
                    expected.get('role', 'prop') == observed['role'] and
                    len(expected_location) == len(observed['location_m']) == 3 and
                    len(expected_rotation) == len(observed['rotation_rad']) == 3 and
                    all(math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=1e-6)
                        for a, b in zip(expected_location, observed['location_m'])) and
                    all(math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=1e-6)
                        for a, b in zip(expected_rotation, observed['rotation_rad'])) and
                    math.isclose(float(expected_scale), observed['scale'], rel_tol=0.0, abs_tol=1e-6))
                matches = matches and expected.get('parent_instance') == observed.get('parent_instance')
                if not matches:
                    transform_mismatches.append({'id': identifier,
                        'expected': expected, 'observed': observed})
        report['scene_instance_check'] = {
            'status': 'pass' if (not declared_instances or
                (observed_counts == declared_counts and not transform_mismatches)) else 'mismatch',
            'observed_counts': observed_counts,
            'declared_counts': declared_counts,
            'transforms_recorded': all(len(item['location_m']) == 3 and len(item['rotation_rad']) == 3
                                       for item in scene_instances),
            'transform_mismatches': transform_mismatches,
        }
        if declared_instances and report['scene_instance_check']['status'] != 'pass':
            errors.append('scene_instances no coincide con las instancias importadas; revisar inventario y transforms')
    report['errors'] = errors
    report['status'] = 'pass' if not errors else 'fail'
    report['diagnostics'] = diagnostics
    report['platform_limits'] = ({'max_triangles_per_mesh': 20000,
        'source': 'https://create.roblox.com/docs/art/modeling/specifications'}
        if metadata.get('target') == 'roblox' else {})
    (asset / 'validation.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report))
    if report['status'] != 'pass':
        raise RuntimeError('Validación fallida')
elif command == 'export':
    if len(operation_args) > 1:
        raise ValueError('Argumentos de exportación inválidos')
    output = Path(operation_args[0]).resolve() if operation_args else asset / 'exports'
    if operation_args and (output.parent != asset or not output.name.startswith('.exports-stage-')):
        raise ValueError('Directorio temporal de exportación inválido')
    output.mkdir(exist_ok=True)
    metadata = json.loads((asset / 'asset.json').read_text()) if (asset / 'asset.json').exists() else {}
    compatibility_path = root / 'config' / 'blender-compatibility.json'
    compatibility_bytes = compatibility_path.read_bytes()
    compatibility_matrix = json.loads(compatibility_bytes)
    running_blender_version = '.'.join(str(part) for part in bpy.app.version[:3])
    compatibility_entry = next((item for item in compatibility_matrix.get('matrix', [])
                                if item.get('version') == running_blender_version), None)
    export_compatibility_status = (compatibility_entry.get('status') if compatibility_entry
                                   else 'not_in_matrix')
    export_compatibility_matrix_sha256 = hashlib.sha256(compatibility_bytes).hexdigest()
    validation_path = asset / 'validation.json'
    validation_report = json.loads(validation_path.read_text()) if validation_path.is_file() else {}
    if not validation_path.is_file() or validation_report.get('status') != 'pass':
        raise RuntimeError('Export requiere validation.json vigente con status=pass')
    if validation_path.is_file():
        shutil.copyfile(validation_path, output / 'validation.json')
    clips = metadata.get('fbx_clips', [])
    rest_pose_frame = metadata.get('rest_pose_frame', 1)
    if (isinstance(rest_pose_frame, bool) or not isinstance(rest_pose_frame, int) or
            not -100000 <= rest_pose_frame <= 100000):
        raise ValueError('rest_pose_frame debe ser un frame entero entre -100000 y 100000')
    if clips:
        import ast
        import re
        def valid_fbx_clip(clip):
            if (not isinstance(clip, dict) or
                    not {'name', 'start', 'end', 'root_motion'}.issubset(clip) or
                    set(clip) - {'name', 'start', 'end', 'root_motion', 'action', 'loop',
                                 'active_joints', 'priority',
                                 'root_motion_node', 'root_motion_delta',
                                 'root_motion_delta_scale',
                                 'loop_position_tolerance', 'loop_angle_tolerance',
                                 'loop_scale_tolerance', 'root_motion_tolerance',
                                 'curve_round_trip_tolerance'}):
                return False
            if (not isinstance(clip['name'], str) or len(clip['name']) > 64 or
                    not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', clip['name']) or
                    any(isinstance(clip[field], bool) or not isinstance(clip[field], int) or
                        not -100000 <= clip[field] <= 100000 for field in ('start', 'end')) or
                    not 0 < clip['end'] - clip['start'] <= 10000 or
                    clip['root_motion'] not in ('preserve', 'in_place') or
                    ('priority' in clip and clip['priority'] not in (
                        'Core', 'Idle', 'Movement', 'Action', 'Action2', 'Action3', 'Action4')) or
                    ('action' in clip and not (
                        (isinstance(clip['action'], str) and clip['action'] and
                         len(clip['action']) <= 128) or
                        (isinstance(clip['action'], dict) and clip['action'] and
                         all(isinstance(rig_name, str) and rig_name and len(rig_name) <= 128 and
                             isinstance(action_name, str) and action_name and len(action_name) <= 128
                             for rig_name, action_name in clip['action'].items())))) or
                    ('loop' in clip and not isinstance(clip['loop'], bool)) or
                    ('active_joints' in clip and (
                        not isinstance(clip['active_joints'], list) or
                        not clip['active_joints'] or len(clip['active_joints']) > 128 or
                        any(not isinstance(node, str) or not node or len(node) > 128
                            for node in clip['active_joints']) or
                        len(set(clip['active_joints'])) != len(clip['active_joints']))) or
                    any(key in clip and (isinstance(clip[key], bool) or
                        not isinstance(clip[key], (int, float)) or not math.isfinite(clip[key]) or
                        clip[key] < 0) for key in ('loop_position_tolerance',
                        'loop_angle_tolerance', 'loop_scale_tolerance',
                        'root_motion_tolerance')) or
                    ('curve_round_trip_tolerance' in clip and
                     not 0 < clip['curve_round_trip_tolerance'] <= 0.1)):
                return False
            has_root_node = 'root_motion_node' in clip
            has_root_delta = 'root_motion_delta' in clip
            if has_root_node != has_root_delta:
                return False
            if has_root_node:
                delta = clip['root_motion_delta']
                if (not isinstance(clip['root_motion_node'], str) or not clip['root_motion_node'] or
                        not isinstance(delta, (list, tuple)) or len(delta) != 3 or
                        any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                            not math.isfinite(value) for value in delta)):
                    return False
            delta_scale = clip.get('root_motion_delta_scale')
            if delta_scale is not None:
                parameters = metadata.get('parameters', {})
                parameter = delta_scale.get('parameter') if isinstance(delta_scale, dict) else None
                reference = delta_scale.get('reference_value') if isinstance(delta_scale, dict) else None
                value = parameters.get(parameter) if isinstance(parameters, dict) else None
                if (not isinstance(parameter, str) or not parameter or
                        isinstance(reference, bool) or not isinstance(reference, (int, float)) or
                        not math.isfinite(reference) or reference <= 0 or
                        isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or value <= 0):
                    return False
            return True
        if (not isinstance(clips, list) or len(clips) > 16 or
                any(not valid_fbx_clip(clip) for clip in clips) or
                len({clip['name'] for clip in clips}) != len(clips)):
            raise ValueError('fbx_clips inválidos')
    export_scale = metadata.get('export_scale', 1.0)
    if isinstance(export_scale, bool) or not isinstance(export_scale, (int, float)) or not math.isfinite(export_scale) or export_scale <= 0:
        raise ValueError('export_scale debe ser un número positivo y finito')
    (output / 'environment.json').write_text(json.dumps({
        'schema_version': 1,
        'blender_version': bpy.app.version_string,
        'blender_version_tuple': list(bpy.app.version),
        'python_version': sys.version.split()[0],
        'platform': platform.platform(),
        'export_scale': export_scale,
        'source_up_axis': 'Z',
        'roblox_axis_mapping': 'Blender (x,y,z) -> Roblox (x,z,-y)',
        'render_report': 'renders/render-report.json',
        'compatibility_status': export_compatibility_status,
        'compatibility_supported': export_compatibility_status == 'verified_current_tree',
        'compatibility_matrix_sha256': export_compatibility_matrix_sha256,
        'render_engine': None,
        'render_device': None,
    }, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    objects = list(bpy.context.scene.objects)
    selection = {obj: obj.select_get() for obj in objects}
    active = bpy.context.view_layer.objects.active
    main_selection = [obj for obj in objects
                      if not obj.get('asset_lod', False)
                      and not obj.get('roblox_effect_marker', False)
                      and not obj.get('roblox_preview_light', False)
                      and not obj.name.startswith('flower_proto_')
                      and obj.get('scene_role') != 'flower_prototype']

    def select_objects(selected):
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj in selected:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = next(
            (obj for obj in selected if obj.type == 'MESH'),
            next((obj for obj in selected if obj.type == 'EMPTY'), None))

    def action_curves_for_animation_data(animation_data, action):
        """Return only the curves evaluated through this object's assigned slot."""
        layers = getattr(action, 'layers', None)
        if layers is not None:
            slot = getattr(animation_data, 'action_slot', None)
            if getattr(action, 'slots', None) and slot is None:
                raise RuntimeError('Acción {} no tiene Action Slot asignado'.format(action.name))
            curves = []
            for layer in layers:
                for strip in getattr(layer, 'strips', ()):
                    if getattr(strip, 'type', None) != 'KEYFRAME':
                        continue
                    channelbag_getter = getattr(strip, 'channelbag', None)
                    if not callable(channelbag_getter) or slot is None:
                        continue
                    channelbag = channelbag_getter(slot, ensure=False)
                    if channelbag is not None:
                        curves.extend(channelbag.fcurves)
            return curves
        # Blender versions with the legacy Action API expose fcurves directly.
        return list(getattr(action, 'fcurves', ()))

    def assign_named_action(obj, action, clip_name):
        animation_data = obj.animation_data
        animation_data.action = action
        if not hasattr(animation_data, 'action_slot'):
            return
        suitable = list(getattr(animation_data, 'action_suitable_slots', ()))
        if not suitable:
            if getattr(action, 'slots', None):
                raise RuntimeError('Acción {} no tiene slots compatibles con {}'.format(
                    action.name, obj.name))
            return
        matching = [slot for slot in suitable if
                    getattr(slot, 'name_display', None) == obj.name or
                    getattr(slot, 'name', None) == obj.name or
                    getattr(slot, 'identifier', '').endswith(obj.name)]
        candidates = matching or suitable
        if len(candidates) != 1:
            raise RuntimeError('Acción {} tiene slots ambiguos para {} en clip {}'.format(
                action.name, obj.name, clip_name))
        animation_data.action_slot = candidates[0]

    originals = {obj: obj.matrix_world.copy() for obj in objects}
    original_object_actions = {
        obj: (obj.animation_data.action,
              getattr(obj.animation_data, 'action_slot', None),
              getattr(obj.animation_data, 'use_nla', False))
        for obj in objects if obj.animation_data
    }
    scene = bpy.context.scene
    original_range = (scene.frame_start, scene.frame_end, scene.frame_current, scene.frame_subframe)
    try:
        # Export effect transforms and persist host IDs before GLB/FBX writers
        # see the scene. Relative positions are derived from the unscaled source
        # hierarchy; export_scale is applied once by the sidecar serializer.
        export_roblox_effects([obj for obj in bpy.context.scene.objects
                               if not obj.get('asset_lod', False)],
                              output, export_scale)
        if export_scale != 1.0:
            from mathutils import Matrix
            scale_matrix = Matrix.Diagonal((export_scale, export_scale, export_scale, 1.0))
            for obj in objects:
                obj.matrix_world = scale_matrix @ originals[obj]
            bpy.context.view_layer.update()
        fbx_scale = metadata.get('fbx_apply_scale', 'FBX_SCALE_NONE')
        original_unit_settings = (scene.unit_settings.system,
                                  scene.unit_settings.scale_length)
        if fbx_scale == 'FBX_SCALE_UNITS':
            # Blender 5.2's FBX_SCALE_UNITS places unit_scale into FBX's
            # global units and its own importer multiplies object transforms
            # by that factor again. Roblox consumes the object-space studs;
            # keep Blender unit settings neutral so file round-trips stay
            # numerically stable and unit metadata remains sidecar driven.
            scene.unit_settings.system = 'NONE'
            scene.unit_settings.scale_length = 1.0
        select_objects(main_selection)
        texture_bake = metadata.get('texture_bake')
        if texture_bake is not None:
            if not isinstance(texture_bake, dict) or set(texture_bake) - {
                    'objects', 'uv_name', 'resolution', 'margin', 'maps',
                    'uv_angle_limit_degrees'}:
                raise ValueError('texture_bake contiene campos desconocidos')
            object_names = texture_bake.get('objects')
            if (not isinstance(object_names, list) or not object_names or
                    any(not isinstance(name, str) or not name for name in object_names) or
                    len(set(object_names)) != len(object_names)):
                raise ValueError('texture_bake.objects debe contener nombres únicos')
            bake_objects = [bpy.data.objects.get(name) for name in object_names]
            if any(obj is None or obj.type != 'MESH' or obj not in main_selection
                   for obj in bake_objects):
                raise ValueError('texture_bake.objects debe referir mallas exportadas existentes')
            from materials import bake_material_atlases
            bake_manifest = bake_material_atlases(
                bake_objects, output / 'textures',
                resolution=texture_bake.get('resolution'), maps=texture_bake.get('maps'),
                margin=texture_bake.get('margin', 8),
                uv_name=texture_bake.get('uv_name', 'UVMap'),
                uv_angle_limit_degrees=texture_bake.get(
                    'uv_angle_limit_degrees', 66.0))
        if clips:
            scene.frame_set(rest_pose_frame)
            bpy.context.view_layer.update()
        bpy.ops.export_scene.gltf(filepath=str(output / 'model.glb'), export_format='GLB', export_apply=True, use_selection=True, export_animation_mode=metadata.get('gltf_animation_mode', 'ACTIONS'), export_anim_scene_split_object=metadata.get('gltf_animation_mode', 'ACTIONS') != 'SCENE')
        fbx_scale = metadata.get('fbx_apply_scale', 'FBX_SCALE_NONE')
        if fbx_scale not in ('FBX_SCALE_NONE', 'FBX_SCALE_UNITS', 'FBX_SCALE_CUSTOM', 'FBX_SCALE_ALL'):
            raise ValueError('fbx_apply_scale no es un valor válido de Blender')
        fbx_round_trip_tolerance = metadata.get('fbx_round_trip_tolerance', 2e-4)
        if (isinstance(fbx_round_trip_tolerance, bool) or
                not isinstance(fbx_round_trip_tolerance, (int, float)) or
                not math.isfinite(fbx_round_trip_tolerance) or
                not 0 <= fbx_round_trip_tolerance <= 0.1):
            raise ValueError('fbx_round_trip_tolerance debe estar entre 0 y 0.1')
        bake_animation = metadata.get('fbx_bake_animation', False)
        if not isinstance(bake_animation, bool):
            raise ValueError('fbx_bake_animation debe ser booleano')
        exported_objects = [obj for obj in main_selection
                            if obj.type in {'MESH', 'EMPTY', 'ARMATURE'}]
        # Empty logical scene roots group independently exported descendants;
        # they are source organization, not standalone FBX objects.
        exported_objects = [obj for obj in exported_objects
                            if not (obj.type == 'EMPTY' and obj.get('scene_role') in
                                    {'tree', 'duck', 'flower_patch'}) and
                            not (obj.type == 'EMPTY' and obj.get('scene_role') == 'root')]
        if metadata.get('id') == 'field-lake':
            exported_objects = [obj for obj in exported_objects
                                if obj.type == 'MESH' and
                                not obj.name.startswith('flower_proto_')]
            export_set = set(exported_objects)
            for obj in exported_objects:
                if obj.parent not in export_set:
                    obj.parent = None
                    obj.matrix_parent_inverse.identity()
            # Object datablocks have already been modified; the active layer
            # view will be updated below by the exporter selection pass.
        select_objects(exported_objects)
        if clips:
            scene.frame_set(rest_pose_frame)
            bpy.context.view_layer.update()
        armature_pose_modes = {obj.data: obj.data.pose_position for obj in exported_objects
                               if obj.type == 'ARMATURE'}
        try:
            if fbx_scale == 'FBX_SCALE_UNITS':
                scene.unit_settings.system = 'NONE'
                scene.unit_settings.scale_length = 1.0
            if not clips:
                for armature_data in armature_pose_modes:
                    armature_data.pose_position = 'REST'
                bpy.context.view_layer.update()
            bpy.ops.export_scene.fbx(
                filepath=str(output / 'model.fbx'), object_types={'MESH', 'EMPTY', 'ARMATURE'},
                add_leaf_bones=False, global_scale=1.0, apply_scale_options=fbx_scale,
                bake_anim=bake_animation, use_mesh_modifiers=True, use_selection=True,
                path_mode=('COPY' if texture_bake else metadata.get('fbx_path_mode', 'AUTO')),
                embed_textures=(True if texture_bake else metadata.get('fbx_embed_textures', False)),
                axis_forward=metadata.get('fbx_axis_forward', '-Z'),
                axis_up=metadata.get('fbx_axis_up', 'Y'))
        finally:
            scene.unit_settings.system = original_unit_settings[0]
            scene.unit_settings.scale_length = original_unit_settings[1]
            for armature_data, pose_position in armature_pose_modes.items():
                armature_data.pose_position = pose_position
            bpy.context.view_layer.update()
        import tempfile
        exported_object_set = set(exported_objects)
        inspection_pose_modes = {obj.data: obj.data.pose_position for obj in exported_objects
                                 if obj.type == 'ARMATURE'}
        for armature_data in inspection_pose_modes:
            armature_data.pose_position = 'REST'
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        static_records = []
        roundtrip_objects = exported_objects
        if metadata.get('id') == 'field-lake':
            roundtrip_objects = [obj for obj in objects
                                 if obj.type == 'MESH' and
                                 not obj.name.startswith('flower_proto_')]
        for obj in roundtrip_objects:
            if metadata.get('id') == 'field-lake' and obj.name.startswith('field_flowers_') and 'three_bloom_clump' in obj.name:
                continue
            skin_armatures = sorted({modifier.object.name for modifier in obj.modifiers
                                     if obj.type == 'MESH' and modifier.type == 'ARMATURE' and
                                     modifier.object is not None})
            if len(skin_armatures) > 1:
                raise RuntimeError('El FBX estático no admite varios armatures en una malla: ' + obj.name)
            evaluated = obj.evaluated_get(depsgraph)
            record = {'name': obj.name, 'type': obj.type,
                      'parent': obj.parent.name if obj.parent in exported_object_set else None,
                      'skin_armature': skin_armatures[0] if skin_armatures else None,
                      'matrix_world': [float(value) for row in obj.matrix_world for value in row]}
            if obj.type == 'MESH':
                evaluated_mesh = evaluated.to_mesh()
                try:
                    evaluated_mesh.calc_loop_triangles()
                    points = [evaluated.matrix_world @ vertex.co
                              for vertex in evaluated_mesh.vertices]
                    record.update({
                        'triangles': len(evaluated_mesh.loop_triangles),
                        'bounds': ([[float(min(point[axis] for point in points)) for axis in range(3)],
                                    [float(max(point[axis] for point in points)) for axis in range(3)]]
                                   if points else None),
                        'has_uv': bool(evaluated_mesh.uv_layers),
                        'material_slots': len({polygon.material_index
                            for polygon in evaluated_mesh.polygons
                            if polygon.material_index < len(obj.material_slots) and
                            obj.material_slots[polygon.material_index].material}),
                    })
                finally:
                    evaluated.to_mesh_clear()
            static_records.append(record)
        for armature_data, pose_position in inspection_pose_modes.items():
            armature_data.pose_position = pose_position
        bpy.context.view_layer.update()
        with tempfile.TemporaryDirectory(prefix='.static-fbx-', dir=str(output)) as temporary:
            request_path = Path(temporary) / 'inspection-request.json'
            report_path = output / 'fbx-inspection.json'
            request_path.write_text(json.dumps({
                'file': '../model.fbx', 'objects': static_records,
                'allow_extra_objects': metadata.get('id') == 'field-lake',
                'source_frame': scene.frame_current if clips else None,
                'transform_tolerance': fbx_round_trip_tolerance,
                'bounds_tolerance': metadata.get('fbx_bounds_round_trip_tolerance',
                    max(fbx_round_trip_tolerance,
                        metadata.get('fbx_bounds_round_trip_tolerance_default', 2e-2))),
                    'coordinate_mapping': {'forward': metadata.get('fbx_axis_forward', '-Z'),
                                       'up': metadata.get('fbx_axis_up', 'Y'),
                                       'export_scale': export_scale},
            }, allow_nan=False))
            inspector = root / 'tools' / 'blender' / 'fbx_static_inspect.py'
            completed = subprocess.run(
                [bpy.app.binary_path, '--background', '--factory-startup',
                 '--python-exit-code', '1', '--python', str(inspector), '--',
                 str(request_path), str(report_path)],
                capture_output=True, text=True, timeout=120)
            if completed.returncode or not report_path.is_file():
                raise RuntimeError('Falló la reimportación estática FBX:\n' +
                                   (completed.stdout + completed.stderr)[-8000:])
            static_fbx_report = json.loads(report_path.read_text())
            if static_fbx_report.get('status') != 'pass':
                raise RuntimeError('El round-trip estático FBX no pasó: ' +
                                   json.dumps(static_fbx_report.get('errors', []), ensure_ascii=False))
        if clips:
            import subprocess
            import tempfile
            animations = output / 'animations'
            animations.mkdir(exist_ok=True)
            fps = scene.render.fps / scene.render.fps_base
            records = []
            rigs = []
            rigid_animated = []
            rigid_rigs = []
            by_parent = {}
            for candidate in main_selection:
                if candidate.parent:
                    by_parent.setdefault(candidate.parent, []).append(candidate)
            for obj in main_selection:
                if obj.get('asset_rigid_rig') == 'rigid_chain_v1':
                    descendants = []
                    pending = [obj]
                    while pending:
                        current = pending.pop()
                        descendants.append(current)
                        pending.extend(by_parent.get(current, []))
                    rigid_rigs.append({
                        'root': obj.name,
                        'root_parent': (obj.parent.name if obj.parent in main_selection else None),
                        'nodes': [{'name': node.name, 'type': node.type,
                                   'parent': node.parent.name if node.parent else None}
                                  for node in descendants],
                        'joints': [node.name for node in descendants
                                   if 'asset_rigid_joint_index' in node],
                        'segments': [node.name for node in descendants
                                     if 'asset_rigid_segment_index' in node],
                    })
                if obj.type == 'ARMATURE':
                    animation = obj.animation_data
                    rigs.append({'name': obj.name,
                                 'bones': {bone.name: bone.parent.name if bone.parent else None
                                           for bone in obj.data.bones},
                                 'animated': bool(animation and (animation.action or
                                     (animation.use_nla and animation.nla_tracks)))})
                elif obj.type in {'MESH', 'EMPTY'} and obj.animation_data and (obj.animation_data.action or obj.animation_data.nla_tracks):
                    if (obj.animation_data.action or
                            (obj.animation_data.use_nla and obj.animation_data.nla_tracks)):
                        rigid_animated.append(obj.name)
            skinning = None
            if metadata.get('skinning_check'):
                expected = metadata['skinning_check']
                source_mesh = bpy.data.objects.get(expected['mesh'])
                source_rig = bpy.data.objects.get(expected['armature'])
                if not source_mesh or source_mesh.type != 'MESH' or not source_rig or source_rig.type != 'ARMATURE':
                    raise RuntimeError('Malla o armature declarado para skinning ausente')
                weighted = {assignment.group for vertex in source_mesh.data.vertices
                            for assignment in vertex.groups if assignment.weight > 0}
                bone_names = {bone.name for bone in source_rig.data.bones if bone.use_deform}
                groups = [group.name for group in source_mesh.vertex_groups
                          if group.index in weighted and group.name in bone_names]
                if not groups:
                    raise RuntimeError('Malla declarada sin pesos a huesos deformables')
                skinning = {'mesh': source_mesh.name, 'armature': source_rig.name,
                            'weighted_groups': groups}
            with tempfile.TemporaryDirectory(prefix='.clips-', dir=str(animations)) as temporary:
                staged = Path(temporary)
                for clip in clips:
                    # Each clip starts from the source rig state; a prior clip's
                    # explicit selection must not leak into the next export.
                    for animated_obj, (source_action, source_slot, source_use_nla) in original_object_actions.items():
                        animated_obj.animation_data.action = source_action
                        if source_action is not None and hasattr(animated_obj.animation_data, 'action_slot'):
                            animated_obj.animation_data.action_slot = source_slot
                        animated_obj.animation_data.use_nla = source_use_nla
                    if clip.get('action'):
                        action_selection = clip['action']
                        if isinstance(action_selection, str):
                            selected_actions = {rig['name']: action_selection for rig in rigs}
                        else:
                            exportable_names = {obj.name for obj in main_selection
                                                if obj.type in {'ARMATURE', 'MESH', 'EMPTY'}}
                            unknown_objects = set(action_selection) - exportable_names
                            if unknown_objects:
                                raise RuntimeError('Objetos desconocidos en selección de acciones: ' +
                                                   ', '.join(sorted(unknown_objects)))
                            selected_actions = action_selection
                        # An explicit clip map is a complete allowlist. Clear
                        # actions on omitted objects so they cannot leak into
                        # this FBX alongside the declared clip.
                        selected_object_names = set(selected_actions)
                        for candidate in main_selection:
                            if (candidate.type in {'ARMATURE', 'MESH', 'EMPTY'} and
                                    candidate.name not in selected_object_names and
                                    candidate.animation_data):
                                candidate.animation_data.action = None
                        for object_name, action_name in selected_actions.items():
                            obj = bpy.data.objects.get(object_name)
                            if not obj.animation_data:
                                raise RuntimeError('Objeto sin animation_data para clip: ' + object_name)
                            action = bpy.data.actions.get(action_name)
                            if action is None:
                                raise RuntimeError('Acción ausente para clip {} en {}: {}'.format(
                                    clip['name'], object_name, action_name))
                            assign_named_action(obj, action, clip['name'])
                            curves = action_curves_for_animation_data(obj.animation_data, action)
                            keyframes = [float(point.co.x) for curve in curves
                                         for point in curve.keyframe_points]
                            if not keyframes:
                                raise RuntimeError('Acción {} de {} no tiene curvas/keys en su slot'.format(
                                    action_name, object_name))
                            action_start, action_end = min(keyframes), max(keyframes)
                            if action_start > clip['start'] + 1e-4 or action_end < clip['end'] - 1e-4:
                                raise RuntimeError('Acción {} de {} no cubre el rango {}-{} del clip {}'.format(
                                    action_name, object_name, clip['start'], clip['end'], clip['name']))
                    explicitly_selected_objects = set(selected_actions) if clip.get('action') else set()
                    for animated_obj in main_selection:
                        animation_data = animated_obj.animation_data
                        if not animation_data:
                            continue
                        if (animation_data.use_nla and animation_data.nla_tracks and
                                animated_obj.name not in explicitly_selected_objects):
                            raise RuntimeError('Clip {} tiene NLA activa no seleccionada para {}; '
                                               'declara una acción explícita para ese objeto'.format(
                                                   clip['name'], animated_obj.name))
                        # FBX clip exports use the explicitly assigned Action only;
                        # NLA strips are not exported by this route.
                        animation_data.use_nla = False
                    # Blender's FBX exporter/importer round-trip shifts the
                    # baked key range by +1 frame. Export a temporary action
                    # shifted by -1 and sample the matching shifted scene range
                    # so the destination clip retains the declared frames and
                    # evaluates the same source poses. Keep source actions intact.
                    clip_source_actions = {}
                    clip_source_curves = {}
                    for animated_obj in main_selection:
                        animation_data = animated_obj.animation_data
                        source_action = animation_data.action if animation_data else None
                        if source_action is None:
                            continue
                        clip_source_actions[animated_obj.name] = source_action
                        clip_source_curves[animated_obj.name] = action_curves_for_animation_data(
                            animation_data, source_action)
                        shifted_action = source_action.copy()
                        shifted_action.name = '{}__fbx_{}'.format(source_action.name, clip['name'])
                        assign_named_action(animated_obj, shifted_action, clip['name'])
                        for curve in action_curves_for_animation_data(animation_data, shifted_action):
                            for keyframe in curve.keyframe_points:
                                keyframe.co.x -= 1.0
                                keyframe.handle_left.x -= 1.0
                                keyframe.handle_right.x -= 1.0
                    scene.frame_start, scene.frame_end = clip['start'] - 1, clip['end'] - 1
                    scene.frame_set(clip['start'] - 1)
                    clip_rigs = []
                    for rig in rigs:
                        rig_object = bpy.data.objects.get(rig['name'])
                        animation_data = rig_object.animation_data if rig_object else None
                        clip_rigs.append({**rig, 'animated': bool(animation_data and
                            (animation_data.action or
                             (animation_data.use_nla and animation_data.nla_tracks)))})
                    clip_rigid_animated = [obj.name for obj in main_selection
                        if obj.type in {'MESH', 'EMPTY'} and obj.animation_data and
                        (obj.animation_data.action or
                         (obj.animation_data.use_nla and obj.animation_data.nla_tracks))]
                    clip_action_bindings = []
                    seen_action_bindings = set()
                    for animated_obj in main_selection:
                        animation_data = animated_obj.animation_data
                        action = animation_data.action if animation_data else None
                        if action is None:
                            if animation_data and animation_data.use_nla and animation_data.nla_tracks:
                                clip_action_bindings.append({'source_object': animated_obj.name,
                                    'source_node': animated_obj.name, 'source_action': None,
                                    'path': None, 'status': 'source_channel_unresolved'})
                            continue
                        source_action = clip_source_actions.get(animated_obj.name, action)
                        object_binding_start = len(clip_action_bindings)
                        bindings_by_channel = {}
                        action_curves = (clip_source_curves[animated_obj.name]
                                         if animated_obj.name in clip_source_curves else
                                         action_curves_for_animation_data(animation_data, source_action))
                        for curve in action_curves:
                            data_path = curve.data_path
                            path_name = ('rotation' if 'rotation' in data_path else
                                         'translation' if 'location' in data_path else
                                         'scale' if 'scale' in data_path else
                                         'weights' if ('shape_keys' in data_path or
                                                       'key_blocks' in data_path) else None)
                            bone_match = re.search(r'pose\.bones\["((?:\\.|[^"])*)"\]', data_path)
                            source_node = (ast.literal_eval('"' + bone_match.group(1) + '"')
                                           if bone_match else animated_obj.name)
                            if path_name:
                                bindings_by_channel.setdefault((source_node, path_name), []).append(curve)
                            binding = (animated_obj.name, source_node, source_action.name, path_name)
                            if binding in seen_action_bindings:
                                continue
                            seen_action_bindings.add(binding)
                            clip_action_bindings.append({'source_object': animated_obj.name,
                                'source_node': source_node, 'source_action': source_action.name,
                                'path': path_name,
                                'status': ('pending_studio_mapping' if path_name else
                                           'source_channel_unresolved')})
                        if len(clip_action_bindings) == object_binding_start:
                            clip_action_bindings.append({'source_object': animated_obj.name,
                                'source_node': animated_obj.name, 'source_action': source_action.name,
                                'path': None, 'status': 'source_channel_unresolved'})
                        for binding in clip_action_bindings[object_binding_start:]:
                            key = (binding['source_node'], binding['path'])
                            source_curves = bindings_by_channel.get(key, [])
                            if not source_curves:
                                binding['source_metrics'] = None
                                continue
                            source_frames = sorted({float(point.co.x)
                                for curve in source_curves for point in curve.keyframe_points
                                if clip['start'] - 1e-4 <= point.co.x <= clip['end'] + 1e-4})
                            sample_frames = sorted(set(source_frames +
                                [float(clip['start']), float(clip['end'])]))
                            max_step = max((sum((curve.evaluate(second) - curve.evaluate(first)) ** 2
                                for curve in source_curves) ** 0.5
                                for first, second in zip(sample_frames, sample_frames[1:])), default=0.0)
                            source_node = binding['source_node']
                            path_name = binding['path']
                            frame_span = clip['end'] - clip['start']
                            sample_count = min(frame_span + 1, 101)
                            semantic_frames = sorted({int(round(clip['start'] +
                                index * frame_span / max(1, sample_count - 1)))
                                for index in range(sample_count)})
                            semantic_samples = []
                            for sample_frame in semantic_frames:
                                scene.frame_set(sample_frame - 1)
                                bpy.context.view_layer.update()
                                pose_bone = (animated_obj.pose.bones.get(source_node)
                                             if animated_obj.type == 'ARMATURE' else None)
                                basis = pose_bone.matrix_basis if pose_bone else animated_obj.matrix_basis
                                if path_name == 'rotation':
                                    value = list(basis.to_quaternion())
                                elif path_name == 'translation':
                                    value = list(basis.translation)
                                elif path_name == 'scale':
                                    value = list(basis.to_scale())
                                else:
                                    value = None
                                if value is not None:
                                    semantic_samples.append({'frame': sample_frame, 'value': value})
                            binding['source_metrics'] = {'curve_count': len(source_curves),
                                'keyframe_count': len(source_frames),
                                'frame_range': [sample_frames[0], sample_frames[-1]],
                                'max_component_step': max_step,
                                'transform_samples': semantic_samples,
                                'metric_space': 'source_action_curve_components'}
                    scene.frame_set(clip['start'] - 1)
                    bpy.context.view_layer.update()
                    filename = clip['name'] + '.fbx'
                    bpy.ops.export_scene.fbx(
                        filepath=str(staged / filename), object_types={'MESH', 'EMPTY', 'ARMATURE'},
                        add_leaf_bones=False, global_scale=1.0, apply_scale_options=fbx_scale,
                        bake_anim=True, bake_anim_use_all_bones=True,
                        bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False,
                        bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0,
                        use_selection=True, path_mode='COPY', embed_textures=True,
                        axis_forward=metadata.get('fbx_axis_forward', '-Z'),
                        axis_up=metadata.get('fbx_axis_up', 'Y'))
                    if not (staged / filename).is_file() or not (staged / filename).stat().st_size:
                        raise RuntimeError('Clip FBX vacío: ' + filename)
                    records.append({'name': clip['name'], 'file': filename,
                                    'start': clip['start'], 'end': clip['end'], 'fps': fps,
                                    'duration_seconds': (clip['end'] - clip['start']) / fps,
                                    'action': clip.get('action'),
                                    'rigs': clip_rigs,
                                    'rigid_animated': clip_rigid_animated,
                                    'action_bindings': clip_action_bindings,
                                    'root_motion': clip['root_motion'],
                                    'active_joints': clip.get('active_joints'),
                                    'loop': clip.get('loop', False),
                                    'root_motion_node': clip.get('root_motion_node'),
                                    'root_motion_delta': ([component * export_scale * (
                                        metadata['parameters'][clip['root_motion_delta_scale']['parameter']] /
                                        clip['root_motion_delta_scale']['reference_value'])
                                                          for component in clip['root_motion_delta']]
                                                          if clip.get('root_motion_delta_scale') else
                                                          [component * export_scale for component in clip['root_motion_delta']]
                                                          if clip.get('root_motion_delta') else None),
                                    'loop_position_tolerance': clip.get('loop_position_tolerance', 0.01),
                                    'loop_angle_tolerance': clip.get('loop_angle_tolerance', 0.02),
                                    'loop_scale_tolerance': clip.get('loop_scale_tolerance', 0.01),
                                    'root_motion_tolerance': clip.get('root_motion_tolerance', 0.02),
                                    'curve_round_trip_tolerance': clip.get(
                                        'curve_round_trip_tolerance', 1e-3),
                                    'action_bindings': clip_action_bindings})
                (staged / 'manifest.json').write_text(json.dumps(
                    {'version': 1, 'clips': records}, indent=2, allow_nan=False) + '\n')
                request = {'clips': records, 'rigs': rigs, 'rigid_animated': rigid_animated,
                           'rigid_rigs': rigid_rigs, 'skinning': skinning,
                           'nodes': [{'name': obj.name,
                                      'parent': obj.parent.name if obj.parent else None}
                                     for obj in main_selection],
                           'fps': scene.render.fps, 'fps_base': scene.render.fps_base}
                request_path = staged / 'inspection-request.json'
                request_path.write_text(json.dumps(request, allow_nan=False))
                inspector = root / 'tools' / 'blender' / 'fbx_clip_inspect.py'
                completed = subprocess.run(
                    [bpy.app.binary_path, '--background', '--factory-startup',
                     '--python-exit-code', '1', '--python', str(inspector), '--',
                     str(request_path), str(staged / 'inspection.json')],
                    capture_output=True, text=True, timeout=120)
                if completed.returncode or not (staged / 'inspection.json').is_file():
                    raise RuntimeError('Falló la reimportación FBX:\n' + (completed.stdout + completed.stderr)[-8000:])
                clip_inspection = json.loads((staged / 'inspection.json').read_text())
                if clip_inspection.get('status') != 'pass':
                    raise RuntimeError('El round-trip de clips FBX quedó incompleto: ' +
                                       json.dumps(clip_inspection.get('clips', []), ensure_ascii=False))
                # Stage the complete clip set before replacing published files;
                # recover the previous set if any individual rename fails.
                clip_package = staged / 'package'
                clip_package.mkdir()
                for record in records:
                    (staged / record['file']).replace(clip_package / record['file'])
                (staged / 'manifest.json').replace(clip_package / 'manifest.json')
                (staged / 'inspection.json').replace(clip_package / 'inspection.json')
                backup = animations / '.clips-backup'
                if backup.exists():
                    raise RuntimeError('Existe .clips-backup de una exportación interrumpida; '
                                       'recupéralo antes de publicar clips nuevos')
                if any(animations.iterdir()):
                    # Keep only stable files belonging to the previous clip
                    # package in the backup; temporary staging is outside here.
                    backup.mkdir()
                    for old_path in list(animations.iterdir()):
                        if old_path == backup:
                            continue
                        if old_path.is_file() and (old_path.suffix == '.fbx' or
                                old_path.name in {'manifest.json', 'inspection.json'}):
                            old_path.replace(backup / old_path.name)
                        elif old_path.is_dir() and old_path.name.startswith('.clips-backup'):
                            continue
                try:
                    for new_path in list(clip_package.iterdir()):
                        new_path.replace(animations / new_path.name)
                except Exception:
                    for new_path in list(animations.iterdir()):
                        if new_path.is_file() and (new_path.suffix == '.fbx' or
                                new_path.name in {'manifest.json', 'inspection.json'}):
                            new_path.unlink()
                    if backup.exists():
                        for old_path in list(backup.iterdir()):
                            old_path.replace(animations / old_path.name)
                    raise
                finally:
                    if backup.exists():
                        shutil.rmtree(backup)
    finally:
        scene.frame_start, scene.frame_end = original_range[:2]
        scene.frame_set(original_range[2], subframe=original_range[3])
        for animated_obj, (action, action_slot, use_nla) in original_object_actions.items():
            if animated_obj.animation_data:
                animated_obj.animation_data.action = action
                if action is not None and hasattr(animated_obj.animation_data, 'action_slot'):
                    animated_obj.animation_data.action_slot = action_slot
                animated_obj.animation_data.use_nla = use_nla
        for obj, matrix in originals.items():
            obj.matrix_world = matrix
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj, was_selected in selection.items():
            if was_selected:
                obj.select_set(True)
        bpy.context.view_layer.objects.active = active
        bpy.context.view_layer.update()
    sys.path.insert(0, str(root / 'tools'))
    from glb_inspect import inspect_glb, require_skinned_mesh
    glb_report = inspect_glb(output / 'model.glb')
    export_diagnostics = []
    export_warnings = []
    effects_payload = json.loads((output / 'roblox-effects.json').read_text())
    effect_records = effects_payload.get('effects', [])
    neon_records = effects_payload.get('neon_parts', [])
    runtime_effect_counts = {
        'max_roblox_lights': sum(record.get('kind') == 'light'
                                 for record in effect_records if isinstance(record, dict)),
        'max_roblox_effects': len(effect_records),
        'max_neon_parts': len(neon_records)}
    runtime_effect_checks = {}
    for budget_key, observed in runtime_effect_counts.items():
        limit = metadata.get(budget_key)
        if limit is None:
            status = 'not_configured'
        elif isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            status = 'invalid_configuration'
            export_diagnostics.append({'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
                'metric': budget_key, 'configured': limit,
                'message': '{} debe ser un entero no negativo.'.format(budget_key)})
        elif observed > limit:
            status = 'exceeds_budget'
            export_diagnostics.append({'code': 'ROBLOX_RUNTIME_EFFECT_BUDGET_EXCEEDED',
                'severity': 'error', 'metric': budget_key, 'observed': observed,
                'limit': limit, 'scope': 'project_profile',
                'policy': 'project_starter_runtime_effect_count',
                'message': '{} excede el presupuesto propio del perfil.'.format(budget_key)})
        else:
            status = 'within_budget'
        runtime_effect_checks[budget_key] = {
            'configured_limit': limit, 'observed': observed,
            'scope': 'asset', 'count_basis': {
                'max_roblox_lights': 'roblox-effects.json effects where kind=light',
                'max_roblox_effects': 'roblox-effects.json effects records',
                'max_neon_parts': 'roblox-effects.json neon_parts records'}[budget_key],
            'status': status, 'verification': 'roblox_effect_sidecar_manifest'}
    total_triangle_budget = metadata.get('max_triangles')
    total_triangle_budget_check = {
        'configured_limit': total_triangle_budget,
        'observed': glb_report['metrics']['triangles'],
        'scope': 'asset',
        'count_basis': 'sum_node_primitive_triangles;instances_multiplied',
        'status': 'not_configured',
        'verification': 'glb_binary_inspection',
    }
    total_vertex_budget_check = {
        'configured_limit': metadata.get('max_vertices'),
        'observed': glb_report['metrics']['vertices_per_primitive'],
        'scope': 'asset',
        'count_basis': 'sum_mesh_resource_primitive_positions;mesh_resources_once;instances_not_multiplied',
        'status': ('not_configured' if metadata.get('max_vertices') is None else
                   'invalid_configuration' if isinstance(metadata.get('max_vertices'), bool) or
                   not isinstance(metadata.get('max_vertices'), int) or metadata['max_vertices'] <= 0 else
                   'within_budget' if glb_report['metrics']['vertices_per_primitive'] <=
                   metadata['max_vertices'] else 'exceeds_budget'),
        'verification': 'glb_binary_inspection',
    }
    texture_images = glb_report.get('image_resources', [])
    unique_texture_images = [
        image for image in texture_images
        if image.get('content_unique', image.get('duplicate_of_index') is None)]
    texture_duplicate_references = len(texture_images) - len(unique_texture_images)
    unresolved_texture_dimensions = sum(
        not isinstance(image.get('dimensions'), list) or len(image['dimensions']) != 2 or
        any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
            for value in image['dimensions'])
        for image in unique_texture_images)
    texture_decoded_bytes_estimate = sum(
        image['dimensions'][0] * image['dimensions'][1] * 4
        for image in unique_texture_images
        if isinstance(image.get('dimensions'), list) and len(image['dimensions']) == 2 and
        all(isinstance(value, int) and not isinstance(value, bool) and value > 0
            for value in image['dimensions']))
    texture_mip_chain_bytes_estimate = sum(
        math.ceil(image['dimensions'][0] * image['dimensions'][1] * 4 * (4.0 / 3.0))
        for image in unique_texture_images
        if isinstance(image.get('dimensions'), list) and len(image['dimensions']) == 2 and
        all(isinstance(value, int) and not isinstance(value, bool) and value > 0
            for value in image['dimensions']))
    texture_budget_limit = metadata.get('max_texture_decoded_bytes')
    if texture_budget_limit is None:
        texture_budget_status = 'not_configured'
    elif (isinstance(texture_budget_limit, bool) or
          not isinstance(texture_budget_limit, int) or texture_budget_limit <= 0):
        texture_budget_status = 'invalid_configuration'
        export_diagnostics.append({'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
            'metric': 'max_texture_decoded_bytes', 'configured': texture_budget_limit,
            'message': 'max_texture_decoded_bytes debe ser un entero positivo.'})
    elif texture_decoded_bytes_estimate > texture_budget_limit:
        texture_budget_status = 'exceeds_budget'
        export_diagnostics.append({'code': 'TEXTURE_DECODED_BUDGET_EXCEEDED', 'severity': 'error',
            'metric': 'texture_decoded_rgba_bytes_estimate',
            'observed': texture_decoded_bytes_estimate, 'limit': texture_budget_limit,
            'scope': 'project_profile', 'policy': 'rgba8_decoded_texture_size_estimate',
            'message': 'La estimación RGBA8 de texturas excede el presupuesto configurado.'})
    elif unresolved_texture_dimensions:
        texture_budget_status = 'incomplete'
        export_warnings.append({'code': 'TEXTURE_DECODED_BUDGET_INCOMPLETE', 'severity': 'warning',
            'metric': 'texture_decoded_rgba_bytes_estimate',
            'observed': texture_decoded_bytes_estimate, 'limit': texture_budget_limit,
            'scope': 'project_profile', 'policy': 'rgba8_decoded_texture_size_estimate',
            'message': 'No se pudo estimar el tamaño decodificado de todas las texturas.'})
    else:
        texture_budget_status = 'within_budget'
    texture_budget_check = {
        'configured_limit': texture_budget_limit,
        'observed_rgba8_bytes_estimate': texture_decoded_bytes_estimate,
        'observed_rgba8_mip_chain_bytes_estimate': texture_mip_chain_bytes_estimate,
        'unresolved_dimensions': unresolved_texture_dimensions,
        'texture_count': len(texture_images),
        'unique_texture_count': len(unique_texture_images),
        'duplicate_texture_references': texture_duplicate_references,
        'unique_texture_source_bytes': sum(image.get('bytes') or 0
                                           for image in unique_texture_images),
        'scope': 'asset',
        'count_basis': 'unique_sha256_content;unresolved_images_counted_per_index',
        'status': texture_budget_status,
        'verification': 'glb_image_metadata_estimate_not_runtime_memory',
        'mip_chain_estimate_basis': 'rgba8_full_mip_chain_approx_four_thirds_base_level',
    }
    glb_node_name_counts = {}
    for glb_node in glb_report.get('nodes', []):
        glb_node_name_counts[glb_node['name']] = glb_node_name_counts.get(glb_node['name'], 0) + 1
    glb_nodes_by_name = {node['name']: node for node in glb_report.get('nodes', [])}
    node_names_by_index = {node['index']: node['name'] for node in glb_report.get('nodes', [])}
    node_records_by_index = {node['index']: node for node in glb_report.get('nodes', [])}
    glb_meshes_by_node = {mesh['node'] or node_names_by_index.get(mesh['node_index']): mesh
                          for mesh in glb_report['meshes']}
    for budget_key, metric_key, code in (
            ('max_triangles', 'triangles', 'PROJECT_TRIANGLE_BUDGET_EXCEEDED'),
            ('max_vertices', 'vertices_per_primitive', 'PROJECT_VERTEX_BUDGET_EXCEEDED')):
        budget = metadata.get(budget_key)
        if budget is None:
            continue
        if isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0:
            if budget_key == 'max_vertices':
                total_vertex_budget_check['status'] = 'invalid_configuration'
            export_diagnostics.append({
                'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
                'metric': budget_key, 'configured': budget,
                'message': '{} debe ser un entero positivo.'.format(budget_key)})
            continue
        observed = glb_report['metrics'][metric_key]
        if observed > budget:
            if budget_key == 'max_triangles':
                total_triangle_budget_check['status'] = 'exceeds_budget'
            elif budget_key == 'max_vertices':
                total_vertex_budget_check['status'] = 'exceeds_budget'
            export_diagnostics.append({
                'code': code, 'severity': 'error', 'metric': metric_key,
                'observed': observed, 'limit': budget, 'scope': 'project_profile',
                'policy': 'glb_exported_asset_budget',
                'message': 'El GLB excede el presupuesto total {}: {} > {}.'.format(
                    budget_key, observed, budget)})
        elif budget_key == 'max_triangles':
            total_triangle_budget_check['status'] = 'within_budget'
        elif budget_key == 'max_vertices':
            total_vertex_budget_check['status'] = 'within_budget'
    mesh_part_budget = metadata.get('max_mesh_parts')
    mesh_part_budget_check = {
        'configured_limit': mesh_part_budget,
        'observed_glb_mesh_nodes': glb_report['metrics']['mesh_nodes'],
        'count_basis': 'glb_mesh_nodes_proxy',
        'status': 'not_configured',
        'verification': ('pending_studio_import' if metadata.get('target') == 'roblox'
                         else 'not_applicable'),
    }
    if mesh_part_budget is not None:
        if (isinstance(mesh_part_budget, bool) or not isinstance(mesh_part_budget, int) or
                mesh_part_budget <= 0):
            raise ValueError('max_mesh_parts debe ser un entero positivo')
        proxy_exceeded = glb_report['metrics']['mesh_nodes'] > mesh_part_budget
        mesh_part_budget_check['status'] = (
            ('proxy_exceeds_budget_pending_studio' if metadata.get('target') == 'roblox'
             else 'proxy_exceeds_budget') if proxy_exceeded else
            'proxy_within_budget_pending_studio' if metadata.get('target') == 'roblox' else
            'proxy_within_budget_not_applicable')
        if proxy_exceeded:
            export_warnings.append({
                'code': 'PROJECT_MESHPART_PROXY_OVER_BUDGET', 'severity': 'warning',
                'metric': 'glb_mesh_nodes', 'observed': glb_report['metrics']['mesh_nodes'],
                'limit': mesh_part_budget, 'scope': 'project_profile',
                'policy': 'glb_mesh_nodes_proxy_pending_studio_import',
                'message': 'Los nodos de malla GLB exceden el presupuesto configurado de MeshParts; '
                           'este conteo es un proxy, no el número final de MeshParts en Studio.'})
    configured_mesh_limit = metadata.get('max_triangles_per_mesh')
    valid_configured_mesh_limit = (
        isinstance(configured_mesh_limit, int) and
        not isinstance(configured_mesh_limit, bool) and configured_mesh_limit > 0)
    if configured_mesh_limit is not None and not valid_configured_mesh_limit:
        export_diagnostics.append({
            'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
            'metric': 'max_triangles_per_mesh', 'configured': configured_mesh_limit,
            'message': 'max_triangles_per_mesh debe ser un entero positivo.'})
    configured_bone_limit = metadata.get('max_bones')
    valid_bone_limit = (isinstance(configured_bone_limit, int) and
                        not isinstance(configured_bone_limit, bool) and configured_bone_limit > 0)
    if configured_bone_limit is not None and not valid_bone_limit:
        export_diagnostics.append({'code': 'INVALID_PROJECT_BUDGET', 'severity': 'error',
            'metric': 'max_bones', 'configured': configured_bone_limit,
            'message': 'max_bones debe ser un entero positivo.'})
    unique_glb_bone_nodes = {joint['index'] for skin in glb_report.get('skins', [])
                             for joint in skin.get('joint_hierarchy', [])}
    if valid_bone_limit and len(unique_glb_bone_nodes) > configured_bone_limit:
        export_diagnostics.append({'code': 'PROJECT_BONE_BUDGET_EXCEEDED', 'severity': 'error',
            'metric': 'glb_unique_skin_joint_nodes', 'observed': len(unique_glb_bone_nodes),
            'limit': configured_bone_limit, 'scope': 'project_profile',
            'count_basis': 'unique_joint_node_indices_across_glb_skins',
            'message': 'El GLB excede el presupuesto propio de huesos del perfil.'})
    max_triangles_per_mesh = configured_mesh_limit if valid_configured_mesh_limit else None
    if metadata.get('target') == 'roblox':
        max_triangles_per_mesh = (min(max_triangles_per_mesh, 20000)
                                  if max_triangles_per_mesh is not None else 20000)
        for skin in glb_report.get('skins', []):
            root_check = skin.get('root_influence_check', {})
            if root_check.get('status') == 'fail':
                export_diagnostics.append({
                    'code': 'ROBLOX_ROOT_BONE_WEIGHTED', 'severity': 'error',
                    'skin_index': skin['index'], 'root_joints': root_check.get('root_joints', []),
                    'observed': root_check.get('weighted_vertices'), 'limit': 0,
                    'message': 'El root de un skin Roblox no puede tener vértices asignados.'})
            elif root_check.get('status') == 'unavailable':
                export_diagnostics.append({
                    'code': 'ROBLOX_ROOT_INFLUENCE_UNVERIFIED', 'severity': 'error',
                    'skin_index': skin['index'], 'root_joints': root_check.get('root_joints', []),
                    'message': 'No se pudo identificar o verificar el root del skin GLB.'})
    meshes_by_resource = {}
    for mesh in glb_report['meshes']:
        meshes_by_resource.setdefault(mesh['mesh_index'], []).append(mesh)
    resource_triangles_by_index = {
        resource_index: sum(primitive['triangles']
                            for primitive in resource_nodes[0]['primitives'])
        for resource_index, resource_nodes in meshes_by_resource.items()}
    resource_vertices_by_index = {
        resource_index: resource_nodes[0]['vertices_per_primitive']
        for resource_index, resource_nodes in meshes_by_resource.items()}
    max_resource_triangles = max(
        resource_triangles_by_index.values(), default=0)
    if max_triangles_per_mesh is not None:
        for mesh_resource_index, resource_nodes in meshes_by_resource.items():
            resource_triangles = resource_triangles_by_index[mesh_resource_index]
            if resource_triangles > max_triangles_per_mesh:
                platform_cap_applies = (
                    metadata.get('target') == 'roblox' and resource_triangles > 20000 and
                    (configured_mesh_limit is None or configured_mesh_limit >= 20000))
                limit_code = ('ROBLOX_MESH_TRIANGLE_LIMIT' if platform_cap_applies
                              else 'MESH_TRIANGLE_BUDGET_EXCEEDED')
                export_diagnostics.append({
                    'code': limit_code, 'severity': 'error',
                    'mesh_resource_index': mesh_resource_index,
                    'nodes': [mesh['node'] for mesh in resource_nodes],
                    'mesh': resource_nodes[0]['mesh'],
                    'value': resource_triangles, 'limit': max_triangles_per_mesh,
                    'policy': ('roblox_general_mesh' if platform_cap_applies
                               else 'project_profile_per_mesh_budget'),
                    'message': 'El recurso mesh GLB excede el límite por recurso: {} > {}.'.format(
                        resource_triangles, max_triangles_per_mesh)})
        for mesh in glb_report['meshes']:
            for skinning_metrics in mesh.get('skinning', []):
                if skinning_metrics['max_influences'] is not None and skinning_metrics['max_influences'] > 4:
                    export_diagnostics.append({
                        'code': 'ROBLOX_SKIN_INFLUENCE_LIMIT', 'severity': 'error',
                        'node': mesh['node'], 'value': skinning_metrics['max_influences'],
                        'limit': 4,
                        'message': 'La malla supera cuatro influencias por vértice tras exportar.'})
                if skinning_metrics['zero_influence_vertices']:
                    export_diagnostics.append({
                        'code': 'ROBLOX_SKIN_UNWEIGHTED_VERTICES', 'severity': 'error',
                        'node': mesh['node'], 'value': skinning_metrics['zero_influence_vertices'],
                        'message': 'Hay vértices GLB sin influencia de hueso.'})
                if skinning_metrics['non_normalized_vertices']:
                    export_diagnostics.append({
                        'code': 'ROBLOX_SKIN_WEIGHTS_NOT_NORMALIZED', 'severity': 'error',
                        'node': mesh['node'], 'value': skinning_metrics['non_normalized_vertices'],
                        'message': 'Hay vértices cuyos pesos no suman aproximadamente uno.'})
                if skinning_metrics.get('joint_indices_out_of_range'):
                    export_diagnostics.append({
                        'code': 'ROBLOX_SKIN_JOINT_INDEX_INVALID', 'severity': 'error',
                        'node': mesh['node'], 'value': skinning_metrics['joint_indices_out_of_range'],
                        'message': 'Hay influencias que apuntan fuera de la tabla de joints del skin.'})
                if skinning_metrics.get('invalid_weights'):
                    export_diagnostics.append({
                        'code': 'ROBLOX_SKIN_WEIGHT_INVALID', 'severity': 'error',
                        'node': mesh['node'], 'value': skinning_metrics['invalid_weights'],
                        'message': 'Hay pesos GLB negativos o no finitos en las influencias de skin.'})
        for mesh_name in metadata.get('collision_meshes', []):
            collider_mesh = glb_meshes_by_node.get(mesh_name)
            if collider_mesh is None:
                continue
            if collider_mesh['triangles'] == 0:
                export_diagnostics.append({
                    'code': 'ROBLOX_COLLIDER_EMPTY', 'severity': 'error', 'node': mesh_name,
                    'message': 'El collider declarado no contiene triángulos.'})
            if collider_mesh['skin'] is not None:
                export_diagnostics.append({
                    'code': 'ROBLOX_COLLIDER_SKINNED', 'severity': 'error', 'node': mesh_name,
                    'message': 'El collider declarado no puede depender de deformación skinned.'})
            if (max_triangles_per_mesh is not None and
                    resource_triangles_by_index.get(collider_mesh['mesh_index'],
                                                    collider_mesh['triangles']) > max_triangles_per_mesh):
                export_diagnostics.append({
                    'code': 'ROBLOX_COLLIDER_TRIANGLE_LIMIT', 'severity': 'error',
                    'node': mesh_name,
                    'mesh_resource_index': collider_mesh['mesh_index'],
                    'value': resource_triangles_by_index.get(collider_mesh['mesh_index'],
                                                             collider_mesh['triangles']),
                    'limit': max_triangles_per_mesh,
                    'policy': ('roblox_general_mesh'
                               if metadata.get('target') == 'roblox' and max_triangles_per_mesh == 20000
                               else 'project_profile_per_mesh_budget'),
                    'message': 'El recurso GLB del collider excede el presupuesto por malla; simplifícalo antes de exportar.'})
    texture_bake = metadata.get('texture_bake')
    if texture_bake:
        material_by_index = {material['index']: material
                             for material in glb_report['material_details']}
        images_by_index = {image['index']: image
                           for image in glb_report['image_resources']}
        bake_objects_by_name = {entry['object']: entry for entry in bake_manifest['objects']}
        gltf_slots = {
            'base_color': 'base_color',
            'roughness': 'metallic_roughness',
            'metallic': 'metallic_roughness',
            'normal': 'normal',
        }
        for object_name in texture_bake['objects']:
            baked_meshes = [mesh for mesh in glb_report['meshes']
                            if mesh['node'] == object_name]
            if not baked_meshes:
                export_diagnostics.append({
                    'code': 'BAKED_ATLAS_MESH_MISSING', 'severity': 'error',
                    'node': object_name,
                    'message': 'La malla declarada para atlas no aparece como nodo mesh en el GLB.'})
            for mesh in baked_meshes:
                if mesh['material_count'] != 1:
                    export_diagnostics.append({
                        'code': 'BAKED_ATLAS_MATERIAL_COUNT', 'severity': 'error',
                        'node': object_name, 'observed': mesh['material_count'], 'limit': 1,
                        'message': 'El atlas exportado debe resolver a una asignación material por malla.'})
                for material_index in mesh['material_indices']:
                    material_report = material_by_index.get(material_index)
                    if material_report is None:
                        continue
                    for baked_map in texture_bake['maps']:
                        gltf_slot = gltf_slots[baked_map]
                        binding = material_report['maps'][gltf_slot]
                        map_record = bake_objects_by_name[object_name]['maps'][baked_map]
                        if binding is None:
                            export_diagnostics.append({
                                'code': 'BAKED_ATLAS_MAP_MISSING', 'severity': 'error',
                                'node': object_name, 'material': material_report['name'],
                                'map': baked_map, 'gltf_slot': gltf_slot,
                                'message': 'El mapa solicitado no está asignado al canal PBR correspondiente del GLB.'})
                            continue
                        image_report = images_by_index[binding['image_index']]
                        map_record['glb_binding'] = {
                            'material_index': material_index,
                            'material_name': material_report['name'],
                            'slot': gltf_slot,
                            'texture_index': binding['texture_index'],
                            'image_index': binding['image_index'],
                            'image_name': binding['image_name'],
                            'texcoord': binding['texcoord'],
                            'channel': map_record['gltf_channel'],
                            'image_embedded': image_report['embedded'],
                        }
                        if not image_report['embedded'] and not image_report.get('exists', False):
                            export_diagnostics.append({
                                'code': 'BAKED_ATLAS_IMAGE_MISSING', 'severity': 'error',
                                'node': object_name, 'map': baked_map,
                                'image': binding['image_index'],
                                'message': 'El recurso de imagen del mapa no está embebido ni existe como archivo externo.'})
                        dimensions = image_report.get('dimensions')
                        if dimensions and dimensions != [texture_bake['resolution'],
                                                         texture_bake['resolution']]:
                            export_diagnostics.append({
                                'code': 'BAKED_ATLAS_IMAGE_SIZE', 'severity': 'error',
                                'node': object_name, 'map': baked_map,
                                'observed': dimensions,
                                'expected': [texture_bake['resolution'], texture_bake['resolution']],
                                'message': 'La resolución de imagen exportada no coincide con el bake declarado.'})
        (output / 'textures' / 'manifest.json').write_text(
            json.dumps(bake_manifest, indent=2, ensure_ascii=False,
                       allow_nan=False) + '\n')
    if metadata.get('skinning_check'):
        require_skinned_mesh(glb_report, metadata['skinning_check']['mesh'])
    skinning_source = validation_report.get('skinning_check') or {}
    regional_skinning = skinning_source.get('region_validation', {})
    regional_skinning_status = (
        'not_required' if not metadata.get('skinning_check', {}).get('require_region_validation') else
        'verified_in_blender_source' if regional_skinning.get('status') == 'pass' else
        'failed_in_blender_source' if regional_skinning.get('status') == 'fail' else 'unavailable')
    if (metadata.get('skinning_check', {}).get('require_region_validation') and
            regional_skinning_status != 'verified_in_blender_source'):
        export_diagnostics.append({
            'code': 'SKIN_REGION_VALIDATION_UNAVAILABLE', 'severity': 'error',
            'status': regional_skinning_status,
            'message': 'El rig requiere evidencia regional persistida y validada en la malla fuente.'})
    rig_mode = metadata.get('rig_mode')
    if rig_mode is not None:
        has_skin = bool(glb_report.get('skins'))
        has_rigid_joints = bool(metadata.get('roblox_joints'))
        satisfied = {
            'static': not has_skin and not has_rigid_joints,
            'rigid': not has_skin and has_rigid_joints,
            'skinned': has_skin and bool(metadata.get('skinning_check')),
            'hybrid': has_skin and bool(metadata.get('skinning_check')) and has_rigid_joints,
        }.get(rig_mode, False)
        if not satisfied:
            export_diagnostics.append({
                'code': 'RIG_MODE_CONTRACT_UNSATISFIED', 'severity': 'error',
                'rig_mode': rig_mode, 'has_skin': has_skin,
                'skinning_check_declared': bool(metadata.get('skinning_check')),
                'rigid_joints_declared': has_rigid_joints,
                'message': 'El export no satisface el modo de rig declarado por asset.json.'})
    required_channels = metadata.get('glb_required_channels', [])
    motor6d_nodes = {joint['animation_node'] for joint in metadata.get('roblox_joints', [])
                     if joint.get('class') == 'Motor6D' and joint.get('animation_node')}
    required_transform_nodes = {item['node'] for item in required_channels
                                if item['path'] in ('translation', 'rotation', 'scale')}
    missing_motor6d_channels = sorted(motor6d_nodes - required_transform_nodes)
    if missing_motor6d_channels:
        export_diagnostics.append({
            'code': 'MOTOR6D_GLB_CHANNELS_UNDECLARED', 'severity': 'error',
            'nodes': missing_motor6d_channels,
            'message': 'Cada animation_node Motor6D requiere un canal transform declarado en glb_required_channels.'})
    if required_channels:
        required = {(item['node'], item['path']) for item in required_channels}
        if not any(required.issubset({(item['node'], item['path']) for item in animation['channels']})
                   for animation in glb_report['animations']):
            raise RuntimeError('Ningún clip GLB contiene todos los canales requeridos: ' + str(sorted(required)))
    for requirement in metadata.get('glb_motion_requirements', []):
        maximum = requirement.get('maximum_step')
        if maximum is not None and maximum < requirement['minimum_step']:
            raise ValueError('maximum_step no puede ser menor que minimum_step para ' + requirement['node'])
        matching = [channel for animation in glb_report['animations']
                    for channel in animation['channels']
                    if channel['node'] == requirement['node'] and channel['path'] == requirement['path']]
        observed = max((channel.get('max_step', 0.0) for channel in matching), default=0.0)
        if observed < requirement['minimum_step']:
            export_diagnostics.append({
                'code': 'GLB_ANIMATION_MOTION_TOO_SMALL', 'severity': 'error',
                'node': requirement['node'], 'path': requirement['path'],
                'value': observed, 'limit': requirement['minimum_step'],
                'message': 'El movimiento exportado no alcanza el mínimo declarado.'})
        if maximum is not None and observed > maximum:
            export_diagnostics.append({
                'code': 'GLB_ANIMATION_MOTION_TOO_LARGE', 'severity': 'error',
                'node': requirement['node'], 'path': requirement['path'],
                'value': observed, 'limit': maximum,
                'message': 'El paso de movimiento exportado supera el máximo declarado.'})
    collision_meshes = metadata.get('collision_meshes', [])
    if not isinstance(collision_meshes, list) or len(set(collision_meshes)) != len(collision_meshes):
        raise ValueError('collision_meshes debe ser una lista de nombres únicos')
    collider_records = []
    validation_topology = {record['object']: record
                           for record in validation_report.get('mesh_topology', [])}
    for mesh_name in collision_meshes:
        if glb_node_name_counts.get(mesh_name, 0) > 1:
            export_diagnostics.append({'code': 'COLLIDER_NODE_AMBIGUOUS', 'severity': 'error',
                                       'node': mesh_name,
                                       'message': 'El nombre de collider coincide con varios nodos GLB.'})
            continue
        mesh = glb_meshes_by_node.get(mesh_name)
        if mesh is None:
            export_diagnostics.append({'code': 'COLLIDER_MESH_MISSING', 'severity': 'error',
                                       'node': mesh_name,
                                       'message': 'La malla de colisión declarada no aparece en GLB.'})
        else:
            source_topology = validation_topology.get(mesh_name, {})
            collider_shells = source_topology.get('shells', [])
            collider_records.append({'id': mesh_name, 'node': mesh_name,
                                     'triangles': mesh['triangles'],
                                     'resource_triangles': resource_triangles_by_index.get(
                                         mesh['mesh_index'], mesh['triangles']),
                                     'status': 'generated_collision_setup_pending_studio',
                                     'can_collide': True, 'collision_group': None,
                                     'geometry': ('triangle_mesh' if mesh['triangles'] > 0 else 'empty'),
                                     'skinned': mesh['skin'] is not None,
                                     'topology': {
                                         'connected_components': source_topology.get('connected_components'),
                                         'closed_shells': sum(shell['surface_closed'] for shell in collider_shells),
                                         'shells': collider_shells,
                                         'status': ('inspected' if source_topology else 'unavailable')},
                                     'within_target_mesh_budget': (
                                         (resource_triangles_by_index.get(
                                              mesh['mesh_index'], mesh['triangles']) <= max_triangles_per_mesh
                                          if max_triangles_per_mesh is not None else None)
                                         if metadata.get('target') == 'roblox' else None)})
    attachment_records = []
    seen_attachment_ids = set()
    def attachment_frame_from_blender(attachment):
        host_name = attachment['node']
        anchor_name = attachment['blender_anchor']
        host = bpy.context.scene.objects.get(host_name)
        anchor = bpy.context.scene.objects.get(anchor_name)
        if host is None or host.type != 'MESH':
            raise ValueError('El host Blender del attachment no es una malla: ' + host_name)
        if anchor is None or anchor.type != 'EMPTY':
            raise ValueError('El source_anchor del attachment no es Empty: ' + anchor_name)
        scene = bpy.context.scene
        previous_frame = (scene.frame_current, scene.frame_subframe)
        frame = attachment.get('blender_frame', scene.frame_current)
        try:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            host_world = host.matrix_world.copy()
            anchor_world = anchor.matrix_world.copy()
            if export_scale != 1.0:
                from mathutils import Matrix
                unscale = Matrix.Diagonal((1.0 / export_scale, 1.0 / export_scale,
                                           1.0 / export_scale, 1.0))
                host_world = unscale @ host_world
                anchor_world = unscale @ anchor_world
            host_location, host_rotation, _host_scale = host_world.decompose()
            anchor_location = anchor_world.translation.copy()
            anchor_rotation = anchor_world.to_quaternion()
            local_position = host_rotation.inverted() @ (anchor_location - host_location)
            local_rotation = host_rotation.inverted() @ anchor_rotation
            # Blender Z-up to Roblox Y-up, matching the documented import axis mapping.
            basis = Quaternion((math.sqrt(0.5), -math.sqrt(0.5), 0.0, 0.0))
            roblox_position = basis @ local_position
            # export_scale is the source-to-target unit conversion. unit_scale_m
            # only reports physical dimensions and must not be applied twice.
            roblox_position *= export_scale
            roblox_rotation = (basis @ local_rotation @ basis.inverted()).normalized()
            return ([float(value) for value in roblox_position],
                    [float(roblox_rotation.x), float(roblox_rotation.y),
                     float(roblox_rotation.z), float(roblox_rotation.w)])
        finally:
            scene.frame_set(previous_frame[0], subframe=previous_frame[1])
            bpy.context.view_layer.update()

    for attachment in metadata.get('attachments', []):
        identifier, node_name = attachment['id'], attachment['node']
        if identifier in seen_attachment_ids:
            raise ValueError('attachments contiene ids duplicados: ' + identifier)
        seen_attachment_ids.add(identifier)
        if node_name not in glb_nodes_by_name:
            export_diagnostics.append({'code': 'ATTACHMENT_NODE_MISSING', 'severity': 'error',
                                       'attachment': identifier, 'node': node_name,
                                       'message': 'El nodo del attachment lógico no aparece en GLB.'})
        elif glb_node_name_counts.get(node_name, 0) > 1:
            export_diagnostics.append({'code': 'ATTACHMENT_NODE_AMBIGUOUS', 'severity': 'error',
                                       'attachment': identifier, 'node': node_name,
                                       'message': 'El host del attachment coincide con varios nodos GLB.'})
        position_studs = attachment.get('position_studs')
        rotation_quaternion = attachment.get('rotation_quaternion_xyzw')
        transform_status = ('explicit_roblox_local_frame' if position_studs is not None else
                            'frame_not_declared')
        if 'blender_anchor' in attachment:
            try:
                position_studs, rotation_quaternion = attachment_frame_from_blender(attachment)
                transform_status = 'derived_from_blender_anchor_pending_studio'
            except (ValueError, TypeError, OverflowError) as error:
                export_diagnostics.append({'code': 'ATTACHMENT_FRAME_DERIVATION_FAILED',
                                           'severity': 'error', 'attachment': identifier,
                                           'node': node_name,
                                           'source_anchor': attachment.get('blender_anchor'),
                                           'message': str(error)})
        attachment_records.append({'id': identifier, 'source_node': node_name,
                                   'kind': attachment.get('kind', 'generic'),
                                   'position_studs': position_studs,
                                   'rotation_quaternion_xyzw': rotation_quaternion,
                                   'source_anchor': attachment.get('blender_anchor'),
                                   'blender_frame': attachment.get('blender_frame'),
                                   'transform_status': transform_status,
                                   'status': ('ambiguous_source_node'
                                              if glb_node_name_counts.get(node_name, 0) > 1 else
                                              'requires_studio_attachment_creation'
                                              if node_name in glb_nodes_by_name else 'missing_source_node')})
    rigid_joint_records = []
    assembly_specs = []
    root_candidates = [part['id'] for part in metadata.get('parts', [])
                       if isinstance(part, dict) and part.get('role') == 'root']
    root_part = root_candidates[0] if len(root_candidates) == 1 else None
    if len(root_candidates) > 1:
        export_diagnostics.append({'code': 'ROBLOX_ROOT_AMBIGUOUS', 'severity': 'error',
                                   'nodes': root_candidates,
                                   'message': 'Solo se puede declarar un root Roblox para PrimaryPart.'})
    elif root_part is not None:
        if glb_node_name_counts.get(root_part, 0) > 1:
            export_diagnostics.append({'code': 'ROBLOX_ROOT_NODE_AMBIGUOUS', 'severity': 'error',
                                       'node': root_part,
                                       'message': 'El root coincide con varios nodos GLB.'})
        elif ((root_part not in glb_nodes_by_name and metadata.get('rig_mode')) or
              (root_part in glb_nodes_by_name and
               glb_nodes_by_name[root_part].get('mesh_index') is None and
               (metadata.get('rig_mode') or
                any(root_part in (joint.get('part0'), joint.get('part1'))
                    for joint in metadata.get('roblox_joints', []))))):
            export_diagnostics.append({'code': 'ROBLOX_ROOT_MESH_MISSING', 'severity': 'error',
                                       'node': root_part,
                                       'message': 'El root físico debe exportarse como un mesh GLB único.'})
    attachments_by_id = {attachment['id']: attachment
                         for attachment in metadata.get('attachments', [])}
    for joint in metadata.get('roblox_joints', []):
        record = dict(joint)
        assembly_spec = dict(joint)
        for endpoint in ('part0', 'part1'):
            if glb_node_name_counts.get(joint[endpoint], 0) > 1:
                export_diagnostics.append({'code': 'ROBLOX_JOINT_ENDPOINT_AMBIGUOUS', 'severity': 'error',
                                           'joint': joint['id'], 'node': joint[endpoint],
                                           'message': 'El endpoint coincide con varios nodos GLB.'})
            elif joint[endpoint] in glb_nodes_by_name and glb_nodes_by_name[joint[endpoint]].get('mesh_index') is None:
                export_diagnostics.append({'code': 'ROBLOX_JOINT_ENDPOINT_NOT_MESH', 'severity': 'error',
                                           'joint': joint['id'], 'node': joint[endpoint],
                                           'message': 'El endpoint de joint no se exportó como mesh GLB.'})
            elif joint[endpoint] not in glb_nodes_by_name:
                export_diagnostics.append({'code': 'ROBLOX_JOINT_ENDPOINT_MISSING', 'severity': 'error',
                                           'joint': joint['id'], 'node': joint[endpoint],
                                           'message': 'El endpoint de joint no aparece en GLB.'})
        if joint['class'] == 'Motor6D':
            joint_frames_valid = True
            for attachment_field, frame_field in (('attachment0', 'attachment0_frame'),
                                                  ('attachment1', 'attachment1_frame')):
                attachment_spec = attachments_by_id.get(joint[attachment_field], {})
                attachment_record = next((item for item in attachment_records
                                          if item['id'] == joint[attachment_field]), None)
                if (attachment_record and attachment_record.get('position_studs') is not None and
                        attachment_record.get('rotation_quaternion_xyzw') is not None):
                    assembly_spec[frame_field] = (attachment_record['position_studs'],
                                                  attachment_record['rotation_quaternion_xyzw'])
                else:
                    joint_frames_valid = False
                    export_diagnostics.append({
                        'code': 'ROBLOX_JOINT_ATTACHMENT_FRAME_INVALID', 'severity': 'error',
                        'joint': joint['id'], 'attachment': joint[attachment_field],
                        'message': 'Motor6D requiere frame local finito en ambos attachments.'})
            for attachment_id in (joint['attachment0'], joint['attachment1']):
                if attachment_id not in seen_attachment_ids:
                    export_diagnostics.append({'code': 'ROBLOX_JOINT_ATTACHMENT_MISSING', 'severity': 'error',
                                               'joint': joint['id'], 'attachment': attachment_id,
                                               'message': 'Motor6D refiere un attachment lógico no declarado.'})
            if not joint_frames_valid:
                # Keep the manifest diagnostic useful, but prevent generation
                # of a Lua package whose C0/C1 values cannot be constructed.
                continue
        record['status'] = 'pending_studio_mapping'
        rigid_joint_records.append(record)
        assembly_specs.append(assembly_spec)
    assembly_script = None
    assembly_status = 'not_requested'
    collision_visual_names = []
    if collision_meshes:
        for mesh in glb_report['meshes']:
            node_name = mesh['node'] or node_names_by_index.get(mesh['node_index'])
            if node_name in set(collision_meshes):
                continue
            if glb_node_name_counts.get(node_name, 0) > 1:
                export_diagnostics.append({
                    'code': 'COLLISION_VISUAL_NODE_AMBIGUOUS', 'severity': 'error',
                    'node': node_name,
                    'message': 'No se puede aplicar una política de CanCollide por nombre ambiguo: ' +
                               str(node_name)})
                continue
            if node_name is None:
                export_diagnostics.append({
                    'code': 'COLLISION_VISUAL_NODE_UNNAMED', 'severity': 'error',
                    'node_index': mesh['node_index'],
                    'message': 'Cada malla visual requiere nombre único para configurar CanCollide.'})
                continue
            collision_visual_names.append(node_name)
    if rigid_joint_records or root_candidates or collision_meshes:
        generate_roblox_assembly(assembly_specs, output / 'roblox-assembly.luau',
                                 root_part=root_part, colliders=collision_meshes,
                                 noncolliders=collision_visual_names)
        assembly_script = 'roblox-assembly.luau'
        assembly_status = 'generated_pending_studio_mapping'
    else:
        stale_assembly_script = output / 'roblox-assembly.luau'
        if stale_assembly_script.is_file():
            stale_assembly_script.unlink()
    mechanism = metadata.get('mechanism_motion')
    if mechanism is not None:
        if (not isinstance(mechanism, dict) or not isinstance(mechanism.get('joints'), dict) or
                not isinstance(mechanism.get('roots', {}), dict) or
                not isinstance(mechanism.get('clips'), dict)):
            raise ValueError('mechanism_motion requiere joints, roots y clips como objetos')
        motor_ids = {item['id'] for item in assembly_specs if item['class'] == 'Motor6D'}
        effects_payload = json.loads((output / 'roblox-effects.json').read_text())
        effect_ids = {record['id'] for record in effects_payload.get('effects', []) if isinstance(record, dict)}
        effect_kinds = {record['id']: record.get('kind') for record in effects_payload.get('effects', [])
                        if isinstance(record, dict) and isinstance(record.get('id'), str)}
        for record in effects_payload.get('neon_parts', []):
            if isinstance(record, dict) and isinstance(record.get('host_id'), str):
                effect_ids.add(record['host_id'])
                effect_kinds[record['host_id']] = 'neon'
        joint_channels_by_id = {}
        for target, binding in mechanism.get('joints', {}).items():
            if (not isinstance(target, str) or not target or not isinstance(binding, dict) or
                    binding.get('id') not in motor_ids or binding.get('axis') not in ('x', 'y', 'z') or
                    binding.get('type') not in ('joint_angle', 'joint_displacement')):
                raise ValueError('mechanism_motion contiene binding inválido: ' + str(target))
            aliases = joint_channels_by_id.setdefault(
                binding['id'], {'type': binding['type'], 'axes': set()})
            if aliases['type'] != binding['type'] or binding['axis'] in aliases['axes']:
                raise ValueError('Los aliases de un Motor6D deben usar tipo y ejes únicos: ' + binding['id'])
            aliases['axes'].add(binding['axis'])
        root_bindings = mechanism.get('roots', {})
        if len(root_bindings) > 1:
            raise ValueError('mechanism_motion admite un solo binding root por Model')
        for target, binding in root_bindings.items():
            if (not isinstance(target, str) or not target or not isinstance(binding, dict) or
                    binding.get('id') != root_part or root_part is None):
                raise ValueError('mechanism_motion contiene binding root inválido: ' + str(target))
        for target, binding in mechanism.get('effects', {}).items():
            if (not isinstance(target, str) or not target or not isinstance(binding, dict) or
                    binding.get('id') not in effect_ids or
                    binding.get('kind') not in ('light', 'neon', 'particles', 'beam', 'trail') or
                    effect_kinds.get(binding.get('id')) != binding.get('kind')):
                raise ValueError('mechanism_motion contiene binding de efecto inválido: ' + str(target))
        if not (mechanism.get('joints') or mechanism.get('roots') or mechanism.get('effects')) or not mechanism.get('clips'):
            raise ValueError('mechanism_motion requiere bindings y clips no vacíos')
        for clip_name, clip in mechanism['clips'].items():
            if (not isinstance(clip_name, str) or not clip_name or not isinstance(clip, dict) or
                    isinstance(clip.get('duration_s'), bool) or
                    not isinstance(clip.get('duration_s'), (int, float)) or
                    not math.isfinite(clip['duration_s']) or clip['duration_s'] <= 0 or
                    ('loop' in clip and not isinstance(clip['loop'], bool)) or
                    not isinstance(clip.get('targets'), dict) or
                    not isinstance(clip.get('roots', {}), dict) or
                    not isinstance(clip.get('effects', {}), dict) or
                    not isinstance(clip.get('events', []), list) or
                    not (clip.get('targets') or clip.get('roots') or clip.get('effects') or clip.get('events')) or
                    clip.get('root_motion', 'none') not in ('none', 'runtime')):
                raise ValueError('mechanism_motion contiene clip inválido: ' + str(clip_name))
            if bool(clip.get('roots')) != (clip.get('root_motion', 'none') == 'runtime'):
                raise ValueError('root_motion runtime requiere tracks roots y viceversa: ' + str(clip_name))
            for target, value in clip['targets'].items():
                if clip.get('loop', False):
                    keys = value.get('keys') if isinstance(value, dict) else None
                    closes = False
                    if (isinstance(keys, list) and len(keys) >= 2 and
                            all(isinstance(key, (list, tuple)) and len(key) == 2 for key in keys)):
                        first_value, last_value = keys[0][1], keys[-1][1]
                        numeric_pair = all(not isinstance(number, bool) and
                                           isinstance(number, (int, float)) and math.isfinite(number)
                                           for number in (first_value, last_value))
                        closes = numeric_pair and math.isclose(
                            first_value, last_value, rel_tol=0.0, abs_tol=1e-6)
                        joint_binding = mechanism['joints'].get(target)
                        if (numeric_pair and isinstance(joint_binding, dict) and
                                joint_binding.get('type') == 'joint_angle'):
                            closes = abs(math.remainder(last_value - first_value, 2.0 * math.pi)) <= 1e-6
                    invalid_value = (not isinstance(value, dict) or
                        set(value) != {'keys', 'interpolation'} or
                        value.get('interpolation') not in ('linear', 'smooth') or
                        not isinstance(keys, list) or len(keys) < 3 or
                        any(not isinstance(key, (list, tuple)) or len(key) != 2 or
                            isinstance(key[0], bool) or not isinstance(key[0], (int, float)) or
                            not math.isfinite(key[0]) or isinstance(key[1], bool) or
                            not isinstance(key[1], (int, float)) or not math.isfinite(key[1])
                            for key in keys) or
                        (isinstance(keys, list) and len(keys) >= 2 and (
                            keys[0][0] != 0 or keys[-1][0] != clip['duration_s'] or
                            not closes or
                            any(right[0] <= left[0] for left, right in zip(keys, keys[1:])))))
                else:
                    if isinstance(value, dict):
                        keys = value.get('keys')
                        invalid_value = (set(value) != {'keys', 'interpolation'} or
                            value.get('interpolation') not in ('linear', 'smooth') or
                            not isinstance(keys, list) or len(keys) < 2 or
                            any(not isinstance(key, (list, tuple)) or len(key) != 2 or
                                isinstance(key[0], bool) or not isinstance(key[0], (int, float)) or
                                not math.isfinite(key[0]) or isinstance(key[1], bool) or
                                not isinstance(key[1], (int, float)) or not math.isfinite(key[1])
                                for key in keys) or
                            (isinstance(keys, list) and len(keys) >= 2 and (
                                keys[0][0] != 0 or keys[-1][0] != clip['duration_s'] or
                                any(right[0] <= left[0] for left, right in zip(keys, keys[1:])))))
                    else:
                        invalid_value = (isinstance(value, bool) or
                            not isinstance(value, (int, float)) or not math.isfinite(value))
                if target not in mechanism['joints'] or invalid_value:
                    raise ValueError('mechanism_motion contiene target inválido: ' + str(target))
            for target, value in clip.get('roots', {}).items():
                if (target not in root_bindings or not isinstance(value, dict) or
                        not value or set(value) - {'translation', 'rotation', 'yaw'}):
                    raise ValueError('mechanism_motion contiene root transform inválido: ' + str(target))
                for channel, root_track in value.items():
                    keys = root_track.get('keys') if isinstance(root_track, dict) else None
                    invalid_value = (not isinstance(root_track, dict) or
                        set(root_track) != {'keys', 'interpolation'} or
                        root_track.get('interpolation') not in ('linear', 'smooth') or
                        not isinstance(keys, list) or len(keys) < 2 or
                        any(not isinstance(key, (list, tuple)) or len(key) != 2 or
                            isinstance(key[0], bool) or not isinstance(key[0], (int, float)) or
                            not math.isfinite(key[0]) or
                            (channel == 'translation' and
                             (not isinstance(key[1], (list, tuple)) or len(key[1]) != 3 or
                              any(isinstance(component, bool) or
                                  not isinstance(component, (int, float)) or not math.isfinite(component)
                                  for component in key[1]))) or
                            (channel == 'rotation' and
                             (not isinstance(key[1], (list, tuple)) or len(key[1]) != 3 or
                              any(isinstance(component, bool) or not isinstance(component, (int, float)) or
                                  not math.isfinite(component) for component in key[1]))) or
                            (channel == 'yaw' and (isinstance(key[1], bool) or
                             not isinstance(key[1], (int, float)) or not math.isfinite(key[1])))
                            for key in keys) or
                        (isinstance(keys, list) and len(keys) >= 2 and (
                            keys[0][0] != 0 or keys[-1][0] != clip['duration_s'] or
                            any(right[0] <= left[0] or right[0] > clip['duration_s']
                                for left, right in zip(keys, keys[1:])))))
                    if invalid_value:
                        raise ValueError('mechanism_motion contiene root channel inválido: ' + str(target))
                    if clip.get('loop', False):
                        if len(keys) < 3:
                            raise ValueError('root loop requiere tres claves: ' + str(target))
                        if channel == 'translation':
                            closes = all(abs(first - last) <= 1e-6
                                         for first, last in zip(keys[0][1], keys[-1][1]))
                        elif channel == 'rotation':
                            closes = all(abs(math.remainder(first - last, 2.0 * math.pi)) <= 1e-6
                                         for first, last in zip(keys[0][1], keys[-1][1]))
                        else:
                            difference = (keys[0][1] - keys[-1][1] + math.pi) % (2 * math.pi) - math.pi
                            closes = abs(difference) <= 1e-6
                        if not closes:
                            raise ValueError('root loop debe cerrar en la pose inicial: ' + str(target))
            for target, change in clip.get('effects', {}).items():
                if clip.get('loop', False):
                    keys = change.get('keys') if isinstance(change, dict) else None
                    invalid_change = (not isinstance(change, dict) or set(change) != {'keys'} or
                        not isinstance(keys, list) or len(keys) < 2 or
                        any(not isinstance(key, (list, tuple)) or len(key) != 2 or
                            isinstance(key[0], bool) or not isinstance(key[0], (int, float)) or
                            not math.isfinite(key[0]) or type(key[1]) is not bool for key in keys) or
                        (isinstance(keys, list) and len(keys) >= 2 and (
                            keys[0][0] != 0 or keys[-1][0] != clip['duration_s'] or
                            any(right[0] <= left[0] for left, right in zip(keys, keys[1:])))))
                else:
                    invalid_change = (not isinstance(change, dict) or
                        type(change.get('initial')) is not bool or type(change.get('final')) is not bool)
                if target not in mechanism.get('effects', {}) or invalid_change:
                    raise ValueError('mechanism_motion contiene estado de efecto inválido: ' + str(target))
        generate_mechanism_runtime(output / 'motion-runtime.luau')
        runtime_mechanism = copy.deepcopy(mechanism)
        for clip in runtime_mechanism['clips'].values():
            for root_channels in clip.get('roots', {}).values():
                for key in root_channels.get('translation', {}).get('keys', []):
                    x, y, z = key[1]
                    key[1] = [float(x) * export_scale, float(z) * export_scale,
                              -float(y) * export_scale]
        (output / 'motion-runtime.json').write_text(json.dumps(
            runtime_mechanism, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
        generate_mechanism_config(runtime_mechanism, output / 'motion-runtime-config.luau')
    else:
        for filename in ('motion-runtime.luau', 'motion-runtime.json',
                         'motion-runtime-config.luau'):
            stale = output / filename
            if stale.is_file():
                stale.unlink()
    destruction = metadata.get('destruction_motion')
    if destruction is not None:
        mesh_names = [mesh['node'] or node_names_by_index.get(mesh['node_index'])
                      for mesh in glb_report['meshes']]
        validate_destruction_spec(destruction, mesh_names)
        generate_destruction_runtime(output / 'destruction-runtime.luau')
        (output / 'destruction-runtime.json').write_text(json.dumps(
            destruction, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
        generate_destruction_config(
            destruction, output / 'destruction-runtime-config.luau', 'kinematic destruction')
    else:
        for filename in ('destruction-runtime.luau', 'destruction-runtime.json',
                         'destruction-runtime-config.luau'):
            stale = output / filename
            if stale.is_file():
                stale.unlink()
    physical_release = metadata.get('physical_release')
    if physical_release is not None:
        mesh_names = [mesh['node'] or node_names_by_index.get(mesh['node_index'])
                      for mesh in glb_report['meshes']]
        effects_payload = json.loads((output / 'roblox-effects.json').read_text())
        validate_physical_release_spec(
            physical_release, mesh_names, destruction,
            exported_effects=effects_payload.get('effects', []))
        generate_physical_release_runtime(output / 'physical-release.luau')
        (output / 'physical-release.json').write_text(json.dumps(
            physical_release, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
        generate_destruction_config(
            physical_release, output / 'physical-release-config.luau', 'physical release')
    else:
        for filename in ('physical-release.luau', 'physical-release.json',
                         'physical-release-config.luau'):
            stale = output / filename
            if stale.is_file():
                stale.unlink()
    hybrid_path = output / 'hybrid-destruction.luau'
    if destruction is not None and physical_release is not None:
        generate_hybrid_destruction_runtime(hybrid_path)
    elif hybrid_path.is_file():
        hybrid_path.unlink()
    topology_codes = {'MESH_BOUNDARY_EDGES', 'MESH_NONMANIFOLD_EDGES',
                      'MESH_WIRE_EDGES', 'MESH_LOOSE_VERTICES',
                      'MESH_INCONSISTENT_WINDING', 'MESH_DEGENERATE_TRIANGLES',
                      'MESH_NONFINITE_TRIANGLES', 'MESH_TOPOLOGY_THRESHOLD_EXCEEDED',
                      'MESH_COMPONENTS_EXCEEDED',
                      'MESH_SURFACE_POLICY_REQUIRED',
                      'MESH_SHELL_INWARD', 'MESH_SHELL_ZERO_VOLUME',
                      'SWEEP_ADAPTIVE_TOLERANCE_CAPPED',
                      'MESH_SHELL_ORIENTATION_INDETERMINATE'}
    for item in validation_report.get('diagnostics', []):
        if not isinstance(item, dict) or item.get('code') not in topology_codes:
            continue
        exported_item = dict(item)
        exported_item['source'] = 'validation.json'
        if item.get('severity') == 'error':
            export_diagnostics.append(exported_item)
        elif item.get('severity') == 'warning':
            export_warnings.append(exported_item)
    glb_report['export_validation'] = {
        'status': 'fail' if export_diagnostics else 'pass',
        'target': metadata.get('target', 'custom'), 'diagnostics': export_diagnostics,
        'warnings': export_warnings}
    for filename in ('model.glb', 'model.fbx'):
        path = output / filename
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError('Exportación vacía: ' + filename)
    inspection_tmp = output / '.glb-inspection.tmp'
    inspection_tmp.write_text(json.dumps(glb_report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    inspection_tmp.replace(output / 'glb-inspection.json')
    validation_status = validation_report.get('status', 'not_run')
    review_path = asset / 'visual-review.json'
    review_status = 'not_reviewed'
    if review_path.is_file():
        review = json.loads(review_path.read_text())
        expected_review_hashes = review.get('render_sha256', {})
        review_images = ('renders/contact-sheet.png', 'renders/thumbnail.png')
        review_status = ('current' if all(
            isinstance(expected_review_hashes.get(relative), str) and
            (asset / relative).is_file() and
            hashlib.sha256((asset / relative).read_bytes()).hexdigest() ==
            expected_review_hashes[relative] for relative in review_images) else 'stale')
    animation_records = []
    interchange_animation_records = []
    asset_id = metadata.get('id', asset.name)
    animation_names = set()

    def resource_slug(value):
        slug = re.sub(r'[^a-z0-9]+', '-', str(value or '').lower()).strip('-')
        return slug or 'unnamed'

    def animation_logical_id(format_name, name):
        digest = hashlib.sha256(name.encode('utf-8')).hexdigest()[:16]
        return 'animation:{}:{}:{}:{}'.format(
            resource_slug(asset_id), format_name, resource_slug(name), digest)

    for animation_index, animation in enumerate(glb_report['animations'], 1):
        animation_name = animation.get('name') or 'animation-{:03d}'.format(animation_index)
        if not isinstance(animation_name, str):
            raise ValueError('El nombre de animación GLB debe ser texto')
        animation_key = ('glb', animation_name)
        if animation_key in animation_names:
            raise ValueError('Animaciones GLB con nombre duplicado no tienen identidad lógica inequívoca: ' +
                             animation_name)
        animation_names.add(animation_key)
        bindings = [{'source_object': channel.get('node') or
                                      'Node_{}'.format(channel['node_index']),
                     'source_node': channel.get('node') or
                                    'Node_{}'.format(channel['node_index']),
                     'source_node_index': channel['node_index'],
                     'source_action': animation_name, 'path': channel['path'],
                     'status': 'pending_studio_mapping',
                     'round_trip_status': 'verified_in_glb',
                     'round_trip_metrics': {
                         'keyframe_count': channel['keyframes'],
                         'time_range_seconds': [channel['time_min'][0], channel['time_max'][0]],
                         'max_step': channel.get('max_step'),
                         'metric_space': 'gltf_seconds'}}
                    for channel in animation['channels']]
        if len(bindings) != animation['channel_count']:
            raise RuntimeError('El resumen de canales GLB perdió bindings de ' + animation_name)
        channel_times = [value[0] for channel in animation['channels']
                         for value in (channel.get('time_min'), channel.get('time_max'))
                         if isinstance(value, list) and value and
                         isinstance(value[0], (int, float)) and math.isfinite(value[0])]
        glb_time_range = ([min(channel_times), max(channel_times)]
                          if channel_times else [0.0, 0.0])
        interchange_animation_records.append({'logical_id': animation_logical_id('glb', animation_name),
                                  'name': animation_name, 'format': 'glb', 'file': 'model.glb',
                                  'duration_seconds': animation['duration_seconds'],
                                  'time_origin_seconds': glb_time_range[0],
                                  'time_range_seconds': glb_time_range,
                                  'fps_expected': scene.render.fps / scene.render.fps_base,
                                  'looped': metadata.get('gltf_animation_looped', False),
                                  'channels': animation['channel_count'],
                                  'bindings': bindings,
                                  'resource_id': None, 'status': 'pending_upload_or_studio_binding'})
    clip_records_by_name = {record['name']: record for record in records} if clips else {}
    fbx_binding_inspection = {}
    fbx_clip_inspections = {}
    fbx_inspection_path = output / 'animations' / 'inspection.json'
    if fbx_inspection_path.is_file():
        fbx_inspection = json.loads(fbx_inspection_path.read_text())
        for inspected_clip in fbx_inspection.get('clips', []):
            fbx_clip_inspections[inspected_clip['name']] = inspected_clip
            fbx_binding_inspection[inspected_clip['name']] = {
                (binding['source_object'], binding['source_node'], binding.get('source_action'),
                 binding.get('path')): binding
                for binding in inspected_clip.get('action_bindings', [])}
    for clip in clips:
        animation_key = ('fbx', clip['name'])
        if animation_key in animation_names:
            raise ValueError('Nombre de clip FBX duplicado: ' + clip['name'])
        animation_names.add(animation_key)
        clip_record = clip_records_by_name.get(clip['name'], {})
        inspected_clip = fbx_clip_inspections.get(clip['name'], {})
        bindings = []
        inspected_bindings = fbx_binding_inspection.get(clip['name'], {})
        for source_binding in clip_record.get('action_bindings', []):
            key = (source_binding['source_object'], source_binding['source_node'],
                   source_binding.get('source_action'), source_binding.get('path'))
            inspected = inspected_bindings.get(key)
            binding = dict(source_binding)
            binding['round_trip_status'] = (
                'verified_in_fbx_round_trip' if inspected and
                inspected.get('round_trip_status') == 'pass' else
                'comparison_failed' if inspected and
                inspected.get('round_trip_status') == 'comparison_failed' else
                'source_channel_unresolved' if source_binding['status'] ==
                'source_channel_unresolved' else 'not_checked')
            if (source_binding['status'] == 'pending_studio_mapping' and
                    (not inspected or not isinstance(inspected.get('round_trip_metrics'), dict))):
                raise RuntimeError('El inspector no produjo evidencia para el binding FBX {} / {} / {}'.format(
                    clip['name'], source_binding['source_object'], source_binding['source_node']))
            if inspected and inspected.get('imported_action'):
                binding['imported_action'] = inspected['imported_action']
            if inspected and inspected.get('round_trip_metrics'):
                binding['round_trip_metrics'] = inspected['round_trip_metrics']
            bindings.append(binding)
        clip_round_trip_status = ('pass' if bindings and all(
            binding.get('round_trip_status') == 'verified_in_fbx_round_trip'
            for binding in bindings) else 'partial')
        animation_records.append({'logical_id': animation_logical_id('fbx', clip['name']),
                                  'name': clip['name'], 'format': 'fbx',
                                  'file': 'animations/' + clip['name'] + '.fbx',
                                  'looped': clip.get('loop', False),
                                  'priority': clip.get('priority', 'Action'),
                                  **({'active_joints': clip['active_joints']}
                                     if clip.get('active_joints') is not None else {}),
                                  'root_motion': clip['root_motion'],
                                  'root_motion_check': {
                                      'status': ('pass' if inspected_clip.get('root_motion_mode') ==
                                                 clip['root_motion'] else 'not_checked'),
                                      'mode': clip['root_motion'],
                                      'armatures': [
                                          {'name': rig.get('name'), **rig['in_place']}
                                          for rig in inspected_clip.get('rigs', [])
                                          if rig.get('in_place') is not None],
                                      'rigid_rigs': inspected_clip.get('rigid_in_place', []),
                                      'explicit_delta': inspected_clip.get('root_motion')},
                                  'frame_range': inspected_clip.get('frame_range'),
                                  'fps': inspected_clip.get('fps'),
                                  'fps_expected': inspected_clip.get('fps_expected'),
                                  'fps_tolerance': inspected_clip.get('fps_tolerance'),
                                  'fps_evidence': inspected_clip.get('fps_evidence'),
                                  'expected_animated_objects': inspected_clip.get(
                                      'expected_animated_objects'),
                                  'observed_animated_objects': inspected_clip.get(
                                      'observed_animated_objects'),
                                  'round_trip_status': clip_round_trip_status,
                                  'duration_seconds': (clip['end'] - clip['start']) /
                                  (bpy.context.scene.render.fps / bpy.context.scene.render.fps_base),
                                  'bindings': bindings,
                                  'resource_id': None, 'status': 'pending_upload_or_studio_binding'})
    texture_records = []
    for image in glb_report.get('image_resources', []):
        digest = image.get('sha256')
        if digest:
            source_key = digest
        else:
            unresolved_identity = image.get('uri') or image.get('name') or 'image-index-{}'.format(image['index'])
            source_key = 'unresolved-' + hashlib.sha256(
                str(unresolved_identity).encode('utf-8')).hexdigest()[:16] + '-index-{}'.format(image['index'])
        texture_records.append({'logical_id': 'texture:{}:{}'.format(
                                    resource_slug(asset_id), source_key),
                                'index': image['index'], 'name': image['name'],
                                'sha256': digest, 'source_uri': image.get('uri'),
                                'content_id': image.get('content_id'),
                                'content_unique': image.get('content_unique', True),
                                'duplicate_of_index': image.get('duplicate_of_index'),
                                'bytes': image.get('bytes'),
                                'embedded': image['embedded'], 'mime_type': image.get('mime_type'),
                                'dimensions': image.get('dimensions'),
                                'resource_id': None,
                                'status': ('pending_upload_or_studio_binding' if digest
                                           else 'source_content_unresolved')})
    # GLB scene actions are retained as interchange evidence, but Roblox
    # Animator requires named clip resources (FBX) with independently managed IDs.
    animation_player_records = animation_records
    animation_manifest_records = []
    for animation in animation_player_records:
        animation_path = output / animation['file']
        if not animation_path.is_file() or animation_path.stat().st_size <= 0:
            raise RuntimeError('Archivo de animación ausente o vacío para el manifest: ' +
                               animation['file'])
        animation['file_bytes'] = animation_path.stat().st_size
        animation['file_sha256'] = hashlib.sha256(animation_path.read_bytes()).hexdigest()
        record = {key: animation[key] for key in (
            'logical_id', 'name', 'format', 'file', 'file_bytes', 'file_sha256',
            'duration_seconds', 'looped', 'resource_id', 'status')}
        if 'priority' in animation:
            record['priority'] = animation['priority']
        if 'active_joints' in animation:
            record['active_joints'] = animation['active_joints']
        for key in ('channels', 'fps_expected', 'time_origin_seconds', 'time_range_seconds'):
            if key in animation:
                record[key] = animation[key]
        bindings = animation.get('bindings', [])
        verified_statuses = {'verified_in_glb', 'verified_in_fbx_round_trip'}
        record['verification'] = {
            'round_trip_status': animation.get(
                'round_trip_status', 'verified_in_glb' if animation.get('format') == 'glb' else 'not_checked'),
            'binding_count': len(bindings),
            'verified_binding_count': sum(binding.get('round_trip_status') in verified_statuses
                                          for binding in bindings if isinstance(binding, dict)),
            'bindings': [{'source_node': binding.get('source_node'),
                          'source_node_index': binding.get('source_node_index'),
                          'path': binding.get('path'),
                          'round_trip_status': binding.get('round_trip_status')}
                         for binding in bindings if isinstance(binding, dict)],
            'frame_range': animation.get('frame_range'),
        }
        animation['verification'] = record['verification']
        animation_manifest_records.append(record)
    animation_manifest = {
        'schema_version': 1,
        'asset_id': metadata.get('id', asset.name),
        'player_module': 'animation-player.luau',
        'status': 'pending_studio_upload' if animation_manifest_records else 'no_animations',
        'animations': animation_manifest_records,
        'interchange_animations': interchange_animation_records,
        'limitations': [
            'resource_id permanece null hasta subir y mapear el clip en Roblox Studio.',
            'La presencia y reimportación del archivo no demuestra playback en Roblox.'
        ]}
    animation_manifest_path = output / 'animations' / 'manifest.json'
    animation_manifest_path.parent.mkdir(parents=True, exist_ok=True)
    animation_manifest_path.write_text(json.dumps(
        animation_manifest, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    generate_animation_player(animation_player_records,
                              output / 'animations' / 'animation-player.luau')
    package_files = []
    for packaged_file in sorted(path for path in output.rglob('*')
                                if path.is_file() and path.name != 'roblox-import-manifest.json'):
        package_files.append({'path': packaged_file.relative_to(output).as_posix(),
                              'bytes': packaged_file.stat().st_size,
                              'sha256': hashlib.sha256(packaged_file.read_bytes()).hexdigest()})
    packaged_paths = {record['path'] for record in package_files}
    packaged_hashes = {record['path']: record['sha256'] for record in package_files}
    packaged_records_by_path = {record['path']: record for record in package_files}
    if len(packaged_paths) != len(package_files):
        raise RuntimeError('El inventario contiene rutas de archivo duplicadas')
    required_package_files = {'model.glb', 'model.fbx', 'validation.json', 'roblox-effects.json',
                              'roblox-effects.luau', 'animations/manifest.json',
                              'animations/animation-player.luau'}
    if assembly_script:
        required_package_files.add(assembly_script)
    if mechanism is not None:
        required_package_files.update(('motion-runtime.luau', 'motion-runtime.json',
                                       'motion-runtime-config.luau'))
    if destruction is not None:
        required_package_files.update(('destruction-runtime.luau', 'destruction-runtime.json',
                                       'destruction-runtime-config.luau'))
    if physical_release is not None:
        required_package_files.update(('physical-release.luau', 'physical-release.json',
                                       'physical-release-config.luau'))
    if destruction is not None and physical_release is not None:
        required_package_files.add('hybrid-destruction.luau')
    required_package_files.add('environment.json')
    missing_package_files = sorted(required_package_files - packaged_paths)
    if missing_package_files:
        raise RuntimeError('Faltan artefactos obligatorios del handoff: ' +
                           ', '.join(missing_package_files))
    animation_ids_in_manifest = [record['logical_id'] for record in animation_records]
    if len(animation_ids_in_manifest) != len(set(animation_ids_in_manifest)):
        raise RuntimeError('El manifest generó IDs lógicos de animación duplicados')
    expected_fbx_clips = {clip['name']: clip for clip in clips}
    fbx_animation_records = [record for record in animation_records if record.get('format') == 'fbx']
    fbx_animation_by_name = {record['name']: record for record in fbx_animation_records}
    if (len(fbx_animation_by_name) != len(fbx_animation_records) or
            set(fbx_animation_by_name) != set(expected_fbx_clips)):
        raise RuntimeError('Los registros FBX del handoff no coinciden con los clips solicitados: ' +
                           json.dumps({'expected': sorted(expected_fbx_clips),
                                       'manifest': sorted(fbx_animation_by_name)}, ensure_ascii=False))
    for name, clip in expected_fbx_clips.items():
        animation = fbx_animation_by_name[name]
        if (animation.get('file') != 'animations/' + name + '.fbx' or
                animation.get('root_motion') != clip['root_motion'] or
                animation.get('root_motion_check', {}).get('status') != 'pass' or
                animation.get('root_motion_check', {}).get('mode') != clip['root_motion'] or
                animation.get('frame_range', {}).get('expected') != [clip['start'], clip['end']] or
                animation.get('frame_range', {}).get('verified') is not True):
            raise RuntimeError('El registro lógico FBX no coincide con su clip validado: ' + name)
        if motor6d_nodes:
            verified_endpoints = {binding.get('source_node') for binding in animation.get('bindings', [])
                                  if binding.get('path') in ('translation', 'rotation',
                                                             'location', 'rotation_euler',
                                                             'rotation_quaternion', 'scale') and
                                  binding.get('round_trip_status') == 'verified_in_fbx_round_trip'}
            expected_endpoints = set(clip.get('active_joints', motor6d_nodes))
            unknown_endpoints = sorted(expected_endpoints - motor6d_nodes)
            if unknown_endpoints:
                raise RuntimeError('El clip FBX {} declara active_joints desconocidos: {}'.format(
                    name, ', '.join(unknown_endpoints)))
            missing_endpoints = sorted(expected_endpoints - verified_endpoints)
            if missing_endpoints:
                failures = [{'node': binding.get('source_node'),
                             'path': binding.get('path'),
                             'status': binding.get('round_trip_status'),
                             'metrics': binding.get('round_trip_metrics')}
                            for binding in animation.get('bindings', [])
                            if binding.get('source_node') in missing_endpoints]
                raise RuntimeError('El clip FBX {} no conserva bindings transform verificados '
                    'para todos los animation_node Motor6D: {}; evidencia={}'.format(
                        name, ', '.join(missing_endpoints),
                        json.dumps(failures, ensure_ascii=False)))
    for animation in animation_records:
        if animation['file'] not in packaged_paths:
            raise RuntimeError('Archivo de animación ausente del paquete: ' + animation['file'])
        file_record = packaged_records_by_path[animation['file']]
        animation['file_bytes'] = file_record['bytes']
        animation['file_sha256'] = file_record['sha256']
    if (len(animation_manifest_records) != len(animation_records) or
            any(record != {key: animation[key] for key in record}
                for record, animation in zip(animation_manifest_records, animation_records))):
        raise RuntimeError('El manifest de animaciones cambió respecto a sus registros fuente')
    for image in glb_report.get('image_resources', []):
        if image.get('embedded'):
            continue
        uri = image.get('uri')
        parsed_uri = urlsplit(uri or '')
        decoded_path = unquote(parsed_uri.path)
        relative_path = PurePosixPath(decoded_path)
        if (not uri or parsed_uri.scheme or parsed_uri.netloc or parsed_uri.query or
                parsed_uri.fragment or not decoded_path or relative_path.is_absolute() or '\\' in decoded_path or
                any(part in ('', '.', '..') for part in relative_path.parts)):
            raise RuntimeError('La textura externa no tiene una ruta local empaquetable: ' + str(uri))
        package_path = relative_path.as_posix()
        if package_path not in packaged_paths:
            raise RuntimeError('La textura externa no está incluida en el paquete: ' + package_path)
        if not image.get('sha256') or image['sha256'] != packaged_hashes[package_path]:
            raise RuntimeError('El hash de la textura externa no coincide con el recurso empaquetado: ' +
                               package_path)
    static_fbx_report = json.loads((output / 'fbx-inspection.json').read_text())
    if clips and (static_fbx_report.get('status') != 'pass' or
                  static_fbx_report.get('source_frame') != rest_pose_frame):
        raise RuntimeError('El FBX base no conserva el frame rest_pose_frame declarado')
    base_pose_record = {
        'frame': rest_pose_frame if clips else None,
        'file': 'model.fbx',
        'glb_scene_frame': rest_pose_frame if clips else None,
        'status': ('declared_pose_round_trip_pass' if clips else 'not_applicable'),
        'evidence_file': 'fbx-inspection.json'}
    clip_inspection_path = output / 'animations' / 'inspection.json'
    clip_inspection = (json.loads(clip_inspection_path.read_text())
                       if clip_inspection_path.is_file() else None)
    if clips:
        expected_clip_names = [clip['name'] for clip in clips]
        inspected_clips = clip_inspection.get('clips', []) if clip_inspection else []
        inspected_clip_names = [record.get('name') for record in inspected_clips
                                if isinstance(record, dict)]
        if (clip_inspection is None or clip_inspection.get('status') not in ('pass', 'partial') or
                len(inspected_clip_names) != len(inspected_clips) or
                len(inspected_clip_names) != len(set(inspected_clip_names)) or
                set(inspected_clip_names) != set(expected_clip_names)):
            raise RuntimeError('El inventario de clips inspeccionados no coincide con los clips exportados: ' +
                               json.dumps({'expected': expected_clip_names,
                                           'inspected': inspected_clip_names}, ensure_ascii=False))
        inspected_by_name = {record['name']: record for record in inspected_clips}
        for clip in clips:
            inspected = inspected_by_name[clip['name']]
            if (inspected.get('status') not in ('pass', 'partial') or
                    inspected.get('root_motion_mode') != clip['root_motion']):
                raise RuntimeError('El clip FBX no pasó o cambió su modo root_motion: ' + clip['name'])
            frame_report = inspected.get('frame_range', {})
            if not isinstance(frame_report, dict):
                frame_report = {}
            observed_ranges = frame_report.get('observed_actions', [])
            if (not frame_report.get('verified') or not observed_ranges or
                    any(not isinstance(record, dict) or
                        not isinstance(record.get('object'), str) or not record['object'] or
                        isinstance(record.get('start'), bool) or
                        not isinstance(record.get('start'), (int, float)) or
                        not math.isfinite(record['start']) or
                        isinstance(record.get('end'), bool) or
                        not isinstance(record.get('end'), (int, float)) or
                        not math.isfinite(record['end'])
                        for record in observed_ranges) or
                    len({record.get('object') for record in observed_ranges}) != len(observed_ranges) or
                    any(abs(record.get('start', float('inf')) - clip['start']) > 0.1 or
                        abs(record.get('end', float('-inf')) - clip['end']) > 0.1
                        for record in observed_ranges)):
                raise RuntimeError('El clip FBX no tiene rango de frames verificado: ' + clip['name'])
            expected_fps = clip_records_by_name[clip['name']]['fps']
            imported_fps = inspected.get('fps')
            reported_expected_fps = inspected.get('fps_expected')
            fps_tolerance = inspected.get('fps_tolerance')
            if (inspected.get('fps_evidence') != 'reimported_scene_fps_from_fbx_global_settings' or
                    isinstance(imported_fps, bool) or not isinstance(imported_fps, (int, float)) or
                    not math.isfinite(imported_fps) or isinstance(fps_tolerance, bool) or
                    isinstance(reported_expected_fps, bool) or
                    not isinstance(reported_expected_fps, (int, float)) or
                    not math.isfinite(reported_expected_fps) or
                    not isinstance(fps_tolerance, (int, float)) or not math.isfinite(fps_tolerance) or
                    fps_tolerance < 0 or abs(imported_fps - expected_fps) > fps_tolerance or
                    abs(reported_expected_fps - expected_fps) > fps_tolerance):
                raise RuntimeError('El clip FBX no tiene FPS de reimportación coincidente: ' + clip['name'])
            expected_animated = sorted(
                [rig['name'] for rig in clip_records_by_name[clip['name']].get('rigs', [])
                 if rig.get('animated')] +
                clip_records_by_name[clip['name']].get('rigid_animated', []))
            expected_animated = set(expected_animated)
            object_parents = {obj.name: obj.parent.name if obj.parent else None
                              for obj in main_selection}
            grew = True
            while grew:
                grew = False
                for object_name, parent_name in object_parents.items():
                    if object_name not in expected_animated and parent_name in expected_animated:
                        expected_animated.add(object_name)
                        grew = True
            expected_animated = sorted(expected_animated)
            inspected_expected = animation.get('expected_animated_objects')
            observed_animated = animation.get('observed_animated_objects')
            if (not isinstance(inspected_expected, list) or
                    any(not isinstance(name, str) or not name for name in inspected_expected) or
                    not set(inspected_expected).issubset(set(expected_animated)) or
                    not isinstance(observed_animated, list) or
                    any(not isinstance(name, str) or not name for name in observed_animated) or
                    len(observed_animated) != len(set(observed_animated)) or
                    not set(observed_animated).issubset(set(expected_animated))):
                raise RuntimeError('El clip FBX contiene acciones extra o no conserva el inventario de objetos animados: ' +
                    '{}; esperado={}, inspeccionado={}, observado={}'.format(
                        clip['name'], expected_animated, inspected_expected, observed_animated) +
                    '; acciones fuente={}, jerarquía raíz={}'.format(
                        clip_records_by_name[clip['name']].get('rigid_animated'),
                        [name for name in expected_animated
                         if object_parents.get(name) is None]) +
                    '; declaración recibida por inspector={}'.format(
                        fbx_clip_inspections.get(clip['name'], {}).get(
                            'declared_animated_objects')) +
                    '; padres fuente inspector={}'.format(
                        fbx_clip_inspections.get(clip['name'], {}).get(
                            'source_hierarchy_parents')))
            if clip['root_motion'] == 'in_place' and not (
                    inspected.get('rigid_in_place') or
                    any(rig.get('in_place') is not None for rig in inspected.get('rigs', []))):
                raise RuntimeError('El clip in_place carece de métricas de raíz verificables: ' + clip['name'])
    glb_inspection_status = ('pass' if glb_report.get('inspection_level') == 'binary'
                             else 'metadata_only')
    clip_inspection_status = clip_inspection.get('status') if clip_inspection else 'not_applicable'
    exchange_status = ('pass' if glb_inspection_status == 'pass' and
                       static_fbx_report.get('status') == 'pass' and
                       (clip_inspection_status == 'pass' if clips else
                        clip_inspection_status == 'not_applicable') else 'fail')
    if exchange_status != 'pass':
        export_diagnostics.append({
            'code': 'EXCHANGE_ROUND_TRIP_INCOMPLETE', 'severity': 'error',
            'glb_inspection': glb_inspection_status,
            'static_fbx_round_trip': static_fbx_report.get('status', 'fail'),
            'fbx_clip_round_trip': clip_inspection_status,
            'message': ('El intercambio requiere inspección binaria GLB, round-trip FBX estático aprobado '
                        'y round-trip completo de todos los clips declarados.')})
    collision_node_names = set(collision_meshes)
    articulated_node_names = {joint[key] for joint in rigid_joint_records
                              for key in ('part0', 'part1')}
    root_node_names = {part['id'] for part in metadata.get('parts', [])
                       if isinstance(part, dict) and part.get('role') == 'root'}

    def roblox_mesh_mapping(mesh):
        node_name = mesh['node'] or node_names_by_index.get(mesh['node_index'])
        roles = ['collision_candidate'] if node_name in collision_node_names else ['visual']
        if node_name in articulated_node_names:
            roles.append('joint_endpoint')
        if node_name in root_node_names:
            roles.append('root_candidate')
        return {'instance': 'MeshPart', 'node_index': mesh['node_index'],
                'source_path': node_records_by_index[mesh['node_index']]['identity_path'],
                'roles': roles,
                'can_collide': True if node_name in collision_node_names else False,
                'anchored': None, 'collision_group': None,
                'properties_status': 'requires_studio_assembly_policy',
                'status': 'pending_studio_import'}

    studio_checklist = ['Import model.fbx or model.glb and inspect names, pivots and bounds.',
                        'Confirm the actual imported MeshPart count in Studio; GLB mesh_nodes is only a proxy.',
                        'Run roblox-assembly.luau twice to create joints, enable declared colliders and disable visual-mesh collision; configure collision groups for the game.',
                        'Upload/bind texture and animation resource IDs where required.',
                        'Set uploaded animation IDs with animation-player.setId(logical_id, asset_id), then load/play from a server-created Animator.',
                        'Map animation source_object/source_node bindings to imported Bones or Motor6D targets; verify timing and playback.',
                        'Run effects apply twice, clone, master OFF, and test lighting orientation.',
                        'Verify rig playback, material appearance, physics and target device budget.']
    if mechanism is not None:
        studio_checklist.append(
            'Apply roblox-assembly.luau and roblox-effects.luau, require motion-runtime-config.luau, then bind motion-runtime.luau (server mechanisms default to replicated_c0; Animator clips use animation-player separately); play, interrupt, reset and destroy each clip.')
    glb_morph_targets = sum(mesh.get('morph_targets', 0) for mesh in glb_report['meshes'])
    glb_animation_channels = sum(animation.get('channel_count', 0)
                                 for animation in glb_report.get('animations', []))
    glb_transform_channels = sum(1 for animation in glb_report.get('animations', [])
        for channel in animation.get('channels', [])
        if channel.get('path') in ('translation', 'rotation', 'scale'))
    source_shape_key_count = 0
    source_shape_keys = [{'object': obj.name,
                          'keys': max(0, len(obj.data.shape_keys.key_blocks) - 1)}
                         for obj in bpy.context.scene.objects
                         if obj.type == 'MESH' and obj.data.shape_keys is not None and
                         len(obj.data.shape_keys.key_blocks) > 1]
    source_shape_key_count = sum(item['keys'] for item in source_shape_keys)
    source_constraints = [{'object': obj.name,
                           'types': sorted({constraint.type for constraint in obj.constraints})}
                          for obj in bpy.context.scene.objects if obj.constraints]
    source_drivers = [{'object': obj.name,
                       'count': len(obj.animation_data.drivers)}
                      for obj in bpy.context.scene.objects
                      if obj.animation_data and obj.animation_data.drivers]

    def capability_record(feature, present, classification, status, source, format_evidence):
        return {'feature': feature, 'present': bool(present),
                'classification': classification, 'status': status,
                'source_evidence': source, 'format_evidence': format_evidence,
                'roblox_status': 'pending_studio_verification' if present else 'not_applicable'}

    effects_payload = json.loads((output / 'roblox-effects.json').read_text())
    effect_count = len(effects_payload.get('effects', []))
    neon_count = len(effects_payload.get('neon_parts', []))
    morph_status = ('not_present' if not source_shape_key_count and not glb_morph_targets else
                    'verified_in_glb' if source_shape_key_count == glb_morph_targets and
                        glb_inspection_status == 'pass' else
                    'source_only_requires_bake_or_export_review' if source_shape_key_count else
                    'glb_morph_targets_without_source_key_match')
    capability_matrix = [
        capability_record('static_mesh_geometry', bool(glb_report['meshes']),
            'direct_format' if glb_report['meshes'] else 'not_present',
            'verified_in_exchange_files' if glb_inspection_status == 'pass' and
                static_fbx_report.get('status') == 'pass' else 'exchange_evidence_incomplete',
            {'glb_mesh_nodes': len(glb_report['meshes'])},
            {'glb_binary_inspection': glb_inspection_status,
             'static_fbx_round_trip': static_fbx_report.get('status', 'fail')}),
        capability_record('skinned_deformation', bool(glb_report.get('skins')) or
                metadata.get('rig_mode') in ('skinned', 'hybrid'),
            'direct_format' if glb_report.get('skins') else
                'unsupported' if metadata.get('rig_mode') in ('skinned', 'hybrid') else 'not_present',
            'verified_in_glb' if glb_report.get('skins') and glb_inspection_status == 'pass' else
                'declared_but_missing' if metadata.get('rig_mode') in ('skinned', 'hybrid') else 'not_present',
            {'declared_rig_mode': metadata.get('rig_mode'),
             'skin_count': len(glb_report.get('skins', []))},
            {'glb_skin_count': len(glb_report.get('skins', [])),
             'skinning_check': 'declared' if metadata.get('skinning_check') else 'not_declared'}),
        capability_record('morph_target_deformation', source_shape_key_count > 0 or glb_morph_targets > 0,
            'direct_format' if glb_morph_targets else
                'bake_required' if source_shape_key_count else
                'unsupported' if glb_morph_targets else 'not_present',
            morph_status,
            {'shape_key_objects': source_shape_keys, 'source_shape_key_count': source_shape_key_count},
            {'glb_morph_target_count': glb_morph_targets,
             'glb_weight_animation_channels': sum(
                 1 for animation in glb_report.get('animations', [])
                 for channel in animation.get('channels', []) if channel.get('path') == 'weights')}),
        capability_record('node_transform_animation', bool(glb_transform_channels or animation_records),
            'direct_format' if glb_transform_channels or
                (animation_records and clip_inspection_status == 'pass') else
                'bake_required' if animation_records else 'not_present',
            'verified_in_glb' if glb_transform_channels and glb_inspection_status == 'pass' else
                'verified_in_fbx_round_trip' if animation_records and clip_inspection_status == 'pass' else
                'clips_declared_without_verified_delivery' if animation_records else 'not_present',
            {'glb_animation_count': len(glb_report.get('animations', [])),
             'clip_count': len(animation_player_records),
             'interchange_animation_count': len(interchange_animation_records)},
            {'glb_animation_channels': glb_animation_channels,
             'glb_transform_channels': glb_transform_channels,
             'fbx_clip_round_trip': clip_inspection_status}),
        capability_record('rigid_joint_runtime_setup', bool(rigid_joint_records),
            'luau_reimplementation' if rigid_joint_records and assembly_script else
                'unsupported' if rigid_joint_records else 'not_present',
            'generated_sidecar_pending_studio' if rigid_joint_records and assembly_script else
                'joint_declarations_without_assembly' if rigid_joint_records else 'not_present',
            {'joint_count': len(rigid_joint_records)},
            {'assembly_module': assembly_script,
             'assembly_status': assembly_status}),
        capability_record('collider_collision_configuration', bool(collision_meshes),
            'luau_reimplementation' if collision_meshes and assembly_script else
                'unsupported' if collision_meshes else 'not_present',
            'generated_sidecar_pending_studio' if collision_meshes and assembly_script else
                'collider_declarations_without_setup' if collision_meshes else 'not_present',
            {'collider_nodes': collision_meshes},
            {'assembly_module': assembly_script,
             'can_collide_on_apply': True,
             'visual_nodes': collision_visual_names,
             'visual_can_collide_on_apply': False,
             'original_can_collide_restored_on_remove': True,
             'collision_group': 'pending_game_policy'}),
        capability_record('blender_constraints', bool(source_constraints),
            'bake_required' if source_constraints else 'not_present',
            'source_controls_not_proven_baked' if source_constraints else 'not_present',
            {'objects': source_constraints},
            {'animation_round_trip': clip_inspection_status}),
        capability_record('blender_drivers', bool(source_drivers),
            'bake_required' if source_drivers else 'not_present',
            'source_controls_not_proven_baked' if source_drivers else 'not_present',
            {'objects': source_drivers},
            {'animation_round_trip': clip_inspection_status}),
        capability_record('roblox_effect_runtime', bool(effect_count or neon_count),
            'luau_reimplementation' if effect_count or neon_count else 'not_present',
            'generated_sidecar_pending_studio' if effect_count or neon_count else 'not_present',
            {'effect_records': effect_count, 'neon_parts': neon_count},
            {'module': 'roblox-effects.luau', 'behavior_verified_in_studio': False})]
    mechanism_motion_manifest = None
    if mechanism is not None:
        has_root_tracks = any(clip.get('roots') for clip in mechanism['clips'].values())
        has_root_yaw = any('yaw' in channels for clip in mechanism['clips'].values()
                           for channels in clip.get('roots', {}).values())
        has_root_rotation = any('rotation' in channels for clip in mechanism['clips'].values()
                                for channels in clip.get('roots', {}).values())
        has_joint_bindings = bool(mechanism.get('joints'))
        preview_clip_ids = {clip.get('id') for clip in metadata.get('motion_preview', {}).get('clips', [])
                            if isinstance(clip, dict)}
        preview_clips_by_id = {clip.get('id'): clip for clip in metadata.get('motion_preview', {}).get('clips', [])
                               if isinstance(clip, dict)}
        fbx_records_by_name = {record['name']: record for record in animation_records
                               if record.get('format') == 'fbx'}
        mechanism_motion_manifest = {
            'module': 'motion-runtime.luau',
            'configuration': 'motion-runtime.json',
            'configuration_module': 'motion-runtime-config.luau',
            'backend': 'luau_mechanism_runtime',
            'root_part': root_part if mechanism.get('roots') else None,
            'coordinate_conversion': ({
                'source_space': 'blender_local_z_up',
                'runtime_space': 'roblox_local_y_up_studs',
                'axis_mapping': 'Blender (x,y,z) -> Roblox (x,z,-y)',
                **({'root_yaw_mapping': 'Blender +Z -> Roblox +Y; radians'}
                   if has_root_yaw else {}),
                **({'root_rotation_mapping': 'Blender Euler XYZ Rz*Ry*Rx -> CFrame.Angles(0, yaw+Z, 0) * CFrame.Angles(0, 0, -Y) * CFrame.Angles(X, 0, 0); radians'}
                   if has_root_rotation else {}),
                'export_scale': export_scale,
                'status': 'converted_in_motion_runtime_json'} if has_root_tracks or has_joint_bindings else None),
            'clips': [{
                'name': name,
                'duration_seconds': clip['duration_s'],
                'looped': clip.get('loop', False),
                'root_motion': clip.get('root_motion', 'none'),
                'joint_targets': sorted(clip.get('targets', {})),
                'root_targets': sorted(clip.get('roots', {})),
                'effect_targets': sorted(clip.get('effects', {})),
                'bindings': mechanism_clip_bindings(mechanism, clip),
                'events': clip.get('events', []),
                'event_count': len(clip.get('events', [])),
                'preview_bindings': ([{
                    'target': track['target'],
                    'source_object': track['object'],
                    'track_type': track['type'],
                    'axis': track.get('axis')}
                    for track in preview_clips_by_id[name].get('tracks', [])]
                    if name in preview_clip_ids else []),
                'preview_file': (fbx_records_by_name[name]['file']
                                 if name in preview_clip_ids and name in fbx_records_by_name else None),
                'preview_export_status': ('generated' if name in preview_clip_ids and
                                          name in fbx_records_by_name else 'not_requested'),
                'fbx_round_trip_status': (fbx_records_by_name[name].get('round_trip_status', 'not_checked')
                                          if name in preview_clip_ids and name in fbx_records_by_name
                                          else 'not_present'),
                'studio_playback_status': 'pending_studio_verification',
                'studio_evidence_files': [],
                'studio_notes': ''}
                for name, clip in mechanism['clips'].items()],
            'studio_verification': {
                'status': 'pending',
                'studio_version': None,
                'place_version': None,
                'verified_at': None,
                'evidence_files': [],
            },
            'status': 'generated_pending_studio_verification'}
    import_manifest = {
        'schema_version': 1,
        'status': 'prepared_pending_studio_review',
        'asset_id': metadata.get('id', asset.name),
        'target': metadata.get('target', 'unspecified'),
        'base_pose': base_pose_record,
        'profile': {'category': metadata.get('category'), 'subprofile': metadata.get('subprofile'),
                    'unit_scale_m': metadata.get('unit_scale_m', 1.0),
                    'max_triangles_per_mesh': metadata.get('max_triangles_per_mesh',
                                                           20000 if metadata.get('target') == 'roblox' else None),
                    'platform_max_triangles_per_mesh': (20000
                        if metadata.get('target') == 'roblox' else None),
                    'effective_max_triangles_per_mesh': max_triangles_per_mesh,
                    'max_mesh_parts': metadata.get('max_mesh_parts'),
                    'max_bones': metadata.get('max_bones'),
                    'max_roblox_lights': metadata.get('max_roblox_lights'),
                    'max_roblox_effects': metadata.get('max_roblox_effects'),
                    'max_neon_parts': metadata.get('max_neon_parts'),
                    'budget_override_reason': metadata.get('budget_override_reason'),
                    'export_scale': export_scale,
                    'source_up_axis': 'Z',
                    'fbx_forward': metadata.get('fbx_axis_forward', '-Z'),
                    'fbx_up': metadata.get('fbx_axis_up', 'Y'),
                    'fbx_round_trip_tolerance': fbx_round_trip_tolerance},
        'environment': {
            'blender_version': bpy.app.version_string,
            'blender_version_tuple': list(bpy.app.version),
            'python_version': sys.version.split()[0],
            'platform': platform.platform(),
            'export_scale': export_scale,
            'source_up_axis': 'Z',
            'roblox_axis_mapping': 'Blender (x,y,z) -> Roblox (x,z,-y)',
            'render_report': 'renders/render-report.json',
            'compatibility_status': export_compatibility_status,
            'compatibility_matrix_sha256': export_compatibility_matrix_sha256,
            'render_engine': None,
            'render_device': None,
        },
        'metrics': {'triangles': glb_report['metrics']['triangles'],
                    'triangle_count_basis': 'sum_node_primitive_triangles;instances_multiplied',
                    'max_resource_triangles': max_resource_triangles,
                    'resource_triangle_count_basis': 'max_mesh_resource_primitive_triangles;resource_once;instances_not_multiplied',
                    'resource_vertex_count_basis': 'sum_mesh_resource_primitive_positions;resource_once;instances_not_multiplied',
                    'total_triangle_budget_check': total_triangle_budget_check,
                    'vertex_budget_check': total_vertex_budget_check,
                    'vertices_per_primitive': glb_report['metrics']['vertices_per_primitive'],
                    'unique_position_vertices': glb_report['metrics']['unique_position_vertices'],
                    'vertex_count_basis': 'sum_mesh_resource_primitive_positions;mesh_resources_once;instances_not_multiplied',
                    'vertex_count_verification': 'glb_binary_inspection;not_roblox_memory_measurement',
                    'mesh_nodes': glb_report['metrics']['mesh_nodes'],
                    'mesh_resources': glb_report['metrics']['mesh_resources'],
                    'unique_skin_joint_nodes': len(unique_glb_bone_nodes),
                    'bone_budget_check': {
                        'configured_limit': configured_bone_limit,
                        'observed_unique_glb_joint_nodes': len(unique_glb_bone_nodes),
                        'count_basis': 'unique_joint_node_indices_across_glb_skins',
                        'status': ('not_configured' if configured_bone_limit is None else
                                   'invalid_configuration' if not valid_bone_limit else
                                   'exceeds_budget' if len(unique_glb_bone_nodes) > configured_bone_limit else
                                   'within_budget'),
                        'verification': 'binary_glb_skin_joint_hierarchy'},
                    'mesh_part_budget_check': mesh_part_budget_check,
                    'texture_source_bytes': sum(image.get('bytes') or 0
                                                for image in texture_images),
                    'texture_unique_source_bytes': sum(image.get('bytes') or 0
                                                       for image in unique_texture_images),
                    'texture_unique_count': len(unique_texture_images),
                    'texture_duplicate_references': texture_duplicate_references,
                    'texture_decoded_rgba_bytes_estimate': texture_decoded_bytes_estimate,
                    'texture_rgba8_mip_chain_bytes_estimate': texture_mip_chain_bytes_estimate,
                    'texture_budget_check': texture_budget_check,
                    'runtime_effect_budget_checks': runtime_effect_checks,
                    'mesh_part_count_basis': 'glb_mesh_nodes_proxy_pending_studio',
                    'dimensions_m': validation_report.get('dimensions'),
                    'configured_dimensions_m': metadata.get('dimensions_m'),
                    'dimension_check': validation_report.get('dimension_check')},
        'files': package_files,
        'meshes': [{'node': mesh['node'] or node_names_by_index.get(mesh['node_index']), 'mesh': mesh['mesh'],
                    'mesh_resource_index': mesh['mesh_index'],
                    'resource_vertices': resource_vertices_by_index[mesh['mesh_index']],
                    'node_index': mesh['node_index'],
                    'triangles': mesh['triangles'],
                    'resource_triangles': resource_triangles_by_index[mesh['mesh_index']],
                    'bounds': {
                        'min': [min(primitive['bounds']['min'][axis] for primitive in mesh['primitives'])
                                for axis in range(3)] if mesh['primitives'] else [0.0, 0.0, 0.0],
                        'max': [max(primitive['bounds']['max'][axis] for primitive in mesh['primitives'])
                                for axis in range(3)] if mesh['primitives'] else [0.0, 0.0, 0.0]},
                    'vertices_per_primitive': mesh['vertices_per_primitive'],
                    'primitives': mesh['primitive_count'], 'materials': mesh['material_names'],
                    'skin_index': mesh['skin'],
                    'skinning_metrics': mesh.get('skinning', []),
                    'roblox_mapping': roblox_mesh_mapping(mesh)}
                   for mesh in glb_report['meshes']],
        'rigs': [{'index': skin['index'], 'name': skin.get('name'),
                  'skeleton': skin.get('skeleton'), 'joints': skin['joints'],
                  'root_influence_check': skin.get('root_influence_check'),
                  'joint_hierarchy': [dict(joint,
                                           roblox_mapping={'instance': 'Bone',
                                                           'status': 'pending_studio_import'})
                                      for joint in skin['joint_hierarchy']],
                  'inverse_bind_matrices': skin['inverse_bind_matrices'],
                  'mapping_status': 'pending_studio_import'}
                 for skin in glb_report['skins']],
        'rig_contract': {
            'declared_mode': metadata.get('rig_mode'),
            'observed_mode': ('hybrid' if glb_report['skins'] and rigid_joint_records else
                              'skinned' if glb_report['skins'] else
                              'rigid' if rigid_joint_records else 'static'),
            'skinned_resources': len(glb_report['skins']),
            'rigid_joints': len(rigid_joint_records),
            'skinning_check': ('declared' if metadata.get('skinning_check') else 'not_declared'),
            'regional_skinning': regional_skinning_status,
            'regional_skinning_scope': 'blender_source_validation_only',
            'status': ('not_declared' if not metadata.get('rig_mode') else
                       'fail' if any(item.get('code') == 'RIG_MODE_CONTRACT_UNSATISFIED'
                                     for item in export_diagnostics) else 'pass')},
        'capability_matrix': capability_matrix,
        'colliders': collider_records,
        'collider_policy': 'declared' if collision_meshes else 'not_declared',
        'attachments': attachment_records,
        'attachment_policy': 'declared' if attachment_records else 'not_declared',
        'rigid_joints': rigid_joint_records,
        'rigid_assembly': {'luau': assembly_script, 'root_part': root_part,
                           'status': assembly_status},
        'mechanism_motion': mechanism_motion_manifest,
        'textures': texture_records,
        'animations': animation_records,
        'animation_player': {'module': 'animations/animation-player.luau',
                             'status': 'generated_pending_uploaded_ids'},
        'validation': {'status': validation_status,
                       'file': ('validation.json' if validation_path.is_file() else None),
                       'report_sha256': (hashlib.sha256(validation_path.read_bytes()).hexdigest()
                                         if validation_path.is_file() else None),
                       'dimension_check': validation_report.get('dimension_check'),
                       'material_validation': validation_report.get('material_validation', []),
                       'mesh_topology': validation_report.get('mesh_topology', []),
                       'geometry_generation_reports': validation_report.get(
                           'geometry_generation_reports', []),
                       'diagnostics': validation_report.get('diagnostics', []),
                       'warnings': validation_report.get('warnings', []),
                       'skinning_check': validation_report.get('skinning_check')},
        'design_plan_check': validation_report.get('design_plan_check'),
        'export_validation': glb_report['export_validation'],
        'effects': {'json': 'roblox-effects.json', 'luau': 'roblox-effects.luau',
                    'status': 'generated_for_studio_review'},
        'evidence': {'blender_valid': validation_status,
                     'visual_review': review_status,
                     'exchange_valid': exchange_status,
                     'glb_inspection': glb_inspection_status,
                     'static_fbx_round_trip': static_fbx_report.get('status', 'fail'),
      'fbx_clip_round_trip': clip_inspection_status,
                     'roblox_verified': 'not_run',
                     'export_validation': glb_report['export_validation']['status']},
        'studio_checklist': studio_checklist +
            (['Run roblox-assembly.luau twice to apply declared joints/root and collider policy; it enables colliders, disables visual meshes, restores prior CanCollide values on remove, and creates declared Attachments from explicit frames. Configure game-specific collision groups separately. WeldConstraint preserves current imported offsets.']
                             if assembly_script else []),
    }
    (output / 'roblox-import-manifest.json').write_text(
        json.dumps(import_manifest, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    if export_diagnostics:
        raise RuntimeError('La validación pos-exportación GLB falló: ' +
                           json.dumps(export_diagnostics, ensure_ascii=False))
elif command == 'lod':
    metadata = json.loads((asset / 'asset.json').read_text())
    ratios = metadata.get('lod_ratios')
    if (not isinstance(ratios, list) or not 1 <= len(ratios) <= 3 or
            any(isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or
                not math.isfinite(ratio) or not 0 < ratio < 1 for ratio in ratios) or
            any(first <= second for first, second in zip(ratios, ratios[1:]))):
        raise ValueError('lod_ratios debe contener entre 1 y 3 ratios finitos descendentes')
    source_meshes = list(meshes)
    for source in source_meshes:
        if source.data.shape_keys is not None:
            raise ValueError('No se pueden exportar LOD automáticos con shape keys: ' + source.name)
    deformation_spec = metadata.get('lod_deformation_check')
    def has_animated_parent_chain(obj):
        current = obj
        seen = set()
        while current is not None and current.as_pointer() not in seen:
            seen.add(current.as_pointer())
            animation = current.animation_data
            if (animation is not None and
                    (animation.action is not None or bool(animation.drivers) or
                     bool(animation.nla_tracks))):
                return True
            if len(current.constraints):
                return True
            current = current.parent
        return False

    articulated_sources = [source for source in source_meshes
                           if source.parent_type == 'BONE' or
                           any(modifier.type == 'ARMATURE' for modifier in source.modifiers) or
                           has_animated_parent_chain(source) or
                           bool(metadata.get('roblox_joints'))]
    if articulated_sources and deformation_spec is None:
        raise ValueError('LOD de mallas articuladas requiere lod_deformation_check con frames, tolerancia y max_samples')
    if deformation_spec is not None:
        if (not isinstance(deformation_spec, dict) or
                set(deformation_spec) != {'frames', 'max_distance_ratio', 'max_samples'}):
            raise ValueError('lod_deformation_check requiere frames, max_distance_ratio y max_samples')
        check_frames = deformation_spec['frames']
        distance_limit = deformation_spec['max_distance_ratio']
        max_samples = deformation_spec['max_samples']
        if (not isinstance(check_frames, list) or not check_frames or len(check_frames) > 128 or
                any(isinstance(frame, bool) or not isinstance(frame, int) or
                    not -100000 <= frame <= 100000 for frame in check_frames) or
                len(check_frames) != len(set(check_frames))):
            raise ValueError('lod_deformation_check.frames requiere frames enteros únicos')
        if (isinstance(distance_limit, bool) or not isinstance(distance_limit, (int, float)) or
                not math.isfinite(distance_limit) or not 0 < distance_limit <= 0.5):
            raise ValueError('lod_deformation_check.max_distance_ratio debe estar entre 0 y 0.5')
        if isinstance(max_samples, bool) or not isinstance(max_samples, int) or not 8 <= max_samples <= 10000:
            raise ValueError('lod_deformation_check.max_samples debe estar entre 8 y 10000')
        maximum_queries = len(source_meshes) * len(check_frames) * max_samples * 2
        if maximum_queries > 5000000:
            raise ValueError('lod_deformation_check excede el presupuesto global de 5000000 consultas BVH')
    else:
        check_frames, distance_limit, max_samples = [], None, None
    names = ['{}_lod{:02d}'.format(source.name, level)
             for level in range(1, len(ratios) + 1) for source in source_meshes]
    if any(bpy.data.objects.get(name) is not None for name in names):
        raise ValueError('Colisión de nombres al construir LOD; elimina o renombra objetos existentes')

    from optimization import decimated_copy
    output = asset / 'exports' / 'lods'
    output.mkdir(parents=True, exist_ok=True)
    all_objects = list(bpy.context.scene.objects)
    originals = {obj: obj.matrix_world.copy() for obj in all_objects}
    selection = {obj: obj.select_get() for obj in all_objects}
    active = bpy.context.view_layer.objects.active
    manifest = {'schema_version': 1, 'asset_id': metadata.get('id'), 'levels': []}
    created = []
    original_frame = bpy.context.scene.frame_current
    export_scale = metadata.get('export_scale', 1.0)
    fbx_scale = metadata.get('fbx_apply_scale', 'FBX_SCALE_NONE')
    bake_animation = metadata.get('fbx_bake_animation', False)
    fbx_path_mode = metadata.get('fbx_path_mode', 'AUTO')
    fbx_embed_textures = metadata.get('fbx_embed_textures', False)
    fbx_axis_forward = metadata.get('fbx_axis_forward', '-Z')
    fbx_axis_up = metadata.get('fbx_axis_up', 'Y')
    export_frame = metadata.get('rest_pose_frame', 1) if metadata.get('fbx_clips') else original_frame

    def check_deformed_surface(source, lod, frame):
        from mathutils import Vector
        from mathutils.bvhtree import BVHTree
        scene = bpy.context.scene
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        evaluated = []
        for obj in (source, lod):
            obj_eval = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = obj_eval.to_mesh()
            try:
                points = [obj_eval.matrix_world @ vertex.co for vertex in mesh.vertices]
                polygons = [tuple(poly.vertices) for poly in mesh.polygons if len(poly.vertices) >= 3]
                mesh.calc_loop_triangles()
                if len(points) < 4 or not polygons:
                    raise RuntimeError('LOD deformed surface has insufficient geometry: ' + obj.name)
                vertex_sample_limit = max(1, max_samples // 2)
                vertex_stride = max(1, math.ceil(len(points) / vertex_sample_limit))
                vertex_samples = points[::vertex_stride][:vertex_sample_limit]
                triangle_sample_limit = max_samples - len(vertex_samples)
                triangle_stride = max(1, math.ceil(len(mesh.loop_triangles) /
                                                   max(1, triangle_sample_limit)))
                triangle_samples = []
                if triangle_sample_limit:
                    for triangle_index, triangle in enumerate(mesh.loop_triangles):
                        if triangle_index % triangle_stride:
                            continue
                        vertices = [points[index] for index in triangle.vertices]
                        triangle_samples.append(sum(vertices, Vector((0.0, 0.0, 0.0))) / 3.0)
                        if len(triangle_samples) >= triangle_sample_limit:
                            break
                surface_samples = vertex_samples + triangle_samples
                tree = BVHTree.FromPolygons(points, polygons, all_triangles=False)
                if tree is None:
                    raise RuntimeError('Could not build a BVH for deformed LOD surface: ' + obj.name)
                evaluated.append((points, tree, surface_samples,
                                  len(vertex_samples), len(triangle_samples)))
            finally:
                obj_eval.to_mesh_clear()
        source_points, source_tree, source_samples, source_vertex_samples, source_triangle_samples = evaluated[0]
        lod_points, lod_tree, lod_samples, lod_vertex_samples, lod_triangle_samples = evaluated[1]
        mins = [min(point[axis] for point in source_points) for axis in range(3)]
        maxs = [max(point[axis] for point in source_points) for axis in range(3)]
        diagonal = math.sqrt(sum((maxs[axis] - mins[axis]) ** 2 for axis in range(3)))
        if not math.isfinite(diagonal) or diagonal <= 1e-9:
            raise RuntimeError('LOD source has degenerate bounds at frame {}'.format(frame))

        def sample_error(sample, target_tree):
            errors = []
            for point in sample:
                nearest = target_tree.find_nearest(point)
                if nearest is None or nearest[3] is None or not math.isfinite(nearest[3]):
                    raise RuntimeError('LOD nearest-surface query failed at frame {}'.format(frame))
                errors.append(float(nearest[3]) / diagonal)
            return max(errors, default=0.0), len(sample)

        forward_error, source_count = sample_error(source_samples, lod_tree)
        reverse_error, lod_count = sample_error(lod_samples, source_tree)
        maximum = max(forward_error, reverse_error)
        return {'frame': frame, 'source_to_lod_max_distance_ratio': forward_error,
                'lod_to_source_max_distance_ratio': reverse_error,
                'max_distance_ratio': maximum, 'source_samples': source_count,
                'source_vertex_samples': source_vertex_samples,
                'source_triangle_centroid_samples': source_triangle_samples,
                'lod_samples': lod_count,
                'lod_vertex_samples': lod_vertex_samples,
                'lod_triangle_centroid_samples': lod_triangle_samples,
                'sample_basis': 'even_vertex_and_triangle_centroid_surface_samples',
                'passed': maximum <= distance_limit}
    try:
        if export_scale != 1.0:
            from mathutils import Matrix
            scale_matrix = Matrix.Diagonal((export_scale, export_scale, export_scale, 1.0))
            for obj in all_objects:
                obj.matrix_world = scale_matrix @ originals[obj]
            bpy.context.view_layer.update()
        for level, ratio in enumerate(ratios, 1):
            level_objects = []
            source_triangles = lod_triangles = 0
            for source in source_meshes:
                evaluated_source = source.evaluated_get(bpy.context.evaluated_depsgraph_get())
                source_mesh = evaluated_source.to_mesh()
                try:
                    source_mesh.calc_loop_triangles()
                    source_triangles += len(source_mesh.loop_triangles)
                finally:
                    evaluated_source.to_mesh_clear()
                lod = decimated_copy('{}_lod{:02d}'.format(source.name, level), source, ratio)
                lod.parent = source.parent
                lod.parent_type = source.parent_type
                lod.parent_bone = source.parent_bone
                lod.parent_vertices = source.parent_vertices
                lod.matrix_world = source.matrix_world.copy()
                lod['lod_level'] = level
                created.append(lod)
                level_objects.append(lod)
            bpy.context.view_layer.update()
            deformation_records = []
            if check_frames:
                for frame in check_frames:
                    for source, lod in zip(source_meshes, level_objects):
                        record = check_deformed_surface(source, lod, frame)
                        record.update({'source': source.name, 'lod': lod.name})
                        deformation_records.append(record)
                failures = [record for record in deformation_records if not record['passed']]
                if failures:
                    raise RuntimeError('LOD excede la tolerancia de deformación: ' +
                                       json.dumps(failures, ensure_ascii=False))
            bpy.context.scene.frame_set(export_frame)
            bpy.context.view_layer.update()
            for lod in level_objects:
                evaluated_lod = lod.evaluated_get(bpy.context.evaluated_depsgraph_get())
                lod_mesh = evaluated_lod.to_mesh()
                try:
                    lod_mesh.calc_loop_triangles()
                    lod_triangles += len(lod_mesh.loop_triangles)
                finally:
                    evaluated_lod.to_mesh_clear()
            directory_path = output / ('lod-{}'.format(level))
            directory_path.mkdir(exist_ok=True)
            export_objects = ([obj for obj in all_objects
                               if obj.type != 'MESH' and not obj.get('asset_lod', False)] + level_objects)
            for obj in bpy.context.selected_objects:
                obj.select_set(False)
            for obj in export_objects:
                obj.select_set(True)
            bpy.context.view_layer.objects.active = level_objects[0]
            glb_path = directory_path / 'model.glb'
            fbx_path = directory_path / 'model.fbx'
            bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format='GLB', export_apply=True, use_selection=True)
            bpy.ops.export_scene.fbx(
                filepath=str(fbx_path), object_types={'MESH', 'EMPTY', 'ARMATURE'},
                add_leaf_bones=False, global_scale=1.0, apply_scale_options=fbx_scale,
                bake_anim=bake_animation, use_selection=True, path_mode=fbx_path_mode,
                embed_textures=fbx_embed_textures, axis_forward=fbx_axis_forward,
                axis_up=fbx_axis_up)
            if any(not path.is_file() or path.stat().st_size == 0 for path in (glb_path, fbx_path)):
                raise RuntimeError('Exportación LOD vacía en nivel {}'.format(level))
            level_files = [str(path.relative_to(asset)) for path in (glb_path, fbx_path)]
            manifest['levels'].append({'level': level, 'ratio_requested': ratio,
                                       'source_meshes': len(source_meshes),
                                       'source_triangles': source_triangles,
                                       'lod_triangles': lod_triangles,
                                       'triangle_reduction': (1 - lod_triangles / source_triangles) if source_triangles else None,
                                       'deformation_check': ({'status': 'pass',
                                                              'frames': check_frames,
                                                              'max_distance_ratio_limit': distance_limit,
                                                              'maximum_bvh_queries': (len(source_meshes) *
                                                                                      len(check_frames) *
                                                                                      max_samples * 2),
                                                              'records': deformation_records}
                                                             if check_frames else
                                                             {'status': 'not_applicable'}),
                                       'files': level_files,
                                       'file_evidence': [
                                           {'path': relative,
                                            'bytes': (asset / relative).stat().st_size,
                                            'sha256': hashlib.sha256(
                                                (asset / relative).read_bytes()).hexdigest()}
                                           for relative in level_files]})
    finally:
        bpy.context.scene.frame_set(original_frame)
        for obj in all_objects + created:
            if obj.name in bpy.context.scene.objects and obj in originals:
                obj.matrix_world = originals[obj]
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj, was_selected in selection.items():
            if was_selected and obj.name in bpy.context.scene.objects:
                obj.select_set(True)
        bpy.context.view_layer.objects.active = active
        for lod in created:
            bpy.data.objects.remove(lod, do_unlink=True)
        bpy.context.view_layer.update()
    (output / 'lods.json').write_text(json.dumps(manifest, indent=2) + '\n')
elif command == 'render':
    render_started = time.perf_counter()
    requested_output = Path(operation_args[0]) if operation_args else asset / 'renders'
    if operation_args and requested_output.is_symlink():
        raise ValueError('Directorio temporal de render no puede ser enlace simbólico')
    output = requested_output.resolve()
    if operation_args and (output.parent != asset or not output.name.startswith('.renders-stage-')):
        raise ValueError('Directorio temporal de render inválido')
    output.mkdir(exist_ok=True)
    from array import array
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = []
    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        corners.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    if not all(math.isfinite(value) for corner in corners for value in corner):
        raise RuntimeError('Límites no finitos; valida la geometría antes de renderizar')
    low = Vector(tuple(min(p[i] for p in corners) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in corners) for i in range(3)))
    center = (low + high) / 2
    size = max((high - low).length, 0.1)
    bpy.ops.object.camera_add()
    camera = bpy.context.object
    camera.data.type = 'ORTHO'
    camera.data.clip_start = max(size * 0.001, 0.00001)
    camera.data.clip_end = max(1000, size * 10)
    bpy.context.scene.camera = camera
    bpy.ops.object.light_add(type='AREA', location=center + Vector((1, -2, 3)) * size)
    light = bpy.context.object
    light.data.energy = 60 * size * size
    light.data.shape = 'DISK'
    light.data.size = size * 3
    scene = bpy.context.scene
    render_metadata = json.loads((asset / 'asset.json').read_text()) if (asset / 'asset.json').exists() else {}
    render_profile = render_metadata.get('render_profile', 'inspection')
    fallback = render_metadata.get('render_fallback', 'none')
    if render_profile not in ('fast', 'inspection', 'technical'):
        raise ValueError('render_profile debe ser fast, inspection o technical')
    if fallback not in ('none', 'cycles_cpu', 'workbench'):
        raise ValueError('render_fallback inválido')
    if fallback == 'workbench' and render_profile != 'technical':
        raise ValueError('Workbench sólo se permite con render_profile=technical')
    if fallback == 'workbench' and render_metadata.get('lighting_preview'):
        raise ValueError('Workbench no puede generar lighting_preview porque no valida iluminación ni emisión')
    # Blender 4.2+ renamed EEVEE; inspect the running build instead of
    # assuming that either enum exists. A fallback is used only when explicitly
    # requested by the asset's review profile.
    engines = scene.render.bl_rna.properties['engine'].enum_items.keys()
    engine = next((name for name in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE')
                   if name in engines), None)
    if engine is None:
        if fallback == 'cycles_cpu' and 'CYCLES' in engines:
            engine = 'CYCLES'
        elif fallback == 'workbench' and 'BLENDER_WORKBENCH' in engines:
            engine = 'BLENDER_WORKBENCH'
        else:
            raise RuntimeError('No hay EEVEE disponible y el perfil no permite un fallback de render')
    scene.render.engine = engine
    if engine == 'CYCLES':
        scene.cycles.device = 'CPU'
        scene.cycles.samples = 16 if render_profile == 'fast' else 32
    elif engine == 'BLENDER_WORKBENCH':
        scene.display.shading.light = 'STUDIO'
        scene.display.shading.color_type = 'MATERIAL'
        scene.display.shading.show_cavity = True
    if scene.world is None:
        scene.world = bpy.data.worlds.new('AssetGenerator_InspectionWorld')
    scene.world.use_nodes = True
    world_background = scene.world.node_tree.nodes.get('Background')
    world_background.inputs['Color'].default_value = (0.055, 0.065, 0.08, 1.0)
    world_background.inputs['Strength'].default_value = 0.8
    # Inspection lighting stays fixed in world space so different views reveal
    # surface orientation instead of changing the lighting with the camera.
    light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()
    resolution = {'fast': 256, 'inspection': 384, 'technical': 512}[render_profile]
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = False
    views = build_view_directions(bpy.context.scene.objects)
    images = []
    def fit_orthographic_view(view_direction, padding=1.16):
        """Fit the mesh's projected bounds in the camera plane, not its 3D diagonal."""
        camera.location = center + Vector(view_direction).normalized() * size * 2
        camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
        bpy.context.view_layer.update()
        inverse_rotation = camera.rotation_euler.to_quaternion().inverted()
        projected = [inverse_rotation @ (point - center) for point in corners]
        width = max(point.x for point in projected) - min(point.x for point in projected)
        height = max(point.y for point in projected) - min(point.y for point in projected)
        scale = max(width, height, .05) * padding
        camera.data.ortho_scale = scale
        return scale
    for name, direction in views:
        view_direction = Vector(direction).normalized()
        fit_orthographic_view(view_direction)
        path = output / (name + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        images.append(bpy.data.images.load(str(path), check_existing=False))
    # Blender pixel buffers use a bottom-left origin. Six views in a 3 × 2 grid.
    columns, rows = 3, 2
    width, height = resolution * columns, resolution * rows
    pixels = array('f', [0.0]) * (width * height * 4)
    for index, source in enumerate(images):
        src = array('f', [0.0]) * (resolution * resolution * 4)
        source.pixels.foreach_get(src)
        offset_x = (index % columns) * resolution
        offset_y = (rows - 1 - index // columns) * resolution
        for row in range(resolution):
            begin = ((offset_y + row) * width + offset_x) * 4
            pixels[begin:begin + resolution * 4] = src[row * resolution * 4:(row + 1) * resolution * 4]
        bpy.data.images.remove(source)
    sheet = bpy.data.images.new('contact-sheet', width=width, height=height, alpha=True)
    sheet.pixels.foreach_set(pixels)
    sheet.filepath_raw = str(output / 'contact-sheet.png')
    sheet.file_format = 'PNG'
    sheet.save()
    # Render independiente: misma vista isométrica, fondo transparente.
    preview_direction = Vector(views[0][1]).normalized()
    preview_scale = fit_orthographic_view(preview_direction)
    scene.render.film_transparent = True
    scene.render.filepath = str(output / 'thumbnail.png')
    bpy.ops.render.render(write_still=True)
    if render_metadata.get('lighting_preview', False):
        scene.render.film_transparent = False
        preview_scale = fit_orthographic_view(preview_direction)
        render_states = {obj: obj.hide_render for obj in scene.objects}
        preview_lights = [obj for obj in scene.objects if obj.get('roblox_preview_light')]
        emitters = set()
        emission_inputs = {}
        neon_material_slots = []
        neon_preview_records = []

        def neon_linear_color(hex_color):
            channels = [int(hex_color[index:index + 2], 16) / 255.0
                        for index in (1, 3, 5)]
            return tuple(channel / 12.92 if channel <= 0.04045 else
                         ((channel + 0.055) / 1.055) ** 2.4 for channel in channels)

        def set_preview_socket(socket, value):
            if socket is None:
                return
            for link in list(socket.links):
                socket.node.id_data.links.remove(link)
            socket.default_value = value

        for neon_obj in meshes:
            if not neon_obj.get('roblox_neon'):
                continue
            on_color = neon_obj.get('roblox_neon')
            off_color = neon_obj.get('roblox_neon_off_color', '#171C24')
            intended_enabled = neon_obj.get('roblox_neon_enabled', True)
            if (not isinstance(on_color, str) or len(on_color) != 7 or
                    not isinstance(off_color, str) or len(off_color) != 7 or
                    not isinstance(intended_enabled, bool)):
                raise RuntimeError('Propiedades roblox_neon inválidas en ' + neon_obj.name)
            emitters.add(neon_obj)
            records = []
            for slot_index, slot in enumerate(neon_obj.material_slots):
                original_link, original_material = slot.link, slot.material
                if original_material is None:
                    continue
                temporary_material = original_material.copy()
                slot.link = 'OBJECT'
                slot.material = temporary_material
                neon_material_slots.append((slot, original_link, original_material,
                                            temporary_material))
                shader = (temporary_material.node_tree.nodes.get('Principled BSDF')
                          if temporary_material.use_nodes and temporary_material.node_tree else None)
                if shader is None:
                    temporary_material.use_nodes = True
                    shader = temporary_material.node_tree.nodes.get('Principled BSDF')
                base_socket = shader.inputs.get('Base Color') if shader else None
                emission_socket = (shader.inputs.get('Emission Color') if shader else None)
                if emission_socket is None and shader:
                    emission_socket = shader.inputs.get('Emission')
                strength_socket = shader.inputs.get('Emission Strength') if shader else None
                original_strength = (float(strength_socket.default_value)
                                     if strength_socket is not None else 0.0)
                records.append({'material': temporary_material,
                                'base': base_socket, 'emission': emission_socket,
                                'strength': strength_socket,
                                'on_strength': max(original_strength, 2.0)})
            neon_preview_records.append({'object': neon_obj.name,
                                         'on_color': on_color,
                                         'off_color': off_color,
                                         'enabled': intended_enabled,
                                         'slots': records})

        def apply_neon_preview_state(master_enabled):
            for record in neon_preview_records:
                active = master_enabled and record['enabled']
                hex_color = record['on_color'] if active else record['off_color']
                linear = neon_linear_color(hex_color)
                rgba = (*linear, 1.0)
                for slot_record in record['slots']:
                    set_preview_socket(slot_record['base'], rgba)
                    set_preview_socket(slot_record['emission'], rgba)
                    if slot_record['strength'] is not None:
                        set_preview_socket(slot_record['strength'],
                                           slot_record['on_strength'] if active else 0.0)
                    slot_record['material'].diffuse_color = rgba

        for obj in meshes:
            for slot in obj.material_slots:
                mat = slot.material
                shader = mat.node_tree.nodes.get('Principled BSDF') if mat and mat.use_nodes and mat.node_tree else None
                strength = shader.inputs.get('Emission Strength') if shader else None
                if strength and strength.default_value > 0:
                    emitters.add(obj)
                    key = (mat.as_pointer(), strength.name)
                    emission_inputs.setdefault(key, (mat, shader.name, strength.name,
                                                     float(strength.default_value)))

        def set_emission_strengths(value_getter):
            # Reacquire RNA sockets from their owning material each time.
            # Holding socket wrappers across temporary material slot swaps
            # can leave stale pointers in Blender 5.2 headless renders.
            for material, node_name, socket_name, original in emission_inputs.values():
                if material.name not in bpy.data.materials:
                    continue
                node = material.node_tree.nodes.get(node_name) if material.use_nodes and material.node_tree else None
                socket = node.inputs.get(socket_name) if node else None
                if socket is not None:
                    socket.default_value = value_getter(original)
        def state_render(filename):
            scene.render.filepath = str(output / filename)
            bpy.ops.render.render(write_still=True)

        def camera_snapshot():
            rotation = camera.rotation_euler.to_quaternion()
            return {
                'location': [round(float(value), 7) for value in camera.location],
                'rotation_quaternion': [round(float(value), 7) for value in rotation],
                'orthographic_scale': round(float(camera.data.ortho_scale), 7),
                'resolution': [scene.render.resolution_x, scene.render.resolution_y],
            }

        lighting_diagnostics = {
            'schema_version': 1, 'states': {},
            'neon_intentions': [{'object': record['object'],
                                 'enabled': record['enabled'],
                                 'on_color': record['on_color'],
                                 'off_color': record['off_color']}
                                for record in neon_preview_records]}

        def diagnostic_render(name, filename):
            lighting_diagnostics['states'][name] = camera_snapshot()
            state_render(filename)

        for obj in preview_lights:
            obj.hide_render = False
        set_emission_strengths(lambda original: original)
        apply_neon_preview_state(True)
        fit_orthographic_view(preview_direction)
        camera.data.ortho_scale = preview_scale
        diagnostic_render('on', 'lighting-on.png')

        for obj in preview_lights:
            obj.hide_render = True
        set_emission_strengths(lambda _original: 0.0)
        apply_neon_preview_state(False)
        fit_orthographic_view(preview_direction)
        camera.data.ortho_scale = preview_scale
        diagnostic_render('off', 'lighting-off.png')

        for obj in scene.objects:
            if obj.type == 'MESH':
                obj.hide_render = obj not in emitters
            elif obj.type == 'LIGHT':
                obj.hide_render = True
        apply_neon_preview_state(True)
        fit_orthographic_view(preview_direction)
        camera.data.ortho_scale = preview_scale
        diagnostic_render('emitter', 'lighting-emitter.png')

        # Restore original emitter values before swapping temporary neon
        # materials out of object slots; this keeps their owning datablocks
        # alive while RNA sockets are reacquired.
        set_emission_strengths(lambda original: original)
        for obj, previous in render_states.items():
            obj.hide_render = previous
        for slot, original_link, original_material, temporary_material in reversed(neon_material_slots):
            slot.link = 'OBJECT'
            slot.material = original_material
            slot.link = original_link
            if temporary_material.users == 0:
                bpy.data.materials.remove(temporary_material)
        for obj in preview_lights:
            obj.hide_render = False
        light.hide_render = True
        fit_orthographic_view(preview_direction)
        previous_scale = camera.data.ortho_scale
        camera.data.ortho_scale = preview_scale * 2.0
        coverage_direction = (light.location - center).normalized()
        bpy.ops.mesh.primitive_plane_add(size=size * 2.1,
                                         location=center - coverage_direction * size * 0.035)
        coverage = bpy.context.object
        coverage.name = 'lighting_coverage_reference'
        coverage.rotation_euler = (light.location - coverage.location).to_track_quat('Z', 'Y').to_euler()
        coverage_material = bpy.data.materials.new('lighting_coverage_reference_material')
        coverage_material.diffuse_color = (0.18, 0.2, 0.23, 1)
        coverage_material.use_nodes = True
        coverage_material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = coverage_material.diffuse_color
        coverage_material.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.72
        coverage.data.materials.append(coverage_material)
        bpy.context.view_layer.update()
        coverage_normal = (coverage.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
        light_direction = (light.location - coverage.location).normalized()
        lighting_diagnostics['coverage'] = {
            'camera': camera_snapshot(),
            'normal_world': [round(float(value), 7) for value in coverage_normal],
            'direction_to_light_world': [round(float(value), 7) for value in light_direction],
            'normal_light_dot': round(float(coverage_normal.dot(light_direction)), 7),
        }
        state_render('lighting-coverage.png')
        (output / 'lighting-diagnostics.json').write_text(
            json.dumps(lighting_diagnostics, indent=2, allow_nan=False) + '\n')
        bpy.data.objects.remove(coverage, do_unlink=True)
        if coverage_material.users == 0:
            bpy.data.materials.remove(coverage_material)
        light.hide_render = render_states.get(light, False)
        camera.data.ortho_scale = previous_scale
        for obj, previous in render_states.items():
            obj.hide_render = previous
    motion_sheet_report = {'status': 'not_applicable', 'frames': []}
    motion_videos_report = []
    fbx_motion_clips = render_metadata.get('fbx_clips', [])
    motion_preview = render_metadata.get('motion_preview', {})
    preview_clips = motion_preview.get('clips', []) if isinstance(motion_preview, dict) else []
    preview_ids = {clip.get('id') for clip in preview_clips if isinstance(clip, dict)}
    # MotionSpec previews include runtime-only channels such as root yaw, which
    # are deliberately absent from fbx_clips. Use their named Blender Actions
    # for the motion sheet, and avoid rendering a second copy when a skeletal
    # preview also has an FBX declaration.
    declared_motion_clips = [clip for clip in fbx_motion_clips
                             if clip.get('name') not in preview_ids]
    declared_motion_clips.extend({
        'name': clip['id'], 'start': clip['start'], 'end': clip['end'],
        'action': clip.get('actions'), 'loop': bool(clip.get('loop', False)),
    } for clip in preview_clips if isinstance(clip, dict) and
        all(key in clip for key in ('id', 'start', 'end')))
    motion_frame_requests = []
    if declared_motion_clips:
        for clip in declared_motion_clips:
            start, end = float(clip['start']), float(clip['end'])
            if not math.isfinite(start) or not math.isfinite(end) or end < start:
                raise RuntimeError('Rango inválido para motion sheet: ' + str(clip.get('name')))
            # Looping motion sheets must show distinct poses. Sampling only
            # quarter points aliases common mechanical cycles (e.g. a 3-blade
            # rotor or meshing gears) and hides continuous motion. Do not repeat
            # the endpoint for loops: it is the same pose as the start.
            fractions = (tuple(index / 8 for index in range(8))
                         if clip.get('loop') else
                         (0.0, 0.25, 0.5, 0.75, 1.0))
            for fraction in fractions:
                motion_frame_requests.append({
                    'clip': clip['name'], 'frame': start + (end - start) * fraction,
                    'action': clip.get('action')})
    else:
        motion_check = render_metadata.get('motion_check')
        skinning_check = render_metadata.get('skinning_check', {})
        pose_check = skinning_check.get('pose_check', {}) if isinstance(skinning_check, dict) else {}
        deformation_check = render_metadata.get('deformation_check', {})
        if isinstance(motion_check, dict) and motion_check.get('frames'):
            source_frames = motion_check['frames']
            motion_label = 'motion_check'
            motion_action = motion_check.get('action')
        elif isinstance(pose_check, dict) and pose_check.get('frames'):
            source_frames = pose_check['frames']
            motion_label = 'skinning_check'
            motion_action = None
        elif (isinstance(deformation_check, dict) and
              all(key in deformation_check for key in ('start', 'end', 'samples'))):
            start, end = float(deformation_check['start']), float(deformation_check['end'])
            count = int(deformation_check['samples'])
            source_frames = ([start] if count <= 1 else
                             [start + (end - start) * index / (count - 1)
                              for index in range(count)])
            motion_label = 'deformation_check'
            motion_action = None
        else:
            source_frames = []
            motion_label = None
            motion_action = None
        motion_frame_requests = [{'clip': motion_label, 'frame': float(frame), 'action': None}
                                 for frame in source_frames]
        for request in motion_frame_requests:
            request['action'] = motion_action
    if motion_frame_requests:
        render_frame_before_motion = scene.frame_current
        original_actions = {}
        for obj in scene.objects:
            animation_data = obj.animation_data
            if animation_data:
                original_actions[obj] = (
                    animation_data.action,
                    getattr(animation_data, 'action_slot', None),
                    animation_data.use_nla)

        def reset_motion_actions():
            for obj, (action, slot, use_nla) in original_actions.items():
                if obj.animation_data:
                    obj.animation_data.action = action
                    if action is not None and hasattr(obj.animation_data, 'action_slot'):
                        obj.animation_data.action_slot = slot
                    obj.animation_data.use_nla = use_nla

        def apply_motion_action(action_selection):
            if not action_selection:
                return {}
            if isinstance(action_selection, str):
                selected = {obj.name: action_selection for obj in scene.objects
                            if obj.type == 'ARMATURE'}
            else:
                selected = dict(action_selection)
            selected_names = set(selected)
            for obj in scene.objects:
                if (obj.type in {'ARMATURE', 'MESH', 'EMPTY'} and
                        obj.name not in selected_names and obj.animation_data):
                    obj.animation_data.action = None
            for object_name, action_name in selected.items():
                obj = bpy.data.objects.get(object_name)
                action = bpy.data.actions.get(action_name)
                if obj is None or action is None or obj.animation_data is None:
                    raise RuntimeError('Motion sheet no puede resolver acción {} en {}'.format(
                        action_name, object_name))
                animation_data = obj.animation_data
                animation_data.action = action
                if hasattr(animation_data, 'action_slot'):
                    suitable = list(getattr(animation_data, 'action_suitable_slots', ()))
                    if suitable:
                        matching = [slot for slot in suitable if
                                    getattr(slot, 'name_display', None) == obj.name or
                                    getattr(slot, 'name', None) == obj.name or
                                    getattr(slot, 'identifier', '').endswith(obj.name)]
                        candidates = matching or suitable
                        if len(candidates) != 1:
                            raise RuntimeError('Motion sheet encontró slots ambiguos en ' + obj.name)
                        animation_data.action_slot = candidates[0]
                    elif getattr(action, 'slots', None):
                        raise RuntimeError('Motion sheet no encontró slot compatible para ' + obj.name)
                obj.animation_data.use_nla = False
            return selected

        frame_samples = []
        sampled_bounds = []
        motion_runtime = render_metadata.get('mechanism_motion', {})
        runtime_effect_bindings = (motion_runtime.get('effects', {})
                                   if isinstance(motion_runtime, dict) else {})
        runtime_effect_clips = (motion_runtime.get('clips', {})
                                if isinstance(motion_runtime, dict) else {})
        effect_preview_lights = {}
        effect_preview_hosts = {}
        effect_preview_defaults = {}
        effect_preview_materials = {}
        effect_preview_material_slots = []
        preview_lights_by_host = {}
        for candidate in scene.objects:
            if candidate.get('roblox_preview_light') and candidate.parent is not None:
                preview_lights_by_host.setdefault(candidate.parent, []).append(candidate)
        for marker in scene.objects:
            if not marker.get('roblox_effect_marker') or marker.parent is None:
                continue
            try:
                effect_data = json.loads(marker.get('roblox_effect', '{}'))
            except (TypeError, ValueError):
                continue
            effect_id = effect_data.get('id')
            effect_name = effect_data.get('name')
            if not effect_id or not effect_name:
                continue
            candidates = [candidate for candidate in preview_lights_by_host.get(marker.parent, [])
                          if candidate.name == 'Preview_' + effect_name]
            if len(candidates) > 1:
                raise RuntimeError('Motion preview encontró luces ambiguas para el efecto ' + effect_id)
            if candidates:
                preview_light = candidates[0]
                effect_preview_lights[effect_id] = preview_light
                effect_preview_hosts[effect_id] = marker.parent
                effect_preview_defaults[effect_id] = {
                    'enabled': bool(effect_data.get('enabled', True)),
                    'energy': float(effect_data.get('brightness', 1.0)) * 600.0,
                    'original_energy': float(preview_light.data.energy),
                    'color': effect_data.get('color', '#FFFFFF'),
                }
        for host in set(effect_preview_hosts.values()):
            material_records = []
            for slot in host.material_slots:
                original_material = slot.material
                if original_material is None:
                    continue
                temporary_material = original_material.copy()
                original_link = slot.link
                slot.link = 'OBJECT'
                slot.material = temporary_material
                material_records.append((slot, original_link, original_material,
                                         temporary_material))
                shader = (temporary_material.node_tree.nodes.get('Principled BSDF')
                          if temporary_material.use_nodes and temporary_material.node_tree else None)
                if shader is None:
                    temporary_material.use_nodes = True
                    shader = temporary_material.node_tree.nodes.get('Principled BSDF')
                emission = (shader.inputs.get('Emission Color') if shader else None)
                if emission is None and shader:
                    emission = shader.inputs.get('Emission')
                strength = shader.inputs.get('Emission Strength') if shader else None
                base_color = shader.inputs.get('Base Color') if shader else None
                if emission is not None and strength is not None and base_color is not None:
                    material_records[-1] = material_records[-1] + (
                        emission.name, strength.name, tuple(emission.default_value),
                        float(strength.default_value), base_color.name,
                        tuple(base_color.default_value))
            effect_preview_materials[host] = material_records

        effect_preview_proxies = {}
        for effect_id, host in effect_preview_hosts.items():
            color = effect_preview_defaults[effect_id]['color']
            channels = [int(color[index:index + 2], 16) / 255.0 for index in (1, 3, 5)]
            linear = tuple(value / 12.92 if value <= 0.04045 else
                           ((value + 0.055) / 1.055) ** 2.4 for value in channels)
            proxy_material = bpy.data.materials.new('MotionPreviewEffect_' +
                                                    re.sub(r'[^A-Za-z0-9_]+', '_', effect_id))
            proxy_material.use_nodes = True
            nodes = proxy_material.node_tree.nodes
            nodes.clear()
            output_node = nodes.new('ShaderNodeOutputMaterial')
            emission_node = nodes.new('ShaderNodeEmission')
            emission_node.inputs['Color'].default_value = (*linear, 1.0)
            emission_node.inputs['Strength'].default_value = 5.0
            proxy_material.node_tree.links.new(emission_node.outputs['Emission'],
                                               output_node.inputs['Surface'])
            radius = max(0.02, min(max(host.dimensions) * 0.12, 0.055))
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=radius)
            proxy = bpy.context.object
            proxy.name = 'MotionPreviewEffect_' + re.sub(r'[^A-Za-z0-9_]+', '_', effect_id)
            proxy.parent = host
            proxy.location = (0.0, -float(host.dimensions.y) / 2.0 - radius * 0.15, 0.0)
            proxy.data.materials.append(proxy_material)
            proxy.hide_render = True
            proxy['motion_preview_only'] = True
            effect_preview_proxies[effect_id] = (proxy, proxy_material)

        def set_effect_preview_emission(states):
            active_by_host = {}
            for target, binding in runtime_effect_bindings.items():
                if not isinstance(binding, dict):
                    continue
                effect_id = binding.get('id')
                host = effect_preview_hosts.get(effect_id)
                if host is not None and states.get(target, False):
                    active_by_host.setdefault(host, []).append(effect_id)
            for host, material_records in effect_preview_materials.items():
                active_ids = active_by_host.get(host, [])
                selected_id = active_ids[0] if active_ids else None
                color = effect_preview_defaults[selected_id]['color'] if selected_id else '#FFFFFF'
                channels = [int(color[index:index + 2], 16) / 255.0 for index in (1, 3, 5)]
                linear = tuple(value / 12.92 if value <= 0.04045 else
                               ((value + 0.055) / 1.055) ** 2.4 for value in channels)
                rgba = (*linear, 1.0)
                for record in material_records:
                    if len(record) < 10:
                        continue
                    (_, _, _, material, emission_name, strength_name, original_emission,
                     original_strength, base_name, original_base) = record
                    shader = (material.node_tree.nodes.get('Principled BSDF')
                              if material.use_nodes and material.node_tree else None)
                    emission = None
                    strength = None
                    base_color = None
                    if shader:
                        emission = shader.inputs.get(emission_name)
                        strength = shader.inputs.get(strength_name)
                        base_color = shader.inputs.get(base_name)
                    if emission is not None:
                        emission.default_value = rgba if selected_id else original_emission
                    if strength is not None:
                        strength.default_value = max(3.0, original_strength) if selected_id else original_strength
                    if base_color is not None:
                        base_color.default_value = rgba if selected_id else original_base
                    material.diffuse_color = rgba if selected_id else tuple(original_base)

        def apply_motion_effect_preview(clip_name, frame):
            """Evaluate compiled boolean light channels for Blender preview only."""
            clip = runtime_effect_clips.get(clip_name, {})
            clip_effects = clip.get('effects', {}) if isinstance(clip, dict) else {}
            events = clip.get('events', []) if isinstance(clip, dict) else []
            preview_clip = next((entry for entry in preview_clips
                                 if isinstance(entry, dict) and entry.get('id') == clip_name), {})
            start_frame = float(preview_clip.get('start', frame))
            fps = float(scene.render.fps) / max(float(scene.render.fps_base), 1e-8)
            elapsed = max(0.0, (float(frame) - start_frame) / fps)
            duration = float(preview_clip.get('duration_s', 0.0))
            looping = bool(preview_clip.get('loop', False))
            if looping and duration > 0:
                elapsed %= duration
            states = {target: effect_preview_defaults.get(binding.get('id'), {}).get('enabled', False)
                      for target, binding in runtime_effect_bindings.items()
                      if isinstance(binding, dict)}
            for target, channel in clip_effects.items():
                if not isinstance(channel, dict):
                    continue
                if 'initial' in channel:
                    states[target] = bool(channel['initial'])
                for key in channel.get('keys', []):
                    if isinstance(key, (list, tuple)) and len(key) == 2 and key[0] <= elapsed:
                        states[target] = bool(key[1])
            for event in events:
                if (isinstance(event, dict) and event.get('type') == 'effect_state' and
                        event.get('time_s', math.inf) <= elapsed and event.get('target') in states):
                    states[event['target']] = bool(event.get('value'))
            if not looping and duration > 0 and elapsed >= duration:
                for target, channel in clip_effects.items():
                    if isinstance(channel, dict) and 'final' in channel:
                        states[target] = bool(channel['final'])
            for target, binding in runtime_effect_bindings.items():
                if not isinstance(binding, dict):
                    continue
                effect_id = binding.get('id')
                preview_light = effect_preview_lights.get(effect_id)
                if preview_light is not None:
                    preview_light.data.energy = (effect_preview_defaults[effect_id]['energy']
                                                 if states.get(target, False) else 0.0)
                preview_proxy = effect_preview_proxies.get(effect_id)
                if preview_proxy is not None:
                    preview_proxy[0].hide_render = not states.get(target, False)
            set_effect_preview_emission(states)
            return {target: bool(value) for target, value in states.items()}

        try:
            for request in motion_frame_requests:
                clip_name, frame = request['clip'], request['frame']
                if (isinstance(frame, bool) or not isinstance(frame, (int, float)) or
                        not math.isfinite(frame)):
                    raise RuntimeError('Frame inválido para motion sheet: ' + str(frame))
                if any(record['clip'] == clip_name and
                       abs(record['frame'] - frame) < 1e-6 for record in frame_samples):
                    continue
                reset_motion_actions()
                selected_actions = apply_motion_action(request['action'])
                whole = math.floor(frame)
                scene.frame_set(whole, subframe=frame - whole)
                bpy.context.view_layer.update()
                effect_states = apply_motion_effect_preview(clip_name, frame)
                bpy.context.view_layer.update()
                frame_bounds = []
                for mesh_obj in meshes:
                    evaluated = mesh_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
                    frame_bounds.extend(evaluated.matrix_world @ Vector(corner)
                                        for corner in evaluated.bound_box)
                if not frame_bounds or not all(math.isfinite(value)
                                               for point in frame_bounds for value in point):
                    raise RuntimeError('Motion sheet encontró bounds vacíos/no finitos en {} frame {}'.format(
                        clip_name, frame))
                sampled_bounds.extend(frame_bounds)
                frame_samples.append({'clip': clip_name, 'frame': frame,
                                      'actions': selected_actions,
                                      'effect_states': effect_states})
            if len(frame_samples) > 24:
                chosen = [round(index * (len(frame_samples) - 1) / 23)
                          for index in range(24)]
                frame_samples = [frame_samples[index] for index in sorted(set(chosen))]
            low = Vector(tuple(min(point[axis] for point in sampled_bounds) for axis in range(3)))
            high = Vector(tuple(max(point[axis] for point in sampled_bounds) for axis in range(3)))
            motion_center = (low + high) / 2
            motion_size = max((high - low).length, 0.1)
            base_center, base_size, base_corners = center, size, corners
            center, size, corners = motion_center, motion_size, sampled_bounds
            columns = min(4, len(frame_samples))
            rows = math.ceil(len(frame_samples) / columns)
            motion_images = []
            scene.render.film_transparent = False
            light.hide_render = False
            light.location = motion_center + Vector((1, -2, 3)) * motion_size
            light.data.energy = 60 * motion_size * motion_size
            light.data.size = motion_size * 3
            camera.data.clip_end = max(1000, motion_size * 10)
            for index, record in enumerate(frame_samples):
                reset_motion_actions()
                apply_motion_action(record['actions'])
                whole = math.floor(record['frame'])
                scene.frame_set(whole, subframe=record['frame'] - whole)
                bpy.context.view_layer.update()
                apply_motion_effect_preview(record['clip'], record['frame'])
                bpy.context.view_layer.update()
                fit_orthographic_view(preview_direction)
                label = bpy.data.curves.new('MotionSheetLabel', type='FONT')
                label.body = '{}  f={:.2f}'.format(record['clip'], record['frame'])
                label.size = min(camera.data.ortho_scale * 0.045,
                                 camera.data.ortho_scale * 0.82 /
                                 max(1.0, len(label.body) * 0.62))
                label.extrude = 0
                label_material = bpy.data.materials.new('MotionSheetLabelMaterial')
                label_material.diffuse_color = (1, 1, 1, 1)
                label_material.use_nodes = True
                shader = label_material.node_tree.nodes.get('Principled BSDF')
                if shader:
                    shader.inputs['Base Color'].default_value = (1, 1, 1, 1)
                    emission = shader.inputs.get('Emission Color')
                    if emission is None:
                        emission = shader.inputs.get('Emission')
                    if emission:
                        emission.default_value = (1, 1, 1, 1)
                    strength = shader.inputs.get('Emission Strength')
                    if strength:
                        strength.default_value = 2.0
                label_obj = bpy.data.objects.new('MotionSheetLabel', label)
                scene.collection.objects.link(label_obj)
                label_obj.parent = camera
                label_obj.location = (-camera.data.ortho_scale * 0.46,
                                      -camera.data.ortho_scale * 0.46, -0.2)
                label_obj.rotation_euler = (0, 0, 0)
                label_obj.data.materials.append(label_material)
                scene.render.filepath = str(output / '.motion-frame-{:02d}.png'.format(index))
                bpy.ops.render.render(write_still=True)
                motion_images.append(bpy.data.images.load(scene.render.filepath, check_existing=False))
                bpy.data.objects.remove(label_obj, do_unlink=True)
                bpy.data.curves.remove(label)
                bpy.data.materials.remove(label_material)
            sheet_width, sheet_height = resolution * columns, resolution * rows
            sheet_pixels = array('f', [0.0]) * (sheet_width * sheet_height * 4)
            for index, source_image in enumerate(motion_images):
                source_pixels = array('f', [0.0]) * (resolution * resolution * 4)
                source_image.pixels.foreach_get(source_pixels)
                offset_x = (index % columns) * resolution
                offset_y = (rows - 1 - index // columns) * resolution
                for row in range(resolution):
                    target = ((offset_y + row) * sheet_width + offset_x) * 4
                    sheet_pixels[target:target + resolution * 4] = source_pixels[
                        row * resolution * 4:(row + 1) * resolution * 4]
                bpy.data.images.remove(source_image)
            motion_sheet = bpy.data.images.new('motion-sheet', width=sheet_width,
                                               height=sheet_height, alpha=True)
            motion_sheet.pixels.foreach_set(sheet_pixels)
            motion_sheet.filepath_raw = str(output / 'motion-sheet.png')
            motion_sheet.file_format = 'PNG'
            motion_sheet.save()
            bpy.data.images.remove(motion_sheet)
            for path in output.glob('.motion-frame-*.png'):
                path.unlink(missing_ok=True)
            motion_sheet_report = {
                'status': 'success', 'file': 'motion-sheet.png',
                'columns': columns, 'rows': rows,
                'sampling': ('8 evenly spaced loop poses without duplicate endpoint; one-shot start, quarter, midpoint, three-quarter, end' if declared_motion_clips
                             else 'declared motion_check/skinning/deformation frames') +
                            '; capped at 24 frames',
                'frames': [{'clip': record['clip'], 'frame': record['frame'],
                            'actions': record['actions'],
                            'effect_states': record.get('effect_states', {}),
                            'cell': index} for index, record in enumerate(frame_samples)]}
            (output / 'motion-sheet.json').write_text(
                json.dumps(motion_sheet_report, indent=2, ensure_ascii=False,
                           allow_nan=False) + '\n')
            center, size, corners = base_center, base_size, base_corners
            # Produce short, continuous previews from Blender's evaluated scene,
            # rather than turning the sparse contact sheet into a fake video.
            video_clips = list(declared_motion_clips)
            if not video_clips:
                motion_check = render_metadata.get('motion_check')
                if isinstance(motion_check, dict) and motion_check.get('frames'):
                    frames = motion_check['frames']
                    video_clips = [{'name': 'motion', 'start': min(frames),
                                    'end': max(frames), 'action': motion_check.get('action')}]
            video_settings = {
                'resolution_x': scene.render.resolution_x,
                'resolution_y': scene.render.resolution_y,
                'resolution_percentage': scene.render.resolution_percentage,
                'fps': scene.render.fps,
                'fps_base': scene.render.fps_base,
                'frame_start': scene.frame_start,
                'frame_end': scene.frame_end,
                'frame_step': scene.frame_step,
                'image_file_format': scene.render.image_settings.file_format,
                'color_mode': scene.render.image_settings.color_mode,
                'filepath': scene.render.filepath,
            }
            ffmpeg_executable = shutil.which('ffmpeg')
            if video_clips and not ffmpeg_executable:
                raise RuntimeError('Se requiere ffmpeg disponible en PATH para codificar previews MP4')
            active_effect_clip = {'name': None}

            def update_motion_effect_preview(scene_value):
                clip_name = active_effect_clip['name']
                if clip_name is not None:
                    frame_value = scene_value.frame_current + scene_value.frame_subframe
                    apply_motion_effect_preview(clip_name, frame_value)

            bpy.app.handlers.frame_change_pre.append(update_motion_effect_preview)
            try:
                scene.render.resolution_x = min(resolution, 256)
                scene.render.resolution_y = min(resolution, 256)
                scene.render.resolution_percentage = 100
                scene.render.image_settings.file_format = 'PNG'
                scene.render.image_settings.color_mode = 'RGB'
                for clip in video_clips:
                    clip_name = str(clip['name'])
                    active_effect_clip['name'] = clip_name
                    safe_name = re.sub(r'[^A-Za-z0-9_-]+', '-', clip_name).strip('-') or 'clip'
                    start, end = int(math.floor(float(clip['start']))), int(math.ceil(float(clip['end'])))
                    if end < start:
                        raise RuntimeError('Rango inválido para motion preview: ' + clip_name)
                    reset_motion_actions()
                    apply_motion_action(clip.get('action'))
                    scene.frame_start, scene.frame_end, scene.frame_step = start, end, 1
                    frame_prefix = output / ('.motion-video-' + safe_name + '-')
                    scene.render.filepath = str(frame_prefix)
                    bpy.ops.render.render(animation=True)
                    video_path = output / ('motion-preview-' + safe_name + '.mp4')
                    subprocess.run([ffmpeg_executable, '-hide_banner', '-loglevel', 'error',
                                    '-y', '-framerate', str(scene.render.fps),
                                    '-start_number', str(start), '-i', str(frame_prefix) + '%04d.png',
                                    '-frames:v', str(end - start + 1), '-c:v', 'libx264',
                                    '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                                    str(video_path)], check=True, capture_output=True, text=True)
                    for frame_path in output.glob(frame_prefix.name + '*.png'):
                        frame_path.unlink(missing_ok=True)
                    if not video_path.is_file() or video_path.stat().st_size == 0:
                        raise RuntimeError('Blender no produjo el video continuo de ' + clip_name)
                    motion_videos_report.append({'clip': clip_name,
                                                'file': video_path.name,
                                                'start': start, 'end': end,
                                                'fps': scene.render.fps,
                                                'frames': end - start + 1,
                                                'status': 'success'})
            finally:
                active_effect_clip['name'] = None
                if update_motion_effect_preview in bpy.app.handlers.frame_change_pre:
                    bpy.app.handlers.frame_change_pre.remove(update_motion_effect_preview)
                for key, value in video_settings.items():
                    if key in ('frame_start', 'frame_end', 'frame_step'):
                        setattr(scene, key, value)
                    elif key not in ('image_file_format', 'color_mode'):
                        setattr(scene.render, key, value)
                scene.render.image_settings.file_format = video_settings['image_file_format']
                scene.render.image_settings.color_mode = video_settings['color_mode']
                reset_motion_actions()
                scene.frame_set(render_frame_before_motion)
                bpy.context.view_layer.update()
        finally:
            for effect_id, preview_light in effect_preview_lights.items():
                preview_light.data.energy = effect_preview_defaults[effect_id]['original_energy']
            for proxy, proxy_material in effect_preview_proxies.values():
                proxy_mesh = proxy.data
                bpy.data.objects.remove(proxy, do_unlink=True)
                if proxy_mesh.users == 0:
                    bpy.data.meshes.remove(proxy_mesh)
                if proxy_material.users == 0:
                    bpy.data.materials.remove(proxy_material)
            for records in effect_preview_materials.values():
                for record in reversed(records):
                    slot, original_link, original_material, temporary_material = record[:4]
                    slot.link = 'OBJECT'
                    slot.material = original_material
                    slot.link = original_link
                    if temporary_material.users == 0:
                        bpy.data.materials.remove(temporary_material)
            reset_motion_actions()
            scene.frame_set(render_frame_before_motion)
            bpy.context.view_layer.update()

    render_system = bpy.context.preferences.system
    render_device = ('CPU' if engine == 'CYCLES' else
                     ('WORKBENCH' if engine == 'BLENDER_WORKBENCH' else 'UNVERIFIED_EEVEE_BACKEND'))
    compatibility_path = root / 'config' / 'blender-compatibility.json'
    compatibility_bytes = compatibility_path.read_bytes()
    compatibility_matrix = json.loads(compatibility_bytes)
    running_version = '.'.join(str(part) for part in bpy.app.version[:3])
    compatibility_entry = next((item for item in compatibility_matrix.get('matrix', [])
                                if item.get('version') == running_version), None)
    compatibility_status = (compatibility_entry.get('status') if compatibility_entry
                            else 'not_in_matrix')
    export_compatibility_status = compatibility_status
    render_report = {
        'schema_version': 1,
        'status': 'success',
        'blender_version': bpy.app.version_string,
        'blender_version_tuple': list(bpy.app.version),
        'compatibility_status': compatibility_status,
        'supported': compatibility_status == 'verified_current_tree',
        'compatibility_matrix_sha256': hashlib.sha256(compatibility_bytes).hexdigest(),
        'python_version': sys.version.split()[0],
        'platform': platform.platform(),
        'engine': scene.render.engine,
        'device': render_device,
        'samples': (scene.cycles.samples if engine == 'CYCLES' else None),
        'resolution_percentage': scene.render.resolution_percentage,
        'render_profile': render_profile,
        'render_fallback_requested': fallback,
        'motion_sheet': motion_sheet_report,
        'motion_videos': motion_videos_report,
        'material_lighting_validated': engine != 'BLENDER_WORKBENCH',
        'emission_lighting_validated': engine != 'BLENDER_WORKBENCH',
        'device_backend': getattr(render_system, 'gpu_backend', None),
        'device_status': ('forced_cpu' if engine == 'CYCLES' else
                          'not_applicable' if engine == 'BLENDER_WORKBENCH' else
                          'render_succeeded_backend_unverified'),
        'cycles_device': getattr(getattr(scene, 'cycles', None), 'device', None),
        'render_settings': {
            'resolution': [scene.render.resolution_x, scene.render.resolution_y],
            'resolution_percentage': scene.render.resolution_percentage,
            'pixel_aspect': [scene.render.pixel_aspect_x, scene.render.pixel_aspect_y],
            'image_format': scene.render.image_settings.file_format,
            'color_mode': scene.render.image_settings.color_mode,
            'film_transparent': scene.render.film_transparent,
            'view_transform': scene.view_settings.view_transform,
            'look': scene.view_settings.look,
            'exposure': scene.view_settings.exposure,
            'gamma': scene.view_settings.gamma,
        },
        'seed': render_metadata.get('seed'),
        'resolution': [scene.render.resolution_x, scene.render.resolution_y,
                       scene.render.resolution_percentage],
        'color_mode': scene.render.image_settings.color_mode,
        'film_transparent': scene.render.film_transparent,
        'outputs': sorted(path.name for path in output.iterdir()
                          if path.is_file() and path.suffix.lower() in ('.png', '.jpg', '.jpeg', '.mp4')),
        'duration_seconds': round(time.perf_counter() - render_started, 3),
    }
    if hashlib.sha256(compatibility_path.read_bytes()).digest() != hashlib.sha256(compatibility_bytes).digest():
        raise RuntimeError('La matriz Blender cambió durante el render')
    (output / 'render-report.json').write_text(
        json.dumps(render_report, indent=2, allow_nan=False) + '\n')
