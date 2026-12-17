"""Fantasma flotante con superficie abierta y rasgos separados."""
import math
import bpy
from surfaces import loft
from geometry import sphere

N = 32
sections = []
for z, radius in [(0.0, 1.0), (0.28, 0.96), (0.8, 0.87), (1.35, 0.72), (1.65, 0.48), (1.78, 0.12)]:
    ring = []
    for i in range(N):
        angle = 2 * math.pi * i / N
        wave = (0.10 * math.cos(4 * angle)) if z == 0 else 0
        ring.append((radius * math.cos(angle), radius * math.sin(angle), z + wave))
    sections.append(ring)
body = loft('ghost_body', sections, closed_profile=True)
# Close only the crown, leaving the bottom of the ghost open.
import bmesh
bm = bmesh.new()
bm.from_mesh(body.data)
bm.verts.ensure_lookup_table()
bm.faces.new([bm.verts[(len(sections) - 1) * N + i] for i in range(N)])
bm.to_mesh(body.data)
bm.free()
body_mat = bpy.data.materials.new('porcelain_ghost')
body_mat.diffuse_color = (0.55, 0.82, 0.9, 1)
body_mat.use_nodes = True
body_mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = body_mat.diffuse_color
body.data.materials.append(body_mat)
for polygon in body.data.polygons:
    polygon.use_smooth = True
face = bpy.data.materials.new('face')
face.diffuse_color = (0.012, 0.02, 0.04, 1)
face.use_nodes = True
face.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = face.diffuse_color
for name, x in [('left_eye', -0.27), ('right_eye', 0.27)]:
    eye = sphere(name, radius=0.14, segments=16, rings=8, location=(x, -0.72, 1.28))
    eye.scale = (0.8, 0.45, 1.2)
    eye.data.materials.append(face)

# Flotación local de todo el conjunto; la superficie inferior sigue abierta.
from assembly import parent_keep_world
from articulated import float_cycle
root = bpy.data.objects.new('ghost_root', None)
bpy.context.collection.objects.link(root)
for obj in (body, bpy.data.objects['left_eye'], bpy.data.objects['right_eye']):
    parent_keep_world(obj, root)
float_cycle(root, amplitude=0.15, period=24)
from deformation import hem_wave
hem_wave(body, amplitude=0.12, frequency=3, height=0.7, period=24)
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 25
bpy.context.scene.frame_set(1)
shader = body_mat.node_tree.nodes['Principled BSDF']
shader.inputs['Emission Color'].default_value = (0.25,0.65,0.8,1)
shader.inputs['Emission Strength'].default_value = 0.2
