"""Genera una demostración local: cuerno curvo y membrana entre perfiles.

Ejecutar con Blender: blender -b -P projects/geometry-demo/showcase.py
"""
from pathlib import Path
import sys
import bpy

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'library' / 'blender'))
from curves import tube_mesh
from surfaces import loft, sweep

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
horn = tube_mesh('horn', [(0,0,0), (0,0,0.8), (0.35,0,1.5), (0.8,0,1.8)], [0.25,0.2,0.1,0.015])
wing = loft('membrane', [[(0,0,0), (0,0,0.7), (0,0,1.4)], [(0.8,0,0.15), (1.0,0.1,0.55), (1.25,0,1.1)], [(1.6,0,0.25), (1.8,0.05,0.4), (2.1,0,0.8)]])
wing.location.x = 1.1
ribbon = sweep('swept_profile', [(0, 2, 0), (0, 2, 0.7), (0.5, 2, 1.4)], [(-0.2,-0.1),(0.2,-0.1),(0.2,0.1),(-0.2,0.1)], scales=[1,0.8,0.35])
for obj in (horn, wing, ribbon):
    for face in obj.data.polygons:
        face.use_smooth = True
bpy.ops.wm.save_as_mainfile(filepath=str(root / 'projects' / 'geometry-demo' / 'geometry-demo.blend'))
