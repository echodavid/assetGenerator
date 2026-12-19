"""Second composition assembled from mine reference assets around a clear service aisle."""
import bpy
import json
from assembly import append_scene_instances, build_scene_blocks
from materials import palette_material

unit = 1 / METADATA['unit_scale_m']
rock = palette_material('Service alcove basalt', 'secondary', STYLE['palette'], roughness=0.94)
slate = palette_material('Service floor slate', 'light', STYLE['palette'], roughness=0.9)
iron = palette_material('Service iron', 'metal', STYLE['palette'], roughness=0.62, metallic=0.48)
ore = palette_material('Service ore', 'ore', STYLE['palette'], roughness=0.3, metallic=0.15)
block_objects = build_scene_blocks(
    METADATA['scene_blocks'], {'secondary': rock,
        'rock_mid': palette_material('Service rock mid', 'rock_mid', STYLE['palette'], roughness=0.96),
        'rock_shadow': palette_material('Service rock shadow', 'rock_shadow', STYLE['palette'], roughness=0.97),
        'rock_highlight': palette_material('Service rock highlight', 'rock_highlight', STYLE['palette'], roughness=0.94),
        'dark': palette_material(
        'Service basalt dark', 'dark', STYLE['palette'], roughness=0.97),
        'charcoal': palette_material('Service basalt charcoal', 'charcoal',
                                     STYLE['palette'], roughness=0.97),
        'light': slate, 'metal': iron, 'ore': ore},
    METADATA['unit_scale_m'],
    max_triangles_per_mesh=METADATA.get('target_profile_values', {}).get(
        'max_triangles_per_mesh', 20000))
rows=[]
for name, obj in block_objects.items():
    rows.append({'id':name,'role':'root' if name=='service_floor' else 'structural_component',
                 'topology_validation':{'surface_policy':'solid'}})
# Reusable prop placement comes from asset.json; layout remains editable there.
scene_assets = append_scene_instances(
    METADATA['scene_instances'], ASSET_DIR.parent, METADATA['unit_scale_m'])
bpy.context.scene['asset_generated_parts']=json.dumps(rows)
