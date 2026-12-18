"""Serpiente skinned: esqueleto longitudinal, idle ondulante y cuerpo con tapas."""
import math
import bpy
from surfaces import sweep
from geometry import sphere
from rigging import build_rig_motion, bind_weights_by_sections
from assembly import parent_keep_world

body_material = bpy.data.materials.new('jade')
body_material.diffuse_color = (0.07, 0.42, 0.23, 1)
body_material.use_nodes = True
body_material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = body_material.diffuse_color
eye_material = bpy.data.materials.new('gold')
eye_material.diffuse_color = (0.95, 0.55, 0.03, 1)
eye_material.use_nodes = True
eye_material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = eye_material.diffuse_color
points = [(-2.3, 0.2, 0.2), (-1.9, -0.2, 0.22), (-1.4, -0.6, 0.25), (-0.8, -0.55, 0.28), (-0.2, -0.15, 0.32), (0.4, 0.25, 0.35), (1.0, 0.25, 0.42), (1.35, 0.12, 0.72), (1.48, 0.0, 1.15)]
profile = [(math.cos(i*2*math.pi/16), math.sin(i*2*math.pi/16)) for i in range(16)]
body = sweep('serpent_body', points, profile,
             scales=[0.025,0.10,0.16,0.21,0.25,0.26,0.24,0.20,0.17],
             subdivisions=5, cap_start=True, cap_end=True)
# Sweep stores a normalized control-span parameter on every generated vertex.
body.data.materials.append(body_material)
for face in body.data.polygons: face.use_smooth = True

deform_count = len(points) - 1
root = {'name': 'serpent_root', 'head': (0.0, 0.0, 0.0),
        'tail': (0.08, 0.0, 0.0), 'deform': False}
bones = [root]
spans = []
for index in range(deform_count):
    start = index / deform_count
    end = (index + 1) / deform_count
    head_point = points[index]
    tail_point = points[index + 1]
    name = 'serpent_spine_{:02d}'.format(index)
    bones.append({'name': name, 'head': head_point, 'tail': tail_point,
                  'parent': 'serpent_root' if index == 0 else 'serpent_spine_{:02d}'.format(index - 1),
                  'deform': True, 'region': 'body_{:02d}'.format(index),
                  'limits': {'axis': 'x', 'min_radians': -0.35, 'max_radians': 0.35}})
    spans.append({'start': start, 'end': end, 'bone': name})
tracks = []
tracks.append({'bone': 'serpent_root', 'keys': [
    {'frame': frame, 'rotation': (0.0, 0.0, 0.0)} for frame in (1, 7, 13, 19, 25)
]})
for index in range(deform_count):
    phase = index * 0.52
    keys = []
    for frame in (1, 7, 13, 19, 25):
        angle = 0.12 * math.sin(2 * math.pi * (frame - 1) / 24 - phase)
        keys.append({'frame': frame, 'rotation': (angle, 0.0, 0.0)})
    tracks.append({'bone': 'serpent_spine_{:02d}'.format(index), 'keys': keys})
rig_result = build_rig_motion({'version': 1, 'mode': 'skinned', 'root': 'serpent_root',
    'bones': bones, 'clips': [{'name': 'idle', 'start': 1, 'end': 25, 'fps': 24,
    'loop': True, 'root_motion': 'in_place', 'tracks': tracks}]}, armature_name='serpent_rig')
armature = rig_result['armature']
# Bind from the sweep's persisted parameter so uniform/adaptive sampling use
# the same bone-span coordinates without inferring rings from vertex order.
bind_weights_by_sections(body, armature, spans,
                          max_influences=2, transition=0.055)

def bind_rigid_mesh_to_bone(child, rig, bone_name):
    """Skin a rigid detail entirely to one bone for consistent GLB/FBX rigs."""
    group = child.vertex_groups.new(name=bone_name)
    group.add(list(range(len(child.data.vertices))), 1.0, 'REPLACE')
    modifier = child.modifiers.new('SerpentRigidBoneBinding', 'ARMATURE')
    modifier.object = rig
    modifier.use_vertex_groups = True
    bpy.context.view_layer.update()
head = sphere('head', radius=0.27, segments=24, rings=12, location=(1.48,-0.03,1.23))
head.scale = (1.25, 1.1, 0.85)
head.data.materials.append(body_material)
bind_rigid_mesh_to_bone(head, armature, 'serpent_spine_07')
for i,x in enumerate((1.31,1.65)):
    eye = sphere('eye_'+str(i), radius=0.065, segments=12, rings=8, location=(x,-0.27,1.3))
    eye.data.materials.append(eye_material)
    bind_rigid_mesh_to_bone(eye, armature, 'serpent_spine_07')
