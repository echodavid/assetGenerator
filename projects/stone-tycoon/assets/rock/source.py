"""Ejemplo reproducible de roca; ejecutar dentro de Blender."""
import bpy
import json
import random
from pathlib import Path

out = Path(__file__).resolve().parent
random.seed(42)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1)
rock = bpy.context.object
rock.name = 'rock'
for v in rock.data.vertices:
    v.co *= random.uniform(0.8, 1.15)
    v.co.z *= 0.7
mat = bpy.data.materials.new('Stone Gray')
mat.diffuse_color = (0.25, 0.28, 0.31, 1)
rock.data.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'model.blend'))
bpy.ops.export_scene.gltf(filepath=str(out / 'model.glb'), export_format='GLB')
rock.data.calc_loop_triangles()
report = {'vertices': len(rock.data.vertices), 'triangles': len(rock.data.loop_triangles), 'dimensions': list(rock.dimensions), 'visual_review': 'pending'}
(out / 'validation.json').write_text(json.dumps(report, indent=2))
