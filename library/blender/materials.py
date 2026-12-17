"""Materials reutilizables basados en paletas de estilo de proyecto."""
import math
from pathlib import Path
import tempfile
import bpy

from geometry import material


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


def procedural_noise_material(name, seed=0, color_low='#243447',
                              color_high='#D2A86A', resolution=256,
                              scale=5, octaves=4, roughness=0.72,
                              metallic=0.0):
    """Create a tileable seeded noise material backed by a packed image.

    The material uses the active UV layer and a packed sRGB image, so the
    texture can be inspected and edited in Blender and exported as a regular
    image texture. Returns (material, image). The generator does not unwrap
    meshes or guarantee the absence of UV seams in the receiving asset.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if bpy.data.materials.get(name) is not None or bpy.data.images.get(name + '_texture') is not None:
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

    pixels = [0.0] * (resolution * resolution * 4)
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
            index = (y * resolution + x) * 4
            for channel in range(3):
                pixels[index + channel] = low[channel] * (1.0 - amount) + high[channel] * amount
            pixels[index + 3] = 1.0

    generated = bpy.data.images.new(name + '_texture', width=resolution,
                                    height=resolution, alpha=False, float_buffer=False)
    generated.colorspace_settings.name = 'sRGB'
    generated.pixels.foreach_set(pixels)
    generated.update()
    # FBX's media embedding path requires a file-backed image. Save to a
    # temporary PNG, reload and pack it so the .blend owns the bytes without
    # leaving an untracked sidecar in the project.
    with tempfile.TemporaryDirectory(prefix='procedural-texture-') as temporary:
        filepath = Path(temporary) / (name + '.png')
        generated.filepath_raw = str(filepath)
        generated.file_format = 'PNG'
        generated.save()
        image = bpy.data.images.load(str(filepath), check_existing=False)
        image.pack()
    bpy.data.images.remove(generated)
    image.name = name + '_texture'
    image['procedural_seed'] = seed
    image['procedural_scale'] = scale
    image['procedural_octaves'] = octaves
    image['procedural_colors'] = color_low.upper() + ',' + color_high.upper()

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
    mat['procedural_texture'] = image.name
    mat['procedural_seed'] = seed
    mat['procedural_color_space'] = 'sRGB'
    return mat, image
