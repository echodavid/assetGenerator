"""Construye un asset a partir de su fuente Python."""
import bpy
import json
import random
from pathlib import Path
import runpy
import sys
from mathutils import Vector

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
motion_source = metadata.get('motion_source')
if motion_source is not None:
    import importlib.util
    project_root = asset.parent.parent.resolve()
    motion_path = (project_root / motion_source['path']).resolve()
    if not motion_path.is_relative_to(project_root) or not motion_path.is_file():
        raise ValueError('motion_source debe estar dentro del proyecto')
    motion_spec = json.loads(motion_path.read_text())
    motion_module_spec = importlib.util.spec_from_file_location(
        'assetgenerator_motion_build', root / 'library' / 'blender' / 'motion.py')
    motion_module = importlib.util.module_from_spec(motion_module_spec)
    motion_module_spec.loader.exec_module(motion_module)
    compiled = motion_module.compile_motion(motion_spec)
    preview = motion_module.compile_blender_preview(motion_spec)
    # JSON stores vectors and key pairs as arrays; the compiler uses tuples
    # internally. Compare the public, serialized shape of the preview contract.
    preview = json.loads(json.dumps(preview, allow_nan=False))
    if preview != metadata.get('motion_preview'):
        raise ValueError('motion_preview no coincide con MotionSpec; vuelve a ejecutar animate')
    scene = bpy.context.scene
    scene.render.fps = preview['fps']
    for clip in preview['clips']:
        tracks_by_object = {}
        for track in clip['tracks']:
            tracks_by_object.setdefault(track['object'], []).append(track)
        for object_name, tracks in tracks_by_object.items():
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                raise ValueError('preview_bindings refiere objeto Blender ausente: ' + object_name)
            original_mode = obj.rotation_mode
            has_rotation_tracks = any(track['type'] in ('joint_angle', 'root_yaw', 'root_rotation')
                                      for track in tracks)
            obj.rotation_mode = 'XYZ'
            obj.animation_data_create()
            original_action = obj.animation_data.action
            original_slot = getattr(obj.animation_data, 'action_slot', None)
            obj.animation_data.action = None
            action = bpy.data.actions.new(clip['actions'][object_name])
            action.use_fake_user = True
            obj.animation_data.action = action
            slot = None
            if hasattr(obj.animation_data, 'action_slot'):
                if getattr(action, 'slots', None) is not None:
                    slot = action.slots.new(id_type='OBJECT', name=obj.name)
                    obj.animation_data.action_slot = slot
            base_rotation = obj.rotation_euler.copy()
            base_location = obj.location.copy()
            components = set()
            for track in tracks:
                if track['type'] == 'root_translation':
                    channels = {('location', axis) for axis in range(3)}
                elif track['type'] == 'root_yaw':
                    channels = {('rotation_euler', 2)}
                elif track['type'] == 'root_rotation':
                    channels = {('rotation_euler', axis) for axis in range(3)}
                else:
                    blender_axis = {'x': (0, 1.0), 'y': (1, 1.0), 'z': (2, 1.0)}[track['axis']]
                    channel = ('rotation_euler' if track['type'] == 'joint_angle' else 'location',
                               blender_axis[0])
                    channels = {channel}
                if components.intersection(channels):
                    raise ValueError('preview tracks collide on a Blender transform channel for {}'.format(
                        object_name))
                components.update(channels)
            duration_frames = clip['end'] - clip['start']
            sample_count = min(4097, max(2, duration_frames * 4 + 1))
            for sample in range(sample_count):
                fraction = sample / (sample_count - 1)
                time_s = clip['duration_s'] * fraction
                frame = clip['start'] + duration_frames * fraction
                values = motion_module.evaluate_clip(compiled, clip['id'], time_s)
                obj.rotation_euler = base_rotation
                obj.location = base_location
                for track in tracks:
                    value = values[(track['target'], track['type'])]
                    if track['type'] == 'root_translation':
                        obj.location = base_location + Vector(value)
                        obj.keyframe_insert(data_path='location', frame=frame)
                        continue
                    if track['type'] == 'root_yaw':
                        obj.rotation_euler[2] = base_rotation[2] + value
                        obj.keyframe_insert(data_path='rotation_euler', index=2, frame=frame)
                        continue
                    if track['type'] == 'root_rotation':
                        obj.rotation_euler = tuple(base_rotation[axis] + value[axis]
                                                   for axis in range(3))
                        obj.keyframe_insert(data_path='rotation_euler', frame=frame)
                        continue
                    component, sign = {'x': (0, 1.0), 'y': (1, 1.0), 'z': (2, 1.0)}[track['axis']]
                    if track['type'] == 'joint_angle':
                        obj.rotation_euler[component] = base_rotation[component] + value * sign
                        obj.keyframe_insert(data_path='rotation_euler', index=component, frame=frame)
                    else:
                        obj.location[component] = base_location[component] + value * sign
                        obj.keyframe_insert(data_path='location', index=component, frame=frame)
            if slot is not None:
                for layer in action.layers:
                    for strip in layer.strips:
                        channelbag = strip.channelbag(slot)
                        if channelbag:
                            for fcurve in channelbag.fcurves:
                                for point in fcurve.keyframe_points:
                                    point.interpolation = 'LINEAR'
            # These actions contain rotation_euler F-curves. Keep the object's
            # mode aligned with those curves so Blender evaluates the preview
            # after this build is saved (restoring QUATERNION/AXIS_ANGLE makes
            # the generated Euler curves inert). Switching modes preserves
            # the base orientation; translation-only previews retain the mode.
            if not has_rotation_tracks:
                obj.rotation_mode = original_mode
            obj.animation_data.action = original_action
            if original_action is not None and hasattr(obj.animation_data, 'action_slot'):
                obj.animation_data.action_slot = original_slot
            obj.location = base_location
            obj.rotation_euler = base_rotation
    scene.frame_set(1)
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
