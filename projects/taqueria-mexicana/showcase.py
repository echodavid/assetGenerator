"""Renderiza vistas cercanas y contexto con avatares blocky de showcase.

Los personajes se agregan solo a renders/showcase/showcase.blend; no modifican
model.blend ni las exportaciones del asset base.
"""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'library' / 'blender'))
from geometry import box, rounded_box, cylinder, sphere, material
from materials import hex_to_linear_rgba


def args_after_separator():
    args = sys.argv[sys.argv.index('--') + 1:]
    result = {}
    for index, token in enumerate(args):
        if token in ('--asset', '--output') and index + 1 < len(args):
            result[token[2:]] = args[index + 1]
    if 'asset' not in result:
        raise ValueError('Uso: showcase.py -- --asset <carpeta-asset> [--output <carpeta>]')
    return result


ARGS = args_after_separator()
ASSET = Path(ARGS['asset']).resolve()
OUTPUT = Path(ARGS.get('output', ASSET / 'renders' / 'showcase')).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ASSET / 'model.blend'))


MATERIALS = {}


def mat(name, hex_color, roughness=0.72, metallic=0.0):
    if name not in MATERIALS:
        MATERIALS[name] = material('showcase_' + name,
                                   hex_to_linear_rgba(hex_color),
                                   roughness, metallic)
    return MATERIALS[name]


COLORS = {
    'skin_warm': mat('skin_warm', '#C8895A'),
    'skin_light': mat('skin_light', '#E0B38A'),
    'skin_deep': mat('skin_deep', '#8E533D'),
    'hair': mat('hair', '#38271F'),
    'hair_black': mat('hair_black', '#25272A'),
    'eyes': mat('eyes', '#251D18', roughness=0.45),
    'white': mat('white', '#FFF7E7'),
    'pants_blue': mat('pants_blue', '#344E67'),
    'pants_green': mat('pants_green', '#41624C'),
    'chile_shirt': mat('chile_shirt', '#BA4634'),
    'jade_shirt': mat('jade_shirt', '#467454'),
    'turquoise_shirt': mat('turquoise_shirt', '#2F8890'),
    'maize_shirt': mat('maize_shirt', '#E4A934'),
    'apron': mat('apron', '#F3E7D0'),
    'corn': mat('corn', '#E8B74B'),
    'lettuce': mat('lettuce', '#5F9450'),
    'tomato': mat('tomato', '#BD4938'),
    'meat': mat('meat', '#79452F'),
}


def point(origin, yaw, local):
    x, y, z = local
    c, s = math.cos(yaw), math.sin(yaw)
    return (origin[0] + c * x - s * y,
            origin[1] + s * x + c * y,
            z)


def create_box(name, dimensions, origin, yaw, local, material_obj,
               local_rotation=(0, 0, 0), bevel=0.035):
    safe_bevel = min(bevel, min(dimensions) * 0.22) if bevel else 0
    obj = (rounded_box(name, dimensions, radius=safe_bevel,
                       segments=2, location=point(origin, yaw, local))
           if safe_bevel else box(name, dimensions,
                                  location=point(origin, yaw, local)))
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = (Euler((0, 0, yaw)).to_quaternion() @
                               Euler(local_rotation).to_quaternion())
    obj.data.materials.append(material_obj)
    obj['showcase_only'] = True
    return obj


def create_ball(name, scales, origin, yaw, local, material_obj,
                segments=10, rings=6):
    obj = sphere(name, radius=1.0, segments=segments, rings=rings,
                 location=point(origin, yaw, local))
    obj.scale = scales
    obj.data.materials.append(material_obj)
    obj['showcase_only'] = True
    return obj


def create_taco(prefix, origin, yaw, local):
    corn = COLORS['corn']
    filling = (COLORS['lettuce'], COLORS['tomato'], COLORS['meat'])
    taco = create_box(prefix + '_shell', (0.40, 0.26, 0.14), origin, yaw,
                      local, corn, bevel=0.06)
    for index, color in enumerate(filling):
        offset_x = (-0.11, 0.0, 0.11)[index]
        create_ball(prefix + '_filling_' + str(index), (0.09, 0.075, 0.045),
                    origin, yaw, (local[0] + offset_x, local[1] - 0.02,
                                  local[2] + 0.085), color, segments=8, rings=5)
    return taco


def face(prefix, origin, yaw, skin, hair, head_center):
    create_box(prefix + '_neck', (0.22, 0.21, 0.17), origin, yaw,
               (0, 0, head_center[2] - 0.34), skin, bevel=0.025)
    create_box(prefix + '_head', (0.54, 0.48, 0.54), origin, yaw,
               head_center, skin, bevel=0.045)
    create_box(prefix + '_hair_cap', (0.57, 0.51, 0.16), origin, yaw,
               (0, 0.015, head_center[2] + 0.29), hair, bevel=0.045)
    for side in (-1, 1):
        create_ball(prefix + '_eye_' + str(side), (0.033, 0.018, 0.042),
                    origin, yaw, (side * 0.115, -0.251, head_center[2] + 0.025),
                    COLORS['eyes'], segments=8, rings=5)
    create_box(prefix + '_smile', (0.10, 0.018, 0.025), origin, yaw,
               (0, -0.254, head_center[2] - 0.105), COLORS['hair'],
               bevel=0.008)


def seated_diner(name, origin, yaw, skin, hair, shirt, pants):
    # Chair seat is at z~0.74; bent thighs, vertical shins, and feet reach the patio.
    create_box(name + '_hip', (0.63, 0.39, 0.25), origin, yaw,
               (0, 0, 0.93), pants)
    for side in (-1, 1):
        create_box(name + '_thigh_' + str(side), (0.25, 0.53, 0.25),
                   origin, yaw, (side * 0.17, -0.30, 0.94), pants, bevel=0.03)
        create_box(name + '_shin_' + str(side), (0.23, 0.24, 0.72),
                   origin, yaw, (side * 0.17, -0.56, 0.46), pants, bevel=0.03)
        create_box(name + '_shoe_' + str(side), (0.27, 0.41, 0.16),
                   origin, yaw, (side * 0.17, -0.67, 0.10), COLORS['hair_black'])
    create_box(name + '_torso', (0.72, 0.42, 0.63), origin, yaw,
               (0, 0, 1.30), shirt, bevel=0.07)
    face(name, origin, yaw, skin, hair, (0, 0, 1.91))
    for side in (-1, 1):
        create_box(name + '_upper_arm_' + str(side), (0.23, 0.25, 0.44),
                   origin, yaw, (side * 0.43, -0.13, 1.47), shirt,
                   local_rotation=(0.78, 0, 0), bevel=0.035)
        create_box(name + '_forearm_' + str(side), (0.20, 0.38, 0.20),
                   origin, yaw, (side * 0.20, -0.42, 1.67), skin, bevel=0.035)
        create_ball(name + '_hand_' + str(side), (0.12, 0.11, 0.12),
                    origin, yaw, (side * 0.09, -0.61, 1.81), skin)
    create_taco(name + '_taco', origin, yaw, (0, -0.63, 1.82))
    return name


def standing_cook(name, origin):
    yaw = 0.0  # Local -Y faces the customer/front counter.
    skin, hair = COLORS['skin_warm'], COLORS['hair_black']
    create_box(name + '_hip', (0.60, 0.38, 0.24), origin, yaw,
               (0, 0, 0.98), COLORS['pants_blue'])
    for side in (-1, 1):
        create_box(name + '_leg_' + str(side), (0.27, 0.32, 0.90),
                   origin, yaw, (side * 0.17, 0, 0.52), COLORS['pants_blue'])
        create_box(name + '_shoe_' + str(side), (0.30, 0.42, 0.17),
                   origin, yaw, (side * 0.17, -0.07, 0.10), hair)
    create_box(name + '_torso', (0.75, 0.42, 0.73), origin, yaw,
               (0, 0, 1.36), COLORS['turquoise_shirt'], bevel=0.07)
    create_box(name + '_apron', (0.58, 0.045, 0.69), origin, yaw,
               (0, -0.235, 1.25), COLORS['apron'], bevel=0.025)
    face(name, origin, yaw, skin, hair, (0, 0, 1.98))
    create_box(name + '_hat_brim', (0.66, 0.59, 0.12), origin, yaw,
               (0, 0, 2.30), COLORS['white'], bevel=0.04)
    create_box(name + '_chef_hat', (0.49, 0.48, 0.30), origin, yaw,
               (0, 0, 2.48), COLORS['white'], bevel=0.09)
    create_box(name + '_left_arm', (0.24, 0.26, 0.58), origin, yaw,
               (-0.48, -0.07, 1.36), COLORS['turquoise_shirt'],
               local_rotation=(0.2, 0, 0))
    create_box(name + '_right_arm', (0.23, 0.28, 0.50), origin, yaw,
               (0.46, -0.19, 1.43), COLORS['turquoise_shirt'],
               local_rotation=(0.66, 0, 0))
    create_box(name + '_right_forearm', (0.20, 0.42, 0.20), origin, yaw,
               (0.43, -0.47, 1.61), skin)
    create_ball(name + '_right_hand', (0.12, 0.11, 0.11), origin, yaw,
                (0.43, -0.70, 1.62), skin)
    # A small serving plate and taco make the cooking interaction readable.
    create_box(name + '_plate', (0.52, 0.38, 0.08), origin, yaw,
               (0.43, -0.74, 1.54), COLORS['white'], bevel=0.03)
    create_taco(name + '_serving_taco', origin, yaw,
                (0.43, -0.74, 1.63))


# Avatar placements follow the four chair orientations in source.py.
seated_diner('showcase_diner_left_outer', (-4.28, -4.65, 0), math.pi / 2,
             COLORS['skin_warm'], COLORS['hair'], COLORS['jade_shirt'], COLORS['pants_blue'])
seated_diner('showcase_diner_left_inner', (-3.05, -5.92, 0), math.pi,
             COLORS['skin_light'], COLORS['hair_black'], COLORS['chile_shirt'], COLORS['pants_green'])
seated_diner('showcase_diner_right_outer', (4.28, -4.65, 0), -math.pi / 2,
             COLORS['skin_deep'], COLORS['hair'], COLORS['maize_shirt'], COLORS['pants_blue'])
seated_diner('showcase_diner_right_inner', (3.05, -5.92, 0), math.pi,
             COLORS['skin_warm'], COLORS['hair_black'], COLORS['turquoise_shirt'], COLORS['pants_green'])
standing_cook('showcase_cook', (3.75, 2.95, 0))

# Camera and soft studio lighting are isolated to the showcase BLEND and renders.
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 1280
scene.render.resolution_y = 800
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'
scene.world.color = (0.16, 0.16, 0.16)

for name, location, energy, size, color in (
        ('showcase_key', (0, -8, 13), 2100, 8.0, (1.0, 0.86, 0.70)),
        ('showcase_fill', (10, 1, 9), 1450, 7.0, (0.73, 0.84, 1.0)),
        ('showcase_rim', (-8, 4, 8), 1050, 6.0, (1.0, 0.91, 0.77))):
    bpy.ops.object.light_add(type='AREA', location=location)
    light = bpy.context.object
    light.name = name
    light.data.energy = energy
    light.data.shape = 'DISK'
    light.data.size = size
    light.data.color = color

bpy.ops.object.camera_add()
camera = bpy.context.object
camera.name = 'showcase_camera'
camera.data.type = 'ORTHO'
camera.data.lens = 52
camera.data.clip_start = 0.05
camera.data.clip_end = 200
scene.camera = camera

VIEWS = [
    ('01_taqueria_overview', (15, -20, 14), (0, -0.5, 2.1), 20.0),
    ('02_patio_all_diners', (1, -11, 5.6), (0, -4.8, 1.25), 10.0),
    ('03_patio_left_eating', (-0.5, -10, 4.4), (-3.2, -4.9, 1.25), 6.0),
    ('04_patio_right_eating', (0.5, -10, 4.4), (3.2, -4.9, 1.25), 6.0),
    ('05_service_counter_food', (0, -6.6, 3.7), (0, -0.1, 1.5), 9.4),
    # Awning/counter close-up from the open front; hanging papel picado partly
    # occludes the cook from this customer-side angle.
    ('06_awning_counter_detail', (2.0, -3.6, 2.2), (3.75, 2.95, 1.9), 5.8),
    ('07_roof_left_gable', (-10, 2.2, 8.0), (-5.3, 3.0, 4.5), 6.0),
    ('08_roof_right_gable', (10, 2.2, 8.0), (5.3, 3.0, 4.5), 6.0),
    ('09_side_door_detail', (11, 2.9, 4.2), (5.35, 2.95, 1.55), 5.0),
    # Dedicated kitchen-side view, behind the service counter and clear of the
    # awning flags, to inspect the cook and serving pose.
    ('10_kitchen_cook', (3.2, 0.65, 2.3), (3.75, 3.05, 1.72), 4.5),
]
for view_name, location, target, scale in VIEWS:
    camera.location = location
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.ortho_scale = scale
    scene.render.filepath = str(OUTPUT / (view_name + '.png'))
    bpy.ops.render.render(write_still=True)

showcase_blend = OUTPUT / 'taqueria-showcase.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(showcase_blend))
print(json.dumps({'status': 'pass', 'images': [name + '.png' for name, *_ in VIEWS],
                  'showcase_blend': str(showcase_blend),
                  'render_only_characters': 5}, ensure_ascii=False))
