"""Reusable mine cart prop; dimensions authored in metres, Z up."""
import bpy

UNIT = 1 / METADATA['unit_scale_m']

def mat(name, color, metallic=0.0, roughness=0.7):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    shader=m.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value=(*color,1)
    shader.inputs['Metallic'].default_value=metallic
    shader.inputs['Roughness'].default_value=roughness
    return m

wood=mat('weathered_mine_oak',(0.19,0.105,0.052),0,0.78)
metal=mat('oxidized_iron',(0.105,0.13,0.125),0.72,0.52)
ore_a=mat('ore_charcoal',(0.12,0.13,0.14),0.18,0.88)
ore_b=mat('ore_slate',(0.20,0.21,0.205),0.08,0.9)
objects=[]
def box(name,loc,size,material,bevel=0.018):
    bpy.ops.mesh.primitive_cube_add(size=1,location=tuple(v*UNIT for v in loc))
    o=bpy.context.object; o.name=name; o.dimensions=tuple(v*UNIT for v in size)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.data.materials.append(material)
    if bevel:
        mod=o.modifiers.new('worn_edges','BEVEL'); mod.width=bevel*UNIT; mod.segments=2
        mod=o.modifiers.new('weighted_corner_normals','WEIGHTED_NORMAL')
        bpy.context.view_layer.objects.active=o; bpy.ops.object.modifier_apply(modifier='worn_edges')
        bpy.ops.object.modifier_apply(modifier='weighted_corner_normals')
    objects.append(o); return o

def cyl(name,loc,radius,depth,material,vertices=16,axis='X'):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=radius*UNIT,depth=depth*UNIT,
        location=tuple(v*UNIT for v in loc))
    o=bpy.context.object; o.name=name
    if axis=='X': o.rotation_euler[1]=1.57079632679
    bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
    o.data.materials.append(material); objects.append(o); return o

# Open timber body, 1.45 m long by 0.92 m wide.
box('cart_base',(0,0,0.49),(0.92,1.50,0.13),wood)
for x in (-0.43,0.43):
    for y in (-0.66,0.66): box('cart_corner_post',(x,y,0.78),(0.10,0.10,0.72),metal,0.008)
for level in range(3):
    z=0.62+level*0.22
    for x in (-0.46,0.46): box('cart_side_slat',(x,0,z),(0.08,1.42,0.17),wood)
    for y in (-0.70,0.70): box('cart_end_slat',(0,y,z),(0.84,0.08,0.17),wood)
# Cross braces, drawbar and four iron wheels.
for x in (-0.34,0.34):
    box('undercarriage_beam',(x,0,0.38),(0.10,1.65,0.12),metal,0.01)
box('drawbar',(0,-1.04,0.37),(0.13,0.64,0.11),metal,0.015)
for x in (-0.59,0.59):
    for y in (-0.55,0.55):
        cyl('iron_wheel',(x,y,0.25),0.24,0.13,metal)
        cyl('wheel_hub',(x*1.13,y,0.25),0.105,0.025,wood)
# A small, readable ore load stays below the rim.
for i,(loc,scale,material) in enumerate([
    ((-0.23,-0.25,0.91),(0.25,0.31,0.22),ore_a),
    ((0.12,-0.22,0.91),(0.30,0.24,0.25),ore_b),
    ((0.25,0.10,0.91),(0.24,0.28,0.21),ore_a),
    ((-0.16,0.24,0.92),(0.30,0.25,0.24),ore_b),
    ((0.02,0.02,1.02),(0.27,0.27,0.27),ore_a),
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1,location=tuple(v*UNIT for v in loc))
    o=bpy.context.object; o.name='ore_chunk_%02d'%i; o.scale=tuple(v*UNIT for v in scale)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True); o.data.materials.append(material); objects.append(o)

bpy.ops.object.select_all(action='DESELECT')
for o in objects: o.select_set(True)
bpy.context.view_layer.objects.active=objects[0]
bpy.ops.object.join()
cart=bpy.context.object; cart.name='mine_cart'; cart.data.name='mine_cart_mesh'
