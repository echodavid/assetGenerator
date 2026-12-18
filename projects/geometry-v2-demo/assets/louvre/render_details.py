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
camera.data.clip_end = 5000
views = [
    ('detail-pyramid', (38,-47,49), (0,0,8), 52),
    ('detail-courtyard-plan', (0,0,90), (0,0,0), 50),
    ('detail-main-gateway', (4,-178,40), (0,-73,15), 30),
    ('detail-gallery-entry', (0,-70,3.2), (0,-42,3.2), 52),
    ('detail-interior-section', (0,-138,8), (0,0,3), 38),
    ('detail-underground-hall', (-106,0,-7.3), (-53,0,-7.3), 100),
    ('detail-upper-gallery', (101,0,20.9), (106.7,0,20.9), 52),
]
manifest = []
level_heights = {'detail-underground-hall': -9.0, 'detail-upper-gallery': 18.0}


def duplicate_level_faces(obj, level_z):
    """Create a render-only slice from batched boxes at a single gallery level."""
    source_mesh = obj.data
    matrix = obj.matrix_world.copy()
    faces = []
    used = set()
    for poly in source_mesh.polygons:
        center_z = sum((matrix @ source_mesh.vertices[index].co).z * .28
                       for index in poly.vertices) / len(poly.vertices)
        if level_z - .75 <= center_z <= level_z + 4.9:
            faces.append(tuple(poly.vertices))
            used.update(poly.vertices)
    if not faces:
        return None
    remap = {old: new for new, old in enumerate(sorted(used))}
    mesh = bpy.data.meshes.new(obj.name + '_render_level_Mesh')
    mesh.from_pydata([source_mesh.vertices[index].co for index in sorted(used)], [],
                     [tuple(remap[index] for index in face) for face in faces])
    mesh.materials.clear()
    for material in source_mesh.materials:
        mesh.materials.append(material)
    duplicate = bpy.data.objects.new(obj.name + '_render_level', mesh)
    bpy.context.collection.objects.link(duplicate)
    duplicate.matrix_world = matrix
    return duplicate


def hide_for_plan():
    """Expose courtyard ground plan by hiding roof masses and pavilion caps."""
    hidden = []
    for obj in scene.objects:
        if obj.type == 'MESH' and any(token in obj.name for token in (
                'Mansard_Roofs', 'Roof_Ridges', 'Monumental_Pavilions',
                'Pavilion_Carved_Cornices')):
            hidden.append((obj, obj.hide_render))
            obj.hide_render = True
    return hidden
for name, location, target, lens in views:
    hidden_for_cut = []
    temporary_level_objects = []
    if name == 'detail-courtyard-plan':
        hidden_for_cut.extend(hide_for_plan())
    if name == 'detail-interior-section':
        # Render-only cutaway: hide roof and outer facade shells while retaining all gallery content.
        for obj in scene.objects:
            if obj.type == 'MESH' and any(token in obj.name for token in ('Mansard_Roofs', 'Pavilion_Caps', 'Palace_Wing_Masonry', 'French_Windows', 'Window_Glazing', 'Stone_Surrounds', 'Garden_Tree')):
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
    if name in ('detail-underground-hall', 'detail-upper-gallery'):
        # Isolate gallery cutaways by hiding the exterior shell and roof mass.
        keep = ('Interior_Floors', 'Stairs_and_Lifts', 'Artworks_and_Vases',
                'Painted_Canvases', 'Painting_Pigments', 'Painting_Highlights',
                'Ceramic_Vases', 'Visitors_and_Cameras', 'Visitor_Heads', 'Visitor_Cameras')
        level_z = level_heights[name]
        for obj in list(scene.objects):
            if obj.type != 'MESH':
                continue
            hidden_for_cut.append((obj, obj.hide_render))
            obj.hide_render = True
            if any(token in obj.name for token in keep):
                duplicate = duplicate_level_faces(obj, level_z)
                if duplicate:
                    hidden_for_cut.append((duplicate, duplicate.hide_render))
                    temporary_level_objects.append(duplicate)
                    duplicate.hide_render = False
    if name == 'detail-upper-gallery':
        for obj in scene.objects:
            if obj.type == 'MESH' and any(token in obj.name for token in ('Mansard_Roofs', 'Pavilion_Caps', 'Palace_Wing_Masonry', 'French_Windows', 'Window_Glazing', 'Stone_Surrounds', 'Monumental_Pavilions', 'Pavilion_Carved', 'Cornices_and_Pilasters', 'Facade_Pilasters')):
                if (obj, obj.hide_render) not in hidden_for_cut:
                    hidden_for_cut.append((obj, obj.hide_render))
                obj.hide_render = True
    camera.location = Vector(location) / 0.28
    camera.rotation_euler = (Vector(target) / 0.28 - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'ORTHO' if name == 'detail-courtyard-plan' else 'PERSP'
    if camera.data.type == 'ORTHO':
        camera.data.ortho_scale = 1000
    else:
        camera.data.lens = lens
    temporary_fill = None
    if name in ('detail-interior-section', 'detail-underground-hall', 'detail-upper-gallery'):
        light_data = bpy.data.lights.new('Louvre_Detail_Cutaway_Fill', 'AREA')
        light_data.energy = 2400 if name == 'detail-underground-hall' else 7000
        light_data.shape = 'DISK'
        light_data.size = (4.0 if name == 'detail-underground-hall' else 6.0) / .28
        temporary_fill = bpy.data.objects.new(light_data.name, light_data)
        bpy.context.collection.objects.link(temporary_fill)
        temporary_fill.location = Vector(target) / .28
        temporary_fill.location.z += (0.4 if name == 'detail-underground-hall' else 2.0) / .28
        temporary_fill.rotation_euler = (Vector(target) / .28 - temporary_fill.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(output / (name + '.png'))
    bpy.ops.render.render(write_still=True)
    if temporary_fill:
        light_data = temporary_fill.data
        bpy.data.objects.remove(temporary_fill, do_unlink=True)
        bpy.data.lights.remove(light_data)
    for obj, was_hidden in hidden_for_cut:
        obj.hide_render = was_hidden
    for obj in temporary_level_objects:
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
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
