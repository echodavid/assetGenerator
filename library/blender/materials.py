"""Materials reutilizables basados en paletas de estilo de proyecto."""
import math
import hashlib
import json
import zlib
from pathlib import Path
import tempfile
import bpy

from geometry import material


def _png_dimensions(data, expected_dimensions=None):
    """Validate PNG framing, CRCs and decoded scanline size; return dimensions."""
    signature = b'\x89PNG\r\n\x1a\n'
    if not isinstance(data, bytes) or len(data) < 8 or data[:8] != signature:
        raise ValueError('firma PNG inválida')
    offset, header, idat_chunks = 8, None, []
    saw_idat, ended_idat, saw_iend = False, False, False
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError('chunk PNG truncado')
        length = int.from_bytes(data[offset:offset + 4], 'big')
        chunk_end = offset + 12 + length
        if chunk_end > len(data):
            raise ValueError('datos de chunk PNG truncados')
        chunk_type = data[offset + 4:offset + 8]
        chunk_data = data[offset + 8:offset + 8 + length]
        expected_crc = int.from_bytes(data[offset + 8 + length:chunk_end], 'big')
        if zlib.crc32(chunk_type + chunk_data) & 0xffffffff != expected_crc:
            raise ValueError('CRC de chunk PNG inválido')
        if header is None:
            if chunk_type != b'IHDR' or length != 13:
                raise ValueError('IHDR PNG inválido o ausente')
            width = int.from_bytes(chunk_data[:4], 'big')
            height = int.from_bytes(chunk_data[4:8], 'big')
            bit_depth, color_type = chunk_data[8], chunk_data[9]
            compression, filtering, interlace = chunk_data[10:13]
            header = (width, height, bit_depth, color_type, compression,
                      filtering, interlace)
        elif chunk_type == b'IHDR':
            raise ValueError('PNG contiene IHDR duplicado')
        if chunk_type == b'IDAT':
            if ended_idat:
                raise ValueError('Los chunks IDAT PNG deben ser consecutivos')
            saw_idat = True
            idat_chunks.append(chunk_data)
        elif saw_idat and chunk_type != b'IEND':
            ended_idat = True
        if chunk_type == b'IEND':
            if length != 0 or chunk_end != len(data):
                raise ValueError('IEND PNG inválido o con datos posteriores')
            saw_iend = True
            break
        offset = chunk_end
    if header is None or not saw_idat or not saw_iend:
        raise ValueError('PNG incompleto: requiere IHDR, IDAT e IEND')
    width, height, bit_depth, color_type, compression, filtering, interlace = header
    channels_by_type = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    valid_depths = {0: (1, 2, 4, 8, 16), 2: (8, 16),
                    3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
    if (width <= 0 or height <= 0 or color_type not in channels_by_type or
            bit_depth not in valid_depths.get(color_type, ()) or
            compression != 0 or filtering != 0 or interlace != 0):
        raise ValueError('IHDR PNG contiene valores no admitidos')
    if expected_dimensions is not None and (width, height) != tuple(expected_dimensions):
        raise ValueError('dimensiones PNG no coinciden con las esperadas')
    expected_size = (((width * channels_by_type[color_type] * bit_depth + 7) // 8) + 1) * height
    inflater = zlib.decompressobj()
    decoded_size, scanline_data = 0, bytearray()
    try:
        for chunk in idat_chunks:
            remaining = expected_size + 1 - decoded_size
            decoded_chunk = inflater.decompress(chunk, remaining)
            decoded_size += len(decoded_chunk)
            scanline_data.extend(decoded_chunk)
            if decoded_size > expected_size or inflater.unconsumed_tail:
                raise ValueError('IDAT PNG excede el tamaño de scanlines declarado')
        remaining = expected_size + 1 - decoded_size
        decoded_tail = inflater.flush(remaining)
        decoded_size += len(decoded_tail)
        scanline_data.extend(decoded_tail)
    except zlib.error as exc:
        raise ValueError('corriente zlib IDAT inválida') from exc
    if (decoded_size != expected_size or not inflater.eof or inflater.unused_data or
            inflater.unconsumed_tail):
        raise ValueError('IDAT PNG truncado, excedente o incompatible con IHDR')
    row_size = expected_size // height
    if any(scanline_data[row * row_size] > 4 for row in range(height)):
        raise ValueError('IDAT PNG contiene método de filtro por fila inválido')
    return (width, height)


def _point_segment_distance_2d(point, first, second):
    dx, dy = second[0] - first[0], second[1] - first[1]
    length_squared = dx * dx + dy * dy
    if length_squared <= 1e-30:
        return math.dist(point, first)
    amount = max(0.0, min(1.0, ((point[0] - first[0]) * dx +
                               (point[1] - first[1]) * dy) / length_squared))
    return math.hypot(point[0] - first[0] - amount * dx,
                      point[1] - first[1] - amount * dy)


def _segment_distance_2d(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def on_segment(p, q, r):
        return (min(p[0], r[0]) - 1e-12 <= q[0] <= max(p[0], r[0]) + 1e-12 and
                min(p[1], r[1]) - 1e-12 <= q[1] <= max(p[1], r[1]) + 1e-12)

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if ((o1 * o2 < 0 and o3 * o4 < 0) or
            (abs(o1) <= 1e-12 and on_segment(a, c, b)) or
            (abs(o2) <= 1e-12 and on_segment(a, d, b)) or
            (abs(o3) <= 1e-12 and on_segment(c, a, d)) or
            (abs(o4) <= 1e-12 and on_segment(c, b, d))):
        return 0.0
    return min(_point_segment_distance_2d(a, c, d),
               _point_segment_distance_2d(b, c, d),
               _point_segment_distance_2d(c, a, b),
               _point_segment_distance_2d(d, a, b))


def _point_in_uv_polygon(point, polygon):
    inside, previous = False, polygon[-1]
    for current in polygon:
        if _point_segment_distance_2d(point, previous, current) <= 1e-12:
            return True
        if ((current[1] > point[1]) != (previous[1] > point[1]) and
                point[0] < (previous[0] - current[0]) * (point[1] - current[1]) /
                (previous[1] - current[1]) + current[0]):
            inside = not inside
        previous = current
    return inside


def _measure_uv_island_gap(mesh, uv_layer, resolution, comparison_limit=1_000_000):
    """Measure minimum UV boundary distance between topological islands."""
    polygons = list(mesh.polygons)
    parent = list(range(len(polygons)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def join(first, second):
        first, second = find(first), find(second)
        if first != second:
            parent[max(first, second)] = min(first, second)

    edge_uses, face_uv = {}, {}
    for polygon in polygons:
        loop_indices = list(polygon.loop_indices)
        face_uv[polygon.index] = [tuple(float(value) for value in uv_layer.data[index].uv)
                                  for index in loop_indices]
        for offset, loop_index in enumerate(loop_indices):
            next_index = loop_indices[(offset + 1) % len(loop_indices)]
            loop, next_loop = mesh.loops[loop_index], mesh.loops[next_index]
            endpoints = {
                loop.vertex_index: tuple(float(value) for value in uv_layer.data[loop_index].uv),
                next_loop.vertex_index: tuple(float(value) for value in uv_layer.data[next_index].uv)}
            edge_uses.setdefault(loop.edge_index, []).append((polygon.index, endpoints))

    connected_uses = set()
    for edge_index, uses in edge_uses.items():
        for offset, (first_face, first_uv) in enumerate(uses):
            for second_face, second_uv in uses[offset + 1:]:
                if (first_face != second_face and first_uv.keys() == second_uv.keys() and
                        all(math.dist(first_uv[key], second_uv[key]) <= 1e-8 for key in first_uv)):
                    join(first_face, second_face)
                    connected_uses.update(((edge_index, first_face), (edge_index, second_face)))

    faces_by_island, boundaries, bounds = {}, {}, {}
    for polygon in polygons:
        root = find(polygon.index)
        faces_by_island.setdefault(root, []).append(polygon.index)
        current = bounds.setdefault(root, [math.inf, math.inf, -math.inf, -math.inf])
        for point in face_uv[polygon.index]:
            current[0], current[1] = min(current[0], point[0]), min(current[1], point[1])
            current[2], current[3] = max(current[2], point[0]), max(current[3], point[1])
    for edge_index, uses in edge_uses.items():
        for face_index, endpoints in uses:
            if (edge_index, face_index) not in connected_uses:
                root = find(face_index)
                points = list(endpoints.values())
                boundaries.setdefault(root, []).append((points[0], points[1]))

    roots = sorted(faces_by_island)
    minimum, comparisons = math.inf, 0
    for index, first in enumerate(roots):
        for second in roots[index + 1:]:
            a, b = bounds[first], bounds[second]
            dx = max(a[0] - b[2], b[0] - a[2], 0.0)
            dy = max(a[1] - b[3], b[1] - a[3], 0.0)
            if math.hypot(dx, dy) * resolution >= minimum:
                continue
            for edge_a in boundaries.get(first, []):
                for edge_b in boundaries.get(second, []):
                    comparisons += 1
                    if comparisons > comparison_limit:
                        raise ValueError('La comprobación de padding UV excede el límite de comparaciones')
                    minimum = min(minimum, _segment_distance_2d(*edge_a, *edge_b) * resolution)
                    if minimum <= 1e-8:
                        break
                if minimum <= 1e-8:
                    break
            if minimum > 1e-8:
                # Catch containment, which has no intersecting boundaries.
                contained = False
                for source, target in ((first, second), (second, first)):
                    for face_index in faces_by_island[source]:
                        for point in face_uv[face_index]:
                            for other_face in faces_by_island[target]:
                                comparisons += 1
                                if comparisons > comparison_limit:
                                    raise ValueError(
                                        'La comprobación de padding UV excede el límite de comparaciones')
                                if _point_in_uv_polygon(point, face_uv[other_face]):
                                    contained = True
                                    break
                            if contained:
                                break
                        if contained:
                            break
                    if contained:
                        break
                if contained:
                    minimum = 0.0
            if minimum <= 1e-8:
                break
        if minimum <= 1e-8:
            break
    return {'island_count': len(roots),
            'minimum_island_padding_pixels': round(minimum, 4) if math.isfinite(minimum) else None,
            'island_boundary_comparisons': comparisons,
            'island_padding_status': ('not_applicable' if len(roots) < 2 else
                                      'measured' if math.isfinite(minimum) else 'unavailable')}


def hex_to_linear_rgba(value):
    """Convierte #RRGGBB sRGB convencional a RGBA lineal de Blender."""
    if not isinstance(value, str) or len(value) != 7 or not value.startswith('#'):
        raise ValueError('El color debe usar el formato #RRGGBB')
    try:
        srgb = [int(value[index:index + 2], 16) / 255.0 for index in (1, 3, 5)]
    except ValueError:
        raise ValueError('El color contiene caracteres hexadecimales inválidos')

    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return tuple(linear(channel) for channel in srgb) + (1.0,)


def palette_material(name, palette_key, palette, roughness=0.6, metallic=0.0):
    """Crea/reutiliza un Principled material nombrado desde el perfil STYLE.

    `palette_key` referencia una entrada hexadecimal de `STYLE['palette']`.
    La conversión sRGB → lineal se hace antes de asignar Base Color.
    """
    if not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    if not isinstance(palette_key, str) or palette_key not in palette:
        raise ValueError('Color ausente en la paleta: ' + str(palette_key))
    rgba = hex_to_linear_rgba(palette[palette_key])
    mat = material(name, rgba, roughness=roughness, metallic=metallic)
    mat['palette_key'] = palette_key
    mat['palette_hex'] = palette[palette_key].upper()
    mat['palette_color_space'] = 'sRGB-to-linear'
    return mat


def create_material_specs(specs, palette, seed=0):
    """Create named Principled materials from JSON-compatible asset specs.

    A spec chooses one of palette key, hex base color, or packed procedural
    noise. The returned name-to-material map can be injected into a source
    script as ``MATERIALS``. Texture UVs remain an explicit mesh/build concern.
    """
    if not isinstance(specs, list) or len(specs) > 128:
        raise ValueError('material_specs debe ser una lista de hasta 128 elementos')
    if not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed debe ser entero')
    result = {}
    for spec in specs:
        if not isinstance(spec, dict):
            raise ValueError('Cada material_spec debe ser un objeto')
        name = spec.get('name')
        palette_key = spec.get('palette_key')
        base_color = spec.get('base_color')
        roughness = spec.get('roughness', 0.6)
        metallic = spec.get('metallic', 0.0)
        texture = spec.get('texture')
        if not isinstance(name, str) or not name.strip() or name in result:
            raise ValueError('Cada material_spec requiere name único no vacío')
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
               not math.isfinite(value) or not 0 <= value <= 1
               for value in (roughness, metallic)):
            raise ValueError('roughness y metallic deben estar entre 0 y 1')
        if texture is not None:
            if not isinstance(texture, dict) or texture.get('type') != 'noise':
                raise ValueError('texture soporta únicamente type=noise')
            if palette_key is not None or base_color is not None:
                raise ValueError('noise define sus propios colores; omite palette_key y base_color')
            image_spec = dict(texture)
            image_spec.pop('type', None)
            maps = image_spec.pop('maps', {})
            if not isinstance(maps, dict) or set(maps) - {'roughness', 'normal'}:
                raise ValueError('texture.maps admite únicamente roughness y normal')
            image_spec.setdefault('seed', seed)
            for key, value in {'color_low': '#243447', 'color_high': '#D2A86A',
                               'resolution': 256, 'scale': 5, 'octaves': 4}.items():
                image_spec.setdefault(key, value)
            mat, _image = procedural_noise_material(name, roughness=roughness,
                                                     metallic=metallic,
                                                     roughness_map=maps.get('roughness'),
                                                     normal_map=maps.get('normal'),
                                                     **image_spec)
        elif palette_key is not None:
            mat = palette_material(name, palette_key, palette,
                                   roughness=roughness, metallic=metallic)
        else:
            if not isinstance(base_color, str):
                raise ValueError('material_spec requiere palette_key, base_color o texture')
            mat = material(name, hex_to_linear_rgba(base_color),
                           roughness=roughness, metallic=metallic)
        result[name] = mat
    return result


def procedural_noise_material(name, seed=0, color_low='#243447',
                              color_high='#D2A86A', resolution=256,
                              scale=5, octaves=4, roughness=0.72,
                              metallic=0.0, roughness_map=None,
                              normal_map=None):
    """Create packed tileable seeded color and optional PBR noise maps.

    Optional roughness and tangent-space normal maps are derived from the same
    periodic scalar field. Data maps use Non-Color. Returns (material, albedo).
    The caller remains responsible for UV creation and target-specific baking.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    image_names = [name + '_texture']
    if roughness_map is not None:
        image_names.append(name + '_roughness')
    if normal_map is not None:
        image_names.append(name + '_normal')
    if (bpy.data.materials.get(name) is not None or
            any(bpy.data.images.get(image_name) is not None for image_name in image_names)):
        raise ValueError('Ya existe el material o textura: ' + name)
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero firmado de 64 bits')
    low = hex_to_linear_rgba(color_low)
    high = hex_to_linear_rgba(color_high)
    for value, minimum, maximum, label in ((resolution, 16, 512, 'resolution'),
                                           (scale, 1, 32, 'scale'),
                                           (octaves, 1, 8, 'octaves')):
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError('{} debe ser un entero entre {} y {}'.format(label, minimum, maximum))
    for value, label in ((roughness, 'roughness'), (metallic, 'metallic')):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(label + ' debe estar entre 0 y 1')
    if roughness_map is not None:
        if not isinstance(roughness_map, dict) or set(roughness_map) - {'minimum', 'maximum'}:
            raise ValueError('roughness_map admite minimum y maximum')
        roughness_min = roughness_map.get('minimum', 0.25)
        roughness_max = roughness_map.get('maximum', 0.85)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
               not math.isfinite(value) or not 0 <= value <= 1
               for value in (roughness_min, roughness_max)) or roughness_min > roughness_max:
            raise ValueError('El rango de roughness debe ser finito, ordenado y estar entre 0 y 1')
    if normal_map is not None:
        if not isinstance(normal_map, dict) or set(normal_map) - {'strength'}:
            raise ValueError('normal_map admite strength')
        normal_strength = normal_map.get('strength', 4.0)
        if (isinstance(normal_strength, bool) or not isinstance(normal_strength, (int, float)) or
                not math.isfinite(normal_strength) or not 0 <= normal_strength <= 16):
            raise ValueError('normal_map.strength debe estar entre 0 y 16')

    seed32 = seed & 0xffffffff
    def lattice(ix, iy, period):
        value = ((ix % period) * 374761393 + (iy % period) * 668265263 +
                 seed32 * 1274126177) & 0xffffffff
        value = ((value ^ (value >> 13)) * 1274126177) & 0xffffffff
        value ^= value >> 16
        return value / 2147483647.5 - 1.0

    def smooth(value):
        return value * value * (3.0 - 2.0 * value)

    def noise(x, y, period):
        ix, iy = math.floor(x), math.floor(y)
        fx, fy = smooth(x - ix), smooth(y - iy)
        a = lattice(ix, iy, period) * (1.0 - fx) + lattice(ix + 1, iy, period) * fx
        b = lattice(ix, iy + 1, period) * (1.0 - fx) + lattice(ix + 1, iy + 1, period) * fx
        return a * (1.0 - fy) + b * fy

    count = resolution * resolution
    heights = [0.0] * count
    pixels = [0.0] * (count * 4)
    total_weight = sum(0.5 ** octave for octave in range(octaves))
    for y in range(resolution):
        v = y / resolution
        for x in range(resolution):
            u = x / resolution
            total = 0.0
            for octave in range(octaves):
                frequency = 1 << octave
                period = scale * frequency
                total += noise(u * period, v * period, period) * (0.5 ** octave)
            amount = max(0.0, min(1.0, (total / total_weight + 1.0) * 0.5))
            heights[y * resolution + x] = amount
            index = (y * resolution + x) * 4
            for channel in range(3):
                pixels[index + channel] = low[channel] * (1.0 - amount) + high[channel] * amount
            pixels[index + 3] = 1.0

    def pack_image(image_name, values, color_space, map_type):
        generated = bpy.data.images.new(image_name + '_generated', width=resolution,
                                        height=resolution, alpha=False, float_buffer=False)
        generated.colorspace_settings.name = color_space
        generated.pixels.foreach_set(values)
        generated.update()
        # File-backed packed images are embedded in the .blend and can be
        # copied by FBX export without leaving sidecar files in the project.
        with tempfile.TemporaryDirectory(prefix='procedural-texture-') as temporary:
            filepath = Path(temporary) / (image_name + '.png')
            generated.filepath_raw = str(filepath)
            generated.file_format = 'PNG'
            generated.save()
            image = bpy.data.images.load(str(filepath), check_existing=False)
            image.pack()
        bpy.data.images.remove(generated)
        image.name = image_name
        image.colorspace_settings.name = color_space
        image['procedural_seed'] = seed
        image['procedural_scale'] = scale
        image['procedural_octaves'] = octaves
        image['procedural_map_type'] = map_type
        return image

    image = pack_image(name + '_texture', pixels, 'sRGB', 'base_color')
    image['procedural_colors'] = color_low.upper() + ',' + color_high.upper()
    roughness_image = None
    if roughness_map is not None:
        roughness_pixels = [0.0] * (count * 4)
        for index, height in enumerate(heights):
            value = roughness_min + (roughness_max - roughness_min) * height
            offset = index * 4
            roughness_pixels[offset:offset + 4] = (value, value, value, 1.0)
        roughness_image = pack_image(name + '_roughness', roughness_pixels,
                                     'Non-Color', 'roughness')
    normal_image = None
    if normal_map is not None:
        normal_pixels = [0.0] * (count * 4)
        for y in range(resolution):
            for x in range(resolution):
                index = y * resolution + x
                left = heights[y * resolution + (x - 1) % resolution]
                right = heights[y * resolution + (x + 1) % resolution]
                down = heights[((y - 1) % resolution) * resolution + x]
                up = heights[((y + 1) % resolution) * resolution + x]
                nx = -(right - left) * normal_strength
                ny = -(up - down) * normal_strength
                inverse_length = 1.0 / math.sqrt(nx * nx + ny * ny + 1.0)
                offset = index * 4
                normal_pixels[offset:offset + 4] = (
                    nx * inverse_length * 0.5 + 0.5,
                    ny * inverse_length * 0.5 + 0.5,
                    inverse_length * 0.5 + 0.5, 1.0)
        normal_image = pack_image(name + '_normal', normal_pixels,
                                  'Non-Color', 'normal_tangent_opengl_y_plus')

    mat = material(name, low, roughness=roughness, metallic=metallic)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get('Principled BSDF')
    coordinates = nodes.new('ShaderNodeTexCoord')
    coordinates.name = name + '_uv'
    texture = nodes.new('ShaderNodeTexImage')
    texture.name = name + '_image'
    texture.label = 'Packed seeded procedural texture'
    texture.image = image
    texture.interpolation = 'Linear'
    links.new(coordinates.outputs['UV'], texture.inputs['Vector'])
    links.new(texture.outputs['Color'], shader.inputs['Base Color'])
    if roughness_image is not None:
        roughness_node = nodes.new('ShaderNodeTexImage')
        roughness_node.name = name + '_roughness_image'
        roughness_node.label = 'Packed roughness data (Non-Color)'
        roughness_node.image = roughness_image
        roughness_node.interpolation = 'Linear'
        links.new(coordinates.outputs['UV'], roughness_node.inputs['Vector'])
        links.new(roughness_node.outputs['Color'], shader.inputs['Roughness'])
    if normal_image is not None:
        normal_texture = nodes.new('ShaderNodeTexImage')
        normal_texture.name = name + '_normal_image'
        normal_texture.label = 'Packed tangent normal (OpenGL Y+)'
        normal_texture.image = normal_image
        normal_texture.interpolation = 'Linear'
        links.new(coordinates.outputs['UV'], normal_texture.inputs['Vector'])
        normal_node = nodes.new('ShaderNodeNormalMap')
        normal_node.name = name + '_normal_map'
        normal_node.space = 'TANGENT'
        links.new(normal_texture.outputs['Color'], normal_node.inputs['Color'])
        links.new(normal_node.outputs['Normal'], shader.inputs['Normal'])
    mat['procedural_texture'] = image.name
    mat['procedural_maps'] = ['base_color'] + (['roughness'] if roughness_image else []) + (['normal'] if normal_image else [])
    mat['procedural_seed'] = seed
    mat['procedural_color_space'] = 'sRGB'
    return mat, image


def twill_fabric_material(name, seed=0, color_low='#263746',
                          color_high='#536F7D', resolution=256,
                          scale=32, relief=0.16, roughness=0.62):
    """Create a periodic, UV-aligned diagonal twill finish with PBR maps.

    A diagonal woven ridge pattern is baked into base color, roughness and
    tangent normal images. It is a stylized surface finish, not modeled yarn.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name debe ser texto no vacío')
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero firmado de 64 bits')
    for value, minimum, maximum, label in ((resolution, 32, 512, 'resolution'),
                                           (scale, 2, 32, 'scale')):
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError('{} debe estar entre {} y {}'.format(label, minimum, maximum))
    for value, label, minimum, maximum in ((relief, 'relief', 0, 4),
                                           (roughness, 'roughness', .25, .95)):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or not minimum <= value <= maximum):
            raise ValueError('{} fuera de rango'.format(label))
    if (bpy.data.materials.get(name) is not None or
            any(bpy.data.images.get(name + suffix) is not None
                for suffix in ('_base_color', '_roughness', '_normal'))):
        raise ValueError('Ya existe el material o textura: ' + name)
    low, high = hex_to_linear_rgba(color_low), hex_to_linear_rgba(color_high)
    heights, colors, roughness_pixels = [], [], []
    phase_offset = (seed % scale) / float(scale)
    for y in range(resolution):
        v = y / resolution
        for x in range(resolution):
            u = x / resolution
            phase = (u + v) * scale + phase_offset
            ridge = .5 + .5 * math.cos(2 * math.pi * phase)
            cross = .5 + .5 * math.cos(2 * math.pi * scale * (u - v))
            amount = max(0.0, min(1.0, .43 + .22 * ridge + .06 * cross))
            heights.append(amount)
            colors.extend((low[c] * (1 - amount) + high[c] * amount for c in range(3)))
            colors.append(1.0)
            micro_roughness = max(.25, min(.95, roughness + (1 - ridge) * .10 - cross * .035))
            roughness_pixels.extend((micro_roughness, micro_roughness, micro_roughness, 1.0))

    normal_pixels = []
    for y in range(resolution):
        for x in range(resolution):
            left = heights[y * resolution + (x - 1) % resolution]
            right = heights[y * resolution + (x + 1) % resolution]
            down = heights[((y - 1) % resolution) * resolution + x]
            up = heights[((y + 1) % resolution) * resolution + x]
            nx, ny = -(right - left) * relief, -(up - down) * relief
            length = math.sqrt(nx * nx + ny * ny + 1)
            normal_pixels.extend((nx / length * .5 + .5, ny / length * .5 + .5,
                                  1 / length * .5 + .5, 1.0))

    def packed_image(suffix, pixels, color_space, map_type):
        image = bpy.data.images.new(name + suffix + '_generated', width=resolution,
                                    height=resolution, alpha=False, float_buffer=False)
        image.colorspace_settings.name = color_space
        image.pixels.foreach_set(pixels)
        image.update()
        with tempfile.TemporaryDirectory(prefix='twill-texture-') as directory:
            path = Path(directory) / (name + suffix + '.png')
            image.filepath_raw = str(path)
            image.file_format = 'PNG'
            image.save()
            packed = bpy.data.images.load(str(path), check_existing=False)
            packed.pack()
        bpy.data.images.remove(image)
        packed.name = name + suffix
        packed.colorspace_settings.name = color_space
        packed['procedural_seed'] = seed
        packed['procedural_scale'] = scale
        packed['procedural_map_type'] = map_type
        return packed

    albedo = packed_image('_base_color', colors, 'sRGB', 'base_color_twill')
    roughness_image = packed_image('_roughness', roughness_pixels, 'Non-Color', 'roughness')
    normal_image = packed_image('_normal', normal_pixels, 'Non-Color', 'normal_tangent_opengl_y_plus')
    mat = material(name, low, roughness=roughness, metallic=0.0)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get('Principled BSDF')
    uv = nodes.new('ShaderNodeTexCoord')
    for suffix, image, socket in (('_base_color', albedo, 'Base Color'),
                                  ('_roughness', roughness_image, 'Roughness'),
                                  ('_normal', normal_image, 'Normal')):
        texture = nodes.new('ShaderNodeTexImage')
        texture.name = name + suffix
        texture.image = image
        links.new(uv.outputs['UV'], texture.inputs['Vector'])
        if socket == 'Normal':
            normal = nodes.new('ShaderNodeNormalMap')
            normal.name = name + '_normal_map'
            links.new(texture.outputs['Color'], normal.inputs['Color'])
            links.new(normal.outputs['Normal'], shader.inputs[socket])
        else:
            links.new(texture.outputs['Color'], shader.inputs[socket])
    shader.inputs['Metallic'].default_value = 0.0
    shader.inputs['Anisotropic'].default_value = .18
    shader.inputs['Sheen Weight'].default_value = .08
    mat['surface_finish'] = 'diagonal_twill_uv'
    mat['weave_seed'] = seed
    mat['weave_scale'] = scale
    mat['normal_strength'] = relief
    mat['roughness_range'] = [round(roughness - .035, 4), round(roughness + .065, 4)]
    mat['procedural_maps'] = ['base_color', 'roughness', 'normal']
    return mat, albedo


def bake_material_atlases(objects, output_dir, resolution, maps,
                          margin=8, uv_name='UVMap',
                          uv_angle_limit_degrees=66.0):
    """Bake selected Principled materials into one PBR atlas per mesh.

    The export process operates on its disposable Blender scene, so replacing
    materials here does not discard the editable procedural source in model.blend.
    Each mesh gets a Smart UV atlas and a single material backed by the baked maps.
    """
    from geometry import smart_uv_unwrap

    supported_maps = {'base_color', 'roughness', 'metallic', 'normal'}
    if not isinstance(objects, list) or not objects:
        raise ValueError('texture_bake.objects debe contener al menos una malla')
    if (not isinstance(maps, list) or not maps or
            any(not isinstance(map_name, str) for map_name in maps) or
            'base_color' not in maps or set(maps) - supported_maps):
        raise ValueError('texture_bake.maps requiere base_color y mapas PBR admitidos')
    if len(set(maps)) != len(maps):
        raise ValueError('texture_bake.maps no debe repetir mapas')
    if (isinstance(resolution, bool) or not isinstance(resolution, int) or
            resolution not in (256, 512, 1024) or
            isinstance(margin, bool) or not isinstance(margin, int) or not 0 <= margin <= 64):
        raise ValueError('Resolución o margen de texture_bake inválidos')
    if not isinstance(uv_name, str) or not uv_name.strip():
        raise ValueError('texture_bake.uv_name debe ser texto no vacío')
    if (isinstance(uv_angle_limit_degrees, bool) or
            not isinstance(uv_angle_limit_degrees, (int, float)) or
            not math.isfinite(uv_angle_limit_degrees) or
            not 1 <= uv_angle_limit_degrees <= 89):
        raise ValueError('texture_bake.uv_angle_limit_degrees debe estar entre 1 y 89')
    if any(not isinstance(obj, bpy.types.Object) or obj.type != 'MESH' for obj in objects):
        raise ValueError('texture_bake.objects debe contener mallas Blender con nombres únicos')
    if len({obj.name for obj in objects}) != len(objects):
        raise ValueError('texture_bake.objects debe contener mallas Blender con nombres únicos')
    if len({obj.data.as_pointer() for obj in objects}) != len(objects):
        raise ValueError('texture_bake no admite varios objetos que compartan el mismo datablock Mesh')
    if any(obj.data.users != 1 for obj in objects):
        raise ValueError('texture_bake requiere datablocks Mesh de uso único para evitar alterar meshes compartidos')
    total_map_pixels = resolution * resolution * len(maps) * len(objects)
    if total_map_pixels > 8_388_608:
        raise ValueError('texture_bake excede el presupuesto de 8.388.608 píxeles de mapa por export')

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    expected_paths = [output_dir / ('mesh-{:03d}-{}.png'.format(index, map_name))
                      for index in range(1, len(objects) + 1) for map_name in maps]
    manifest_path = output_dir / 'manifest.json'
    temporary_manifest = output_dir / '.manifest.json.tmp'
    if any(path.exists() for path in expected_paths + [manifest_path, temporary_manifest]):
        raise FileExistsError('texture_bake no sobrescribe mapas ni manifest existentes')
    scene = bpy.context.scene
    engine_ids = scene.render.bl_rna.properties['engine'].enum_items.keys()
    if 'CYCLES' not in engine_ids:
        raise RuntimeError('El motor Cycles no está disponible para bake PBR')
    original_engine = scene.render.engine
    original_selection = {obj: obj.select_get() for obj in bpy.context.scene.objects}
    original_active = bpy.context.view_layer.objects.active
    original_cycles_device = getattr(scene.cycles, 'device', None)
    records = []
    snapshots = {}
    for obj in objects:
        uv = obj.data.uv_layers.get(uv_name)
        snapshots[obj] = {
            'materials': [material for material in obj.data.materials],
            'material_indices': [polygon.material_index for polygon in obj.data.polygons],
            'uv_exists': uv is not None,
            'uv_coordinates': ([tuple(loop.uv) for loop in uv.data] if uv else None),
            'active_uv': obj.data.uv_layers.active.name if obj.data.uv_layers.active else None,
            'active_render_uv': (obj.data.uv_layers.active_render.name
                                 if obj.data.uv_layers.active_render else None),
        }
    created_images, created_materials, created_paths = [], [], []

    def inspect_atlas_uv(obj):
        layer = obj.data.uv_layers.get(uv_name)
        if layer is None:
            raise RuntimeError('Smart UV no produjo la capa {} para {}'.format(uv_name, obj.name))
        coordinates = [(float(loop.uv.x), float(loop.uv.y)) for loop in layer.data]
        nonfinite = sum(not math.isfinite(u) or not math.isfinite(v)
                        for u, v in coordinates)
        outside = sum(math.isfinite(u) and math.isfinite(v) and
                      (u < 0 or u > 1 or v < 0 or v > 1)
                      for u, v in coordinates)
        degenerate_faces = 0
        for polygon in obj.data.polygons:
            points = [coordinates[index] for index in polygon.loop_indices]
            if any(not math.isfinite(u) or not math.isfinite(v) for u, v in points):
                degenerate_faces += 1
                continue
            area2 = sum(first[0] * second[1] - second[0] * first[1]
                        for first, second in zip(points, points[1:] + points[:1]))
            degenerate_faces += abs(area2) <= 1e-12
        finite_points = [(u, v) for u, v in coordinates
                         if math.isfinite(u) and math.isfinite(v)]
        uv_min = ([min(point[axis] for point in finite_points) for axis in range(2)]
                  if finite_points else None)
        uv_max = ([max(point[axis] for point in finite_points) for axis in range(2)]
                  if finite_points else None)
        border_padding_pixels = (
            round(min(uv_min[0], uv_min[1], 1 - uv_max[0], 1 - uv_max[1]) * resolution, 4)
            if uv_min and uv_max else None)
        island_padding = _measure_uv_island_gap(obj.data, layer, resolution)
        island_padding_ok = (
            island_padding['island_padding_status'] == 'not_applicable' or
            (island_padding['island_padding_status'] == 'measured' and
             island_padding['minimum_island_padding_pixels'] + 1e-4 >= margin))
        result = {'status': 'pass' if not (nonfinite or outside or degenerate_faces) and
                  island_padding_ok else 'fail',
                  'uv_min': uv_min, 'uv_max': uv_max,
                  'uv_loops': len(coordinates), 'nonfinite_loops': nonfinite,
                  'out_of_bounds_loops': outside, 'degenerate_faces': degenerate_faces,
                  'minimum_border_padding_pixels': border_padding_pixels,
                  'requested_margin_pixels': margin,
                  'minimum_island_padding_pixels': island_padding[
                      'minimum_island_padding_pixels'],
                  'island_count': island_padding['island_count'],
                  'island_boundary_comparisons': island_padding[
                      'island_boundary_comparisons'],
                  'island_padding_status': island_padding['island_padding_status']}
        if result['status'] != 'pass':
            raise RuntimeError('UV atlas inválido para {}: {}'.format(
                obj.name, json.dumps(result, ensure_ascii=False)))
        return result

    def redirect_principled_scalar_to_emission(materials, input_name):
        states = []
        try:
            for mat in materials:
                principled = [node for node in mat.node_tree.nodes
                              if node.type == 'BSDF_PRINCIPLED']
                outputs = [node for node in mat.node_tree.nodes
                           if node.type == 'OUTPUT_MATERIAL']
                output = next((node for node in outputs
                               if getattr(node, 'is_active_output', False)),
                              outputs[0] if outputs else None)
                if len(principled) != 1 or output is None:
                    raise ValueError('El bake requiere un Principled BSDF y Material Output en ' + mat.name)
                surface = output.inputs.get('Surface')
                if surface is None or not surface.links:
                    raise ValueError('Material Output sin shader conectado en ' + mat.name)
                shader = principled[0]
                if any(link.from_node != shader for link in surface.links):
                    raise ValueError('El bake {} requiere Principled conectado directamente a Material Output en {}'.format(
                        input_name, mat.name))
                value_socket = shader.inputs.get(input_name)
                if value_socket is None:
                    raise ValueError('Principled BSDF sin entrada {} en {}'.format(input_name, mat.name))
                emission = mat.node_tree.nodes.new('ShaderNodeEmission')
                emission.name = mat.name + '_' + input_name.lower() + '_bake_temporary'
                original_links = [link.from_socket for link in surface.links]
                states.append((mat, surface, original_links, emission))
                if value_socket.links:
                    mat.node_tree.links.new(value_socket.links[0].from_socket,
                                            emission.inputs['Color'])
                else:
                    value = value_socket.default_value
                    emission.inputs['Color'].default_value = (value, value, value, 1.0)
                for link in list(surface.links):
                    mat.node_tree.links.remove(link)
                mat.node_tree.links.new(emission.outputs[0], surface)
            return states
        except Exception:
            restore_shader_links(states)
            raise

    def restore_shader_links(states):
        for mat, surface, original_links, emission in reversed(states):
            for link in list(surface.links):
                mat.node_tree.links.remove(link)
            for source in original_links:
                mat.node_tree.links.new(source, surface)
            mat.node_tree.nodes.remove(emission)

    try:
        scene.render.engine = 'CYCLES'
        if original_cycles_device is not None:
            scene.cycles.device = 'CPU'
        bake_types = bpy.ops.object.bake.get_rna_type().properties['type'].enum_items.keys()
        for index, obj in enumerate(objects, 1):
            if not len(obj.data.polygons):
                raise ValueError('No se puede hacer atlas de una malla sin caras: ' + obj.name)
            materials, material_pointers = [], set()
            for slot in obj.material_slots:
                if slot.material and slot.material.as_pointer() not in material_pointers:
                    materials.append(slot.material)
                    material_pointers.add(slot.material.as_pointer())
            if not materials or any(not mat.use_nodes or not mat.node_tree for mat in materials):
                raise ValueError('Todas las ranuras de material requieren nodos: ' + obj.name)
            if any(poly.material_index >= len(obj.material_slots) or
                   obj.material_slots[poly.material_index].material is None
                   for poly in obj.data.polygons):
                raise ValueError('Cada cara del atlas debe referir un material asignado: ' + obj.name)
            # Keep a useful pixel-space gutter after the bake's image dilation.
            smart_uv_unwrap(obj, uv_name=uv_name,
                            island_margin=max(0.001, (margin + 2) / resolution),
                            angle_limit_degrees=uv_angle_limit_degrees)
            uv_validation = inspect_atlas_uv(obj)
            uv_texcoord_index = next(index for index, layer in enumerate(obj.data.uv_layers)
                                     if layer.name == uv_name)
            for selected in bpy.context.selected_objects:
                selected.select_set(False)
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            baked_images = {}
            object_manifest = {'object': obj.name, 'atlas_index': index,
                               'uv_map': uv_name, 'uv_texcoord_index': uv_texcoord_index,
                               'resolution': [resolution, resolution],
                               'uv_angle_limit_degrees': float(uv_angle_limit_degrees),
                               'margin_pixels': margin,
                               'uv_validation': uv_validation, 'maps': {}}
            for map_name in maps:
                image_name = 'mesh-{:03d}-{}'.format(index, map_name)
                image_path = output_dir / (image_name + '.png')
                image = bpy.data.images.new(image_name, width=resolution,
                                            height=resolution, alpha=False)
                created_images.append(image)
                image.colorspace_settings.name = 'sRGB' if map_name == 'base_color' else 'Non-Color'
                target_nodes = []
                scalar_override_states = []
                try:
                    for mat in materials:
                        target = mat.node_tree.nodes.new('ShaderNodeTexImage')
                        target.name = image_name + '_bake_target'
                        target.image = image
                        mat.node_tree.nodes.active = target
                        target_nodes.append((mat, target))
                    if map_name == 'metallic':
                        scalar_override_states = redirect_principled_scalar_to_emission(
                            materials, 'Metallic')
                    elif map_name == 'roughness':
                        scalar_override_states = redirect_principled_scalar_to_emission(
                            materials, 'Roughness')
                    if map_name == 'base_color':
                        bake_type, bake_options = 'DIFFUSE', {'pass_filter': {'COLOR'}}
                    elif map_name in ('metallic', 'roughness'):
                        bake_type, bake_options = 'EMIT', {}
                    else:
                        bake_type, bake_options = map_name.upper(), {}
                    if bake_type not in bake_types:
                        raise RuntimeError('Bake {} no está soportado por esta versión de Blender'.format(bake_type))
                    result = bpy.ops.object.bake(
                        type=bake_type, margin=margin, margin_type='EXTEND',
                        use_clear=True, uv_layer=uv_name,
                        **({'normal_space': 'TANGENT'} if map_name == 'normal' else {}),
                        **bake_options)
                    if 'FINISHED' not in result:
                        raise RuntimeError('Blender no completó el bake {} de {}'.format(map_name, obj.name))
                finally:
                    if scalar_override_states:
                        restore_shader_links(scalar_override_states)
                    for mat, target in target_nodes:
                        mat.node_tree.nodes.remove(target)
                image.filepath_raw = str(image_path)
                image.file_format = 'PNG'
                created_paths.append(image_path)
                image.save()
                png_bytes = image_path.read_bytes() if image_path.is_file() else b''
                try:
                    png_width, png_height = _png_dimensions(
                        png_bytes, expected_dimensions=(resolution, resolution))
                except ValueError as exc:
                    raise RuntimeError('El bake no produjo un PNG íntegro: {} ({})'.format(
                        image_path, exc)) from exc
                if (png_width != resolution or png_height != resolution):
                    raise RuntimeError('El bake no produjo un PNG íntegro de {}x{}: {}'.format(
                        resolution, resolution, image_path))
                image.pack()
                baked_images[map_name] = image
                object_manifest['maps'][map_name] = {
                    'file': image_path.name,
                    'sha256': hashlib.sha256(png_bytes).hexdigest(),
                    'color_space': image.colorspace_settings.name,
                    'channels': image.channels,
                    'bake_type': bake_type,
                    'source_socket': ({'metallic': 'Metallic', 'roughness': 'Roughness'}.get(map_name)),
                    'normal_space': 'TANGENT' if map_name == 'normal' else None,
                    'gltf_channel': {'base_color': 'RGB', 'roughness': 'G',
                                     'metallic': 'B', 'normal': 'RGB'}[map_name],
                }
            baked_material = bpy.data.materials.new(obj.name + '_baked')
            created_materials.append(baked_material)
            object_manifest['material_name'] = baked_material.name
            baked_material.use_nodes = True
            nodes, links = baked_material.node_tree.nodes, baked_material.node_tree.links
            shader = nodes.get('Principled BSDF')

            def connect_baked(map_name, socket_name):
                image = baked_images.get(map_name)
                if image is None:
                    return
                texture_node = nodes.new('ShaderNodeTexImage')
                texture_node.image = image
                texture_node.interpolation = 'Linear'
                links.new(texture_node.outputs['Color'], shader.inputs[socket_name])

            connect_baked('base_color', 'Base Color')
            connect_baked('roughness', 'Roughness')
            connect_baked('metallic', 'Metallic')
            if 'normal' in baked_images:
                normal_texture = nodes.new('ShaderNodeTexImage')
                normal_texture.image = baked_images['normal']
                normal_texture.interpolation = 'Linear'
                normal_node = nodes.new('ShaderNodeNormalMap')
                normal_node.space = 'TANGENT'
                links.new(normal_texture.outputs['Color'], normal_node.inputs['Color'])
                links.new(normal_node.outputs['Normal'], shader.inputs['Normal'])
            while len(obj.data.materials):
                obj.data.materials.pop(index=0)
            obj.data.materials.append(baked_material)
            for polygon in obj.data.polygons:
                polygon.material_index = 0
            object_manifest['atlas_uv_area'] = round(sum(
                abs(sum(obj.data.uv_layers[uv_name].data[loop].uv.x *
                        obj.data.uv_layers[uv_name].data[poly.loop_indices[(i + 1) % len(poly.loop_indices)]].uv.y -
                        obj.data.uv_layers[uv_name].data[poly.loop_indices[(i + 1) % len(poly.loop_indices)]].uv.x *
                        obj.data.uv_layers[uv_name].data[loop].uv.y
                        for i, loop in enumerate(poly.loop_indices)) * 0.5)
                for poly in obj.data.polygons), 12)
            records.append(object_manifest)
        manifest = {'schema_version': 1, 'engine': 'CYCLES', 'maps': maps,
                    'resolution': resolution, 'margin_pixels': margin,
                    'objects': records,
                    'limitations': ['Atlas Smart UV por objeto; no preserva seams semánticos',
                                    'Bake de un único mesh; no es un bake high-to-low con cage']}
        temporary_manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False,
                                                 allow_nan=False) + '\n')
        temporary_manifest.replace(manifest_path)
    except Exception as bake_error:
        rollback_errors = []
        for obj, snapshot in snapshots.items():
            try:
                layers = obj.data.uv_layers
                uv = layers.get(uv_name)
                if not snapshot['uv_exists']:
                    if uv is not None:
                        layers.remove(uv)
                elif uv is not None:
                    for loop, coordinate in zip(uv.data, snapshot['uv_coordinates']):
                        loop.uv = coordinate
                obj.data.materials.clear()
                for material in snapshot['materials']:
                    obj.data.materials.append(material)
                for polygon, material_index in zip(obj.data.polygons, snapshot['material_indices']):
                    polygon.material_index = material_index
                if snapshot['active_uv'] and layers.get(snapshot['active_uv']):
                    layers.active = layers[snapshot['active_uv']]
                if (snapshot['active_render_uv'] and
                        layers.get(snapshot['active_render_uv'])):
                    layers.active_render = layers[snapshot['active_render_uv']]
            except Exception as exc:
                rollback_errors.append('{}: {}'.format(obj.name, exc))
        for material in created_materials:
            try:
                if material.users == 0:
                    bpy.data.materials.remove(material)
            except Exception as exc:
                rollback_errors.append('material {}: {}'.format(material.name, exc))
        for image in created_images:
            try:
                if image.users == 0:
                    bpy.data.images.remove(image)
            except Exception as exc:
                rollback_errors.append('image {}: {}'.format(image.name, exc))
        for path in created_paths:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                rollback_errors.append('{}: {}'.format(path, exc))
        for path in (temporary_manifest, manifest_path):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                rollback_errors.append('{}: {}'.format(path, exc))
        if rollback_errors:
            raise RuntimeError('Falló el bake PBR y el rollback quedó incompleto: {}'.format(
                '; '.join(rollback_errors))) from bake_error
        raise
    finally:
        scene.render.engine = original_engine
        if original_cycles_device is not None:
            scene.cycles.device = original_cycles_device
        for obj in bpy.context.scene.objects:
            if obj.select_get():
                obj.select_set(False)
        for obj, selected in original_selection.items():
            if selected:
                obj.select_set(True)
        bpy.context.view_layer.objects.active = original_active
        bpy.context.view_layer.update()
    return manifest
