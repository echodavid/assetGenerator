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
from geometry import smart_uv_unwrap
from materials import create_material_specs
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
material_specs = metadata.get('material_specs', [])
palette = style.get('palette', {})
if not isinstance(palette, dict):
    raise ValueError('style.palette debe ser un objeto de colores')
materials = create_material_specs(material_specs, palette, seed=seed)

source_globals = runpy.run_path(str(asset / 'source.py'), run_name='__main__', init_globals={
    'ASSET_DIR': asset, 'METADATA': metadata, 'PARAMETERS': parameters,
    'DESIGN_PLAN': metadata.get('design_plan'),
    'SEED': seed, 'STYLE': style, 'MATERIALS': materials})
generated_manifest = source_globals.get('ASSET_GENERATED_MANIFEST_PARTS')
if generated_manifest is not None:
    if not isinstance(generated_manifest, list) or any(not isinstance(row, dict) for row in generated_manifest):
        raise ValueError('ASSET_GENERATED_MANIFEST_PARTS debe ser una lista de componentes')
    metadata['parts'] = generated_manifest
    bpy.context.scene['asset_generated_manifest_parts'] = json.dumps(
        generated_manifest, ensure_ascii=False)
if not any(o.type == 'MESH' for o in bpy.context.scene.objects):
    raise RuntimeError('La fuente no generó geometría')
uv_spec = metadata.get('uv_unwrap')
if uv_spec is not None:
    if not isinstance(uv_spec, dict) or set(uv_spec) - {
            'objects', 'uv_name', 'angle_limit_degrees', 'island_margin'}:
        raise ValueError('uv_unwrap contiene campos desconocidos')
    object_names = uv_spec.get('objects')
    if (not isinstance(object_names, list) or not object_names or
            any(not isinstance(name, str) or not name for name in object_names) or
            len(set(object_names)) != len(object_names)):
        raise ValueError('uv_unwrap.objects debe contener nombres únicos de malla')
    for name in object_names:
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'MESH':
            raise ValueError('uv_unwrap refiere una malla ausente: ' + name)
        smart_uv_unwrap(obj, uv_name=uv_spec.get('uv_name', 'UVMap'),
                        angle_limit_degrees=uv_spec.get('angle_limit_degrees', 66.0),
                        island_margin=uv_spec.get('island_margin', 0.02))
for spec in material_specs:
    if isinstance(spec.get('texture'), dict) and spec['texture'].get('type') == 'noise':
        users = [obj.name for obj in bpy.context.scene.objects if obj.type == 'MESH' and
                 any(slot.material == materials[spec['name']] for slot in obj.material_slots)]
        missing_uv = [name for name in users if not bpy.data.objects[name].data.uv_layers.active]
        if missing_uv:
            raise ValueError('Material procedural requiere UV activa en: ' + ', '.join(missing_uv))
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(output))
