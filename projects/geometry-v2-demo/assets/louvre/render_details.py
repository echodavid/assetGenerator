"""Render focused Louvre views from model.blend with Blender background mode."""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


argsv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
output_arg = argsv[argsv.index('--output-dir') + 1] if '--output-dir' in argsv else 'renders/details'
output = Path(output_arg).resolve()
output.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene
scene.render.engine = next((engine for engine in ('BLENDER_EEVEE_NEXT','BLENDER_EEVEE','CYCLES') if engine in {item.identifier for item in scene.render.bl_rna.properties['engine'].enum_items}), 'BLENDER_EEVEE')
scene.render.resolution_x = 768
scene.render.resolution_y = 768
scene.render.resolution_percentage = 100
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = False
scene.render.image_settings.color_depth = '8'
if hasattr(scene, 'eevee'):
    scene.eevee.taa_render_samples = 64
camera_data = bpy.data.cameras.new('Louvre_Detail_Camera')
camera = bpy.data.objects.new('Louvre_Detail_Camera', camera_data)
bpy.context.collection.objects.link(camera)
scene.camera = camera
views = [
    ('detail-pyramid', (34,-48,72), (0,0,10), 46),
    ('detail-courtyard-plan', (0,0,125), (0,0,0), 30),
    ('detail-main-gateway', (0,-190,54), (0,-68,12), 22),
    ('detail-gallery-entry', (0,-68,10), (0,-28,8), 38),
    ('detail-interior-section', (0,-116,14), (0,-58,1), 46),
    ('detail-underground-hall', (18,-35,-1), (0,0,-8), 38),
    ('detail-upper-gallery', (0,48,27), (0,62,14), 44),
]
manifest = []
for name, location, target, lens in views:
    hidden_for_cut = []
    if name == 'detail-interior-section':
        # Render-only cutaway: hide roof and outer facade shells while retaining all gallery content.
        for obj in scene.objects:
            if obj.type == 'MESH' and any(token in obj.name for token in ('Mansard_Roofs', 'Pavilion_Caps', 'Palace_Wing_Masonry', 'French_Windows', 'Window_Glazing', 'Stone_Surrounds')):
                hidden_for_cut.append((obj, obj.hide_render))
                obj.hide_render = True
    if name in ('detail-interior-section', 'detail-underground-hall', 'detail-upper-gallery'):
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'Medium High Contrast'
        scene.view_settings.exposure = 1.2
        scene.view_settings.gamma = 1.0
    else:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.exposure = 0.0
    if name == 'detail-underground-hall':
        # Isolate the actual under-pyramid entrance level for a readable interior view.
        for obj in scene.objects:
            if obj.type == 'MESH' and not any(token in obj.name for token in ('Interior_Floors', 'Stairs_and_Lifts', 'Artworks_and_Vases', 'Ceramic_Vases', 'Visitors_and_Cameras', 'Visitor_Heads', 'Visitor_Cameras')):
                hidden_for_cut.append((obj, obj.hide_render))
                obj.hide_render = True
    camera.location = Vector(location) / 0.28
    camera.rotation_euler = (Vector(target) / 0.28 - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = lens
    scene.render.filepath = str(output / (name + '.png'))
    bpy.ops.render.render(write_still=True)
    for obj, was_hidden in hidden_for_cut:
        obj.hide_render = was_hidden
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = 0.0
    scene.view_settings.look = 'AgX - Medium High Contrast'
    manifest.append({'view': name, 'file': name + '.png', 'lens_mm': lens,
                     'camera_m': list(location), 'target_m': list(target)})

(output / 'views.json').write_text(json.dumps({
    'blender_version': bpy.app.version_string,
    'asset': 'louvre',
    'resolution': [scene.render.resolution_x, scene.render.resolution_y],
    'views': manifest,
}, indent=2) + '\n')
print(json.dumps(manifest, indent=2))
