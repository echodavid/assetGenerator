"""Construye un asset a partir de su fuente Python."""
import bpy
import json
import random
from pathlib import Path
import runpy
import sys

arguments = sys.argv[sys.argv.index('--') + 1:]
output, asset = (Path(arg).resolve() for arg in arguments)
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'library' / 'blender'))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
metadata_path = asset / 'asset.json'
metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
style_path = asset.parent.parent / 'style.json'
style = json.loads(style_path.read_text()) if style_path.is_file() else {}
if not isinstance(style, dict):
    raise ValueError('style.json debe contener un objeto')
seed = metadata.get('seed', 0)
if not isinstance(seed, int) or isinstance(seed, bool):
    raise ValueError('seed debe ser un entero')
parameters = metadata.get('parameters', {})
if not isinstance(parameters, dict):
    raise ValueError('parameters debe ser un objeto JSON')
random.seed(seed)
runpy.run_path(str(asset / 'source.py'), run_name='__main__', init_globals={'ASSET_DIR': asset, 'METADATA': metadata, 'PARAMETERS': parameters, 'SEED': seed, 'STYLE': style})
if not any(o.type == 'MESH' for o in bpy.context.scene.objects):
    raise RuntimeError('La fuente no generó geometría')
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(output))
