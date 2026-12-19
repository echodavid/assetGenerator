"""Render inspection views only; does not save changes to the source blend."""
import bpy
from mathutils import Vector
from pathlib import Path

out = Path(__file__).resolve().parent / 'evidence'
scale = 1 / 0.28
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.world.color = (0.12, 0.12, 0.12)
for y in (-8, -3, 3, 7):
    data = bpy.data.lights.new('inspection_light', 'POINT')
    data.energy = 60 * scale * scale
    data.shadow_soft_size = scale
    obj = bpy.data.objects.new('inspection_light', data)
    scene.collection.objects.link(obj)
    obj.location = (0, y * scale, 3.2 * scale)
data = bpy.data.lights.new('ore_cart_inspection_light', 'POINT')
data.energy = 60 * scale * scale
data.shadow_soft_size = scale
obj = bpy.data.objects.new('ore_cart_inspection_light', data)
scene.collection.objects.link(obj)
obj.location = (-3.0 * scale, 5.0 * scale, 3.0 * scale)
data = bpy.data.cameras.new('inspection_camera')
cam = bpy.data.objects.new('inspection_camera', data)
scene.collection.objects.link(cam)
scene.camera = cam
data.lens = 20
data.clip_end = 1000
for name, pos, target in [
    ('entrance', (0, -12.5, 1.6), (0, -3, 1.7)),
    ('chamber', (0, -0.5, 1.6), (0, 6, 1.6)),
    ('ore-cart', (-1.0, 2.0, 1.7), (-3.1, 5.1, 0.65)),
]:
    scene.frame_set(35 if name == 'entrance' else 1)
    bpy.context.view_layer.update()
    bpy.data.objects['mine_gate_hinge'].rotation_euler.z = (1.57079632679
        if name == 'entrance' else 0.0)
    bpy.context.view_layer.update()
    cam.location = Vector(pos) * scale
    cam.rotation_euler = (Vector(target) * scale - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / (name + '.png'))
    bpy.ops.render.render(write_still=True)
