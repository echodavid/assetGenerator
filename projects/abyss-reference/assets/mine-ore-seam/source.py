"""A reusable basalt ore seam with separately marked cyan crystal surfaces."""
import bpy, json, random
from geometry import box
from materials import palette_material
from roblox_effects import mark_roblox_neon
unit=1/METADATA['unit_scale_m']
rock=MATERIALS['Ore seam basalt']
root=bpy.data.objects.new('ore_seam_root',None);bpy.context.collection.objects.link(root)
rows=[{'id':root.name,'role':'root'}]
crystal_group=bpy.data.objects.new('ore_seam_crystals',None);bpy.context.collection.objects.link(crystal_group)
crystal_group.parent=root;crystal_group['design_component_id']='crystals'
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1,location=(0,0,1.4))
back=bpy.context.object;back.name='ore_seam_basalt';back.dimensions=(4.2,1.15,2.8)
back['design_component_id']='rock_backing'
bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
back.data.materials.append(rock);back.parent=root
rows.append({'id':back.name,'parent':root.name,'role':'structural_component','topology_validation':{'surface_policy':'solid'}})
_rng=random.Random(METADATA.get('seed',0))
for i,(base_x,base_z,base_tilt) in enumerate(((-1.0,0.95,-0.16),(0.0,1.40,0.05),(1.05,1.90,0.18))):
    x=base_x+_rng.uniform(-0.14,0.14)
    z=base_z+_rng.uniform(-0.12,0.12)
    tilt=base_tilt+_rng.uniform(-0.12,0.12)
    crystal_depth=_rng.uniform(0.56,0.70)
    crystal_radius=_rng.uniform(0.28,0.34)
    bpy.ops.mesh.primitive_cone_add(vertices=6,radius1=crystal_radius,radius2=0.025,
        depth=crystal_depth,location=(x,-0.90,z),rotation=(1.57079632679,0,tilt))
    crystal=bpy.context.object;crystal.name='ore_crystal_%02d'%i
    crystal.rotation_euler[1]=tilt
    glass=bpy.data.materials.new('Ore crystal temp %02d'%i);glass.use_nodes=True
    shader=glass.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value=(0.025,0.42,0.5,1)
    shader.inputs['Metallic'].default_value=0.2;shader.inputs['Roughness'].default_value=0.25
    crystal.data.materials.append(glass)
    mark_roblox_neon(crystal,color='#58C7D1',off_color='#18242A')
    crystal.parent=crystal_group
    rows.append({'id':crystal.name,'parent':crystal_group.name,'role':'structural_component','topology_validation':{'surface_policy':'solid'}})
rows.append({'id':crystal_group.name,'parent':root.name,'role':'structural_component'})
bpy.context.scene['asset_generated_parts']=json.dumps(rows)
