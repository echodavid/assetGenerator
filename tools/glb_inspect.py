#!/usr/bin/env python3
"""Inspect GLB container structure, geometry, skins and animation metadata."""
import argparse
import binascii
import base64
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import struct
from urllib.parse import quote, unquote, unquote_to_bytes, urlsplit

MAX_JSON_BYTES = 64 * 1024 * 1024


def node_identity_paths(nodes):
    """Build unique, hierarchy-aware GLB node paths that retain source indices."""
    if not isinstance(nodes, list):
        raise ValueError('GLB nodes debe ser una lista')
    by_index = {}
    for node in nodes:
        if (not isinstance(node, dict) or isinstance(node.get('index'), bool) or
                not isinstance(node.get('index'), int) or node['index'] < 0 or
                not isinstance(node.get('name'), str) or not node['name']):
            raise ValueError('GLB node requiere index y name válidos')
        if node['index'] in by_index:
            raise ValueError('GLB node index duplicado')
        parent = node.get('parent_index')
        if parent is not None and (isinstance(parent, bool) or not isinstance(parent, int)):
            raise ValueError('GLB parent_index debe ser entero o null')
        by_index[node['index']] = node
    paths, active = {}, set()

    def resolve(index):
        if index in paths:
            return paths[index]
        if index in active:
            raise ValueError('Ciclo en jerarquía de nodos GLB')
        node = by_index.get(index)
        if node is None:
            raise ValueError('GLB node refiere parent ausente')
        active.add(index)
        segment = '{}[{}]'.format(quote(node['name'], safe='-_.~'), index)
        parent = node.get('parent_index')
        path = (resolve(parent) if parent is not None else '') + '/' + segment
        active.remove(index)
        paths[index] = path
        return path

    for index in by_index:
        resolve(index)
    return paths


def require_skinned_mesh(report, node_name):
    """Reject exports that lose a declared skinned mesh or its skin attributes."""
    matches = [mesh for mesh in report['meshes'] if mesh['node'] == node_name]
    if len(matches) != 1 or matches[0]['skin'] is None:
        raise ValueError('GLB no contiene una malla skinned única para ' + node_name)
    mesh = matches[0]
    if not mesh['primitives'] or any(
            not {'JOINTS_0', 'WEIGHTS_0'}.issubset(primitive['attributes'])
            for primitive in mesh['primitives']):
        raise ValueError('GLB no contiene atributos de skinning para ' + node_name)
    if not report['skins'][mesh['skin']]['joints']:
        raise ValueError('GLB contiene un skin sin joints para ' + node_name)


def inspect_glb(path):
    path = Path(path)
    with path.open('rb') as stream:
        header = stream.read(12)
        if len(header) != 12:
            raise ValueError('GLB header truncated')
        magic, version, total = struct.unpack('<4sII', header)
        if magic != b'glTF' or version != 2 or total != path.stat().st_size:
            raise ValueError('Invalid GLB header or length')
        chunks = []
        offset = 12
        raw = None
        binary = None
        while offset < total:
            header = stream.read(8)
            if len(header) != 8:
                raise ValueError('GLB chunk header truncated')
            length, kind = struct.unpack('<I4s', header)
            offset += 8
            if length % 4 or length > total - offset:
                raise ValueError('Invalid GLB chunk length')
            if not chunks and kind != b'JSON':
                raise ValueError('GLB JSON must be the first chunk')
            if kind == b'JSON':
                if raw is not None or length > MAX_JSON_BYTES:
                    raise ValueError('Duplicate or oversized GLB JSON chunk')
                raw = stream.read(length)
            elif kind == b'BIN\x00':
                if binary is not None:
                    raise ValueError('Duplicate GLB BIN chunk')
                binary = stream.read(length)
            else:
                stream.seek(length, 1)
            chunks.append({'type': kind.decode('ascii', errors='replace'), 'bytes': length})
            offset += length
        if raw is None:
            raise ValueError('GLB JSON chunk missing')
        try:
            document = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError('Invalid GLB JSON') from exc
    if not isinstance(document, dict) or document.get('asset', {}).get('version') != '2.0':
        raise ValueError('Invalid glTF asset version')

    nodes = document.get('nodes', [])
    meshes = document.get('meshes', [])
    accessors = document.get('accessors', [])
    skins = document.get('skins', [])
    node_parents = {}
    for parent_index, node in enumerate(nodes):
        for child_index in node.get('children', []):
            if child_index in node_parents:
                raise ValueError('glTF node has multiple parents')
            node_parents[child_index] = parent_index
    node_report = [{'index': index, 'name': node.get('name') or 'Node_{}'.format(index),
                    'parent_index': node_parents.get(index),
                    'parent': ((nodes[node_parents[index]].get('name') or
                                'Node_{}'.format(node_parents[index]))
                               if index in node_parents else None),
                    'mesh_index': node.get('mesh'), 'skin_index': node.get('skin'),
                    'has_translation': 'translation' in node,
                    'has_rotation': 'rotation' in node,
                    'has_scale': 'scale' in node}
                   for index, node in enumerate(nodes)]
    for node_index, identity_path in node_identity_paths(node_report).items():
        node_report[node_index]['identity_path'] = identity_path
    materials = document.get('materials', [])
    textures = document.get('textures', [])
    images = document.get('images', [])
    samplers = document.get('samplers', [])
    buffer_views = document.get('bufferViews', [])
    buffers = document.get('buffers', [])
    if buffers:
        if len(buffers) != 1 or buffers[0].get('uri') is not None:
            raise ValueError('Inspector only supports GLB embedded buffer')
        if binary is None or buffers[0].get('byteLength', -1) > len(binary):
            raise ValueError('Missing or truncated GLB BIN chunk')

    component_formats = {5120: ('b', 1), 5121: ('B', 1), 5122: ('h', 2),
                         5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
    type_widths = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4,
                   'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
    decoded_accessors = {}
    accessor_storage = {}
    decoded_component_count = 0
    max_decoded_components = 4000000

    def item(items, index, label):
        if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index >= len(items):
            raise ValueError('Invalid {} index: {}'.format(label, index))
        value = items[index]
        if not isinstance(value, dict):
            raise ValueError('Invalid {} object'.format(label))
        return value

    def accessor(index):
        value = item(accessors, index, 'accessor')
        count = value.get('count')
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError('Invalid accessor count')
        return value

    def accessor_values(index, limit=2000000):
        nonlocal decoded_component_count
        if index in decoded_accessors:
            return decoded_accessors[index]
        value = accessor(index)
        component_count = value['count'] * type_widths.get(value.get('type'), 0)
        if value['count'] > limit or decoded_component_count + component_count > max_decoded_components:
            raise ValueError('Accessor exceeds inspection value budget')
        decoded_component_count += component_count
        component = value.get('componentType')
        if component not in component_formats or value.get('type') not in type_widths:
            raise ValueError('Unsupported accessor encoding')
        view_index = value.get('bufferView')
        fmt, component_size = component_formats[component]
        width = type_widths[value['type']]
        element_size = component_size * width
        unpack = struct.Struct('<' + fmt * width)
        values = [[0] * width for _ in range(value['count'])]
        if view_index is not None:
            view = item(buffer_views, view_index, 'bufferView')
            if view.get('buffer') != 0 or binary is None:
                raise ValueError('Accessor references missing embedded buffer')
            stride = view.get('byteStride', element_size)
            if stride < element_size or stride % component_size:
                raise ValueError('Invalid accessor byteStride')
            start = view.get('byteOffset', 0) + value.get('byteOffset', 0)
            end = start if not value['count'] else start + (value['count']-1)*stride + element_size
            view_start = view.get('byteOffset', 0)
            view_end = view_start + view.get('byteLength', 0)
            if start < view_start or end > view_end or end > len(binary):
                raise ValueError('Accessor bounds exceed bufferView')
            values = [list(unpack.unpack_from(binary, start + row*stride))
                      for row in range(value['count'])]
            accessor_storage[index] = (stride if value['count'] else 0) * value['count']
        else:
            accessor_storage[index] = 0
        sparse = value.get('sparse')
        if sparse is not None:
            sparse_count = sparse.get('count')
            if isinstance(sparse_count, bool) or not isinstance(sparse_count, int) or not 0 <= sparse_count <= value['count']:
                raise ValueError('Invalid sparse accessor count')
            sparse_indices = sparse.get('indices', {})
            sparse_values = sparse.get('values', {})
            index_component = sparse_indices.get('componentType')
            if index_component not in (5121, 5123, 5125):
                raise ValueError('Invalid sparse accessor index component')
            index_fmt, index_size = component_formats[index_component]
            def sparse_bytes(spec, byte_size):
                view = item(buffer_views, spec.get('bufferView'), 'sparse bufferView')
                start = view.get('byteOffset', 0) + spec.get('byteOffset', 0)
                end = start + sparse_count * byte_size
                if view.get('buffer') != 0 or end > view.get('byteOffset', 0) + view.get('byteLength', 0) or end > len(binary or b''):
                    raise ValueError('Sparse accessor bounds exceed bufferView')
                return start
            index_start = sparse_bytes(sparse_indices, index_size)
            value_start = sparse_bytes(sparse_values, element_size)
            last = -1
            for row in range(sparse_count):
                target = struct.unpack_from('<' + index_fmt, binary, index_start + row*index_size)[0]
                if target <= last or target >= value['count']:
                    raise ValueError('Sparse accessor indices must be increasing and in bounds')
                values[target] = list(unpack.unpack_from(binary, value_start + row*element_size))
                last = target
            accessor_storage[index] = accessor_storage.get(index, 0) + sparse_count * (index_size + element_size)
        flat_values = [number for row in values for number in row]
        if component == 5126 and any(not math.isfinite(number) for number in flat_values):
            raise ValueError('Accessor contains non-finite float values')
        if value.get('normalized'):
            if component == 5120:
                values = [[max(number / 127.0, -1.0) for number in row] for row in values]
            elif component == 5121:
                values = [[number / 255.0 for number in row] for row in values]
            elif component == 5122:
                values = [[max(number / 32767.0, -1.0) for number in row] for row in values]
            elif component == 5123:
                values = [[number / 65535.0 for number in row] for row in values]
            else:
                raise ValueError('Invalid normalized accessor type')
        decoded_accessors[index] = values
        return values

    image_resources = []
    for image_index, image in enumerate(images):
        if not isinstance(image, dict):
            raise ValueError('Invalid image object')
        payload = None
        resource = {'index': image_index, 'name': image.get('name'),
                    'mime_type': image.get('mimeType'), 'embedded': False,
                    'bytes': None, 'dimensions': None, 'sha256': None,
                    'uri': image.get('uri')}
        if 'bufferView' in image:
            view = item(buffer_views, image['bufferView'], 'image bufferView')
            start = view.get('byteOffset', 0)
            length = view.get('byteLength', 0)
            if (view.get('buffer') != 0 or isinstance(start, bool) or
                    not isinstance(start, int) or isinstance(length, bool) or
                    not isinstance(length, int) or start < 0 or length <= 0 or
                    binary is None or start + length > len(binary)):
                raise ValueError('Image bufferView exceeds embedded GLB data')
            payload = binary[start:start + length]
            resource.update({'embedded': True, 'bytes': length,
                             'sha256': hashlib.sha256(payload).hexdigest()})
        elif isinstance(image.get('uri'), str):
            uri = image['uri']
            if uri.startswith('data:') and ',' in uri:
                header, encoded = uri.split(',', 1)
                if ';base64' in header:
                    try:
                        payload = base64.b64decode(encoded, validate=True)
                    except (ValueError, binascii.Error) as exc:
                        raise ValueError('Invalid image data URI') from exc
                else:
                    payload = unquote_to_bytes(encoded)
                resource.update({'embedded': True, 'uri': 'data:',
                                 'bytes': len(payload) if payload is not None else None,
                                 'sha256': hashlib.sha256(payload).hexdigest() if payload is not None else None})
            else:
                parsed_uri = urlsplit(uri)
                decoded_uri_path = unquote(parsed_uri.path)
                image_root = path.parent.resolve()
                local_relative_uri = (not parsed_uri.scheme and not parsed_uri.netloc and
                                      not parsed_uri.query and not parsed_uri.fragment and
                                      bool(decoded_uri_path) and
                                      not PurePosixPath(decoded_uri_path).is_absolute() and
                                      '\\' not in decoded_uri_path and
                                      not any(part in ('', '.', '..')
                                              for part in PurePosixPath(decoded_uri_path).parts))
                if not local_relative_uri:
                    raise ValueError('External image URI must be a safe relative local path')
                image_path = (image_root / Path(*PurePosixPath(decoded_uri_path).parts)).resolve()
                try:
                    image_path.relative_to(image_root)
                except ValueError as exc:
                    raise ValueError('External image URI resolves outside the GLB directory') from exc
                image_exists = image_path.is_file()
                resource.update({'uri': uri, 'exists': image_exists,
                                 'bytes': image_path.stat().st_size if image_exists else None})
                if image_exists:
                    payload = image_path.read_bytes()
                    resource.update({'sha256': hashlib.sha256(payload).hexdigest(),
                                     'bytes': len(payload)})
        else:
            raise ValueError('Image requires bufferView or uri')
        if payload and payload.startswith(b'\x89PNG\r\n\x1a\n') and len(payload) >= 24:
            resource['dimensions'] = list(struct.unpack('>II', payload[16:24]))
        image_resources.append(resource)

    image_content_groups, first_image_by_hash, group_by_hash = [], {}, {}
    for resource in image_resources:
        digest = resource.get('sha256')
        if digest:
            first_index = first_image_by_hash.get(digest)
            if first_index is None:
                first_image_by_hash[digest] = resource['index']
                resource.update({'content_unique': True, 'duplicate_of_index': None,
                                 'content_id': 'sha256:' + digest})
                image_content_groups.append({
                    'content_id': 'sha256:' + digest, 'sha256': digest,
                    'primary_index': resource['index'],
                    'image_indices': [resource['index']],
                    'bytes': resource.get('bytes'),
                    'dimensions': resource.get('dimensions'),
                })
                group_by_hash[digest] = image_content_groups[-1]
            else:
                resource.update({'content_unique': False,
                                 'duplicate_of_index': first_index,
                                 'content_id': 'sha256:' + digest})
                group_by_hash[digest]['image_indices'].append(resource['index'])
        else:
            resource.update({'content_unique': True, 'duplicate_of_index': None,
                             'content_id': 'unresolved-image-index:{}'.format(resource['index'])})
            image_content_groups.append({
                'content_id': resource['content_id'], 'sha256': None,
                'primary_index': resource['index'],
                'image_indices': [resource['index']],
                'bytes': resource.get('bytes'),
                'dimensions': resource.get('dimensions'),
            })

    def resolve_texture(info, label):
        if info is None:
            return None
        if not isinstance(info, dict):
            raise ValueError('Invalid {} texture info'.format(label))
        texture = item(textures, info.get('index'), '{} texture'.format(label))
        source = texture.get('source')
        if source is None:
            extensions = texture.get('extensions', {})
            if not isinstance(extensions, dict):
                raise ValueError('Invalid {} texture extensions'.format(label))
            for extension_name in ('KHR_texture_basisu', 'EXT_texture_webp'):
                extension = extensions.get(extension_name, {})
                if not isinstance(extension, dict):
                    raise ValueError('Invalid {} source extension'.format(label))
                if 'source' in extension:
                    source = extension['source']
                    break
        image = item(images, source, '{} image'.format(label))
        sampler = texture.get('sampler')
        if sampler is not None:
            item(samplers, sampler, '{} sampler'.format(label))
        texcoord = info.get('texCoord', 0)
        if isinstance(texcoord, bool) or not isinstance(texcoord, int) or texcoord < 0:
            raise ValueError('Invalid {} texCoord'.format(label))
        return {'texture_index': info['index'], 'image_index': source,
                'image_name': image.get('name'), 'texcoord': texcoord,
                'sampler_index': sampler}

    material_report = []
    for material_index, material in enumerate(materials):
        if not isinstance(material, dict):
            raise ValueError('Invalid material object')
        pbr = material.get('pbrMetallicRoughness', {})
        if not isinstance(pbr, dict):
            raise ValueError('Invalid pbrMetallicRoughness')
        material_report.append({
            'index': material_index, 'name': material.get('name'),
            'base_color_factor': pbr.get('baseColorFactor'),
            'metallic_factor': pbr.get('metallicFactor', 1.0),
            'roughness_factor': pbr.get('roughnessFactor', 1.0),
            'maps': {
                'base_color': resolve_texture(pbr.get('baseColorTexture'), 'baseColor'),
                'metallic_roughness': resolve_texture(pbr.get('metallicRoughnessTexture'), 'metallicRoughness'),
                'normal': resolve_texture(material.get('normalTexture'), 'normal'),
                'occlusion': resolve_texture(material.get('occlusionTexture'), 'occlusion'),
                'emissive': resolve_texture(material.get('emissiveTexture'), 'emissive'),
            },
            'emissive_factor': material.get('emissiveFactor', [0, 0, 0]),
        })

    mesh_report = []
    for node_index, node in enumerate(nodes):
        index = node.get('mesh')
        if index is None:
            continue
        mesh = item(meshes, index, 'mesh')
        primitives = mesh.get('primitives', [])
        node_skin_index = node.get('skin')
        node_skin = item(skins, node_skin_index, 'mesh skin') if node_skin_index is not None else None
        node_skin_joint_count = len(node_skin.get('joints', [])) if node_skin is not None else 0
        primitive_report = []
        for primitive in primitives:
            attrs = primitive.get('attributes', {})
            skinning_metrics = None
            if 'POSITION' not in attrs:
                raise ValueError('Mesh primitive missing POSITION')
            position_index = attrs['POSITION']
            positions = accessor(position_index)
            position_values = accessor_values(position_index) if binary is not None else None
            if binary is not None and (positions.get('type') != 'VEC3' or positions.get('componentType') != 5126):
                raise ValueError('POSITION must be a float VEC3 accessor')
            for name, attr_index in attrs.items():
                attr = accessor(attr_index)
                values = accessor_values(attr_index) if binary is not None else None
                if attr['count'] != positions['count']:
                    raise ValueError('Attribute count differs from POSITION')
                if name.startswith('JOINTS_'):
                    if (attr.get('type') != 'VEC4' or attr.get('componentType') not in (5121, 5123) or
                            attr.get('normalized', False)):
                        raise ValueError('JOINTS_n debe ser VEC4 UNSIGNED_BYTE/SHORT sin normalizar')
                    if binary is not None and any(
                            component_value >= 65536 for row in values for component_value in row):
                        raise ValueError('Joint attribute index out of supported range')
                if name.startswith('WEIGHTS_'):
                    component_type = attr.get('componentType')
                    normalized = attr.get('normalized', False)
                    valid_weights = (component_type == 5126 and not normalized) or (
                        component_type in (5121, 5123) and normalized)
                    if attr.get('type') != 'VEC4' or not valid_weights:
                        raise ValueError('WEIGHTS_n debe ser VEC4 FLOAT o UNSIGNED_BYTE/SHORT normalizado')
            joint_sets = sorted((name for name in attrs if name.startswith('JOINTS_')),
                                key=lambda value: int(value.split('_')[-1]))
            weight_sets = sorted((name for name in attrs if name.startswith('WEIGHTS_')),
                                 key=lambda value: int(value.split('_')[-1]))
            if joint_sets or weight_sets:
                joint_indices = [int(value.split('_')[-1]) for value in joint_sets]
                weight_indices = [int(value.split('_')[-1]) for value in weight_sets]
                if joint_indices != weight_indices:
                    raise ValueError('JOINTS_n y WEIGHTS_n deben aparecer en pares')
                expected_indices = list(range(len(joint_indices)))
                if joint_indices != expected_indices:
                    raise ValueError('JOINTS_n y WEIGHTS_n deben usar índices consecutivos desde cero')
                if binary is None:
                    skinning_metrics = {'max_influences': None, 'zero_influence_vertices': None,
                                        'non_normalized_vertices': None,
                                        'joint_indices_out_of_range': None,
                                        'invalid_weights': None,
                                        'weight_sum_tolerance': None,
                                        'weight_sets': len(weight_sets),
                                        'joint_weighted_vertices': None}
                else:
                    joint_values = [accessor_values(attrs[name]) for name in joint_sets]
                    weight_values = [accessor_values(attrs[name]) for name in weight_sets]
                    if any(len(joints[0]) != len(weights[0])
                           for joints, weights in zip(joint_values, weight_values)):
                        raise ValueError('JOINTS_n y WEIGHTS_n deben tener el mismo ancho')
                    influence_counts = []
                    zero_influences = 0
                    non_normalized = 0
                    joints_out_of_range = 0
                    invalid_weights = 0
                    joint_weighted_vertex_sets = [set() for _ in range(node_skin_joint_count)]
                    weight_sum_tolerance = 1e-3
                    for name in weight_sets:
                        weight_accessor = accessor(attrs[name])
                        if weight_accessor['componentType'] == 5121:
                            weight_sum_tolerance += 2.0 / 255.0
                        elif weight_accessor['componentType'] == 5123:
                            weight_sum_tolerance += 2.0 / 65535.0
                    for vertex_index in range(positions['count']):
                        weights = [float(row[vertex_index][slot])
                                   for row in weight_values for slot in range(len(row[vertex_index]))]
                        invalid_weights += sum(not math.isfinite(weight) or weight < 0
                                               for weight in weights)
                        weights = [max(0.0, weight) for weight in weights]
                        joint_indices = [int(row[vertex_index][slot])
                                         for row in joint_values for slot in range(len(row[vertex_index]))]
                        positive = sum(weight > 1e-8 for weight in weights)
                        total_weight = sum(weights)
                        influence_counts.append(positive)
                        zero_influences += positive == 0
                        non_normalized += abs(total_weight - 1.0) > weight_sum_tolerance
                        joints_out_of_range += sum(
                            weight > 1e-8 and joint_index >= node_skin_joint_count
                            for weight, joint_index in zip(weights, joint_indices))
                        for weight, joint_index in zip(weights, joint_indices):
                            if weight > 1e-8 and joint_index < node_skin_joint_count:
                                joint_weighted_vertex_sets[joint_index].add(vertex_index)
                    skinning_metrics = {
                        'max_influences': max(influence_counts, default=0),
                        'zero_influence_vertices': zero_influences,
                        'non_normalized_vertices': non_normalized,
                        'joint_indices_out_of_range': joints_out_of_range,
                        'invalid_weights': invalid_weights,
                        'weight_sum_tolerance': weight_sum_tolerance,
                        'weight_sets': len(weight_sets),
                        'joint_weighted_vertices': [len(indices)
                                                    for indices in joint_weighted_vertex_sets],
                    }
            indices = primitive.get('indices')
            if indices is not None:
                index_accessor = accessor(indices)
                index_values = accessor_values(indices) if binary is not None else None
                if binary is not None and (index_accessor['type'] != 'SCALAR' or index_accessor['componentType'] not in (5121, 5123, 5125)):
                    raise ValueError('Indices must use an unsigned scalar accessor')
                if index_values is not None and any(row[0] >= positions['count'] for row in index_values):
                    raise ValueError('Mesh index references a vertex outside POSITION')
                count = index_accessor['count']
            else:
                count = positions['count']
            for target in primitive.get('targets', []):
                for attr_index in target.values():
                    target_accessor = accessor(attr_index)
                    if target_accessor['count'] != positions['count']:
                        raise ValueError('Morph target count differs from POSITION')
                    if binary is not None:
                        accessor_values(attr_index)
            mode = primitive.get('mode', 4)
            if mode not in range(7):
                raise ValueError('Invalid primitive mode')
            if mode == 4 and count % 3:
                raise ValueError('Triangle index count not divisible by 3')
            triangles = count // 3 if mode == 4 else max(0, count - 2) if mode in (5, 6) else 0
            material = primitive.get('material')
            material_name = None
            if material is not None:
                material_name = item(materials, material, 'material').get('name')
            decoded_min = [min(row[axis] for row in position_values) for axis in range(3)] if position_values else positions.get('min', [0, 0, 0])
            decoded_max = [max(row[axis] for row in position_values) for axis in range(3)] if position_values else positions.get('max', [0, 0, 0])
            primitive_report.append({'mode': mode, 'triangles': triangles,
                                     'vertices': positions['count'],
                                     'position_accessor': position_index,
                                     'bounds': {'min': decoded_min, 'max': decoded_max},
                                     'attributes': sorted(attrs), 'material': material,
                                     'material_name': material_name,
                                     'skinning': skinning_metrics,
                                     'morph_targets': len(primitive.get('targets', [])),
                                     'extensions': sorted(primitive.get('extensions', {}))})
        skin_index = node_skin_index
        if skin_index is not None:
            item(skins, skin_index, 'skin')
        mesh_report.append({'node': node.get('name'), 'node_index': node_index,
                            'mesh_index': index, 'mesh': mesh.get('name'),
                            'triangles': sum(p['triangles'] for p in primitive_report),
                            'vertices_per_primitive': sum(p['vertices'] for p in primitive_report),
                            'primitive_count': len(primitive_report),
                            'material_count': len({p['material'] for p in primitive_report}),
                            'material_indices': sorted({p['material'] for p in primitive_report
                                                        if p['material'] is not None}),
                            'material_names': sorted({p['material_name'] for p in primitive_report
                                                      if p['material_name'] is not None}),
                            'primitives': primitive_report,
                            'skin': skin_index,
                            'skinning': [p['skinning'] for p in primitive_report
                                         if p['skinning'] is not None],
                            'morph_targets': max((p['morph_targets'] for p in primitive_report), default=0)})
    skin_report = []
    for skin_index, skin in enumerate(skins):
        joint_records = []
        for joint_index in skin.get('joints', []):
            joint_node = item(nodes, joint_index, 'joint node')
            parent_index = node_parents.get(joint_index)
            joint_records.append({
                'index': joint_index,
                'name': joint_node.get('name') or 'Node_{}'.format(joint_index),
                'parent': ((nodes[parent_index].get('name') or 'Node_{}'.format(parent_index))
                           if parent_index is not None else None),
                'translation': joint_node.get('translation', [0.0, 0.0, 0.0]),
                'rotation': joint_node.get('rotation', [0.0, 0.0, 0.0, 1.0]),
                'scale': joint_node.get('scale', [1.0, 1.0, 1.0]),
            })
        joints = [joint['name'] for joint in joint_records]
        inverse = skin.get('inverseBindMatrices')
        if inverse is not None and accessor(inverse)['count'] < len(joints):
            raise ValueError('Not enough inverse bind matrices for skin')
        skeleton = skin.get('skeleton')
        joint_indices = set(skin.get('joints', []))
        root_indices = ([skeleton] if skeleton in joint_indices else [
            record['index'] for record in joint_records
            if node_parents.get(record['index']) not in joint_indices])
        weighted_by_joint = [0] * len(joint_records)
        weights_available = binary is not None
        for mesh in mesh_report:
            if mesh['skin'] != skin_index:
                continue
            for primitive in mesh['primitives']:
                metrics = primitive.get('skinning')
                counts = metrics.get('joint_weighted_vertices') if metrics else None
                if counts is None:
                    weights_available = False
                    continue
                for joint_index, count in enumerate(counts[:len(weighted_by_joint)]):
                    weighted_by_joint[joint_index] += count
        root_weighted_vertices = sum(
            weighted_by_joint[index] for index, joint_node in enumerate(skin.get('joints', []))
            if joint_node in root_indices)
        root_influence_check = {
            'status': ('unavailable' if not weights_available or len(root_indices) != 1 else
                       'fail' if root_weighted_vertices else 'pass'),
            'root_joints': [joint_records[index]['name'] for index, node_index
                            in enumerate(skin.get('joints', [])) if node_index in root_indices],
            'weighted_vertices': root_weighted_vertices if weights_available else None,
            'verification': 'glb_binary_joint_weights'}
        skin_report.append({'index': skin_index, 'name': skin.get('name'), 'joints': joints,
                            'joint_hierarchy': joint_records,
                            'skeleton': item(nodes, skeleton, 'skeleton node').get('name') if skeleton is not None else None,
                            'inverse_bind_matrices': inverse is not None,
                            'root_influence_check': root_influence_check})
    animations = []
    for animation in document.get('animations', []):
        channels = []
        samplers = animation.get('samplers', [])
        seen_targets = set()
        for channel in animation.get('channels', []):
            target = channel.get('target', {})
            node_index = target.get('node')
            if node_index is None:
                raise ValueError('Animation channel target node missing')
            target_node = item(nodes, node_index, 'animation node')
            target_path = target.get('path')
            if target_path not in ('translation', 'rotation', 'scale', 'weights'):
                raise ValueError('Invalid animation target path')
            if (node_index, target_path) in seen_targets:
                raise ValueError('Duplicate animation channel target')
            seen_targets.add((node_index, target_path))
            sampler = item(samplers, channel.get('sampler'), 'animation sampler')
            times_index = sampler.get('input')
            outputs_index = sampler.get('output')
            times = accessor(times_index)
            output = accessor(outputs_index)
            interpolation = sampler.get('interpolation', 'LINEAR')
            if interpolation not in ('LINEAR', 'STEP', 'CUBICSPLINE'):
                raise ValueError('Invalid animation interpolation mode')
            time_values = accessor_values(times_index) if binary is not None else None
            output_values = None
            if binary is not None:
                output_values = accessor_values(outputs_index)
            scalar_times = [row[0] for row in time_values] if time_values is not None else []
            if binary is not None and (times.get('type') != 'SCALAR' or times['count'] < 1 or any(
                    later <= earlier for earlier, later in zip(scalar_times, scalar_times[1:]))):
                raise ValueError('Animation input times must be strictly increasing scalars')
            multiplier = 3 if interpolation == 'CUBICSPLINE' else 1
            expected_outputs = times['count'] * multiplier
            if binary is not None and target_path != 'weights' and expected_outputs != output['count']:
                raise ValueError('Animation input and output counts differ')
            if binary is not None and target_path == 'weights' and (
                    output.get('type') != 'SCALAR' or not expected_outputs or
                    output['count'] % expected_outputs):
                raise ValueError('Morph weight animation output count is invalid')
            if binary is not None and target_path == 'rotation' and output.get('type') != 'VEC4':
                raise ValueError('Rotation animation output must be VEC4')
            if binary is not None and target_path in ('translation', 'scale') and output.get('type') != 'VEC3':
                raise ValueError('Translation and scale animation output must be VEC3')
            channel_report = {'node': target_node.get('name'), 'node_index': node_index,
                              'path': target_path, 'keyframes': times['count'],
                              'time_min': [min(scalar_times, default=(times.get('min') or [0])[0])],
                              'time_max': [max(scalar_times, default=(times.get('max') or [0])[0])],
                              'interpolation': interpolation}
            if output_values is not None:
                output_width = type_widths[output['type']]
                flat = [component for row in output_values for component in row]
                if target_path == 'weights':
                    key_width = output['count'] // expected_outputs
                    mesh_index = target_node.get('mesh')
                    if mesh_index is None:
                        raise ValueError('Morph weights animation node has no mesh')
                    target_mesh = item(meshes, mesh_index, 'animation morph mesh')
                    morph_count = max((len(primitive.get('targets', []))
                                       for primitive in target_mesh.get('primitives', [])), default=0)
                    if morph_count != key_width:
                        raise ValueError('Morph weight count differs from the target mesh')
                else:
                    key_width = output_width
                centers = []
                for key_index in range(times['count']):
                    offset = key_index * key_width * multiplier
                    if interpolation == 'CUBICSPLINE':
                        offset += key_width
                    values = flat[offset:offset + key_width]
                    if len(values) != key_width:
                        raise ValueError('Animation output key value is truncated')
                    centers.append(values)
                channel_report['output_type'] = output['type']
                channel_report['components_per_key'] = key_width
                channel_report['value_min'] = [min(row[index] for row in centers) for index in range(key_width)]
                channel_report['value_max'] = [max(row[index] for row in centers) for index in range(key_width)]
                if target_path == 'rotation':
                    quaternion_errors = [abs(math.sqrt(sum(component*component for component in row)) - 1.0)
                                          for row in centers]
                    channel_report['max_quaternion_unit_error'] = max(quaternion_errors, default=0.0)
                    if channel_report['max_quaternion_unit_error'] > 0.01:
                        raise ValueError('Animation rotation quaternion is not normalized')
                    steps = []
                    for first, second in zip(centers, centers[1:]):
                        dot = abs(sum(a*b for a, b in zip(first, second)))
                        steps.append(2.0 * math.acos(min(1.0, max(-1.0, dot))))
                    channel_report['max_rotation_step_radians'] = max(steps, default=0.0)
                    channel_report['max_step'] = channel_report['max_rotation_step_radians']
                else:
                    steps = [math.sqrt(sum((b-a)**2 for a, b in zip(first, second)))
                             for first, second in zip(centers, centers[1:])]
                    channel_report['max_value_step'] = max(steps, default=0.0)
                    channel_report['max_step'] = channel_report['max_value_step']
            channels.append(channel_report)
        duration = max((channel['time_max'][0] for channel in channels), default=0.0) - min(
            (channel['time_min'][0] for channel in channels), default=0.0)
        animations.append({'name': animation.get('name'), 'duration_seconds': duration,
                           'channel_count': len(channels),
                           'keyframes': sum(channel['keyframes'] for channel in channels),
                           'channels': channels})
    unique_position = {p['position_accessor']: p['vertices'] for m in mesh_report for p in m['primitives']}
    # Triangle totals represent rendered node instances; vertex budget basis is
    # the encoded mesh resources, counted once even when several nodes instance one.
    total_triangles = sum(mesh['triangles'] for mesh in mesh_report)
    mesh_resource_vertices = {}
    for mesh in mesh_report:
        mesh_resource_vertices.setdefault(mesh['mesh_index'], mesh['vertices_per_primitive'])
    total_vertices = sum(mesh_resource_vertices.values())
    attribute_bytes = sum(accessor_storage.values())
    max_mesh_triangles = max((mesh['triangles'] for mesh in mesh_report), default=0)
    unique_joint_nodes = {joint['index'] for skin in skin_report
                          for joint in skin['joint_hierarchy']}
    animation_metrics = {'animation_count': len(animations),
                         'animation_channels': sum(animation['channel_count'] for animation in animations),
                         'animation_keyframes': sum(animation['keyframes'] for animation in animations),
                         'max_animation_duration_seconds': max(
                             (animation['duration_seconds'] for animation in animations), default=0.0)}
    return {'format': 'GLB 2.0', 'bytes': total, 'chunks': chunks, 'nodes': node_report,
            'meshes': mesh_report,
            'inspection_level': 'binary' if binary is not None else 'metadata',
            'skins': skin_report, 'animations': animations,
            'material_details': material_report, 'image_resources': image_resources,
            'image_content_groups': image_content_groups,
            'materials': len(materials), 'textures': len(document.get('textures', [])),
            'metrics': {'mesh_nodes': len(mesh_report), 'triangles': total_triangles,
                        'vertices_per_primitive': total_vertices,
                        'mesh_resources': len(mesh_resource_vertices),
                        'unique_skin_joint_nodes': len(unique_joint_nodes),
                        'max_triangles_per_mesh': max_mesh_triangles,
                        'unique_position_vertices': sum(unique_position.values()),
                        'unique_position_accessors': len(unique_position),
                        'decoded_accessor_storage_bytes': attribute_bytes,
                        'decoded_floats_and_indices': len(decoded_accessors),
                        **animation_metrics},
            'extensions_used': document.get('extensionsUsed', []),
            'extensions_required': document.get('extensionsRequired', []),
            'note': (('Binary GLB accessors and indices were inspected; ' if binary is not None else
                      'The GLB had no BIN chunk, so accessor data could not be inspected; ') +
                     'vertex totals sum per primitive and can double-count shared data. Storage estimate excludes '
                     'alignment/runtime overhead. FBX, engine compatibility, import appearance and playback '
                     'require independent verification.')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    args = parser.parse_args()
    print(json.dumps(inspect_glb(args.path), indent=2, ensure_ascii=False, allow_nan=False))
