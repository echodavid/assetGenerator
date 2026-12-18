"""Editable modular pavilion with a hand-authored collapse preview."""
import bpy
import math
from roblox_effects import add_roblox_particles

UNIT = 1 / .28
mat = bpy.data.materials.new('Weathered limestone')
mat.diffuse_color = (.62, .53, .42, 1)
mat.use_nodes = True
shader = mat.node_tree.nodes.get('Principled BSDF')
shader.inputs['Base Color'].default_value = (.62, .53, .42, 1)
shader.inputs['Roughness'].default_value = .8


def piece(name, center, size, fall, angle, delay):
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * UNIT for v in center))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(v * UNIT for v in size)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    origin = obj.location.copy()
    for frame, fraction in ((1, 0), (delay, 0), (delay + 36, 1), (90, 1)):
        obj.location = origin + __import__('mathutils').Vector(tuple(v * UNIT * fraction for v in fall))
        obj.rotation_euler = (angle[0] * fraction, angle[1] * fraction, angle[2] * fraction)
        obj.keyframe_insert(data_path='location', frame=frame)
        obj.keyframe_insert(data_path='rotation_euler', frame=frame)
    return obj


# 16 components; the base is fixed and remains available for orientation.
piece('foundation', (0, 0, .2), (6, 5, .4), (0, 0, 0), (0, 0, 0), 2)
for row in range(2):
    for col in range(3):
        x = (col - 1) * 1.8
        for side in (-1, 1):
            name = 'wall_{}_{}_{}'.format(row, col, 'front' if side < 0 else 'back')
            center = (x, side * 2.15, .9 + row * 1.0)
            fall = (x * .08, side * (.35 + .14 * row), -.55 - .7 * row)
            angle = (side * (.3 + .1 * row), 0, side * x * .04)
            piece(name, center, (1.76, .22, .96), fall, angle, 8 + row * 7 + col * 3)
for col in range(3):
    x = (col - 1) * 1.8
    roof = piece('roof_{}'.format(col), (x, 0, 2.5), (1.76, 4.55, .22),
                 (x * .12, .25 * (col - 1), -1.8), (.12 * (col - 1), .12, .08 * col), 22 + col * 3)
    roof['assetgenerator_id'] = 'collapse-pavilion-roof-{}'.format(col)
    add_roblox_particles(roof, 'collapse-dust-{}'.format(col), preset='dust',
                         location=(0, 0, 0), color='#CDBFA8', rate=0,
                         lifetime=(1.8, 3.2), speed=(1.2, 3.8),
                         size=(.35, .9), spread_degrees=65, enabled=False)
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 90
bpy.context.scene.render.fps = 24
bpy.context.scene.frame_set(1)
