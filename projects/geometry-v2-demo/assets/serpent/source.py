"""Serpiente estilizada estática con cuerpo continuo generado por barrido."""
import math
import bpy
from surfaces import sweep
from geometry import sphere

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
body = sweep('serpent_body', points, profile, scales=[0.025,0.10,0.16,0.21,0.25,0.26,0.24,0.20,0.17], subdivisions=5)
body.data.materials.append(body_material)
for face in body.data.polygons: face.use_smooth = True
head = sphere('head', radius=0.27, segments=24, rings=12, location=(1.48,-0.03,1.23))
head.scale = (1.25, 1.1, 0.85)
head.data.materials.append(body_material)
for i,x in enumerate((1.31,1.65)):
    eye = sphere('eye_'+str(i), radius=0.065, segments=12, rings=8, location=(x,-0.27,1.3))
    eye.data.materials.append(eye_material)
