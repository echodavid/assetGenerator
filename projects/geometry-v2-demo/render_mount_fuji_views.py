"""Produce targeted, close inspection PNGs for the regional Mount Fuji scene."""
import bpy
from mathutils import Vector
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSET = ROOT / 'assets' / 'mount-fuji'
SCENE_FILE = ASSET / 'model.blend'
OUT = ASSET / 'renders'
OUT.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(SCENE_FILE))
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 1500
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False
scene.render.resolution_percentage = 100
scene.render.image_settings.color_mode = 'RGBA'
world = scene.world or bpy.data.worlds.new('Fuji_View_World')
scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (.34,.47,.61,1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = .55
scene.view_settings.view_transform = 'Standard'

sun_data = bpy.data.lights.new('Fuji_View_Sun', type='SUN')
sun_data.energy = 2.0
sun = bpy.data.objects.new('Fuji_View_Sun', sun_data)
scene.collection.objects.link(sun)
sun.rotation_euler = (0.35,-0.45,-0.35)


def render(name, location_m, target_m, lens):
    camera_data = bpy.data.cameras.new('Fuji_Camera_' + name)
    camera_data.lens = lens
    camera_data.clip_start = 1.0
    camera_data.clip_end = 300000.0
    camera = bpy.data.objects.new('Fuji_Camera_' + name,camera_data)
    scene.collection.objects.link(camera)
    camera.location = Vector(location_m) / .28
    target = Vector(target_m) / .28
    camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
    scene.camera = camera
    scene.render.filepath = str(OUT / (name + '.png'))
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)

# Regional silhouette and the five lakes.
render('regional-overview',(29000,-41000,18500),(0,0,800),35)
# Summit crater floor, raised rim, snow line and summit ring.
render('summit-crater',(2300,-4300,6100),(-90,55,3570),58)
# Mid-slope hut, gable roof, open doorway, continuous trail and forest edge.
arch = bpy.data.objects['Fuji_Climbing_Huts_Villages_And_Shrines']
hut = arch['station_foundation_centers_m'][7]
x,y,z = (float(v) for v in hut)
render('trail-hut',(x+105,y-165,z+78),(x,y,z+12),65)
# Kawaguchiko shore, cedar belt and the full mountain behind the lake.
render('kawaguchiko-shore',(8200,-21900,5200),(500,-17300,500),48)
print('Rendered Fuji close views:', ', '.join(p.name for p in sorted(OUT.glob('*.png'))))
