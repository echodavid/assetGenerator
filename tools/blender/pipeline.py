"""Operaciones genéricas sobre el BLEND generado."""
import bpy
import bmesh
import json
import math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from pathlib import Path
import sys

command, directory = sys.argv[sys.argv.index('--') + 1:]
asset = Path(directory).resolve()
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'library' / 'blender'))
sys.path.insert(0, str(root / 'tools' / 'blender'))
from front_view import build_view_directions
from roblox_effects import export_roblox_effects
bpy.ops.wm.open_mainfile(filepath=str(asset / 'model.blend'))
meshes = [o for o in bpy.context.scene.objects
          if o.type == 'MESH' and not o.get('asset_lod', False)]
if not meshes:
    raise RuntimeError('No hay mallas')
if command == 'validate':
    vertices = triangles = degenerate = nonfinite = 0
    errors = []
    material_names = set()
    image_records = {}
    corners = []
    topology = {'connected_components': 0, 'objects_with_multiple_components': 0,
                'boundary_edges': 0, 'nonmanifold_edges': 0, 'wire_edges': 0,
                'inconsistent_winding_edges': 0, 'zero_normals': 0,
                'nonfinite_normals': 0, 'closed_shell_components': 0,
                'outward_oriented_shells': 0, 'inward_oriented_shells': 0,
                'indeterminate_shell_orientations': 0}
    mesh_topology = []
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
                                                'materials': set()})['materials'].add(material.name)
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            mesh.update()
            vertices += len(mesh.vertices)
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
                if area2 < 2e-10:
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
            mesh_topology.append({'object': obj.name, 'connected_components': components,
                                  'boundary_edges': boundary_edges,
                                  'nonmanifold_edges': nonmanifold_edges,
                                  'wire_edges': wire_edges,
                                  'inconsistent_winding_edges': inconsistent_winding_edges,
                                  'zero_normals': zero_normals,
                                  'nonfinite_normals': nonfinite_normals,
                                  'uv_layers': len(mesh.uv_layers),
                                  'uv_faces_without_area': degenerate_uv_faces if uv_layer else None,
                                  'shells': shells})
            for vertex in mesh.vertices:
                point = evaluated.matrix_world @ vertex.co
                if all(math.isfinite(x) for x in point):
                    corners.append(point)
                else:
                    nonfinite += 1
            for tri in mesh.loop_triangles:
                a, b, c = (evaluated.matrix_world @ mesh.vertices[i].co for i in tri.vertices)
                if all(math.isfinite(v) for point in (a, b, c) for v in point):
                    degenerate += ((b - a).cross(c - a).length < 2e-10)
        finally:
            evaluated.to_mesh_clear()
    dimensions = [max(p[i] for p in corners) - min(p[i] for p in corners) for i in range(3)] if corners else None
    textures = []
    missing_textures = []
    for record in image_records.values():
        record['materials'] = sorted(record['materials'])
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
    if topology['inconsistent_winding_edges']:
        warnings.append('Hay {} aristas compartidas con winding inconsistente'.format(
            topology['inconsistent_winding_edges']))
    meta_path = asset / 'asset.json'
    metadata = {}
    if meta_path.exists():
        metadata = json.loads(meta_path.read_text())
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
        if target is not None:
            if not isinstance(target, list) or len(target) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in target):
                raise ValueError('dimensions_m debe contener tres números positivos')
            if dimensions_physical and any(abs(a-b) > max(b * 0.05, 0.001) for a, b in zip(dimensions_physical, target)):
                warnings.append('Las dimensiones físicas difieren más del 5% del objetivo según unit_scale_m')
    manifest_parts = metadata.get('parts', [])
    if not isinstance(manifest_parts, list):
        errors.append('parts debe ser una lista')
        manifest_parts = []
    generated_parts = []
    generated_payload = bpy.context.scene.get('asset_generated_parts')
    if generated_payload:
        try:
            generated_parts = json.loads(generated_payload)
            if not isinstance(generated_parts, list):
                raise ValueError('esperaba lista')
        except (TypeError, ValueError):
            errors.append('asset_generated_parts del BLEND debe contener una lista JSON válida')
            generated_parts = []
    # El manifest manual prevalece; los wrappers de biblioteca declaran
    # automáticamente componentes cuando el generador devuelve (raíz, piezas).
    parts = manifest_parts if manifest_parts else generated_parts
    identifiers = set()
    declared_pivots = 0
    pivot_metrics = []
    connection_metrics = []

    def _parent_chain(obj):
        parent = obj.parent
        while parent is not None:
            yield parent
            parent = parent.parent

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
        if 'parent' in part:
            expected = part['parent']
            if not isinstance(expected, str) or not expected:
                errors.append('Parent inválido: ' + identifier)
            elif obj.parent is None or obj.parent.name != expected:
                errors.append('Jerarquía incorrecta: ' + identifier + ' requiere parent ' + expected)
        elif part.get('role') == 'root' and obj.parent is not None:
            errors.append('El componente raíz tiene parent: ' + identifier)
    topology_by_name = {item['object']: item for item in mesh_topology}
    for part in parts:
        expected = part.get('topology_validation')
        if not expected:
            continue
        metric = topology_by_name.get(part['id'])
        if metric is None:
            errors.append('No hay topología de malla para ' + part['id'])
            continue
        if expected.get('closed') and (metric['boundary_edges'] or metric['nonmanifold_edges'] or metric['wire_edges']):
            errors.append('Superficie no cerrada o no manifold: ' + part['id'])
        if metric['connected_components'] > expected.get('max_components', metric['connected_components']):
            errors.append('Demasiados componentes en ' + part['id'])
    for key, count in (('max_triangles', triangles), ('max_vertices', vertices), ('max_objects', len(meshes))):
        budget = metadata.get(key)
        if budget is not None:
            if isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0:
                errors.append('{} debe ser un entero positivo'.format(key))
            elif count > budget:
                errors.append('Presupuesto {} excedido: {} > {}'.format(key, count, budget))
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
                tolerance=skinning.get('tolerance', 1e-4))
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
    report = {'status': 'pass' if not errors else 'fail', 'target': metadata.get('target', 'custom'), 'budget_basis': metadata.get('target_budget_basis', 'asset_metadata'), 'budgets': {key: metadata[key] for key in ('max_triangles', 'max_vertices', 'max_objects') if key in metadata}, 'objects': len(meshes), 'materials': len(material_names), 'textures': textures, 'missing_textures': missing_textures, 'scene_objects': len(bpy.context.scene.objects), 'declared_parts': len(manifest_parts), 'generated_parts': len(generated_parts), 'validated_parts': len(parts), 'component_graph': [{'id': part.get('id'), 'parent': part.get('parent'), 'role': part.get('role')} for part in parts if isinstance(part, dict)], 'declared_pivots': declared_pivots, 'pivot_metrics': pivot_metrics, 'connection_metrics': connection_metrics, 'clearance_checks': clearance_checks if metadata else [], 'animation_check': animation_report, 'deformation_check': deformation_report, 'skinning_check': skinning_report, 'errors': errors, 'vertices': vertices, 'triangles': triangles, 'dimensions': dimensions_physical, 'nonfinite_vertices': nonfinite, 'degenerate_triangles': degenerate, 'topology': topology, 'mesh_topology': mesh_topology, 'aabb_overlap_candidates': aabb_overlaps, 'surface_intersection_candidates': surface_intersections, 'volume_containment_candidates': volume_containment, 'warnings': warnings, 'visual_review': 'not assessed', 'limitations': ['Las métricas topológicas son diagnósticas: bordes abiertos, componentes múltiples y aristas no manifold no se rechazan automáticamente', 'Los candidatos AABB pueden ser falsos positivos; BVH informa cruces de superficie y el muestreo de rayos detecta contención completa entre mallas de un único shell cerrado, outward y sin cruces. La contención parcial, cavidades, shells múltiples y contactos coplanares degenerados pueden quedar sin clasificar', 'clearance_regions usa AABB conservadora: puede rechazar falsos positivos en mallas rotadas o cóncavas; declara check_objects como candidatos relevantes y deja margen de tolerancia geométrica', 'Los componentes automáticos aplican solo a fuentes generadas cuyo callable devuelve (objeto_raíz, lista_de_objetos); el manifest parts manual prevalece', 'UV sin área se reportan por malla pero no fallan; la necesidad de UV depende del flujo de material/destino', 'Las comprobaciones declaradas de pivote y conexión miden geometría; no prueban simulación de juntas ni requisitos específicos del destino']}
    (asset / 'validation.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report))
    if report['status'] != 'pass':
        raise RuntimeError('Validación fallida')
elif command == 'export':
    output = asset / 'exports'
    output.mkdir(exist_ok=True)
    metadata = json.loads((asset / 'asset.json').read_text()) if (asset / 'asset.json').exists() else {}
    export_scale = metadata.get('export_scale', 1.0)
    if isinstance(export_scale, bool) or not isinstance(export_scale, (int, float)) or not math.isfinite(export_scale) or export_scale <= 0:
        raise ValueError('export_scale debe ser un número positivo y finito')
    objects = list(bpy.context.scene.objects)
    selection = {obj: obj.select_get() for obj in objects}
    active = bpy.context.view_layer.objects.active
    main_selection = [obj for obj in objects
                      if not obj.get('asset_lod', False)
                      and not obj.get('roblox_effect_marker', False)
                      and not obj.get('roblox_preview_light', False)]

    def select_objects(selected):
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj in selected:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = next(
            (obj for obj in selected if obj.type == 'MESH'),
            next((obj for obj in selected if obj.type == 'EMPTY'), None))

    originals = {obj: obj.matrix_world.copy() for obj in objects}
    try:
        if export_scale != 1.0:
            from mathutils import Matrix
            scale_matrix = Matrix.Diagonal((export_scale, export_scale, export_scale, 1.0))
            for obj in objects:
                obj.matrix_world = scale_matrix @ originals[obj]
            bpy.context.view_layer.update()
        select_objects(main_selection)
        bpy.ops.export_scene.gltf(filepath=str(output / 'model.glb'), export_format='GLB', export_apply=True, use_selection=True, export_animation_mode=metadata.get('gltf_animation_mode', 'ACTIONS'), export_anim_scene_split_object=metadata.get('gltf_animation_mode', 'ACTIONS') != 'SCENE')
        fbx_scale = metadata.get('fbx_apply_scale', 'FBX_SCALE_NONE')
        if fbx_scale not in ('FBX_SCALE_NONE', 'FBX_SCALE_UNITS', 'FBX_SCALE_CUSTOM', 'FBX_SCALE_ALL'):
            raise ValueError('fbx_apply_scale no es un valor válido de Blender')
        bake_animation = metadata.get('fbx_bake_animation', False)
        if not isinstance(bake_animation, bool):
            raise ValueError('fbx_bake_animation debe ser booleano')
        bpy.ops.export_scene.fbx(
            filepath=str(output / 'model.fbx'), object_types={'MESH', 'EMPTY', 'ARMATURE'},
            add_leaf_bones=False, global_scale=1.0, apply_scale_options=fbx_scale,
            bake_anim=bake_animation, use_selection=True,
            path_mode=metadata.get('fbx_path_mode', 'AUTO'),
            embed_textures=metadata.get('fbx_embed_textures', False),
            axis_forward=metadata.get('fbx_axis_forward', '-Z'),
            axis_up=metadata.get('fbx_axis_up', 'Y'))
        export_roblox_effects([obj for obj in objects if not obj.get('asset_lod', False)],
                              output, export_scale)
    finally:
        for obj, matrix in originals.items():
            obj.matrix_world = matrix
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        for obj, was_selected in selection.items():
            if was_selected:
                obj.select_set(True)
        bpy.context.view_layer.objects.active = active
        bpy.context.view_layer.update()
    required_channels = metadata.get('glb_required_channels', [])
    if required_channels:
        sys.path.insert(0, str(root / 'tools'))
        from glb_inspect import inspect_glb
        glb_report = inspect_glb(output / 'model.glb')
        required = {(item['node'], item['path']) for item in required_channels}
        if not any(required.issubset({(item['node'], item['path']) for item in animation['channels']})
                   for animation in glb_report['animations']):
            raise RuntimeError('Ningún clip GLB contiene todos los canales requeridos: ' + str(sorted(required)))
    for filename in ('model.glb', 'model.fbx'):
        path = output / filename
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError('Exportación vacía: ' + filename)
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
    manifest = {'schema_version': 1, 'levels': []}
    created = []
    export_scale = metadata.get('export_scale', 1.0)
    fbx_scale = metadata.get('fbx_apply_scale', 'FBX_SCALE_NONE')
    bake_animation = metadata.get('fbx_bake_animation', False)
    fbx_path_mode = metadata.get('fbx_path_mode', 'AUTO')
    fbx_embed_textures = metadata.get('fbx_embed_textures', False)
    fbx_axis_forward = metadata.get('fbx_axis_forward', '-Z')
    fbx_axis_up = metadata.get('fbx_axis_up', 'Y')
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
                lod.matrix_world = source.matrix_world.copy()
                lod['lod_level'] = level
                created.append(lod)
                level_objects.append(lod)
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
            manifest['levels'].append({'level': level, 'ratio_requested': ratio,
                                       'source_meshes': len(source_meshes),
                                       'source_triangles': source_triangles,
                                       'lod_triangles': lod_triangles,
                                       'triangle_reduction': (1 - lod_triangles / source_triangles) if source_triangles else None,
                                       'files': [str(path.relative_to(asset)) for path in (glb_path, fbx_path)]})
    finally:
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
    scene.render.engine = 'BLENDER_EEVEE'
    if scene.world is None:
        scene.world = bpy.data.worlds.new('AssetGenerator_InspectionWorld')
    scene.world.use_nodes = True
    world_background = scene.world.node_tree.nodes.get('Background')
    world_background.inputs['Color'].default_value = (0.055, 0.065, 0.08, 1.0)
    world_background.inputs['Strength'].default_value = 0.8
    # Inspection lighting stays fixed in world space so different views reveal
    # surface orientation instead of changing the lighting with the camera.
    light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()
    resolution = 384
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = False
    output = asset / 'renders'
    output.mkdir(exist_ok=True)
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
    if json.loads((asset / 'asset.json').read_text()).get('lighting_preview', False):
        scene.render.film_transparent = False
        preview_scale = fit_orthographic_view(preview_direction)
        render_states = {obj: obj.hide_render for obj in scene.objects}
        preview_lights = [obj for obj in scene.objects if obj.get('roblox_preview_light')]
        emitters = set()
        emission_inputs = {}
        for obj in meshes:
            if obj.get('roblox_neon'):
                emitters.add(obj)
            for slot in obj.material_slots:
                mat = slot.material
                shader = mat.node_tree.nodes.get('Principled BSDF') if mat and mat.use_nodes and mat.node_tree else None
                strength = shader.inputs.get('Emission Strength') if shader else None
                if strength and strength.default_value > 0:
                    emitters.add(obj)
                    emission_inputs.setdefault(strength.as_pointer(), (strength, strength.default_value))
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

        lighting_diagnostics = {'schema_version': 1, 'states': {}}

        def diagnostic_render(name, filename):
            lighting_diagnostics['states'][name] = camera_snapshot()
            state_render(filename)

        for obj in preview_lights:
            obj.hide_render = False
        for strength, original in emission_inputs.values():
            strength.default_value = original
        fit_orthographic_view(preview_direction)
        camera.data.ortho_scale = preview_scale
        diagnostic_render('on', 'lighting-on.png')

        for obj in preview_lights:
            obj.hide_render = True
        for strength, _original in emission_inputs.values():
            strength.default_value = 0
        fit_orthographic_view(preview_direction)
        camera.data.ortho_scale = preview_scale
        diagnostic_render('off', 'lighting-off.png')

        for obj in scene.objects:
            if obj.type == 'MESH':
                obj.hide_render = obj not in emitters
            elif obj.type == 'LIGHT':
                obj.hide_render = True
        fit_orthographic_view(preview_direction)
        camera.data.ortho_scale = preview_scale
        diagnostic_render('emitter', 'lighting-emitter.png')

        for obj, previous in render_states.items():
            obj.hide_render = previous
        for strength, original in emission_inputs.values():
            strength.default_value = original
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
