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
    METADATA['scene_blocks'], {'secondary': rock, 'light': slate, 'metal': iron, 'ore': ore},
    METADATA['unit_scale_m'])
rows=[]
for name, obj in block_objects.items():
    rows.append({'id':name,'role':'root' if name=='service_floor' else 'structural_component',
                 'topology_validation':{'surface_policy':'solid'}})
# Reusable prop placement comes from asset.json; layout remains editable there.
scene_assets = append_scene_instances(
    METADATA['scene_instances'], ASSET_DIR.parent, METADATA['unit_scale_m'])
bpy.context.scene['asset_generated_parts']=json.dumps(rows)
