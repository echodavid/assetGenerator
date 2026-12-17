"""Four small lighting/VFX stations authored for both Blender and Roblox."""
import math
import bpy
from geometry import box, cylinder, sphere
from materials import hex_to_linear_rgba
from roblox_effects import add_roblox_light, add_roblox_particles, mark_roblox_neon


PALETTE = STYLE['palette']


def material(name, color_key, roughness=0.7, emission=0.0):
    rgba = hex_to_linear_rgba(PALETTE[color_key])
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Roughness'].default_value = roughness
    if emission:
        socket = shader.inputs.get('Emission Color') or shader.inputs.get('Emission')
        if socket:
            socket.default_value = rgba
        shader.inputs['Emission Strength'].default_value = emission
    return mat


def paint(obj, mat):
    obj.data.materials.append(mat)
    return obj


def label(body, name, position, size=0.22, color_key='light'):
    data = bpy.data.curves.new(name + '_font', 'FONT')
    data.body = body
    data.align_x = 'CENTER'
    data.align_y = 'CENTER'
    data.size = size
    data.extrude = 0.002
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler[0] = math.radians(90)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target='MESH')
    obj = bpy.context.object
    obj.name = name
    paint(obj, material(name + '_material', color_key, roughness=0.8, emission=0.08))
    return obj


def neon_tube(name, position, paths, color_key='neon_cyan', radius=0.038):
    data = bpy.data.curves.new(name + '_tube_path', 'CURVE')
    data.dimensions = '3D'
    data.resolution_u = 1
    data.bevel_depth = radius
    data.bevel_resolution = 4
    for points, closed in paths:
        spline = data.splines.new('POLY')
        spline.points.add(len(points) - 1)
        for point, (x, z) in zip(spline.points, points):
            point.co = (x, 0, z, 1)
        spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = position
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target='MESH')
    obj = bpy.context.object
    obj.name = name
    paint(obj, material(name + '_material', color_key, roughness=0.2, emission=2.5))
    mark_roblox_neon(obj, PALETTE[color_key])
    return obj


dark = material('stage_metal', 'dark', 0.78)
panel = material('station_shell', 'primary', 0.62)
silver = material('lamp_hardware', 'secondary', 0.38, 0.03)
warm = material('warm_bulb', 'accent', 0.22, 1.8)
cyan = material('neon_cyan', 'neon_cyan', 0.2, 2.5)
magenta = material('neon_magenta', 'neon_magenta', 0.2, 2.5)

# Dark exhibit floor and rear wall: local lamps and neon have readable contrast.
paint(box('showcase_floor', (12, 6.3, 0.35), (0, 0, -0.175), bevel=0.12), dark)
paint(box('showcase_backdrop', (12, 0.2, 4.7), (0, 3.02, 2.35), bevel=0.08), dark)

centers = (-4.5, -1.5, 1.5, 4.5)
for index, x in enumerate(centers):
    paint(box('station_base_' + str(index), (2.65, 2.65, 0.34),
              (x, 0.05, 0.17), bevel=0.12), panel)
    paint(box('station_face_' + str(index), (2.35, 0.08, 0.48),
              (x, -1.29, 0.43), bevel=0.025), dark)

label('POINT LIGHT', 'label_point', (centers[0], -1.34, 0.44), 0.19, 'accent')
label('SPOTLIGHT', 'label_spot', (centers[1], -1.34, 0.44), 0.19, 'secondary')
label('NEON + LIGHT', 'label_neon', (centers[2], -1.34, 0.44), 0.18, 'neon_cyan')
label('FLOATING VFX', 'label_particles', (centers[3], -1.34, 0.44), 0.18, 'dust')

# Warm lamp: the visible bulb is Neon, while its PointLight illuminates the stand.
x = centers[0]
paint(cylinder('lamp_stem', 0.09, 1.65, vertices=16, location=(x, 0.05, 1.13)), silver)
paint(cylinder('lamp_shade', 0.47, 0.28, vertices=32, location=(x, 0.05, 2.08)), silver)
bulb = paint(sphere('warm_bulb', 0.23, segments=20, rings=12,
                    location=(x, 0.05, 1.83)), warm)
mark_roblox_neon(bulb, PALETTE['accent'])
add_roblox_light(bulb, 'warm_point_light', color=PALETTE['accent'],
                 brightness=3.0, range_studs=10, shadows=False)

# A simple overhead housing points its SpotLight down onto the dark floor.
x = centers[1]
paint(box('spot_column', (0.16, 0.16, 2.1), (x, 0.2, 1.24), bevel=0.04), silver)
spot_head = paint(box('spot_head', (0.92, 0.72, 0.42), (x, 0.2, 2.55), bevel=0.12), panel)
paint(cylinder('spot_lens', 0.25, 0.05, vertices=24,
               location=(x, -0.18, 2.33), rotation=(math.pi / 2, 0, 0)), warm)
add_roblox_light(spot_head, 'downward_spotlight', kind='spot', location=(0, 0, -0.29),
                 color='#FFD394', brightness=4, range_studs=15, angle=54, shadows=False)

# Four distinct tube-letter meshes make the neon tubing visible in both the
# source scene and Roblox. A separate PointLight lights the surrounding panel.
x = centers[2]
paint(box('neon_sign_backplate', (2.75, 0.2, 1.38), (x, 0.6, 2.15), bevel=0.08), panel)
left = x - 1.12
z = 1.76
paths = {
    'N_left': [([(0, 0), (0, 0.84), (0.52, 0), (0.52, 0.84)], False)],
    'E': [([(0, 0), (0, 0.84), (0.5, 0.84)], False),
          ([(0, 0.42), (0.38, 0.42)], False), ([(0, 0), (0.5, 0)], False)],
    'O': [([(0.08, 0), (0.42, 0), (0.52, 0.1), (0.52, 0.74),
            (0.42, 0.84), (0.08, 0.84), (0, 0.74), (0, 0.1)], True)],
    'N_right': [([(0, 0), (0, 0.84), (0.52, 0), (0.52, 0.84)], False)],
}
letter_offsets = {'N_left': 0.0, 'E': 0.66, 'O': 1.28, 'N_right': 1.96}
letter_parts = {}
for letter, letter_paths in paths.items():
    letter_parts[letter] = neon_tube('neon_letter_' + letter,
                                     (left + letter_offsets[letter], 0.48, z),
                                     letter_paths)
neon_tube('neon_magenta_underline', (left, 0.47, 1.59),
          [([(0, 0), (2.48, 0)], False)], color_key='neon_magenta', radius=0.025)
add_roblox_light(letter_parts['O'], 'cyan_neon_point', location=(0.26, 0, 0.42),
                 color=PALETTE['neon_cyan'],
                 brightness=3.5, range_studs=4.5, shadows=False)

# Two engine emitters share a single invisible-in-game host; in Blender the
# separate showcase renderer adds a static particle snapshot for comparison.
x = centers[3]
dust_machine = paint(box('dust_machine', (0.8, 0.8, 0.65), (x, 0.4, 0.63), bevel=0.1), panel)
paint(cylinder('dust_nozzle', 0.22, 0.42, vertices=20,
               location=(x, 0.4, 1.13)), silver)
add_roblox_particles(dust_machine, 'soft_floating_dust', preset='dust',
                     location=(0, 0, 0.85), color=PALETTE['dust'], rate=7,
                     lifetime=(2.4, 4.2), speed=(0.08, 0.3), size=(0.035, 0.11))
add_roblox_particles(dust_machine, 'warm_sparkles', preset='sparkle',
                     location=(0, 0, 0.9), color=PALETTE['accent'], rate=2,
                     lifetime=(1.2, 2.5), speed=(0.03, 0.18), size=(0.035, 0.075))

# Camera hint for consistent Studio/Blender forward framing.
root = bpy.data.objects.new('lighting_vfx_demo_root', None)
bpy.context.collection.objects.link(root)
root['front_direction'] = '-Y'
