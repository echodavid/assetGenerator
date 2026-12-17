"""Render a close, four-panel look at the Roblox lighting/VFX test asset."""
from array import array
from pathlib import Path
import random
import sys
import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
asset = Path(args[0]).resolve()
bpy.ops.wm.open_mainfile(filepath=str(asset / 'model.blend'))
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = -0.25

world = scene.world or bpy.data.worlds.new('night_showcase_world')
scene.world = world
background = world.node_tree.nodes.get('Background')
background.inputs['Color'].default_value = (0.008, 0.012, 0.024, 1)
background.inputs['Strength'].default_value = 0.15

# Static point sprites are a render-only snapshot of the in-engine particles.
randomizer = random.Random(17)
preview_material = bpy.data.materials.new('dust_preview_emission')
preview_material.diffuse_color = (0.8, 0.68, 0.45, 1)
preview_material.use_nodes = True
preview_shader = preview_material.node_tree.nodes.get('Principled BSDF')
preview_shader.inputs['Base Color'].default_value = (0.8, 0.68, 0.45, 1)
preview_shader.inputs['Emission Color'].default_value = (0.8, 0.68, 0.45, 1)
preview_shader.inputs['Emission Strength'].default_value = 0.45
host = bpy.data.objects['dust_machine']
for index in range(54):
    x = randomizer.uniform(-0.82, 0.82)
    y = randomizer.uniform(-0.45, 0.45)
    z = randomizer.uniform(1.05, 3.3)
    radius = randomizer.uniform(0.025, 0.065)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=radius,
                                         location=(host.location.x + x,
                                                   host.location.y + y,
                                                   host.location.z + z))
    particle = bpy.context.object
    particle.name = 'render_only_dust_snapshot_{:02d}'.format(index)
    particle.data.materials.append(preview_material)

bpy.ops.object.camera_add()
camera = bpy.context.object
camera.data.type = 'ORTHO'
camera.data.ortho_scale = 3.7
camera.data.lens = 45
scene.camera = camera

output_dir = asset / 'renders'
output_dir.mkdir(exist_ok=True)
centers = [(-4.5, 'point'), (-1.5, 'spotlight'), (1.5, 'neon'), (4.5, 'particles')]
images = []
for center_x, name in centers:
    active_light = {'point': 'Preview_warm_point_light',
                    'spotlight': 'Preview_downward_spotlight',
                    'neon': 'Preview_cyan_neon_point'}.get(name)
    for obj in scene.objects:
        if obj.type == 'LIGHT':
            obj.hide_render = (obj.name != active_light) if active_light else True
        elif obj.type == 'MESH' and obj.name not in ('showcase_floor', 'showcase_backdrop'):
            obj.hide_render = abs(obj.matrix_world.translation.x - center_x) > 1.8
    target = Vector((center_x, 0, 1.75))
    direction = Vector((0, 1, -0.29)).normalized()
    camera.location = target - direction * 9
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    path = output_dir / ('effect-' + name + '.png')
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    images.append(bpy.data.images.load(str(path), check_existing=False))

# Compose all four examples into one shareable comparison image.
size = 640
canvas = bpy.data.images.new('lighting_effect_comparison', width=size * 2,
                             height=size * 2, alpha=True, float_buffer=True)
pixels = array('f', [0.0]) * (size * size * 4)
combined = array('f', [0.0]) * (size * 2 * size * 2 * 4)
for index, image in enumerate(images):
    image.pixels.foreach_get(pixels)
    x_offset = (index % 2) * size
    y_offset = (1 - index // 2) * size
    for row in range(size):
        dst = ((y_offset + row) * size * 2 + x_offset) * 4
        src = row * size * 4
        combined[dst:dst + size * 4] = pixels[src:src + size * 4]
    bpy.data.images.remove(image)
canvas.pixels.foreach_set(combined)
canvas.filepath_raw = str(output_dir / 'effects-comparison.png')
canvas.file_format = 'PNG'
canvas.save()
print('Wrote {}'.format(output_dir / 'effects-comparison.png'))
