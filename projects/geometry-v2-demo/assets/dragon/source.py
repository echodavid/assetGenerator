"""Showcase of reusable assetGenerator components."""
import math
import sys
import bpy
from pathlib import Path
sys.path.insert(0, str((Path(ASSET_DIR) / "../..").resolve()))
from showcase import dragon
dragon(PARAMETERS)

# Preserve the generator's idle Actions as the scene's default preview, and
# create independent flight Actions for the same exportable Motor6D pivots.
idle_actions = {}
flight_targets = []
for side in (-1, 1):
    flight_targets.append((
        bpy.data.objects['dragon_wing_joint_' + str(side)],
        'dragon_wing_flight_' + ('L' if side < 0 else 'R'), 1,
        side * 0.72, 0.0))
for index in range(4):
    joint = bpy.data.objects['dragon_tail_joint_' + str(index)]
    flight_targets.append((
        joint, 'dragon_tail_flight_' + joint.name, 2,
        0.20 * (1.0 - 0.12 * index), index * 0.42))

for obj, action_name, axis, amplitude, phase in flight_targets:
    idle_actions[obj.name] = obj.animation_data.action
    obj.animation_data_create()
    action = bpy.data.actions.new(action_name)
    action.use_fake_user = True
    obj.animation_data.action = action
    for frame in (1, 7, 13, 19, 25):
        angle = amplitude * math.sin(math.tau * (frame - 1) / 24 + phase)
        obj.rotation_euler[axis] = angle
        obj.keyframe_insert(data_path='rotation_euler', index=axis, frame=frame)

for obj, *_ in flight_targets:
    obj.animation_data.action = idle_actions[obj.name]
