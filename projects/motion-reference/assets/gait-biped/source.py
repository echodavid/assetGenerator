"""Parametric rigid biped demonstrating existing planted-foot IK gait."""
import math
import bpy
from mathutils import Vector
from articulated import rigid_chain, apply_rigid_gait_spec, create_look_at_action
from assembly import parent_keep_world
from motion import retarget_rigid_gait

P = globals().get('PARAMETERS', {})
height = float(P.get('height_studs', 6.0))
if not 4.0 <= height <= 9.0:
    raise ValueError('height_studs debe estar entre 4 y 9')
scale = height / 6.0
root = bpy.data.objects.new('biped_root', None)
bpy.context.collection.objects.link(root)


def box(name, location, dimensions, parent):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(x * scale for x in location))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(x * scale for x in dimensions)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    parent_keep_world(obj, parent)
    return obj


torso = box('torso', (0, 0, 4.35), (1.55, .8, 1.7), root)
head = box('head', (0, 0, 5.6), (.82, .72, .8), root)
neck = bpy.data.objects.new('neck', None)
bpy.context.collection.objects.link(neck)
neck.location = (0, 0, 5.15*scale)
parent_keep_world(neck, torso)
neck['asset_rigid_joint'] = 'neck'
parent_keep_world(head, neck)
limbs = []
target_limbs = {}
shoulders = []
for side, label in ((-1, 'left'), (1, 'right')):
    pts = [(side*.43*scale, 0, 3.45*scale),
           (side*.43*scale, -.16*scale, 2.35*scale),
           (side*.43*scale, 0, .33*scale)]
    chain, joints, segments = rigid_chain(label + '_leg', pts, radius=.23*scale, vertices=12)
    parent_keep_world(chain, root)
    base_pole = (side*.43, -2.0, 1.8)
    limbs.append({'role': label, 'joints': [j.name for j in joints],
                  'segments': [s.name for s in segments], 'phase': 0 if side < 0 else .5,
                  'pole': base_pole})
    target_limbs[label] = {'joints': [j.name for j in joints],
                           'segments': [s.name for s in segments],
                           'pole': tuple(v * scale for v in base_pole)}
    shoulder = bpy.data.objects.new(label + '_shoulder', None)
    bpy.context.collection.objects.link(shoulder)
    shoulder.location = (side*.79*scale, 0, 4.95*scale)
    parent_keep_world(shoulder, torso)
    arm = box(label + '_arm', (side*1.02, 0, 4.15), (.38, .48, 1.6), shoulder)
    arm.location = (side*.23*scale, 0, -.8*scale)
    shoulder['asset_rigid_joint'] = 'shoulder'
    shoulders.append((shoulder, 0 if side < 0 else .5))
    foot = box(label + '_foot', (side*.43, -.25, .18), (.48, .9, .3), joints[-1])
    foot.parent = joints[-1]

base_spec = {'version': 1, 'root': root.name, 'start_frame': 1, 'period_frames': 24,
             'duty_factor': .62, 'tolerance': float(P.get('ik_tolerance', .0005)),
             'stride': (0, -.22, 0), 'lift_height': .12, 'limbs': limbs}
spec = retarget_rigid_gait(base_spec, root.name, target_limbs,
                           source_leg_length=3.12, target_leg_length=3.12*scale)
report = apply_rigid_gait_spec(spec, {obj.name: obj for obj in bpy.data.objects})
run_base = dict(base_spec, start_frame=27, period_frames=18, max_iterations=128,
                create_tip_anchors=False)
run_spec = retarget_rigid_gait(run_base, root.name, target_limbs,
                               source_leg_length=3.12, target_leg_length=3.12*scale)
run_report = apply_rigid_gait_spec(run_spec, {obj.name: obj for obj in bpy.data.objects})
# Counter-swing shoulders against each planted-foot cycle.
for shoulder, phase in shoulders:
    for frame in range(1, 26, 3):
        cycle = ((frame - 1) / 24 + phase) % 1.0
        shoulder.rotation_euler[0] = .22 * math.sin(2 * math.pi * cycle)
        shoulder.keyframe_insert(data_path='rotation_euler', index=0, frame=frame)
    shoulder.rotation_euler[0] = 0.0
    shoulder.keyframe_insert(data_path='rotation_euler', index=0, frame=25)
    for frame in range(27, 46, 3):
        cycle = ((frame - 27) / 18 + phase) % 1.0
        shoulder.rotation_euler[0] = .28 * math.sin(2 * math.pi * cycle)
        shoulder.keyframe_insert(data_path='rotation_euler', index=0, frame=frame)
    shoulder.rotation_euler[0] = 0.0
    shoulder.keyframe_insert(data_path='rotation_euler', index=0, frame=45)
for frame in range(1, 26, 3):
    cycle = (frame - 1) / 24
    neck.rotation_euler[1] = .035 * math.sin(2 * math.pi * cycle)
    neck.keyframe_insert(data_path='rotation_euler', index=1, frame=frame)
neck.rotation_euler[1] = 0.0
neck.keyframe_insert(data_path='rotation_euler', index=1, frame=25)
for frame in range(27, 46, 3):
    cycle = (frame - 27) / 18
    neck.rotation_euler[1] = .045 * math.sin(2 * math.pi * cycle)
    neck.keyframe_insert(data_path='rotation_euler', index=1, frame=frame)
neck.rotation_euler[1] = 0.0
neck.keyframe_insert(data_path='rotation_euler', index=1, frame=45)
# Quiet idle uses subtle shoulder breathing and head stabilization, without moving feet.
for shoulder, phase in shoulders:
    for frame in range(47, 72, 3):
        cycle = ((frame - 47) / 24 + phase) % 1.0
        shoulder.rotation_euler[0] = .025 * math.sin(2 * math.pi * cycle)
        shoulder.keyframe_insert(data_path='rotation_euler', index=0, frame=frame)
    shoulder.rotation_euler[0] = 0.0
    shoulder.keyframe_insert(data_path='rotation_euler', index=0, frame=71)
for frame in range(47, 72, 3):
    cycle = (frame - 47) / 24
    neck.rotation_euler[1] = .02 * math.sin(2 * math.pi * cycle)
    neck.keyframe_insert(data_path='rotation_euler', index=1, frame=frame)
neck.rotation_euler[1] = 0.0
neck.keyframe_insert(data_path='rotation_euler', index=1, frame=71)
# A one-shot side glance with a brief hold and smooth return to neutral.
for frame, angle in ((73, 0.0), (79, .34), (85, .68), (91, .34), (97, 0.0)):
    neck.rotation_euler[2] = angle
    neck.keyframe_insert(data_path='rotation_euler', index=2, frame=frame)
# A separate one-shot aims the head at a world-space point and holds the pose.
create_look_at_action(neck, (1.6*scale, -8.0*scale, 5.45*scale),
                      99, 127, 'biped_lookAtAction')
# Turn the complete rigid assembly around its root without extending gait actions.
bpy.context.scene.frame_set(129)
bpy.context.view_layer.update()
turn_origin = root.matrix_world.translation.copy()
turn_target = turn_origin + Vector((0, 10.0*scale, 0))
create_look_at_action(root, turn_target, 129, 157, 'biped_turnAction')
root['gait_max_ik_error'] = max(report['max_ik_error'], run_report['max_ik_error'])
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 157
bpy.context.scene.render.fps = 24
bpy.context.scene.frame_set(1)
