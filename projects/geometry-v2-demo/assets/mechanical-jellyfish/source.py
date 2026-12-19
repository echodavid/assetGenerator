"""Medusa mecánica: composición de perfiles, tubos, luz y partículas."""
import math
import bpy
from surfaces import revolve
from curves import tube_mesh
from geometry import sphere, torus
from assembly import parent_keep_world
from articulated import float_cycle, rigid_chain, oscillate_joints
from roblox_effects import mark_roblox_neon, add_roblox_light, add_roblox_particles

metal=bpy.data.materials.new('metal')
metal.diffuse_color=(0.06,0.16,0.22,1)
metal.use_nodes=True
metal.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=metal.diffuse_color
metal.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value=.7
glow=bpy.data.materials.new('cyan_glow')
glow.diffuse_color=(0.03,0.7,1,1)
glow.use_nodes=True
shader=glow.node_tree.nodes['Principled BSDF']
shader.inputs['Base Color'].default_value=glow.diffuse_color
shader.inputs['Emission Color'].default_value=glow.diffuse_color
shader.inputs['Emission Strength'].default_value=2
root=bpy.data.objects.new('jellyfish_root',None)
bpy.context.collection.objects.link(root)
cap=revolve('shell',[(.8,1.45),(.95,1.6),(.82,1.95),(.5,2.2),(.12,2.3)],segments=32,cap_end=True)
cap.data.materials.append(metal)
parent_keep_world(cap,root)
for face in cap.data.polygons: face.use_smooth=True
rim=torus('glowing_rim',major_radius=.82,minor_radius=.045,major_segments=40,minor_segments=8,location=(0,0,1.48))
rim.data.materials.append(glow)
mark_roblox_neon(rim,'#35E7FF')
parent_keep_world(rim,root)
core=sphere('core',radius=.25,segments=16,rings=8,location=(0,0,1.4))
core.data.materials.append(glow)
mark_roblox_neon(core,'#35E7FF')
parent_keep_world(core,root)
add_roblox_light(core,'core_light',color='#35E7FF',brightness=1.5,range_studs=10)
add_roblox_particles(core,'ambient_sparks',preset='sparkle',color='#35E7FF',rate=4)
for i in range(8):
    angle=2*math.pi*i/8
    x,y=math.cos(angle),math.sin(angle)
    points=[(.6*x,.6*y,1.45),(.72*x,.72*y,1.05),(.85*x,.85*y,.55),(.72*x,.72*y,.12)]
    if i % 2 == 0:
        chain,joints,segments=rigid_chain('tentacle_{}'.format(i),points,radius=.048,vertices=8)
        parent_keep_world(chain,root)
        for segment in segments:
            segment.data.materials.append(metal)
            for face in segment.data.polygons: face.use_smooth=True
        phases=[i/8 + joint_index*.08 for joint_index in range(len(joints))]
        oscillate_joints(joints,[.09,.14,.18],phases=phases,period=24,axis='Z')
        for joint in joints:
            action_name='jellyfish_wave_'+joint.name
            joint.animation_data.action.name=action_name
    else:
        obj=tube_mesh('tentacle_{}'.format(i),points,[.07,.06,.045,.02],resolution=6,sides=8)
        obj.data.materials.append(metal)
        parent_keep_world(obj,root)
        for face in obj.data.polygons: face.use_smooth=True
float_cycle(root,amplitude=.16,period=24)
root.animation_data.action.name='jellyfish_float_idle'
bpy.context.scene.render.fps=24
bpy.context.scene.render.fps_base=1
bpy.context.scene.frame_start=1
bpy.context.scene.frame_end=25
bpy.context.scene.frame_set(1)
