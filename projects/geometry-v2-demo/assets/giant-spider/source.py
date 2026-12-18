"""Araña estilizada con ocho cadenas rígidas de pivotes editables."""
import bpy
from geometry import sphere
from articulated import rigid_chain, apply_rigid_gait_spec, gait_phases_from_groups
from assembly import parent_keep_world

shell = bpy.data.materials.new('shell')
shell.diffuse_color = (0.10, 0.045, 0.08, 1)
shell.use_nodes = True
shell.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = shell.diffuse_color
leg_mat = bpy.data.materials.new('legs')
leg_mat.diffuse_color = (0.19, 0.075, 0.11, 1)
leg_mat.use_nodes = True
leg_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = leg_mat.diffuse_color
eye_mat = bpy.data.materials.new('eyes')
eye_mat.diffuse_color = (0.95, 0.18, 0.05, 1)
eye_mat.use_nodes = True
eye_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = eye_mat.diffuse_color
root = bpy.data.objects.new('spider', None)
bpy.context.collection.objects.link(root)
for name, location, scale in [('abdomen', (0,0.48,1.05), (0.82,1.0,0.68)), ('thorax',(0,-0.52,1.02),(0.67,0.7,0.5))]:
    obj = sphere(name, radius=1, segments=24, rings=12, location=location)
    obj.scale = scale
    obj.data.materials.append(shell)
    parent_keep_world(obj, root)
    for face in obj.data.polygons: face.use_smooth = True
gait_limbs = []
tripod_groups = [[], []]
for side in (-1,1):
    for i,y in enumerate((-0.85,-0.38,0.15,0.55)):
        extension = (i-1.5)*0.23
        pts = [(side*0.52,y,1.03), (side*1.22,y+extension,1.42), (side*1.8,y+extension*2,1.2), (side*2.15,y+extension*2.8,0.09)]
        chain,joints,segments = rigid_chain('leg_{}_{}'.format('L' if side < 0 else 'R',i), pts, radius=0.095, vertices=10)
        parent_keep_world(chain, root)
        role = 'leg_{}_{}'.format('L' if side < 0 else 'R', i)
        group_index = (i + (1 if side > 0 else 0)) % 2
        tripod_groups[group_index].append(role)
        gait_limbs.append({'role': role, 'joints': [joint.name for joint in joints],
                           'segments': [segment.name for segment in segments],
                           'pole': pts[1]})
        for segment in segments: segment.data.materials.append(leg_mat)
        for j, point in enumerate(pts[1:-1]):
            joint = sphere('joint_{}_{}_{}'.format(side,i,j),radius=0.13,segments=12,rings=8,location=point)
            joint.data.materials.append(leg_mat)
            parent_keep_world(joint, joints[j+1])

tripod_phases = gait_phases_from_groups(tripod_groups)
for limb in gait_limbs:
    limb['phase'] = tripod_phases[limb['role']]
for i,(x,z) in enumerate([(-.32,1.10),(-.11,1.19),(.11,1.19),(.32,1.10)]):
    eye=sphere('eye_{}'.format(i),radius=.095,segments=12,rings=8,location=(x,-1.1,z))
    eye.data.materials.append(eye_mat)
    parent_keep_world(eye, root)

# Gait tripodal con root motion, apoyo bloqueado e IK horneado por frame.
gait_spec = {'version': 1, 'root': root.name, 'start_frame': 1,
             'period_frames': 24, 'duty_factor': 0.65,
             'stride': (0.0, -0.32, 0.0), 'lift_height': 0.16,
             'limbs': gait_limbs}
gait_report = apply_rigid_gait_spec(gait_spec,
    {obj.name: obj for obj in bpy.data.objects})
bpy.context.view_layer.objects.active = root
root['gait_max_ik_error'] = gait_report['max_ik_error']
bpy.context.view_layer.update()
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 25
bpy.context.scene.frame_set(1)
