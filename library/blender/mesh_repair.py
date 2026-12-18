"""Conservative, non-destructive mesh repair helpers for Blender."""
import math

import bpy
import bmesh
from mathutils import Vector


def _signed_component_volume(faces, reference):
    volume = 0.0
    for face in faces:
        vertices = list(face.verts)
        if len(vertices) < 3:
            continue
        origin = vertices[0].co - reference
        for index in range(1, len(vertices) - 1):
            first = vertices[index].co - reference
            second = vertices[index + 1].co - reference
            volume += origin.dot(first.cross(second)) / 6.0
    return volume


def repair_closed_shell_winding(obj, volume_tolerance_ratio=1e-12):
    """Recalculate and orient closed manifold shells outward on a mesh copy.

    Open and non-manifold face components are not topologically modified. The
    function does not weld vertices, fill holes, remove
    geometry, or claim to fix self-intersections.
    """
    if not isinstance(obj, bpy.types.Object) or obj.type != 'MESH':
        raise ValueError('obj debe ser un objeto MESH')
    if (isinstance(volume_tolerance_ratio, bool) or
            not isinstance(volume_tolerance_ratio, (int, float)) or
            not math.isfinite(volume_tolerance_ratio) or
            not 0 <= volume_tolerance_ratio <= 1e-4):
        raise ValueError('volume_tolerance_ratio debe estar entre 0 y 1e-4')
    if obj.data.shape_keys or obj.vertex_groups or any(
            modifier.type == 'ARMATURE' for modifier in obj.modifiers):
        raise ValueError('Repara el winding antes de añadir shape keys, grupos de vértices o skinning')
    if any(not math.isfinite(value) for vertex in obj.data.vertices for value in vertex.co):
        raise ValueError('No se puede reparar una malla con coordenadas no finitas')
    determinant = obj.matrix_world.to_3x3().determinant()
    if not math.isfinite(determinant) or determinant <= 1e-12:
        raise ValueError('Aplica transforms con escala positiva antes de reparar el winding')

    replacement = obj.data.copy()
    bm = bmesh.new()
    component_reports = []
    try:
        bm.from_mesh(replacement)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        unvisited = set(bm.faces)
        components = []
        while unvisited:
            seed = unvisited.pop()
            component = {seed}
            pending = [seed]
            while pending:
                face = pending.pop()
                for edge in face.edges:
                    for neighbor in edge.link_faces:
                        if neighbor in unvisited:
                            unvisited.remove(neighbor)
                            component.add(neighbor)
                            pending.append(neighbor)
            components.append(component)

        for component in components:
            edges = {edge for face in component for edge in face.edges}
            closed_manifold = bool(edges) and all(
                edge.is_manifold and len(edge.link_faces) == 2 for edge in edges)
            if not closed_manifold:
                component_reports.append({'faces': len(component),
                                          'status': 'skipped_open_or_nonmanifold',
                                          'edges': len(edges)})
                continue
            bmesh.ops.recalc_face_normals(bm, faces=list(component))
            vertices = {vertex for face in component for vertex in face.verts}
            bounds_min = [min(vertex.co[axis] for vertex in vertices) for axis in range(3)]
            bounds_max = [max(vertex.co[axis] for vertex in vertices) for axis in range(3)]
            diagonal = math.sqrt(sum((bounds_max[i] - bounds_min[i]) ** 2 for i in range(3)))
            reference = Vector(tuple((bounds_min[i] + bounds_max[i]) * 0.5
                                     for i in range(3)))
            signed_volume = _signed_component_volume(component, reference)
            tolerance = max(diagonal ** 3 * volume_tolerance_ratio, 1e-30)
            if abs(signed_volume) <= tolerance:
                component_reports.append({'faces': len(component),
                                          'status': 'skipped_indeterminate_volume',
                                          'signed_volume': signed_volume,
                                          'volume_tolerance': tolerance})
                continue
            reversed_shell = signed_volume < 0
            if reversed_shell:
                bmesh.ops.reverse_faces(bm, faces=list(component))
            component_reports.append({'faces': len(component),
                                      'status': 'reoriented_outward' if reversed_shell else 'already_outward',
                                      'signed_volume': abs(signed_volume),
                                      'reversed': reversed_shell})

        bm.normal_update()
        bm.to_mesh(replacement)
        replacement.update()
    except Exception:
        bpy.data.meshes.remove(replacement)
        raise
    finally:
        bm.free()

    original = obj.data
    obj.data = replacement
    if original.users == 0:
        bpy.data.meshes.remove(original)
    return {'object': obj.name,
            'components': component_reports,
            'closed_shells_reoriented': sum(item.get('reversed', False)
                                             for item in component_reports),
            'closed_shells_unchanged': sum(item['status'] == 'already_outward'
                                            for item in component_reports),
            'skipped_components': sum(item['status'].startswith('skipped_')
                                      for item in component_reports),
            'method': 'closed_manifold_shell_normal_recalculation',
            'object_data_replaced': True}
