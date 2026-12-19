"""Second composition assembled from mine reference assets around a clear service aisle."""
import bpy
import json
from assembly import append_scene_instances
from materials import palette_material

unit = 1 / METADATA['unit_scale_m']
rock = palette_material('Service alcove basalt', 'secondary', STYLE['palette'], roughness=0.94)
slate = palette_material('Service floor slate', 'light', STYLE['palette'], roughness=0.9)
iron = palette_material('Service iron', 'metal', STYLE['palette'], roughness=0.62, metallic=0.48)
ore = palette_material('Service ore', 'ore', STYLE['palette'], roughness=0.3, metallic=0.15)
rows=[]
def box(name, pos_m, size_m, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v*unit for v in pos_m))
    obj=bpy.context.object; obj.name=name
    obj.dimensions=tuple(v*unit for v in size_m)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    rows.append({'id':name,'role':'root' if name=='service_floor' else 'structural_component',
                 'topology_validation':{'surface_policy':'solid'}})
    return obj
# 8 × 8 m alcove: open entrance at -Y, closed rear, 3.8 m clear height.
box('service_floor',(0,0,-0.15),(8,8,0.3),slate)
box('service_left_wall',(-3.9,0,1.9),(0.2,8,3.8),rock)
box('service_right_wall',(3.9,0,1.9),(0.2,8,3.8),rock)
box('service_rear_wall',(0,3.9,1.9),(8,0.2,3.8),rock)
# Reusable prop placement comes from asset.json; layout remains editable there.
scene_assets = append_scene_instances(
    METADATA['scene_instances'], ASSET_DIR.parent, METADATA['unit_scale_m'])
bpy.context.scene['asset_generated_parts']=json.dumps(rows)
