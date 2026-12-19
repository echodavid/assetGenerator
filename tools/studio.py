#!/usr/bin/env python3
"""CLI local: crea proyectos de asset y ejecuta Blender sin depender de un LLM."""
import argparse
import ast
import copy
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
import math
import os
import platform
from pathlib import Path
from pathlib import PurePosixPath
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
EXPORT_TOOL_PATHS = ('tools/glb_inspect.py', 'tools/blender/fbx_static_inspect.py',
                     'tools/blender/fbx_clip_inspect.py', 'library/blender/roblox_assembly.py',
                     'library/blender/roblox_animation.py',
                     'library/blender/roblox_mechanism.py',
                     'library/blender/motion.py',
                     'library/blender/roblox_destruction.py',
                     'schemas/roblox-import-manifest.schema.json',
                     'schemas/environment.schema.json',
                     'schemas/animation-manifest.schema.json',
                     'schemas/texture-bake-manifest.schema.json',
                     'tools/blender/surface_policy.py',
                     'tools/studio.py')
OUTPUTS = {
    'validate': ['validation.json'],
    'render': ['renders/preview.png', 'renders/front.png', 'renders/back.png', 'renders/side.png', 'renders/opposite-side.png', 'renders/top.png', 'renders/contact-sheet.png', 'renders/thumbnail.png', 'renders/render-report.json'],
    'export': ['exports/model.glb', 'exports/model.fbx',
               'exports/validation.json',
               'exports/roblox-effects.json', 'exports/roblox-effects.luau',
               'exports/glb-inspection.json', 'exports/fbx-inspection.json',
               'exports/roblox-import-manifest.json',
               'exports/environment.json',
               'exports/animations/manifest.json',
               'exports/animations/animation-player.luau'],
}

def operation_outputs(directory, operation):
    if operation == 'render':
        outputs = list(OUTPUTS['render'])
        metadata_path = directory / 'asset.json'
        metadata = json.loads(metadata_path.read_text()) if metadata_path.is_file() else {}
        motion_check = metadata.get('motion_check')
        skinning_check = metadata.get('skinning_check')
        deformation_check = metadata.get('deformation_check')
        has_motion_frames = (
            bool(metadata.get('fbx_clips')) or
            isinstance(metadata.get('motion_preview'), dict) and
            bool(metadata['motion_preview'].get('clips')) or
            isinstance(motion_check, dict) and bool(motion_check.get('frames')) or
            isinstance(skinning_check, dict) and
            isinstance(skinning_check.get('pose_check'), dict) and
            bool(skinning_check['pose_check'].get('frames')) or
            isinstance(deformation_check, dict) and
            all(key in deformation_check for key in ('start', 'end', 'samples')))
        if has_motion_frames:
            outputs.extend(('renders/motion-sheet.png', 'renders/motion-sheet.json'))
            video_clips = list(metadata.get('fbx_clips', []))
            preview_clips = metadata.get('motion_preview', {}).get('clips', [])
            preview_ids = {clip.get('id') for clip in preview_clips
                           if isinstance(clip, dict)}
            video_clips = [clip for clip in video_clips
                           if clip.get('name') not in preview_ids]
            video_clips.extend({'name': clip['id']} for clip in preview_clips
                                if isinstance(clip, dict) and clip.get('id'))
            if not video_clips and isinstance(motion_check, dict) and motion_check.get('frames'):
                video_clips = [{'name': 'motion'}]
            outputs.extend('renders/motion-preview-{}.mp4'.format(
                re.sub(r'[^A-Za-z0-9_-]+', '-', str(clip['name'])).strip('-') or 'clip')
                for clip in video_clips if clip.get('name'))
        if metadata.get('lighting_preview'):
            outputs.extend(['renders/lighting-on.png', 'renders/lighting-off.png',
                            'renders/lighting-emitter.png', 'renders/lighting-coverage.png',
                            'renders/lighting-diagnostics.json'])
        return outputs
    if operation == 'export':
        outputs = list(OUTPUTS['export'])
        metadata_path = directory / 'asset.json'
        metadata = json.loads(metadata_path.read_text()) if metadata_path.is_file() else {}
        clips = metadata.get('fbx_clips', [])
        has_roblox_root = any(isinstance(part, dict) and part.get('role') == 'root'
                              for part in metadata.get('parts', []))
        if metadata.get('roblox_joints') or has_roblox_root or metadata.get('collision_meshes'):
            outputs.append('exports/roblox-assembly.luau')
        if metadata.get('mechanism_motion') is not None:
            outputs.extend(('exports/motion-runtime.luau', 'exports/motion-runtime.json',
                            'exports/motion-runtime-config.luau'))
        if metadata.get('destruction_motion') is not None:
            outputs.extend(('exports/destruction-runtime.luau', 'exports/destruction-runtime.json',
                            'exports/destruction-runtime-config.luau'))
        if metadata.get('physical_release') is not None:
            outputs.extend(('exports/physical-release.luau', 'exports/physical-release.json',
                            'exports/physical-release-config.luau'))
        if metadata.get('destruction_motion') is not None and metadata.get('physical_release') is not None:
            outputs.append('exports/hybrid-destruction.luau')
        if clips:
            outputs.append('exports/animations/inspection.json')
            outputs.extend('exports/animations/{}.fbx'.format(name(clip['name'])) for clip in clips)
        bake = metadata.get('texture_bake')
        if bake:
            if (not isinstance(bake, dict) or not isinstance(bake.get('objects'), list) or
                    not isinstance(bake.get('maps'), list)):
                raise ValueError('texture_bake requiere arrays objects y maps')
            outputs.append('exports/textures/manifest.json')
            for index, _object_name in enumerate(bake['objects'], 1):
                outputs.extend('exports/textures/mesh-{:03d}-{}.png'.format(index, map_name)
                               for map_name in bake['maps'])
        return outputs
    if operation != 'lod':
        return OUTPUTS[operation]
    metadata = json.loads((directory / 'asset.json').read_text())
    ratios = metadata.get('lod_ratios', [])
    outputs = ['exports/lods/lods.json']
    for level in range(1, len(ratios) + 1):
        outputs.extend(('exports/lods/lod-{}/model.glb'.format(level),
                        'exports/lods/lod-{}/model.fbx'.format(level)))
    return outputs

def supported_operations(directory):
    result = {operation: operation_outputs(directory, operation) for operation in OUTPUTS}
    metadata_path = directory / 'asset.json'
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text())
        if isinstance(metadata.get('lod_ratios'), list) and metadata['lod_ratios']:
            result['lod'] = operation_outputs(directory, 'lod')
    return result

def blender():
    for p in (os.environ.get('BLENDER'), shutil.which('blender'), '/Volumes/david/Blender.app/Contents/MacOS/Blender'):
        if p and Path(p).is_file() and os.access(p, os.X_OK):
            return p
    raise RuntimeError('Blender no encontrado; configura BLENDER')

def name(value):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', value):
        raise ValueError('Usa nombres con minúsculas, números y guiones')
    return value

def asset_dir(project, asset):
    return ROOT / 'projects' / name(project) / 'assets' / name(asset)

def run_blender(script, extra):
    blender_path = blender()
    command = [blender_path, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(script), '--'] + extra
    operation = 'build' if script.name == 'build.py' else extra[0]
    directory = Path(extra[-1])
    logs = directory / 'logs'
    logs.mkdir(exist_ok=True)
    log = logs / (operation + '.log')
    summary_path = logs / (operation + '.json')
    if log.is_file() or summary_path.is_file():
        started_archive = datetime.now(timezone.utc)
        archive_dir = logs / 'history' / (
            operation + '-' + started_archive.strftime('%Y%m%dT%H%M%S.%fZ'))
        archive_dir.mkdir(parents=True, exist_ok=False)
        archived_log = archive_dir / (operation + '.log')
        archived_summary = archive_dir / (operation + '.json')
        if log.is_file():
            shutil.copy2(log, archived_log)
        if summary_path.is_file():
            previous = json.loads(summary_path.read_text())
            previous['log'] = str(archived_log.relative_to(directory))
            archived_summary.write_text(json.dumps(previous, ensure_ascii=False, indent=2) + '\n')
    summary = {'operation': operation, 'started_utc': datetime.now(timezone.utc).isoformat(),
               'status': 'failed', 'exit_code': None, 'timeout_seconds': 180,
               'log': str(log.relative_to(directory)),
               'environment': {'blender_executable': blender_path,
                               'platform': platform.platform(),
                               'python': sys.version.split()[0]}}
    try:
        version_result = subprocess.run([blender_path, '--version'], capture_output=True,
                                        text=True, check=True, timeout=20)
        summary['environment']['blender_version'] = (
            version_result.stdout.splitlines()[0] if version_result.stdout.splitlines() else None)
    except (OSError, subprocess.SubprocessError) as exc:
        summary['environment']['blender_version_error'] = '{}: {}'.format(
            type(exc).__name__, str(exc)[:300])
    start = time.monotonic()
    try:
        with log.open('w', encoding='utf-8') as stream:
            result = subprocess.run(command, cwd=str(ROOT), timeout=180,
                                    stdout=stream, stderr=subprocess.STDOUT)
        summary['exit_code'] = result.returncode
        summary['status'] = 'success' if result.returncode == 0 else 'failed'
        return result.returncode
    except subprocess.TimeoutExpired:
        summary['status'] = 'timeout'
        raise
    finally:
        summary['duration_seconds'] = round(time.monotonic() - start, 3)
        if operation == 'render' and summary['status'] in ('failed', 'timeout') and log.is_file():
            try:
                log_text = log.read_text(encoding='utf-8', errors='replace').lower()
                device_markers = ('failed to create device', 'no device available',
                                  'failed to initialize gpu', 'egl', 'glx', 'cuda error',
                                  'metal device', 'gpu context', 'headless',
                                  'failed to create gpu context', 'no compatible device found',
                                  'failed to initialize eevee', 'failed to create render context')
                shader_markers = ('failed to compile shader', 'shader compilation failed',
                                  'shader compile error', 'shader linking failed',
                                  'error compiling shader')
                geometry_markers = ('límites no finitos', 'no hay mallas',
                                    'no hay geometría triangulable', 'triángulos degenerados')
                matched_markers = {
                    'device_or_headless': [marker for marker in device_markers if marker in log_text],
                    'shader': [marker for marker in shader_markers if marker in log_text],
                    'scene_geometry': [marker for marker in geometry_markers if marker in log_text],
                }
                summary['failure_evidence'] = {
                    'matched_log_markers': matched_markers,
                    'log_sha256': file_hash(log),
                    'classification_scope': 'heuristic_hint;inspect_full_log_for_root_cause',
                }
                if summary['status'] == 'timeout':
                    summary['failure_category'] = 'render_timeout'
                elif matched_markers['device_or_headless']:
                    summary['failure_category'] = 'device_or_headless_suspected'
                elif matched_markers['scene_geometry']:
                    summary['failure_category'] = 'scene_geometry'
                elif matched_markers['shader']:
                    summary['failure_category'] = 'shader_failure_suspected'
                else:
                    summary['failure_category'] = 'render_execution_unclassified'
                summary['failure_category_is_heuristic'] = True
            except OSError as exc:
                summary['failure_category'] = 'diagnostic_unavailable'
                summary['failure_category_error'] = '{}: {}'.format(type(exc).__name__, str(exc)[:300])
        summary_path.write_text(json.dumps(summary, indent=2) + '\n')
        if not os.environ.get('STUDIO_QUIET'):
            print(json.dumps({'event': 'blender', **summary}, ensure_ascii=False))

def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _resolve_local_module(module, roots):
    """Return imported local files and candidate paths that may have been deleted."""
    if not isinstance(module, str) or not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*', module):
        return set(), set()
    components = module.split('.')
    matches = set()
    candidates = set()
    for root in roots:
        base = root.joinpath(*components)
        module_file = base.with_suffix('.py')
        package_file = base / '__init__.py'
        candidates.update((module_file.resolve(), package_file.resolve()))
        if module_file.is_file():
            matches.add(module_file.resolve())
        if package_file.is_file():
            matches.add(package_file.resolve())
        for index in range(1, len(components)):
            parent = root.joinpath(*components[:index]) / '__init__.py'
            candidates.add(parent.resolve())
            if parent.is_file():
                matches.add(parent.resolve())
    return matches, candidates - matches


def _source_module_dependencies(source_paths, roots):
    """Follow static local imports from build source files; be conservative on dynamic imports."""
    pending = [Path(path).resolve() for path in source_paths if Path(path).is_file()]
    visited = set()
    dependencies = set()
    missing_candidates = set()
    dynamic_import = False
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        try:
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        except SyntaxError:
            dynamic_import = True
            continue
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    dynamic_import = True
                    continue
                modules.add(node.module or '')
                if any(alias.name == '*' for alias in node.names):
                    dynamic_import = True
                modules.update((node.module + '.' + alias.name)
                               for alias in node.names
                               if node.module and alias.name != '*')
            elif isinstance(node, ast.Call):
                function = node.func
                import_call = (isinstance(function, ast.Name) and
                               function.id in {'import_module', '__import__'}) or (
                    isinstance(function, ast.Attribute) and
                    function.attr in {'import_module', '__import__'})
                if import_call:
                    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(
                            node.args[0].value, str):
                        modules.add(node.args[0].value)
                    else:
                        dynamic_import = True
        for module in modules:
            resolved, missing = _resolve_local_module(module, roots)
            missing_candidates.update(missing)
            for dependency in resolved:
                if dependency not in visited:
                    pending.append(dependency)
    dependencies.update(visited - {Path(path).resolve() for path in source_paths})
    return dependencies, missing_candidates, dynamic_import


def _build_inputs_match(recorded, current):
    """Match new scoped fingerprints against older, broader build snapshots."""
    if not isinstance(recorded, dict) or not current:
        return False
    return all((digest == 'missing' and path not in recorded) or
               recorded.get(path) == digest
               for path, digest in current.items())


def build_inputs(directory):
    root = ROOT.resolve()
    source = directory / 'source.py'
    metadata_path = directory / 'asset.json'
    build_script = root / 'tools' / 'blender' / 'build.py'
    library_root = root / 'library' / 'blender'
    paths = [source, metadata_path, build_script,
             library_root / 'geometry.py', library_root / 'materials.py',
             root / 'schemas' / 'asset.schema.json']
    style_path = directory.parent.parent / 'style.json'
    if style_path.is_file():
        paths.append(style_path)
    metadata = json.loads(metadata_path.read_text())
    project_root = directory.parent.parent.resolve()
    previous_inputs = {}
    state_path = directory / 'pipeline-state.json'
    if state_path.is_file():
        try:
            previous_inputs = json.loads(state_path.read_text()).get('build', {}).get('inputs', {})
        except (OSError, ValueError, TypeError, AttributeError):
            previous_inputs = {}
    dependencies, missing_candidates, dynamic_import = _source_module_dependencies(
        [source], [project_root, library_root, directory.resolve()])
    if dynamic_import:
        # Unknown import expressions can select arbitrary local library modules.
        dependencies.update(path.resolve() for path in library_root.rglob('*.py'))
        dependencies.update(path.resolve() for path in project_root.rglob('*.py')
                            if 'assets' not in path.relative_to(project_root).parts)
        for relative in previous_inputs:
            previous_path = (root / relative).resolve()
            if (not previous_path.is_file() and
                    (previous_path.is_relative_to(library_root) or
                     previous_path.is_relative_to(project_root))):
                missing_candidates.add(previous_path)
    paths.extend(sorted(dependencies))
    for candidate in missing_candidates:
        if not candidate.is_file() and str(candidate.relative_to(root)) in previous_inputs:
            paths.append(candidate)
    if metadata.get('motion_source') is not None:
        paths.append(library_root / 'motion.py')
    for dependency in metadata.get('dependencies', []):
        relative = PurePosixPath(dependency)
        dependency_path = (project_root / Path(*relative.parts)).resolve()
        if not dependency_path.is_relative_to(project_root):
            raise ValueError('Ruta dependency fuera del proyecto: ' + dependency)
        paths.append(dependency_path)
    target = metadata.get('target')
    if target:
        paths.append(root / 'config' / 'targets' / (name(target) + '.json'))
    unique_paths = {path.resolve() for path in paths}
    return {str(path.relative_to(root)): (file_hash(path) if path.is_file() else 'missing')
            for path in sorted(unique_paths) if path.is_relative_to(root)}

def project_style(project):
    path = ROOT / 'projects' / name(project) / 'style.json'
    if not path.is_file():
        return None
    style = json.loads(path.read_text())
    if not isinstance(style, dict) or not isinstance(style.get('id'), str) or not style['id']:
        raise ValueError('style.json debe definir un id de texto no vacío')
    if 'palette' in style and not isinstance(style['palette'], dict):
        raise ValueError('palette en style.json debe ser un objeto')
    return style

def initialize_project(project, style_file=None):
    """Crea un proyecto local independiente con perfil artístico editable."""
    project = name(project)
    directory = ROOT / 'projects' / project
    if directory.exists():
        raise FileExistsError('El proyecto ya existe; no se sobrescribirá: ' + str(directory))
    if style_file:
        source = Path(style_file).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError('No existe el perfil artístico: ' + str(source))
        style = json.loads(source.read_text())
    else:
        style = json.loads((ROOT / 'config' / 'styles' / 'generic.json').read_text())
    if (not isinstance(style, dict) or not isinstance(style.get('id'), str) or
            not style['id'].strip() or not isinstance(style.get('palette'), dict) or
            not style['palette']):
        raise ValueError('El perfil artístico debe incluir id y una paleta no vacía')
    if any(not isinstance(key, str) or not key or not isinstance(color, str) or
           not re.fullmatch(r'#[0-9A-Fa-f]{6}', color)
           for key, color in style['palette'].items()):
        raise ValueError('Cada color de la paleta debe tener una clave y formato #RRGGBB')
    serialized_style = json.dumps(style, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    directory.mkdir(parents=True)
    (directory / 'assets').mkdir()
    (directory / 'references').mkdir()
    (directory / 'scenes').mkdir()
    (directory / 'designs').mkdir()
    (directory / 'style.json').write_text(serialized_style)
    palette = ', '.join('`{}` {}'.format(key, value)
                        for key, value in style['palette'].items())
    (directory / 'STYLE.md').write_text(
        '# Dirección artística\n\n'
        '**{}** (`{}`)\n\n{}\n\n'
        'Paleta: {}.\n\n'
        'Edita `style.json` para definir lenguaje de formas, materiales, escala, '
        'iluminación y límites de rendimiento.\n'.format(
            style.get('name', project), style['id'],
            style.get('description', 'Perfil inicial editable.'), palette))
    return directory, style

DESIGN_DETAIL_LEVELS = {'blockout', 'low', 'medium', 'high'}
DESIGN_STRATEGIES = {'reuse', 'procedural', 'freeform', 'hybrid', 'neural-reference'}

def normalize_search_text(value):
    """Case- and accent-insensitive text while keeping Spanish ñ distinct from n."""
    text = str(value).casefold().replace('ñ', '\ue000')
    text = ''.join(character for character in unicodedata.normalize('NFKD', text)
                   if not unicodedata.combining(character))
    return text.replace('\ue000', 'ñ')

def validate_design_brief(data):
    """Validate the structured design Codex prepares before Blender work begins."""
    if not isinstance(data, dict):
        raise ValueError('El brief debe ser un objeto JSON')
    required = ('request', 'category', 'purpose', 'dimensions_m', 'silhouette',
                'components', 'materials', 'detail_level', 'target', 'strategy',
                'functional_requirements', 'acceptance_criteria')
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError('Faltan campos requeridos del brief: ' + ', '.join(missing))
    validate_schema(data, 'design.schema.json', 'brief de diseño')
    for key in ('request', 'category', 'purpose', 'silhouette'):
        if not isinstance(data[key], str) or not data[key].strip():
            raise ValueError(key + ' debe contener texto no vacío')
    dimensions = data['dimensions_m']
    if (not isinstance(dimensions, list) or len(dimensions) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or value <= 0 for value in dimensions)):
        raise ValueError('dimensions_m debe contener tres dimensiones positivas y finitas')
    dimension_tolerance = data.get('dimension_tolerance', 0.05)
    if (isinstance(dimension_tolerance, bool) or
            not isinstance(dimension_tolerance, (int, float)) or
            not math.isfinite(dimension_tolerance) or not 0 <= dimension_tolerance <= 0.5):
        raise ValueError('dimension_tolerance debe estar entre 0 y 0.5')
    components = data['components']
    if (not isinstance(components, list) or not components or
            any(not isinstance(item, dict) or not isinstance(item.get('id'), str) or
                not item['id'].strip() or not isinstance(item.get('role'), str) or
                not item['role'].strip() for item in components)):
        raise ValueError('components debe contener objetos con id y role')
    if len({item['id'] for item in components}) != len(components):
        raise ValueError('components no puede repetir id')
    for component in components:
        if not re.fullmatch(r'[a-z0-9]+(?:[_-][a-z0-9]+)*', component['id']):
            raise ValueError('components.id debe ser un identificador estable en minúsculas: ' +
                             component['id'])
    component_ids = {item['id'] for item in components}
    dependency_graph = {item['id']: item.get('depends_on', []) for item in components}
    for component in components:
        identifier = component['id']
        if not isinstance(component.get('required', True), bool):
            raise ValueError('{}.required debe ser booleano'.format(identifier))
        dependencies = component.get('depends_on', [])
        if (not isinstance(dependencies, list) or
                any(not isinstance(value, str) or not value for value in dependencies) or
                len(set(dependencies)) != len(dependencies)):
            raise ValueError('{}.depends_on debe ser una lista de IDs únicos'.format(identifier))
        if identifier in component.get('depends_on', []):
            raise ValueError('Un componente no puede depender de sí mismo: ' + identifier)
        missing_dependencies = set(component.get('depends_on', [])) - component_ids
        if missing_dependencies:
            raise ValueError('Dependencias de {} no declaradas: {}'.format(
                identifier, ', '.join(sorted(missing_dependencies))))
        transform = component.get('transform', {})
        if not isinstance(transform, dict):
            raise ValueError('{}.transform debe ser un objeto'.format(identifier))
        for tolerance, expected in (
                ('position_tolerance_m', 'position_m'),
                ('rotation_tolerance_degrees', 'rotation_euler_degrees'),
                ('scale_tolerance_ratio', 'scale')):
            if tolerance in transform and expected not in transform:
                raise ValueError('{}.transform.{} requiere {}'.format(
                    identifier, tolerance, expected))
            if tolerance in transform:
                value = transform[tolerance]
                maximum = 180 if tolerance == 'rotation_tolerance_degrees' else (
                    1 if tolerance == 'scale_tolerance_ratio' else None)
                if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or value < 0 or
                        (maximum is not None and value > maximum)):
                    raise ValueError('{}.transform.{} fuera de rango'.format(
                        identifier, tolerance))
        for field in ('position_m', 'rotation_euler_degrees', 'scale'):
            values = transform.get(field, [])
            if field in transform and (not isinstance(values, list) or len(values) != 3):
                raise ValueError('{}.transform.{} debe tener tres componentes'.format(
                    identifier, field))
            if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                   not math.isfinite(value) or (field == 'scale' and value <= 0)
                   for value in values):
                raise ValueError('{}.transform.{} debe contener números finitos{}'.format(
                    identifier, field, ' positivos' if field == 'scale' else ''))
    dependency_state = {}

    def visit_dependency(identifier):
        state = dependency_state.get(identifier, 0)
        if state == 1:
            raise ValueError('Ciclo en dependencias de componentes: ' + identifier)
        if state == 2:
            return
        dependency_state[identifier] = 1
        for dependency in dependency_graph[identifier]:
            visit_dependency(dependency)
        dependency_state[identifier] = 2

    for identifier in component_ids:
        visit_dependency(identifier)
    relation_keys = set()
    for relation in data.get('relations', []):
        if not isinstance(relation, dict):
            raise ValueError('Cada relation debe ser un objeto')
        relation_type = relation.get('type')
        allowed_relation_types = {'attach', 'follow_deformation', 'align', 'contact',
                                  'symmetry', 'separation', 'support', 'containment',
                                  'hinge', 'slide', 'rotate', 'socket'}
        if relation_type not in allowed_relation_types:
            raise ValueError('Tipo de relation no soportado: ' + str(relation_type))
        if not isinstance(relation.get('from'), str) or not isinstance(relation.get('to'), str):
            raise ValueError('relations requiere endpoints de texto')
        required_relation = relation.get('required', False)
        if not isinstance(required_relation, bool):
            raise ValueError('relations.required debe ser booleano')
        relation_key = (relation.get('type'), relation.get('from'), relation.get('to'))
        if relation_key in relation_keys:
            raise ValueError('relations no puede repetir tipo y endpoints: {} -> {}'.format(
                relation.get('from'), relation.get('to')))
        relation_keys.add(relation_key)
        if relation.get('from') == relation.get('to'):
            raise ValueError('Una relación no puede conectar un endpoint consigo mismo: ' +
                             str(relation.get('from')))
        for endpoint in ('from', 'to'):
            reference = relation[endpoint]
            if not re.fullmatch(
                    r'[a-z0-9]+(?:[_-][a-z0-9]+)*(?:\.[a-z0-9]+(?:[_-][a-z0-9]+)*)*',
                    reference):
                raise ValueError('relations.{} debe ser component_id o una ruta estable component_id.socket: {}'.format(
                    endpoint, reference))
            component_id = reference.split('.', 1)[0]
            if component_id not in component_ids:
                raise ValueError('relations.{} refiere componente ausente: {}'.format(
                    endpoint, reference))
        tolerance = relation.get('tolerance_m')
        if (tolerance is not None and
                (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or
                 not math.isfinite(tolerance) or tolerance < 0)):
            raise ValueError('relations.tolerance_m debe ser finito y no negativo')
        parameters = relation.get('parameters', {})
        if not isinstance(parameters, dict):
            raise ValueError('relations.parameters debe ser un objeto')
        for field in ('anchor_from', 'anchor_to'):
            if field in parameters and (not isinstance(parameters[field], str) or
                                        not parameters[field].strip()):
                raise ValueError('relations.parameters.{} debe ser texto no vacío'.format(field))
        if ('anchor_from' in parameters) != ('anchor_to' in parameters):
            raise ValueError('relations.parameters requiere anchor_from y anchor_to juntos')
        has_anchors = 'anchor_from' in parameters
        anchor_options = {'anchor_from', 'anchor_to', 'position_tolerance',
                          'orientation_tolerance_degrees'}
        if anchor_options.intersection(parameters) and relation_type not in (
                'attach', 'align', 'socket', 'hinge', 'slide', 'rotate'):
            raise ValueError('Los parámetros de anclaje no aplican a ' + relation_type)
        if (anchor_options.intersection(parameters) - {'anchor_from', 'anchor_to'} and
                not has_anchors):
            raise ValueError('Las tolerancias requieren anchor_from y anchor_to')
        deformation_options = {'min_displacement', 'max_vertices'}
        if deformation_options.intersection(parameters) and relation['type'] != 'follow_deformation':
            raise ValueError('min_displacement y max_vertices solo aplican a follow_deformation')
        position_tolerance = parameters.get('position_tolerance', 0.001)
        if (isinstance(position_tolerance, bool) or
                not isinstance(position_tolerance, (int, float)) or
                not math.isfinite(position_tolerance) or position_tolerance < 0):
            raise ValueError('relations.parameters.position_tolerance debe ser finita y no negativa')
        orientation_tolerance = parameters.get('orientation_tolerance_degrees', 1.0)
        if (isinstance(orientation_tolerance, bool) or
                not isinstance(orientation_tolerance, (int, float)) or
                not math.isfinite(orientation_tolerance) or
                not 0 <= orientation_tolerance <= 180):
            raise ValueError('relations.parameters.orientation_tolerance_degrees debe estar entre 0 y 180')
        if relation_type in ('attach', 'align', 'socket') and relation.get('required', False) and not has_anchors:
            raise ValueError('{} requerida debe declarar anchor_from y anchor_to'.format(relation_type))
        if relation_type in ('hinge', 'slide', 'rotate'):
            axis = parameters.get('axis')
            if axis is not None and (not isinstance(axis, list) or len(axis) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in axis) or
                    math.sqrt(sum(value * value for value in axis)) <= 1e-12):
                raise ValueError('relations.parameters.axis debe ser un vector 3D finito no nulo')
            for field in ('min_motion', 'max_motion'):
                value = parameters.get(field)
                if value is not None and (isinstance(value, bool) or
                        not isinstance(value, (int, float)) or not math.isfinite(value)):
                    raise ValueError('relations.parameters.{} debe ser finito'.format(field))
            if ('min_motion' in parameters and 'max_motion' in parameters and
                    parameters['min_motion'] > parameters['max_motion']):
                raise ValueError('relations.parameters.min_motion no puede exceder max_motion')
        frames = parameters.get('frames')
        if frames is not None and relation['type'] not in ('attach', 'align', 'follow_deformation'):
            raise ValueError('relations.parameters.frames solo aplica a attach, align o follow_deformation')
        if frames is not None and relation['type'] == 'attach' and not has_anchors:
            raise ValueError('relations.parameters.frames en attach requiere los dos anclajes')
        if (relation['type'] == 'follow_deformation' and required_relation and
                frames is None):
            raise ValueError('follow_deformation requerida debe declarar parameters.frames')
        if (relation['type'] in ('attach', 'align') and required_relation and
                not has_anchors):
            raise ValueError('{} requerida debe declarar anchor_from y anchor_to'.format(
                relation['type']))
        if relation['type'] == 'attach' and required_relation and frames is None:
            raise ValueError('attach requerida debe declarar parameters.frames')
        if frames is not None and (
                not isinstance(frames, list) or len(frames) < 2 or len(frames) > 101 or
                any(isinstance(frame, bool) or not isinstance(frame, int) for frame in frames) or
                len(set(frames)) != len(frames)):
            raise ValueError('relations.parameters.frames requiere 2–101 frames enteros únicos')
        min_displacement = parameters.get('min_displacement', 1e-4)
        if (isinstance(min_displacement, bool) or
                not isinstance(min_displacement, (int, float)) or
                not math.isfinite(min_displacement) or min_displacement <= 0):
            raise ValueError('relations.parameters.min_displacement debe ser positivo y finito')
        max_vertices = parameters.get('max_vertices', 1024)
        if (isinstance(max_vertices, bool) or not isinstance(max_vertices, int) or
                not 1 <= max_vertices <= 4096):
            raise ValueError('relations.parameters.max_vertices debe estar entre 1 y 4096')
    materials = data['materials']
    if (not isinstance(materials, list) or not materials or
            any(not isinstance(item, dict) or not isinstance(item.get('role'), str) or
                not item['role'].strip() or not isinstance(item.get('description'), str) or
                not item['description'].strip() for item in materials)):
        raise ValueError('materials debe contener objetos con role y description')
    if not isinstance(data['detail_level'], str) or data['detail_level'] not in DESIGN_DETAIL_LEVELS:
        raise ValueError('detail_level debe ser uno de: ' + ', '.join(sorted(DESIGN_DETAIL_LEVELS)))
    if data['target'] is not None and (not isinstance(data['target'], str) or
                                       not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', data['target'])):
        raise ValueError('target debe ser un id válido o null')
    if not isinstance(data['strategy'], str) or data['strategy'] not in DESIGN_STRATEGIES:
        raise ValueError('strategy debe ser uno de: ' + ', '.join(sorted(DESIGN_STRATEGIES)))
    for field in ('functional_requirements', 'acceptance_criteria'):
        values = data[field]
        if (not isinstance(values, list) or not values or
                any(not isinstance(value, str) or not value.strip() for value in values)):
            raise ValueError(field + ' debe contener textos no vacíos')
    return data

def design_plan_snapshot(design_id, brief):
    """Stable plan payload exposed to source.py from a validated design brief."""
    return {
        'schema_version': brief.get('schema_version', 1),
        'id': design_id,
        'category': brief['category'],
        'purpose': brief['purpose'],
        'dimensions_m': brief['dimensions_m'],
        'dimension_tolerance': brief.get('dimension_tolerance', 0.05),
        'silhouette': brief['silhouette'],
        'strategy': brief['strategy'],
        'detail_level': brief['detail_level'],
        'components': brief['components'],
        'relations': brief.get('relations', []),
        'materials': brief['materials'],
        'style': brief.get('style', {}),
        'target': brief['target'],
        'functional_requirements': brief['functional_requirements'],
        'acceptance_criteria': brief['acceptance_criteria'],
    }

def design_recommendations(brief, entries, limit=5):
    """Rank registered generators as hints; never auto-select one."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError('limit debe ser un entero no negativo')
    if limit == 0:
        return []
    stopwords = {'para', 'como', 'con', 'sin', 'del', 'las', 'los', 'una', 'uno',
                 'por', 'que', 'and', 'the', 'for', 'with', 'from', 'optional',
                 'procedural', 'stylized', 'module', 'modular', 'editable',
                 'visual', 'independiente', 'independientes', 'component',
                 'components', 'parts', 'partes', 'cuatro', 'four'}
    tokenize = lambda text: {word for word in re.findall(r'[a-z0-9ñ]+', normalize_search_text(text))
                             if len(word) >= 4 and word not in stopwords}
    terms = tokenize(' '.join((brief['request'],
                 brief['purpose'], brief['silhouette'],
                 ' '.join(item['id'] + ' ' + item['role'] for item in brief['components']),
                 ' '.join(item['role'] + ' ' + item['description'] for item in brief['materials']),
                 ' '.join(brief['functional_requirements']),
                 ' '.join(brief['acceptance_criteria']))))
    ranked = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get('kind') != 'generator':
            continue
        category_match = entry.get('category') == brief['category']
        fields = [entry.get(key, '') for key in ('id', 'name', 'description')]
        fields.extend(entry.get('tags', []) if isinstance(entry.get('tags'), list) else [])
        entry_terms = tokenize(' '.join(item for item in fields if isinstance(item, str)))
        overlap = terms & entry_terms
        dimension_fit = dimension_fit_percent(entry, brief['dimensions_m'])
        if not ((category_match and overlap) or len(overlap) >= 4 or
                (len(overlap) >= 2 and dimension_fit is not None and dimension_fit <= 25)):
            continue
        dimension_bonus = (2 if dimension_fit is not None and dimension_fit <= 10 else
                           1 if dimension_fit is not None and dimension_fit <= 25 else 0)
        score = 2 * len(overlap) + (2 if category_match else 0) + dimension_bonus
        ranked.append((score, category_match, dimension_fit, entry.get('id', ''),
                       entry, overlap))
    ranked.sort(key=lambda item: (-item[0], not item[1],
                                  item[2] is None,
                                  item[2] if item[2] is not None else math.inf,
                                  item[3]))
    return [{'id': entry['id'], 'name': entry.get('name'),
             'category': entry.get('category'), 'symbol': entry.get('symbol'),
             'score': score, 'category_match': category_match,
             'matched_terms': sorted(overlap),
             'dimension_fit_percent': round(dimension_fit, 2) if dimension_fit is not None else None}
            for score, category_match, dimension_fit, _identifier, entry, overlap in ranked[:limit]]

def prepare_design(project, asset, file_path, force=False):
    project = name(project)
    asset = name(asset)
    source = Path(file_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError('No existe el brief: ' + str(source))
    brief = validate_design_brief(json.loads(source.read_text()))
    target_profile = None
    if brief['target'] is not None:
        target_path = ROOT / 'config' / 'targets' / (name(brief['target']) + '.json')
        if not target_path.is_file():
            raise ValueError('Destino no configurado: ' + brief['target'])
        raw_target = json.loads(target_path.read_text())
        budgets = raw_target.get('budgets', {})
        category_budget = budgets.get(brief['category'], budgets.get('default', {}))
        target_profile = {'id': raw_target.get('id', brief['target']),
                          'unit_scale_m': raw_target.get('unit_scale_m'),
                          'dimensions_unit': raw_target.get('dimensions_unit'),
                          'budget_basis': raw_target.get('budget_basis'),
                          'budget_category': brief['category'],
                          'budget': category_budget}
    project_dir = ROOT / 'projects' / project
    style = project_style(project)
    if style is None:
        raise ValueError('El proyecto no tiene style.json; inicialízalo primero')
    entries = json.loads((ROOT / 'library' / 'index.json').read_text())
    if not isinstance(entries, list):
        raise ValueError('El índice de biblioteca debe ser una lista')
    directory = project_dir / 'designs'
    directory.mkdir(exist_ok=True)
    output = directory / (asset + '.json')
    if output.exists() and not force:
        raise FileExistsError('El brief ya existe; usa --force para reemplazarlo')
    result = dict(brief)
    result.update({'schema_version': 1, 'id': asset, 'project': project,
                   'style': {'id': style['id'], 'palette': style.get('palette', {})},
                   'target_profile': target_profile,
                   'generator_candidates': design_recommendations(brief, entries),
                   'status': 'design-ready'})
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    return output, result

@lru_cache(maxsize=8)
def schema_validator(filename, schema_digest):
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise RuntimeError('Falta jsonschema; instala las dependencias con python3 -m pip install -r requirements.txt') from exc
    schema_path = ROOT / 'schemas' / filename
    schema = json.loads(schema_path.read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)

def validate_schema(instance, filename, label):
    schema_path = ROOT / 'schemas' / filename
    validator = schema_validator(filename, file_hash(schema_path))
    errors = list(validator.iter_errors(instance))
    if errors:
        error = min(errors, key=lambda item: tuple(str(part) for part in item.absolute_path))
        location = '.'.join(str(part) for part in error.absolute_path) or '$'
        raise ValueError('{} no cumple {} en {}: {}'.format(label, filename, location, error.message))

def validate_baked_texture_binding(object_record, map_record, packaged_map,
                                  expected_filename, expected_slot):
    """Cross-check the atlas UV set against the texture binding in the GLB."""
    if not isinstance(object_record, dict):
        raise RuntimeError('Registro de atlas inválido para ' + str(expected_filename))
    if not isinstance(map_record, dict):
        raise RuntimeError('Registro de mapa inválido para ' + str(expected_filename))
    uv_index = object_record.get('uv_texcoord_index')
    binding = map_record.get('glb_binding')
    if (isinstance(uv_index, bool) or not isinstance(uv_index, int) or uv_index < 0 or
            map_record.get('file') != expected_filename or not isinstance(packaged_map, dict) or
            map_record.get('sha256') != packaged_map.get('sha256') or
            not isinstance(binding, dict) or binding.get('texcoord') != uv_index or
            binding.get('slot') != expected_slot or
            binding.get('channel') != map_record.get('gltf_channel')):
        raise RuntimeError('Mapa baked no coincide con UV/GLB/inventario: {} / {}'.format(
            object_record.get('object'), expected_filename))

def validate_animation_verification(animation):
    """Reject upload records whose channel counts contradict inspection status."""
    verification = animation.get('verification') if isinstance(animation, dict) else None
    if not isinstance(verification, dict):
        raise RuntimeError('Registro de animación sin verificación estructurada')
    bindings = verification.get('bindings')
    if (not isinstance(bindings, list) or verification.get('binding_count') != len(bindings) or
            isinstance(verification.get('binding_count'), bool) or
            not isinstance(verification.get('verified_binding_count'), int) or
            isinstance(verification.get('verified_binding_count'), bool)):
        raise RuntimeError('Conteo de bindings de animación contradictorio')
    verified_statuses = {'verified_in_glb', 'verified_in_fbx_round_trip'}
    verified_count = sum(isinstance(binding, dict) and
                         binding.get('round_trip_status') in verified_statuses
                         for binding in bindings)
    if verification['verified_binding_count'] != verified_count:
        raise RuntimeError('El conteo de bindings verificados no coincide con sus estados')
    if animation.get('format') == 'glb':
        if (animation.get('channels') != len(bindings) or
                verification.get('round_trip_status') != 'verified_in_glb' or
                verified_count != len(bindings) or
                any(binding.get('round_trip_status') != 'verified_in_glb'
                    for binding in bindings if isinstance(binding, dict))):
            raise RuntimeError('La verificación GLB no conserva todos sus canales inspeccionados')
        time_range = animation.get('time_range_seconds')
        time_origin = animation.get('time_origin_seconds')
        duration = animation.get('duration_seconds')
        if (not isinstance(time_range, list) or len(time_range) != 2 or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) for value in time_range) or
                isinstance(time_origin, bool) or not isinstance(time_origin, (int, float)) or
                not math.isfinite(time_origin) or
                abs(time_origin - time_range[0]) > 1e-6 or
                isinstance(duration, bool) or not isinstance(duration, (int, float)) or
                not math.isfinite(duration) or abs(duration - (time_range[1] - time_range[0])) > 1e-5):
            raise RuntimeError('El rango de tiempo GLB contradice su origen o duración')
    elif animation.get('format') == 'fbx':
        expected = ('pass' if bindings and verified_count == len(bindings) else 'partial')
        if verification.get('round_trip_status') != expected:
            raise RuntimeError('El estado FBX no coincide con sus bindings reimportados')
    else:
        raise RuntimeError('Formato de animación sin política de verificación')

def write_scaffold_records(directory, metadata, derived_from=None):
    """Guarda procedencia sin inferir fuentes, atribución o licencia."""
    current = metadata.get('provenance')
    if not isinstance(current, dict):
        current = {}
    record = None
    previous_changelog = None
    source_directory = directory.parent / derived_from if derived_from else None
    if source_directory is not None:
        provenance_path = source_directory / 'provenance.json'
        changelog_path = source_directory / 'CHANGELOG.md'
        if provenance_path.is_file():
            candidate = json.loads(provenance_path.read_text())
            if isinstance(candidate, dict):
                record = candidate
        if changelog_path.is_file():
            previous_changelog = changelog_path.read_text()
    if record is None:
        record = {'schema_version': 1,
                  'origin': current.get('origin', 'unspecified'),
                  'license': current.get('license'),
                  'sources': current.get('sources', []),
                  'attribution': current.get('attribution'),
                  'notes': current.get('notes',
                                       ['Completar fuentes y atribuciones antes de aprobar o distribuir.'])}
    record['derived_from'] = derived_from
    (directory / 'provenance.json').write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n')
    if derived_from:
        entry = '- Variante derivada de `{}` con semilla `{}`.\n'.format(
            derived_from, metadata.get('seed'))
        changelog = previous_changelog or '# Changelog\n\n'
        changelog = changelog.rstrip() + '\n' + entry
    else:
        entry = '- Scaffold creado; todavía no se registra generación ni revisión.\n'
        changelog = ('# Changelog\n\nCambios registrados manualmente para este asset.\n\n'
                     '## Unreleased\n\n' + entry)
    (directory / 'CHANGELOG.md').write_text(changelog)

def library_entry(identifier, allowed_kinds=('generator', 'utility')):
    index_path = ROOT / 'library' / 'index.json'
    entries = json.loads(index_path.read_text())
    if not isinstance(entries, list):
        raise ValueError('El índice de biblioteca debe ser una lista')
    matches = [entry for entry in entries if isinstance(entry, dict) and
               identifier in (entry.get('id'), entry.get('symbol'))]
    if len(matches) != 1:
        raise ValueError('Entrada no encontrada o ambigua en library/index.json: ' + identifier)
    entry = matches[0]
    indexed_path = entry.get('path')
    if not isinstance(indexed_path, str) or not indexed_path:
        raise ValueError('La entrada del generador requiere una ruta local')
    relative = PurePosixPath(indexed_path)
    library_root = (ROOT / 'library' / 'blender').resolve()
    source_path = (ROOT / Path(*relative.parts)).resolve()
    if (entry.get('kind') not in allowed_kinds or relative.is_absolute() or
            any(part in ('', '.', '..') for part in relative.parts) or
            not source_path.is_relative_to(library_root) or not source_path.is_file() or
            not re.fullmatch(r'[A-Za-z_]\w*', source_path.stem)):
        raise ValueError('La entrada no declara un callable Blender local seguro: ' + identifier)
    return entry, source_path.stem

def library_callable(identifier, allowed_kinds=('generator',)):
    entry, module = library_entry(identifier, allowed_kinds=allowed_kinds)
    symbol = entry.get('symbol')
    if not isinstance(symbol, str) or not re.fullmatch(r'[A-Za-z_]\w*', symbol):
        raise ValueError('La entrada no declara un único símbolo Blender seguro: ' + identifier)
    return entry, module, symbol

def library_generator(identifier):
    return library_callable(identifier, allowed_kinds=('generator',))

def describe_generator(identifier):
    entry, module = library_entry(identifier, allowed_kinds=('generator', 'utility'))
    source_path = ROOT / 'library' / 'blender' / (module + '.py')
    tree = ast.parse(source_path.read_text())

    if entry['kind'] == 'generator':
        symbols = [entry.get('symbol')]
    else:
        symbols = entry.get('symbols')
        if symbols is None:
            legacy_symbols = entry.get('symbol')
            symbols = legacy_symbols.split(',') if isinstance(legacy_symbols, str) else None
        if (not isinstance(symbols, list) or not symbols or
                any(not isinstance(symbol, str) or
                    not re.fullmatch(r'[A-Za-z_]\w*', symbol) for symbol in symbols) or
                len(set(symbols)) != len(symbols)):
            raise ValueError('La utilidad no declara symbols seguros en library/index.json: ' + identifier)

    def value(node):
        if node is None:
            return None
        try:
            return ast.literal_eval(node)
        except (ValueError, TypeError):
            return ast.unparse(node)

    def describe_symbol(symbol):
        function = next((node for node in tree.body
                         if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                         and node.name == symbol), None)
        if function is None:
            raise ValueError('No se encontró la función registrada: ' + symbol)
        args = function.args
        positional = list(args.posonlyargs) + list(args.args)
        positional_defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
        parameters = []
        for index, (argument, default_node) in enumerate(zip(positional, positional_defaults)):
            parameters.append({'name': argument.arg,
                               'kind': 'positional_only' if index < len(args.posonlyargs) else 'positional_or_keyword',
                               'required': default_node is None,
                               'default': value(default_node),
                               'annotation': ast.unparse(argument.annotation) if argument.annotation else None})
        for argument, default_node in zip(args.kwonlyargs, args.kw_defaults):
            parameters.append({'name': argument.arg, 'kind': 'keyword_only',
                               'required': default_node is None, 'default': value(default_node),
                               'annotation': ast.unparse(argument.annotation) if argument.annotation else None})
        if args.vararg:
            parameters.append({'name': args.vararg.arg, 'kind': 'variadic_positional',
                               'required': False, 'default': None,
                               'annotation': ast.unparse(args.vararg.annotation) if args.vararg.annotation else None})
        if args.kwarg:
            parameters.append({'name': args.kwarg.arg, 'kind': 'variadic_keyword',
                               'required': False, 'default': None,
                               'annotation': ast.unparse(args.kwarg.annotation) if args.kwarg.annotation else None})
        return {'symbol': symbol, 'parameters': parameters,
                'docstring': ast.get_docstring(function)}

    described = [describe_symbol(symbol) for symbol in symbols]
    result = {'id': entry['id'], 'module': module,
              'description': entry.get('description', '')}
    if len(described) == 1:
        result.update(described[0])
    else:
        result['callables'] = described
    return result

def generated_source(module, symbol):
    return '''"""Fuente editable generada desde la biblioteca local; amplíala para diseños propios."""
import bpy
import bmesh
import json
from importlib import import_module
from inspect import Parameter, signature

_generator = getattr(import_module(__MODULE__), __SYMBOL__)
_signature = signature(_generator)
_kwargs = dict(PARAMETERS)
if 'name' in _signature.parameters:
    _kwargs.setdefault('name', METADATA['id'])
if 'seed' in _signature.parameters:
    _kwargs.setdefault('seed', SEED)
if ('material' in _signature.parameters and _kwargs.get('material') is None and
        isinstance(MATERIALS, dict) and MATERIALS):
    _palette_key = 'wood' if 'wood' in STYLE.get('palette', {}) else next(iter(STYLE.get('palette', {})), None)
    _kwargs['material'] = next((value for value in MATERIALS.values()
                                if isinstance(value, bpy.types.Material) and
                                value.get('palette_key') == _palette_key),
                               next(iter(MATERIALS.values())))
if 'palette' in _signature.parameters and 'STYLE' in globals():
    _kwargs.setdefault('palette', STYLE.get('palette', {}))
_unknown = set(_kwargs) - set(_signature.parameters)
if _unknown and not any(p.kind == Parameter.VAR_KEYWORD for p in _signature.parameters.values()):
    raise ValueError('Parámetros desconocidos para el generador: ' + ', '.join(sorted(_unknown)))
_missing = [p.name for p in _signature.parameters.values()
            if p.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD,
                          Parameter.KEYWORD_ONLY)
            and p.default is Parameter.empty and p.name not in _kwargs]
if _missing:
    raise ValueError('Faltan parámetros obligatorios del generador: ' + ', '.join(_missing))
if any(p.kind == Parameter.POSITIONAL_ONLY for p in _signature.parameters.values()):
    raise ValueError('El generador requiere argumentos posicionales; amplía source.py manualmente')
_GENERATOR_RESULT = _generator(**_kwargs)
if (isinstance(_GENERATOR_RESULT, tuple) and len(_GENERATOR_RESULT) == 2 and
        isinstance(_GENERATOR_RESULT[0], bpy.types.Object) and
        isinstance(_GENERATOR_RESULT[1], (list, tuple))):
    _root, _components = _GENERATOR_RESULT
    if isinstance(DESIGN_PLAN, dict):
        _semantic_groups = {
            'head': {'head', 'neck', 'muzzle', 'nose', 'eye', 'ear'},
            'legs': {'leg', 'paw'},
            'tail': {'tail', 'tail_base', 'tail_mid', 'tail_tip'},
        }
        _new_anchors = []
        for _design_component in DESIGN_PLAN.get('components', []):
            _component_id = _design_component.get('id') if isinstance(_design_component, dict) else None
            if not isinstance(_component_id, str) or not _component_id:
                continue
            _accepted_tags = _semantic_groups.get(_component_id, {_component_id})
            _group = [obj for obj in _components
                      if isinstance(obj, bpy.types.Object) and
                      obj.get('component') in _accepted_tags]
            if not _group:
                if (_root.type == 'EMPTY' and
                        _component_id in {'shell', 'assembly', 'root', 'structure', 'building'}):
                    _root['design_component_id'] = _component_id
                continue
            _anchor_name = '{}__design_component__{}'.format(_root.name, _component_id)
            if bpy.data.objects.get(_anchor_name) is not None:
                raise ValueError('Ya existe el Empty semántico ' + _anchor_name)
            _anchor = bpy.data.objects.new(_anchor_name, None)
            bpy.context.collection.objects.link(_anchor)
            _anchor.parent = _root
            bpy.context.view_layer.update()
            _anchor.matrix_world = _root.matrix_world.copy()
            _anchor['design_component_id'] = _component_id
            for _member in _group:
                _world = _member.matrix_world.copy()
                _member.parent = _anchor
                _member.matrix_world = _world
            _new_anchors.append(_anchor)
        _components.extend(_new_anchors)
    _objects = [_root] + [obj for obj in _components
                          if isinstance(obj, bpy.types.Object) and obj != _root]
    _rows = [{'id': _root.name, 'role': 'root'}]
    for _obj in _objects[1:]:
        _row = {'id': _obj.name}
        if _obj.parent in _objects:
            _row['parent'] = _obj.parent.name
        if _obj.type == 'MESH':
            _bm = bmesh.new()
            try:
                _bm.from_mesh(_obj.data)
                if (_bm.faces and all(edge.is_manifold for edge in _bm.edges) and
                        _bm.calc_volume(signed=True) > 1e-12):
                    _row['topology_validation'] = {'surface_policy': 'solid'}
            finally:
                _bm.free()
        _rows.append(_row)
    bpy.context.scene['asset_generated_parts'] = json.dumps(_rows)
'''.replace('__MODULE__', repr(module)).replace('__SYMBOL__', repr(symbol))

def create_generated_asset(project, asset, generator_id, parameters, seed=0,
                           category=None, target=None, design_id=None):
    name(project)
    name(asset)
    if not isinstance(parameters, dict):
        raise ValueError('parameters debe ser un objeto JSON')
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed debe ser un entero')
    try:
        json.dumps(parameters, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError('parameters debe contener solo valores JSON finitos') from exc
    if 'seed' in parameters:
        raise ValueError('Pasa la semilla con --seed, no dentro de --parameters')
    if 'name' in parameters:
        raise ValueError('El nombre del objeto se deriva del asset; elimina name de --parameters')
    entry, module, symbol = library_generator(generator_id)
    directory = asset_dir(project, asset)
    style = project_style(project)
    resolved_category = category or entry.get('category', 'unspecified')
    if not isinstance(resolved_category, str) or not resolved_category:
        raise ValueError('category debe ser texto no vacío')
    if directory.exists():
        raise FileExistsError('Ya existe el asset; no se sobrescribirá: ' + str(directory))
    design_reference = None
    dependencies = []
    if design_id is not None:
        design_id = name(design_id)
        design_path = ROOT / 'projects' / project / 'designs' / (design_id + '.json')
        if not design_path.is_file():
            raise FileNotFoundError('No existe el brief del proyecto: ' + str(design_path))
        design_data = json.loads(design_path.read_text())
        validate_design_brief(design_data)
        if design_data.get('status') != 'design-ready' or design_data.get('project') != project:
            raise ValueError('El brief no está validado para este proyecto')
        if category is not None and category != design_data['category']:
            raise ValueError('category contradice la categoría del brief')
        if target is not None and target != design_data['target']:
            raise ValueError('target contradice el destino del brief')
        category = design_data['category']
        target = design_data['target']
        resolved_category = category
        design_reference = 'designs/' + design_id + '.json'
        dependencies.append(design_reference)
    registry_provenance = entry.get('provenance', {})
    metadata = {'id': asset, 'project': project, 'category': resolved_category,
                'description': entry.get('description', ''), 'strategy': 'reusable_generator',
                'dimensions_m': None, 'seed': seed, 'parameters': parameters,
                'parts': [], 'tags': entry.get('tags', []),
                'style': style.get('id') if style else None, 'approval': 'draft',
                'provenance': {'origin': 'project',
                               'license': registry_provenance.get('license'),
                               'sources': [{'name': entry['id'], 'role': 'local generator',
                                            'license': registry_provenance.get('license')}],
                               'attribution': None,
                               'notes': ['source.py conserva la llamada editable al generador registrado.']}}
    if design_reference:
        metadata['design_reference'] = design_reference
        metadata['design_id'] = design_id
        metadata['design_dimensions_m'] = design_data['dimensions_m']
        metadata['dimensions_m'] = design_data['dimensions_m']
        metadata['dimension_tolerance'] = design_data.get('dimension_tolerance', 0.05)
        metadata['require_dimensions_match'] = True
        metadata['design_plan'] = design_plan_snapshot(design_id, design_data)
        metadata['dependencies'] = dependencies
    preflight_generated_asset(project, asset, module, symbol, metadata, style, target)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'asset.json').write_text(json.dumps(metadata, ensure_ascii=False,
                                                     indent=2, allow_nan=False) + '\n')
    if target:
        apply_target(directory, target)
    (directory / 'source.py').write_text(generated_source(module, symbol))
    write_scaffold_records(directory, metadata)
    check_metadata(directory)
    return directory, entry

def preflight_generated_asset(project, asset, module, symbol, metadata, style, target):
    """Build/validate en proyecto temporal para rechazar parámetros antes del scaffold real."""
    projects = ROOT / 'projects'
    projects.mkdir(exist_ok=True)
    os.environ['STUDIO_QUIET'] = '1'
    with tempfile.TemporaryDirectory(prefix='generate-preflight-', dir=str(projects)) as temp_root:
        scratch = Path(temp_root) / 'generate-preflight'
        scratch.mkdir()
        if style is not None:
            (scratch / 'style.json').write_text(json.dumps(style, ensure_ascii=False, indent=2) + '\n')
        directory = scratch / 'assets' / asset
        directory.mkdir(parents=True)
        scratch_metadata = dict(metadata, project='generate-preflight')
        (directory / 'asset.json').write_text(json.dumps(
            scratch_metadata, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        if target:
            apply_target(directory, target)
        (directory / 'source.py').write_text(generated_source(module, symbol))
        write_scaffold_records(directory, scratch_metadata)
        try:
            for dependency in scratch_metadata.get('dependencies', []):
                relative = PurePosixPath(dependency)
                original = ROOT / 'projects' / project / Path(*relative.parts)
                copied = scratch / Path(*relative.parts)
                if not original.is_file():
                    raise FileNotFoundError('Falta dependencia de diseño: ' + str(original))
                copied.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, copied)
                if dependency == scratch_metadata.get('design_reference'):
                    scratch_brief = json.loads(copied.read_text())
                    scratch_brief['project'] = 'generate-preflight'
                    copied.write_text(json.dumps(scratch_brief, ensure_ascii=False,
                                                 indent=2, allow_nan=False) + '\n')
            check_metadata(directory)
            build(directory)
            execute_operation(directory, 'validate')
            report = json.loads((directory / 'validation.json').read_text())
            if report.get('status') != 'pass':
                raise RuntimeError('Validación temporal fallida: ' +
                                   json.dumps(report.get('errors', [])))
        except (OSError, RuntimeError, ValueError) as exc:
            logs = directory / 'logs'
            failing_log = next((logs / filename for filename in
                                ('validate.log', 'build.log')
                                if (logs / filename).is_file()), None)
            detail = ''
            if failing_log:
                lines = failing_log.read_text(errors='replace').splitlines()
                detail = '\n' + '\n'.join(lines[-24:])
            raise RuntimeError('Preflight del generador falló: {}{}'.format(exc, detail)) from exc

def blender_identity():
    path = Path(blender()).resolve()
    stat = path.stat()
    return {'path': str(path), 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns}

def write_state(directory, state):
    path = directory / 'pipeline-state.json'
    temporary = directory / '.pipeline-state.tmp'
    temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n')
    temporary.replace(path)

def target_profile(target, category=None):
    if target is None:
        return None
    target = name(target)
    path = ROOT / 'config' / 'targets' / (target + '.json')
    profile = json.loads(path.read_text())
    if not isinstance(profile, dict) or profile.get('id') != target:
        raise ValueError('Perfil de destino inválido: ' + target)
    allowed = ('unit_scale_m', 'export_scale', 'max_triangles', 'max_vertices',
               'max_texture_decoded_bytes', 'max_objects',
               'max_mesh_parts', 'max_bones',
               'max_roblox_lights', 'max_roblox_effects', 'max_neon_parts',
               'max_triangles_per_mesh',
               'fbx_apply_scale', 'fbx_bake_animation', 'fbx_path_mode',
               'fbx_embed_textures', 'fbx_axis_forward', 'fbx_axis_up')
    result = {key: profile.get(key) for key in allowed}
    budgets = profile.get('budgets', {})
    if budgets:
        if not isinstance(budgets, dict):
            raise ValueError('budgets debe ser un objeto')
        # Subprofiles are optional and inherit the selected category preset.
        category_key, separator, subprofile = str(category or '').partition(':')
        if separator:
            category = category_key
        else:
            subprofile = None
        default_budgets = budgets.get('default', {})
        selected_category_budgets = budgets.get(category, {})
        if not isinstance(default_budgets, dict) or not isinstance(selected_category_budgets, dict):
            raise ValueError('Presupuesto de categoría inválido: ' + str(category))
        category_budgets = dict(default_budgets)
        category_budgets.update(selected_category_budgets)
        if subprofile:
            profile_budgets = profile.get('subprofiles', {})
            if not isinstance(profile_budgets, dict) or subprofile not in profile_budgets:
                raise ValueError('Subperfil inválido: ' + subprofile)
            selected = profile_budgets[subprofile]
            if not isinstance(selected, dict):
                raise ValueError('Subperfil inválido: ' + subprofile)
            category_budgets.update(selected)
        for key in ('max_triangles', 'max_vertices', 'max_texture_decoded_bytes', 'max_objects', 'max_mesh_parts', 'max_bones',
                    'max_roblox_lights', 'max_roblox_effects', 'max_neon_parts',
                    'max_triangles_per_mesh'):
            if key in category_budgets:
                result[key] = category_budgets[key]
    return result

def apply_target(directory, target, force=False):
    path = directory / 'asset.json'
    metadata = json.loads(path.read_text())
    profile_path = ROOT / 'config' / 'targets' / (name(target) + '.json')
    profile_hash = file_hash(profile_path)
    previous_target = metadata.get('target')
    previous_category = metadata.get('category')
    previous_subprofile = metadata.get('subprofile')
    previous_key = ('{}:{}'.format(previous_category, previous_subprofile)
                    if previous_category and previous_subprofile else previous_category)
    previous_profile = target_profile(previous_target, previous_key) if previous_target else None
    previous_values = metadata.get('target_profile_values')
    previous_hash = metadata.get('target_profile_sha256')
    category = metadata.get('category')
    subprofile = metadata.get('subprofile')
    selected_profile_key = ('{}:{}'.format(category, subprofile)
                            if category and subprofile else category)
    profile = target_profile(target, selected_profile_key)
    if previous_target and previous_profile and not isinstance(previous_values, dict):
        # Migración de assets antiguos, que no registraban los valores del preset.
        previous_values = {key: metadata[key] for key, value in previous_profile.items() if value is not None and key in metadata}
    conflicts = []
    budget_keys = {'max_triangles', 'max_vertices', 'max_texture_decoded_bytes', 'max_objects',
                   'max_mesh_parts', 'max_bones', 'max_roblox_lights',
                   'max_roblox_effects', 'max_neon_parts', 'max_triangles_per_mesh'}
    stored_profile_key = metadata.get('target_profile_key')
    if isinstance(previous_values, dict):
        conflicts = [key for key, applied in previous_values.items()
                     if key in metadata and metadata[key] != applied]
    reason = metadata.get('budget_override_reason')
    has_override_reason = isinstance(reason, str) and len(reason.strip()) >= 12
    preserve_budget_overrides = {}
    changed_budget_overrides = {}
    if previous_target == target == 'roblox' and isinstance(previous_values, dict):
        changed_budget_overrides = {
            key: metadata[key] for key in budget_keys
            if key in previous_values and key in metadata and
            metadata[key] != previous_values[key]}
        if changed_budget_overrides and not force:
            if has_override_reason:
                preserve_budget_overrides = dict(changed_budget_overrides)
                conflicts = [key for key in conflicts if key not in budget_keys]
            else:
                conflicts = sorted(set(conflicts).union(changed_budget_overrides))
    if conflicts and not force:
        raise ValueError('Conflicto con valores manuales del perfil {}: {}. Repite con --force-target para reemplazarlos.'.format(previous_target, ', '.join(conflicts)))
    if previous_profile:
        for key in previous_profile:
            metadata.pop(key, None)
    metadata['target'] = target
    for key, value in profile.items():
        if value is None:
            metadata.pop(key, None)
        else:
            metadata[key] = value
    metadata.update(preserve_budget_overrides)
    metadata['target_profile_values'] = {key: value for key, value in profile.items() if value is not None}
    metadata['target_profile_sha256'] = profile_hash
    metadata['target_profile_key'] = selected_profile_key
    if (previous_target == target == 'roblox' and previous_hash and
            (previous_hash != profile_hash or previous_key != selected_profile_key)):
        history = metadata.get('target_profile_history', [])
        if not isinstance(history, list):
            history = []
        history.append({
            'from_sha256': previous_hash,
            'to_sha256': profile_hash,
            'from_profile_key': previous_key,
            'to_profile_key': selected_profile_key,
            'preserved_budget_overrides': sorted(preserve_budget_overrides),
            'reset_budget_overrides': sorted(
                set(changed_budget_overrides) - set(preserve_budget_overrides)),
            'override_reason': reason if preserve_budget_overrides else None,
            'applied_utc': datetime.now(timezone.utc).isoformat(),
        })
        metadata['target_profile_history'] = history[-20:]
    metadata['target_budget_basis'] = ('project_starter_presets_not_platform_limits'
                                       if target == 'roblox' and profile.get('max_triangles') else 'custom_or_unlimited')
    if force or not preserve_budget_overrides:
        metadata.pop('budget_override_reason', None)
    serialized = json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    descriptor, temporary_name = tempfile.mkstemp(
        prefix='.asset.json.target-', suffix='.tmp', dir=str(directory))
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as temporary_file:
            temporary_file.write(serialized)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.close(descriptor)
        except OSError:
            pass
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise

def apply_requested_target(directory, target, force=False):
    if target is not None:
        check_metadata(directory, allow_unjustified_budget_override=force,
                       allow_profile_refresh=True)
        apply_target(directory, target, force=force)

def check_metadata(directory, allow_unjustified_budget_override=False,
                   allow_profile_refresh=False):
    """Valida JSON Schema y las invariantes semánticas operativas del asset."""
    data = json.loads((directory / 'asset.json').read_text())
    if not isinstance(data, dict):
        raise ValueError('asset.json debe contener un objeto')
    validate_schema(data, 'asset.schema.json', 'asset.json')
    motion_source = data.get('motion_source')
    if motion_source is not None:
        import importlib.util
        if not isinstance(motion_source, dict) or set(motion_source) != {'path', 'sha256'}:
            raise ValueError('motion_source requiere path y sha256')
        relative = motion_source['path']
        if not isinstance(relative, str) or not relative or relative not in data.get('dependencies', []):
            raise ValueError('motion_source debe estar declarado en dependencies')
        project_root = directory.parent.parent.resolve()
        source_path = (project_root / relative).resolve()
        if not source_path.is_relative_to(project_root) or not source_path.is_file():
            raise ValueError('motion_source debe estar dentro del proyecto')
        if file_hash(source_path) != motion_source['sha256']:
            raise ValueError('MotionSpec cambió; vuelve a ejecutar animate')
        spec = json.loads(source_path.read_text())
        validate_schema(spec, 'motion.schema.json', 'MotionSpec')
        module_spec = importlib.util.spec_from_file_location('assetgenerator_motion', ROOT / 'library/blender/motion.py')
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        # Motion compilers use tuples internally for vectors and key pairs,
        # while asset.json necessarily contains JSON arrays. Compare the
        # serialized contract shape so a valid round-trip does not appear stale.
        compiled_mechanism = json.loads(json.dumps(
            module.compile_mechanism(spec, spec.get('axes')), allow_nan=False))
        compiled_preview = json.loads(json.dumps(
            module.compile_blender_preview(spec), allow_nan=False))
        if (spec.get('asset') != data.get('id') or
                compiled_mechanism != data.get('mechanism_motion') or
                compiled_preview != data.get('motion_preview')):
            raise ValueError('MotionSpec y mechanism_motion no coinciden; vuelve a ejecutar animate')
    gltf_animation_mode = data.get('gltf_animation_mode', 'ACTIONS')
    if gltf_animation_mode not in ('ACTIONS', 'NLA_TRACKS', 'SCENE'):
        raise ValueError('gltf_animation_mode debe ser ACTIONS, NLA_TRACKS o SCENE')
    rig_mode = data.get('rig_mode')
    if rig_mode in ('skinned', 'hybrid') and not data.get('skinning_check'):
        raise ValueError('rig_mode {} requiere skinning_check'.format(rig_mode))
    if rig_mode in ('rigid', 'hybrid') and not data.get('roblox_joints'):
        raise ValueError('rig_mode {} requiere roblox_joints explícitos'.format(rig_mode))
    if rig_mode in ('rigid', 'hybrid'):
        motion = data.get('motion_check')
        if not isinstance(motion, dict):
            raise ValueError('rig_mode {} requiere motion_check de articulaciones'.format(rig_mode))
        has_linear_excursion = motion.get('expected_motion', 0) > 0
        has_angular_excursion = motion.get('expected_rotation', 0) > 0
        if not (has_linear_excursion or has_angular_excursion):
            raise ValueError('motion_check de un rig articulado requiere expected_motion o expected_rotation > 0')
        if motion.get('require_all_joints_move') is not True:
            raise ValueError('motion_check de un rig articulado requiere require_all_joints_move=true')
        checked_joints = set(motion.get('joints', []))
        motor_joints = [joint for joint in data.get('roblox_joints', [])
                        if joint.get('class') == 'Motor6D']
        missing_animation_nodes = [joint['id'] for joint in motor_joints
                                   if not joint.get('animation_node')]
        if missing_animation_nodes:
            raise ValueError('Cada Motor6D de rig_mode rigid/hybrid requiere animation_node: ' +
                             ', '.join(sorted(missing_animation_nodes)))
        animated_nodes = {joint['animation_node'] for joint in motor_joints}
        unchecked_endpoints = sorted(animated_nodes - checked_joints)
        if unchecked_endpoints:
            raise ValueError('motion_check.joints debe cubrir todos los animation_node Motor6D: ' +
                             ', '.join(unchecked_endpoints))
        required_channels = data.get('glb_required_channels', [])
        animated_channel_nodes = {item['node'] for item in required_channels
                                  if item['path'] in ('translation', 'rotation', 'scale')}
        undeclared_channels = sorted(animated_nodes - animated_channel_nodes)
        if undeclared_channels:
            raise ValueError('glb_required_channels debe incluir un canal transform de cada animation_node Motor6D: ' +
                             ', '.join(undeclared_channels))
    if data.get('target') == 'roblox' and not allow_unjustified_budget_override:
        if (not isinstance(data.get('target_profile_values'), dict) or
                not isinstance(data.get('target_profile_sha256'), str)):
            if not allow_profile_refresh:
                raise ValueError('Este asset Roblox no registra la versión y valores del preset; '
                                 'reaplícalo con `quality --target roblox` antes de validarlo')
        current_profile_hash = file_hash(ROOT / 'config' / 'targets' / 'roblox.json')
        stored_profile_hash = data.get('target_profile_sha256')
        if stored_profile_hash != current_profile_hash and not allow_profile_refresh:
            raise ValueError('El perfil Roblox cambió desde que se aplicó a este asset; '
                             'reaplícalo con `quality --target roblox` y revisa los presupuestos resultantes')
        if stored_profile_hash == current_profile_hash and isinstance(data.get('target_profile_values'), dict):
            category = data.get('category')
            subprofile = data.get('subprofile')
            profile_key = ('{}:{}'.format(category, subprofile)
                           if category and subprofile else category)
            baseline = target_profile('roblox', profile_key)
            applied_values = data['target_profile_values']
            budget_keys = ('max_triangles', 'max_vertices', 'max_texture_decoded_bytes', 'max_objects',
                           'max_mesh_parts', 'max_bones', 'max_roblox_lights',
                           'max_roblox_effects', 'max_neon_parts', 'max_triangles_per_mesh')
            snapshot_matches_profile = all(
                applied_values.get(key) == baseline[key]
                for key in budget_keys if baseline.get(key) is not None)
            stored_profile_key = data.get('target_profile_key')
            profile_key_changed = (stored_profile_key is not None and
                                   stored_profile_key != profile_key)
            if (profile_key_changed or not snapshot_matches_profile) and not allow_profile_refresh:
                raise ValueError('Cambió la categoría/subperfil del preset Roblox; reaplícalo con '
                                 '`quality --target roblox` antes de validar el asset')
            overrides = ([key for key in budget_keys
                          if key in baseline and baseline[key] is not None and
                          data.get(key) != baseline[key]] if snapshot_matches_profile else [])
            reason = data.get('budget_override_reason')
            if overrides and (not isinstance(reason, str) or len(reason.strip()) < 12):
                raise ValueError('Overrides de presupuesto Roblox requieren budget_override_reason '
                                 '(al menos 12 caracteres): ' + ', '.join(overrides))
    if not isinstance(data.get('lighting_preview', False), bool):
        raise ValueError('lighting_preview debe ser booleano')
    dependencies = data.get('dependencies', [])
    if not isinstance(dependencies, list):
        raise ValueError('dependencies debe ser una lista de rutas relativas al proyecto')
    project_root = directory.parent.parent.resolve()
    for dependency in dependencies:
        if (not isinstance(dependency, str) or not dependency or '\\' in dependency or
                '\x00' in dependency):
            raise ValueError('Cada dependency debe ser una ruta POSIX relativa al proyecto')
        relative = PurePosixPath(dependency)
        if relative.is_absolute() or any(part in ('', '.', '..') for part in relative.parts):
            raise ValueError('Ruta dependency insegura: ' + dependency)
        resolved = (project_root / Path(*relative.parts)).resolve()
        if not resolved.is_relative_to(project_root):
            raise ValueError('Ruta dependency fuera del proyecto: ' + dependency)
        if not resolved.is_file():
            raise ValueError('No existe dependency: ' + dependency)
    scene_instances = data.get('scene_instances', [])
    if not isinstance(scene_instances, list):
        raise ValueError('scene_instances debe ser una lista')
    instance_ids = set()
    instance_parents = {}
    for index, instance in enumerate(scene_instances):
        if not isinstance(instance, dict):
            raise ValueError('scene_instances[{}] debe ser un objeto'.format(index))
        identifier, asset_id = instance.get('id'), instance.get('asset')
        if not isinstance(identifier, str) or not identifier or identifier in instance_ids:
            raise ValueError('scene_instances requiere IDs no vacíos y únicos')
        instance_ids.add(identifier)
        if not isinstance(asset_id, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', asset_id):
            raise ValueError('scene_instances[{}].asset debe ser un ID slug'.format(index))
        expected_dependency = 'assets/{}/model.blend'.format(asset_id)
        if expected_dependency not in dependencies:
            raise ValueError('scene_instance {} debe declarar dependency {}'.format(
                identifier, expected_dependency))
        parent_id = instance.get('parent_instance')
        if parent_id is not None and (not isinstance(parent_id, str) or not parent_id):
            raise ValueError('scene_instance {}.parent_instance debe ser texto no vacío'.format(
                identifier))
        instance_parents[identifier] = parent_id
    for identifier, parent_id in instance_parents.items():
        if parent_id is not None and parent_id not in instance_parents:
            raise ValueError('scene_instance {} apunta a parent_instance inexistente {}'.format(
                identifier, parent_id))
    parent_states = {}

    def visit_instance_parent(identifier):
        state = parent_states.get(identifier, 0)
        if state == 1:
            raise ValueError('Ciclo en parent_instance de scene_instances: ' + identifier)
        if state == 2:
            return
        parent_states[identifier] = 1
        parent_id = instance_parents[identifier]
        if parent_id is not None:
            visit_instance_parent(parent_id)
        parent_states[identifier] = 2

    for identifier in instance_parents:
        visit_instance_parent(identifier)
    scene_blocks = data.get('scene_blocks', [])
    if not isinstance(scene_blocks, list):
        raise ValueError('scene_blocks debe ser una lista')
    block_ids = set()
    if scene_blocks:
        style_path = project_root / 'style.json'
        if not style_path.is_file():
            raise ValueError('scene_blocks requiere style.json del proyecto')
        style_data = json.loads(style_path.read_text())
        palette_keys = set(style_data.get('palette', {}))
        for index, block in enumerate(scene_blocks):
            if not isinstance(block, dict):
                raise ValueError('scene_blocks[{}] debe ser un objeto'.format(index))
            identifier = block.get('id')
            if not isinstance(identifier, str) or not identifier or identifier in block_ids:
                raise ValueError('scene_blocks requiere IDs no vacíos y únicos')
            block_ids.add(identifier)
            if block.get('material') not in palette_keys:
                raise ValueError('scene_block {} usa una clave fuera de la paleta: {}'.format(
                    identifier, block.get('material')))
            variants = block.get('material_variants', [block.get('material')])
            if (not isinstance(variants, list) or not variants or
                    any(key not in palette_keys for key in variants)):
                raise ValueError('scene_block {} tiene material_variants fuera de la paleta'.format(identifier))
            weights = block.get('material_variant_weights', [1.0] * len(variants))
            if (not isinstance(weights, list) or len(weights) != len(variants) or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or value < 0 for value in weights) or
                    sum(weights) <= 0):
                raise ValueError('scene_block {} tiene material_variant_weights inválidos'.format(identifier))
            if block.get('geometry', 'cuboid') == 'faceted_rock':
                for field, minimum, maximum in (
                        ('facet_spacing_m', 0, None), ('facet_depth_m', 0, None),
                        ('facet_edge_jitter', 0, 0.45)):
                    value = block.get(field)
                    if value is None:
                        continue
                    if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                            not math.isfinite(value) or value < minimum or
                            (maximum is not None and value > maximum) or
                            (field == 'facet_spacing_m' and value == 0)):
                        raise ValueError('scene_block {}.{} fuera de rango'.format(identifier, field))
                seed = block.get('seed', 0)
                if isinstance(seed, bool) or not isinstance(seed, int):
                    raise ValueError('scene_block {}.seed debe ser entero'.format(identifier))
    design_reference = data.get('design_reference')
    design_plan = data.get('design_plan')
    if design_reference is not None or design_plan is not None:
        if (not isinstance(design_reference, str) or not design_reference or
                design_reference not in dependencies):
            raise ValueError('design_reference debe existir y estar incluido en dependencies')
        design_path = (project_root / Path(*PurePosixPath(design_reference).parts)).resolve()
        if not design_path.is_relative_to(project_root) or not design_path.is_file():
            raise ValueError('design_reference debe resolver a un archivo dentro del proyecto')
        if design_plan is not None:
            brief = json.loads(design_path.read_text())
            validate_design_brief(brief)
            if brief.get('project') != data.get('project'):
                raise ValueError('El brief de diseño pertenece a otro proyecto')
            expected_plan = design_plan_snapshot(design_path.stem, brief)
            legacy_plan = dict(expected_plan)
            legacy_plan.pop('detail_level', None)
            if design_plan not in (expected_plan, legacy_plan):
                raise ValueError('design_plan no coincide con el brief referenciado')
            if (data.get('design_id') != design_path.stem or
                    data.get('category') != brief['category'] or
                    data.get('target') != brief['target'] or
                    data.get('dimensions_m') != brief['dimensions_m'] or
                    data.get('dimension_tolerance') != brief.get('dimension_tolerance', 0.05) or
                    data.get('require_dimensions_match') is not True):
                raise ValueError('asset.json no conserva categoría, destino y dimensiones del design_plan')
    provenance_path = directory / 'provenance.json'
    if provenance_path.is_file():
        validate_schema(json.loads(provenance_path.read_text()),
                        'provenance.schema.json', 'provenance.json')
    for field, expected in (('id', directory.name), ('project', directory.parent.parent.name)):
        if data.get(field) != expected:
            raise ValueError('{} debe coincidir con el directorio: {}'.format(field, expected))
    seed = data.get('seed', 0)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed debe ser un entero')
    if not isinstance(data.get('parameters', {}), dict):
        raise ValueError('parameters debe ser un objeto')
    ratios = data.get('lod_ratios')
    if ratios is not None:
        if (not isinstance(ratios, list) or not 1 <= len(ratios) <= 3 or
                any(isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or
                    not math.isfinite(ratio) or not 0 < ratio < 1 for ratio in ratios)):
            raise ValueError('lod_ratios debe contener entre 1 y 3 ratios finitos entre 0 y 1')
        if any(first <= second for first, second in zip(ratios, ratios[1:])):
            raise ValueError('lod_ratios debe estar estrictamente en orden descendente')
        if data.get('rig_mode') in ('skinned', 'rigid', 'hybrid') and not data.get('lod_deformation_check'):
            raise ValueError('LOD de un rig requiere lod_deformation_check con frames y tolerancia')
    dims = data.get('dimensions_m')
    if dims is not None and (not isinstance(dims, list) or len(dims) != 3 or
            any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in dims)):
        raise ValueError('dimensions_m debe contener tres números positivos y finitos')
    dimensions_scale = data.get('dimensions_scale')
    if dimensions_scale is not None:
        parameter = dimensions_scale['parameter']
        reference = dimensions_scale['reference_value']
        value = data.get('parameters', {}).get(parameter)
        if (dims is None or isinstance(reference, bool) or
                not isinstance(reference, (int, float)) or not math.isfinite(reference) or
                reference <= 0 or isinstance(value, bool) or
                not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0):
            raise ValueError('dimensions_scale requiere dimensions_m y parameters.{} y reference_value positivos'.format(
                parameter))
    motion_check = data.get('motion_check', {})
    for contact in motion_check.get('contacts', []):
        point_scale = contact.get('surface_point_scale')
        if point_scale is not None:
            parameter = point_scale['parameter']
            reference = point_scale['reference_value']
            value = data.get('parameters', {}).get(parameter)
            if (isinstance(reference, bool) or not isinstance(reference, (int, float)) or
                    not math.isfinite(reference) or reference <= 0 or
                    isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) or value <= 0):
                raise ValueError('motion_check contact surface_point_scale requiere parameters.{} y reference_value positivos'.format(
                    parameter))
    if data.get('fbx_apply_scale', 'FBX_SCALE_NONE') not in ('FBX_SCALE_NONE', 'FBX_SCALE_UNITS', 'FBX_SCALE_CUSTOM', 'FBX_SCALE_ALL'):
        raise ValueError('fbx_apply_scale no es un valor válido de Blender')
    if not isinstance(data.get('fbx_bake_animation', False), bool):
        raise ValueError('fbx_bake_animation debe ser booleano')
    clips = data.get('fbx_clips', [])
    rest_pose_frame = data.get('rest_pose_frame', 1)
    if (isinstance(rest_pose_frame, bool) or not isinstance(rest_pose_frame, int) or
            not -100000 <= rest_pose_frame <= 100000):
        raise ValueError('rest_pose_frame debe ser un frame entero entre -100000 y 100000')
    clip_names = [clip['name'] for clip in clips]
    if len(clip_names) != len(set(clip_names)):
        raise ValueError('fbx_clips contiene nombres duplicados')
    if any(clip['end'] <= clip['start'] or clip['end'] - clip['start'] > 10000 for clip in clips):
        raise ValueError('Cada clip FBX requiere un rango creciente de hasta 10000 frames')
    parameters = data.get('parameters', {})
    for clip in clips:
        scale = clip.get('root_motion_delta_scale')
        if scale is not None:
            parameter = scale['parameter']
            reference = scale['reference_value']
            value = parameters.get(parameter)
            if (isinstance(reference, bool) or not isinstance(reference, (int, float)) or
                    not math.isfinite(reference) or reference <= 0 or
                    isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) or value <= 0):
                raise ValueError('fbx_clips.{}.root_motion_delta_scale requiere parameters.{} y reference_value positivos'.format(
                    clip['name'], parameter))
    if data.get('fbx_path_mode', 'AUTO') not in ('AUTO', 'ABSOLUTE', 'RELATIVE', 'MATCH', 'STRIP', 'COPY'):
        raise ValueError('fbx_path_mode no es válido')
    if not isinstance(data.get('fbx_embed_textures', False), bool):
        raise ValueError('fbx_embed_textures debe ser booleano')
    if data.get('fbx_embed_textures', False) and data.get('fbx_path_mode', 'AUTO') != 'COPY':
        raise ValueError('fbx_embed_textures requiere fbx_path_mode=COPY')
    axes = ('X', 'Y', 'Z', '-X', '-Y', '-Z')
    forward = data.get('fbx_axis_forward', '-Z')
    up = data.get('fbx_axis_up', 'Y')
    if forward not in axes or up not in axes or forward[-1] == up[-1]:
        raise ValueError('fbx_axis_forward y fbx_axis_up deben ser ejes ortogonales válidos')
    for key in ('unit_scale_m', 'export_scale'):
        scale = data.get(key, 1.0)
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(scale) or scale <= 0:
            raise ValueError('{} debe ser un número positivo y finito'.format(key))
    for key in ('max_triangles', 'max_vertices', 'max_texture_decoded_bytes',
                'max_objects', 'max_mesh_parts', 'max_bones'):
        budget = data.get(key)
        if budget is not None and (isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0):
            raise ValueError('{} debe ser un entero positivo'.format(key))
    for key in ('max_roblox_lights', 'max_roblox_effects', 'max_neon_parts'):
        budget = data.get(key)
        if budget is not None and (isinstance(budget, bool) or not isinstance(budget, int) or budget < 0):
            raise ValueError('{} debe ser un entero no negativo'.format(key))
    tags = data.get('tags', [])
    if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag for tag in tags):
        raise ValueError('tags debe ser una lista de textos no vacíos')
    parts = data.get('parts', [])
    if not isinstance(parts, list):
        raise ValueError('parts debe ser una lista')
    seen = set()
    parents = {}
    for part in parts:
        if not isinstance(part, dict) or not isinstance(part.get('id'), str) or not part['id']:
            raise ValueError('Cada componente requiere un id no vacío')
        if part['id'] in seen:
            raise ValueError('Componente duplicado: ' + part['id'])
        seen.add(part['id'])
        if 'parent' in part and (not isinstance(part['parent'], str) or not part['parent']):
            raise ValueError('parent debe ser texto no vacío')
        parents[part['id']] = part.get('parent')
        for field in ('role', 'attachment', 'joint', 'pivot', 'strategy', 'root_container'):
            if field in part and (not isinstance(part[field], str) or not part[field]):
                raise ValueError('{}.{} debe ser texto no vacío'.format(part['id'], field))
        if 'root_container' in part and (
                part.get('role') != 'root' or 'parent' in part):
            raise ValueError('{}.root_container sólo se permite en un root y sustituye parent'.format(
                part['id']))
        capabilities = part.get('capabilities', [])
        if (not isinstance(capabilities, list) or
                any(not isinstance(value, str) or not value for value in capabilities) or
                len(capabilities) != len(set(capabilities))):
            raise ValueError('{}.capabilities debe contener textos únicos no vacíos'.format(part['id']))
        topology_policy = part.get('topology_validation', {})
        if topology_policy:
            surface_policy = topology_policy.get('surface_policy')
            if ('closed' in topology_policy and surface_policy is not None and
                    topology_policy['closed'] != (surface_policy == 'solid')):
                raise ValueError('{}.topology_validation.closed contradice surface_policy'.format(
                    part['id']))
        connection_check = part.get('connection_validation')
        if connection_check is not None:
            if not isinstance(connection_check, dict):
                raise ValueError('{}.connection_validation debe ser un objeto'.format(part['id']))
            for key in ('anchor', 'target'):
                value = connection_check.get(key)
                if not isinstance(value, str) or not value:
                    raise ValueError('{}.connection_validation.{} debe ser texto no vacío'.format(part['id'], key))
            for key, default, maximum in (
                    ('position_tolerance', 0.001, None),
                    ('orientation_tolerance_degrees', 1.0, 180.0)):
                value = connection_check.get(key, default)
                if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or value < 0 or
                        (maximum is not None and value > maximum)):
                    raise ValueError('{}.connection_validation.{} está fuera de rango'.format(part['id'], key))
        pivot_check = part.get('pivot_validation')
        if pivot_check is not None:
            if 'pivot' not in part or not isinstance(pivot_check, dict):
                raise ValueError('{}.pivot_validation requiere pivot y debe ser un objeto'.format(part['id']))
            if not any(key in pivot_check for key in ('position_local', 'axis_local')):
                raise ValueError('{}.pivot_validation requiere position_local o axis_local'.format(part['id']))
            for key in ('position_local', 'axis_local'):
                if key in pivot_check:
                    vector = pivot_check[key]
                    if (not isinstance(vector, list) or len(vector) != 3 or
                            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                                not math.isfinite(value) for value in vector)):
                        raise ValueError('{}.pivot_validation.{} debe tener tres números finitos'.format(part['id'], key))
                    if key == 'axis_local' and math.sqrt(sum(value * value for value in vector)) <= 1e-12:
                        raise ValueError('{}.pivot_validation.axis_local no puede ser cero'.format(part['id']))
            for key, default, maximum in (('position_tolerance', 0.001, None),
                                          ('axis_tolerance_degrees', 1.0, 180.0)):
                value = pivot_check.get(key, default)
                if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or value < 0 or
                        (maximum is not None and value > maximum)):
                    raise ValueError('{}.pivot_validation.{} está fuera de rango'.format(part['id'], key))
    for identifier in parents:
        visited = set()
        current = identifier
        while current in parents and parents[current] is not None:
            if current in visited:
                raise ValueError('Ciclo en scene graph: ' + identifier)
            visited.add(current)
            current = parents[current]
    animation = data.get('animation_check')
    if animation is not None:
        if not isinstance(animation, dict):
            raise ValueError('animation_check debe ser un objeto')
        start, end = animation.get('start'), animation.get('end')
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end)) or start >= end:
            raise ValueError('animation_check requiere start < end')
        samples = animation.get('samples', 9)
        if isinstance(samples, bool) or not isinstance(samples, int) or not 2 <= samples <= 101:
            raise ValueError('animation_check.samples debe estar entre 2 y 101')
        for key in ('position_tolerance', 'angle_tolerance', 'scale_tolerance', 'min_rotation', 'min_translation'):
            value = animation.get(key, 0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError('animation_check.{} debe ser finito y no negativo'.format(key))
    deformation = data.get('deformation_check')
    if deformation is not None:
        if not isinstance(deformation, dict):
            raise ValueError('deformation_check debe ser un objeto')
        start, end = deformation.get('start'), deformation.get('end')
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end)) or start >= end:
            raise ValueError('deformation_check requiere start < end')
        samples = deformation.get('samples', 9)
        if isinstance(samples, bool) or not isinstance(samples, int) or not 2 <= samples <= 101:
            raise ValueError('deformation_check.samples debe estar entre 2 y 101')
        for key in ('tolerance', 'min_displacement'):
            value = deformation.get(key, 0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError('deformation_check.{} debe ser finito y no negativo'.format(key))
    constraints = data.get('constraints', [])
    if not isinstance(constraints, list) or any(not isinstance(item, str) or not item for item in constraints):
        raise ValueError('constraints debe ser una lista de textos no vacíos')
    exclusions = data.get('collision_exclusions', [])
    if not isinstance(exclusions, list):
        raise ValueError('collision_exclusions debe ser una lista de pares de objetos')
    seen_exclusions = set()
    for pair in exclusions:
        if (not isinstance(pair, list) or len(pair) != 2 or
                any(not isinstance(item, str) or not item for item in pair) or
                pair[0] == pair[1]):
            raise ValueError('Cada collision_exclusion requiere dos nombres de objeto distintos')
        key = frozenset(pair)
        if key in seen_exclusions:
            raise ValueError('collision_exclusions contiene un par duplicado')
        seen_exclusions.add(key)
    collision_meshes = data.get('collision_meshes', [])
    if (not isinstance(collision_meshes, list) or
            any(not isinstance(item, str) or not item.strip() for item in collision_meshes) or
            len(collision_meshes) != len(set(collision_meshes))):
        raise ValueError('collision_meshes debe ser una lista de nombres únicos no vacíos')
    roblox_joints = data.get('roblox_joints', [])
    if roblox_joints and data.get('target') != 'roblox':
        raise ValueError('roblox_joints requiere target roblox')
    attachment_by_id = {}
    for attachment in data.get('attachments', []):
        identifier = attachment['id']
        if identifier in attachment_by_id:
            raise ValueError('attachments contiene ids duplicados: ' + identifier)
        attachment_by_id[identifier] = attachment
        has_position = 'position_studs' in attachment
        has_rotation = 'rotation_quaternion_xyzw' in attachment
        if has_position != has_rotation:
            raise ValueError('Attachment requiere position_studs y rotation_quaternion_xyzw juntos: ' + identifier)
        source_anchor = attachment.get('blender_anchor')
        if source_anchor is not None and (
                not isinstance(source_anchor, str) or not source_anchor.strip()):
            raise ValueError('blender_anchor debe ser un nombre Blender no vacío: ' + identifier)
        blender_frame = attachment.get('blender_frame')
        if blender_frame is not None and (
                isinstance(blender_frame, bool) or not isinstance(blender_frame, int)):
            raise ValueError('blender_frame debe ser entero: ' + identifier)
        if blender_frame is not None and source_anchor is None:
            raise ValueError('blender_frame requiere blender_anchor: ' + identifier)
        if source_anchor is not None and has_position:
            raise ValueError('Elige frames explícitos o blender_anchor, no ambos: ' + identifier)
        for field in ('position_studs', 'rotation_quaternion_xyzw'):
            values = attachment.get(field)
            if values is not None and any(not math.isfinite(value) for value in values):
                raise ValueError('Attachment contiene valores no finitos: {}.{}'.format(identifier, field))
        if has_rotation and math.sqrt(sum(value * value for value in attachment['rotation_quaternion_xyzw'])) < 1e-8:
            raise ValueError('Quaternion de attachment no puede ser cero: ' + identifier)
    joint_ids = set()
    motor_animation_nodes = set()
    joint_part_pairs = set()
    for joint in roblox_joints:
        if joint['id'] in joint_ids:
            raise ValueError('roblox_joints contiene ids duplicados: ' + joint['id'])
        joint_ids.add(joint['id'])
        if joint['part0'] == joint['part1']:
            raise ValueError('roblox_joints requiere dos partes distintas: ' + joint['id'])
        part_pair = frozenset((joint['part0'], joint['part1']))
        if part_pair in joint_part_pairs:
            raise ValueError('roblox_joints conecta el mismo par de partes más de una vez: ' + joint['id'])
        joint_part_pairs.add(part_pair)
        animation_node = joint.get('animation_node')
        if animation_node is not None and (
                not isinstance(animation_node, str) or not animation_node.strip()):
            raise ValueError('animation_node debe ser texto no vacío: ' + joint['id'])
        if joint['class'] == 'Motor6D' and animation_node is not None:
            if animation_node in motor_animation_nodes:
                raise ValueError('Motor6D comparte animation_node duplicado: ' + animation_node)
            motor_animation_nodes.add(animation_node)
        if joint['class'] == 'Motor6D':
            for endpoint_field, attachment_field in (('part0', 'attachment0'),
                                                     ('part1', 'attachment1')):
                logical_attachment = attachment_by_id.get(joint[attachment_field])
                if logical_attachment is None or logical_attachment['node'] != joint[endpoint_field]:
                    raise ValueError('Motor6D {} requiere un attachment declarado bajo {}'.format(
                        joint['id'], joint[endpoint_field]))
                has_explicit_frame = ('position_studs' in logical_attachment and
                                       'rotation_quaternion_xyzw' in logical_attachment)
                has_blender_source = bool(logical_attachment.get('blender_anchor'))
                if not (has_explicit_frame or has_blender_source):
                    raise ValueError('Motor6D {} requiere frame local explícito o blender_anchor para {}'.format(
                        joint['id'], joint[attachment_field]))
    for clip in clips:
        active_joints = clip.get('active_joints')
        if active_joints is not None and (
                not isinstance(active_joints, list) or not active_joints or
                any(not isinstance(node, str) or not node for node in active_joints) or
                len(active_joints) != len(set(active_joints))):
            raise ValueError('active_joints debe ser una lista no vacía de nodos únicos: ' + clip['name'])
        if active_joints is not None and not set(active_joints).issubset(motor_animation_nodes):
            raise ValueError('active_joints refiere animation_node Motor6D no declarado: ' + clip['name'])
    regions = data.get('clearance_regions', [])
    if not isinstance(regions, list):
        raise ValueError('clearance_regions debe ser una lista')
    region_ids = set()
    for region in regions:
        if not isinstance(region, dict):
            raise ValueError('Cada clearance_region debe ser un objeto')
        identifier = region.get('id')
        if not isinstance(identifier, str) or not identifier.strip() or identifier in region_ids:
            raise ValueError('Cada clearance_region requiere un id único no vacío')
        region_ids.add(identifier)
        for key, positive in (('center', False), ('size', True)):
            vector = region.get(key)
            if (not isinstance(vector, list) or len(vector) != 3 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) or (positive and value <= 0)
                        for value in vector)):
                raise ValueError('clearance_regions.{}.{} requiere tres números {}'.format(
                    identifier, key, 'positivos y finitos' if positive else 'finitos'))
        checked_objects = region.get('check_objects')
        if (not isinstance(checked_objects, list) or not checked_objects or
                any(not isinstance(value, str) or not value.strip() for value in checked_objects) or
                len(set(checked_objects)) != len(checked_objects)):
            raise ValueError('clearance_regions.{}.check_objects debe tener nombres únicos'.format(identifier))
    return data

def replace_motion_generated_fbx_clips(existing_clips, previous_preview):
    """Keep authored FBX clips while replacing clips generated by old MotionSpec."""
    generated = set()
    if isinstance(previous_preview, dict):
        for clip in previous_preview.get('clips', []):
            if not isinstance(clip, dict):
                continue
            generated.add(clip.get('id'))
            actions = clip.get('actions', {})
            if isinstance(actions, dict):
                generated.update(value for value in actions.values()
                                 if isinstance(value, str))
    return [clip for clip in existing_clips
            if clip.get('name') not in generated and
            not (isinstance(clip.get('action'), dict) and clip['action'] and
                 all(value in generated for value in clip['action'].values()))]

def build(directory):
    check_metadata(directory)
    inputs = build_inputs(directory)
    identity = blender_identity()
    model = directory / 'model.blend'
    prior_hash = file_hash(model) if model.is_file() else None
    temporary = directory / ('.model-' + uuid.uuid4().hex + '.blend')
    state = {'build': {'status': 'running', 'inputs': inputs, 'blender': identity}, 'operations': {}}
    write_state(directory, state)
    try:
        result = run_blender(ROOT / 'tools/blender/build.py', [str(temporary), str(directory)])
        if result or not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError('La construcción falló o no produjo un BLEND')
        if build_inputs(directory) != inputs or blender_identity() != identity:
            raise RuntimeError('Los archivos de entrada cambiaron durante la construcción')
        current_hash = file_hash(model) if model.is_file() else None
        if current_hash != prior_hash:
            raise RuntimeError('model.blend cambió durante la construcción; no se reemplazó')
        if prior_hash:
            history = directory / 'history'
            history.mkdir(exist_ok=True)
            backup = history / ('model-' + prior_hash + '.blend')
            if not backup.exists():
                try:
                    with model.open('rb') as source, backup.open('xb') as destination:
                        shutil.copyfileobj(source, destination)
                except OSError:
                    if backup.exists():
                        backup.unlink()
                    raise
            if file_hash(backup) != prior_hash or file_hash(model) != prior_hash:
                raise RuntimeError('No se pudo verificar la copia del modelo anterior')
            state['build']['previous_model'] = str(backup.relative_to(directory))
        temporary.replace(model)
        state['build'].update(status='success', model_sha256=file_hash(model))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        state['build']['status'] = 'failed'
        write_state(directory, state)
        raise
    finally:
        if temporary.exists():
            temporary.unlink()
    write_state(directory, state)
    return 0

def export_tree_snapshot(path):
    """Snapshot an operation package without following links outside the asset."""
    if path.is_symlink():
        raise RuntimeError('El paquete de outputs debe ser un directorio real')
    if not path.exists():
        return None
    if not path.is_dir():
        raise RuntimeError('El paquete de outputs debe ser un directorio real')
    result = {}
    for base, directories, files in os.walk(path, followlinks=False):
        for entry in directories + files:
            child = Path(base) / entry
            relative = child.relative_to(path).as_posix()
            if child.is_symlink():
                raise RuntimeError('Enlace simbólico no permitido en outputs: ' + relative)
            if child.is_dir():
                result[relative + '/'] = None
            elif child.is_file():
                result[relative] = file_hash(child)
            else:
                raise RuntimeError('Archivo especial no permitido en outputs: ' + relative)
    return result


def execute_operation(directory, operation):
    outputs_by_operation = supported_operations(directory)
    if operation not in outputs_by_operation:
        raise ValueError('Operación desconocida o sin ratios configurados: ' + operation)
    path = directory / 'pipeline-state.json'
    if not path.is_file():
        raise RuntimeError('Construcción sin registro; ejecuta build antes de continuar')
    state = json.loads(path.read_text())
    build_state = state.get('build', {})
    metadata = json.loads((directory / 'asset.json').read_text()) if (directory / 'asset.json').is_file() else {}
    design_validation_hash = None
    export_validation_hash = None
    render_report_is_current = False
    if build_state.get('status') != 'success':
        raise RuntimeError('La última construcción no terminó correctamente; ejecuta build')
    if operation == 'export':
        validation_report_path = directory / 'validation.json'
        current_operations = inspect_status(directory)['operations']
        render_report_is_current = current_operations.get('render') == 'current'
        if (not validation_report_path.is_file() or
                current_operations.get('validate') != 'current'):
            raise RuntimeError('Export requiere `validate` vigente para la construcción actual')
        validation_report = json.loads(validation_report_path.read_text())
        if validation_report.get('status') != 'pass':
            raise RuntimeError('Export requiere validation.json con status=pass')
        export_validation_hash = file_hash(validation_report_path)
        if metadata.get('design_plan'):
            design_validation_hash = export_validation_hash
            design_check = validation_report.get('design_plan_check')
            if validation_report.get('status') != 'pass' or design_check is None:
                raise RuntimeError('design_plan no tiene una validación vigente aprobada')
            if (design_check.get('required_components_status') == 'fail' or
                    design_check.get('required_component_failures')):
                raise RuntimeError('El design_plan contiene componentes requeridos sin mapping Blender')
            if (design_check.get('required_relations_status') == 'fail' or
                    design_check.get('required_relation_failures')):
                raise RuntimeError('El design_plan contiene relaciones requeridas sin aprobar')
        required_material_specs = [spec for spec in metadata.get('material_specs', [])
                                   if spec.get('required_maps') or spec.get('require_uv')]
        if required_material_specs:
            material_checks = {
                item.get('material'): item
                for item in validation_report.get('material_validation', [])
                if isinstance(item, dict) and isinstance(item.get('material'), str)
            }
            for spec in required_material_specs:
                check = material_checks.get(spec['name'])
                if (not check or check.get('status') != 'pass' or
                        check.get('required_maps') != spec.get('required_maps', []) or
                        check.get('required_uv') is not spec.get('require_uv', False)):
                    raise RuntimeError('Falta evidencia vigente para mapas/UV requeridos del material: ' +
                                       spec['name'])
        backups = sorted(directory.glob('.exports-backup-*'))
        if backups:
            raise RuntimeError('Hay backups de exportación que requieren recuperación: ' + ', '.join(p.name for p in backups))
    if operation == 'render':
        backups = sorted(directory.glob('.renders-backup-*'))
        if backups:
            raise RuntimeError('Hay backups de render que requieren recuperación: ' + ', '.join(p.name for p in backups))
    model = directory / 'model.blend'
    if (not _build_inputs_match(build_state.get('inputs'), build_inputs(directory)) or
            blender_identity() != build_state.get('blender') or not model.is_file() or
            file_hash(model) != build_state.get('model_sha256')):
        raise RuntimeError('La fuente, los metadatos, la biblioteca o el modelo cambiaron; ejecuta build')
    pipeline_hash = file_hash(ROOT / 'tools' / 'blender' / 'pipeline.py')
    export_tool_hashes = ({relative: file_hash(ROOT / relative)
                           for relative in EXPORT_TOOL_PATHS} if operation == 'export' else None)
    import_manifest_schema = ROOT / 'schemas' / 'roblox-import-manifest.schema.json'
    import_manifest_schema_hash = file_hash(import_manifest_schema) if operation == 'export' else None
    asset_provenance_path = directory / 'provenance.json'
    asset_provenance_hash = (file_hash(asset_provenance_path)
                             if operation == 'export' and asset_provenance_path.is_file() else None)
    compatibility_path = ROOT / 'config' / 'blender-compatibility.json'
    compatibility_hash = file_hash(compatibility_path) if operation in ('render', 'export') else None
    operations = state.setdefault('operations', {})
    previous_operation_record = operations.get(operation, {})
    operations[operation] = {'status': 'running'}
    write_state(directory, state)
    stage = None
    try:
        outputs = outputs_by_operation[operation]
        package_name = {'export': 'exports', 'render': 'renders'}.get(operation)
        package_dir = directory / package_name if package_name else None
        transactional = package_name is not None
        current_generated = ({Path(name).relative_to(package_name).as_posix()
                              for name in outputs} if operation == 'export' else set())
        preserved_package_files = {}
        before = export_tree_snapshot(package_dir) if transactional else None
        if transactional:
            stage = Path(tempfile.mkdtemp(prefix='.' + package_name + '-stage-', dir=directory))
        if transactional and operation == 'export' and package_dir.is_dir():
            previous_generated = {
                path[len('exports/'):]
                for path in previous_operation_record.get('outputs', {})
                if isinstance(path, str) and path.startswith('exports/')
            }
            previous_manifest_path = package_dir / 'roblox-import-manifest.json'
            if previous_manifest_path.is_file():
                try:
                    previous_manifest = json.loads(previous_manifest_path.read_text())
                    previous_generated.update(
                        record['path'] for record in previous_manifest.get('files', [])
                        if isinstance(record, dict) and isinstance(record.get('path'), str))
                    previous_generated.add('roblox-import-manifest.json')
                except (OSError, json.JSONDecodeError):
                    # An unreadable legacy manifest is not trusted as an
                    # inventory; retain files conservatively and let export
                    # validation report conflicts instead of deleting data.
                    pass
            staged_before_preserve = export_tree_snapshot(stage)
            for source_path in sorted(package_dir.rglob('*')):
                relative = source_path.relative_to(package_dir).as_posix()
                if source_path.is_dir():
                    destination = stage / relative
                    if not destination.exists():
                        destination.mkdir(parents=True, exist_ok=True)
                    continue
                if (relative in previous_generated or relative in current_generated or
                        relative in staged_before_preserve):
                    continue
                destination = stage / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_path, destination)
                preserved_package_files[relative] = file_hash(destination)
        if transactional:
            # Exports are a generated package: start clean so removed clips,
            # texture maps, assemblies, or optional sidecars cannot leak from
            # a prior manifest into the new inventory. Renders retain their
            # non-output files while declared render outputs are replaced.
            if before is not None and operation != 'export':
                shutil.copytree(package_dir, stage, dirs_exist_ok=True)
                if export_tree_snapshot(package_dir) != before:
                    raise RuntimeError(package_name + ' cambió durante la preparación')
            cleanup_outputs = list(outputs)
            if operation == 'render':
                cleanup_outputs.extend([
                    'renders/lighting-on.png', 'renders/lighting-off.png',
                    'renders/lighting-emitter.png', 'renders/lighting-coverage.png',
                    'renders/lighting-diagnostics.json'])
            for relative in cleanup_outputs:
                staged_file = stage / Path(relative).relative_to(package_name)
                if staged_file.is_file():
                    staged_file.unlink()
            args = [operation, str(stage), str(directory)]
        else:
            args = [operation, str(directory)]
        result = run_blender(ROOT / 'tools/blender/pipeline.py', args)
        if result:
            raise RuntimeError('Falló la operación ' + operation)
        output_paths = {name: (stage / Path(name).relative_to(package_name) if stage else directory / name)
                        for name in outputs}
        if operation == 'lod':
            lod_path = output_paths['exports/lods/lods.json']
            lod_manifest = json.loads(lod_path.read_text())
            validate_schema(lod_manifest, 'lod-manifest.schema.json', 'exports/lods/lods.json')
            expected_ratios = metadata.get('lod_ratios', [])
            levels = lod_manifest.get('levels', [])
            if (lod_manifest.get('asset_id') != metadata.get('id') or
                    len(levels) != len(expected_ratios) or
                    [level.get('ratio_requested') for level in levels] != expected_ratios or
                    [level.get('level') for level in levels] != list(range(1, len(expected_ratios) + 1))):
                raise RuntimeError('El manifest LOD no coincide con asset.json ni sus niveles ordenados')
            expected_files = set()
            for level in levels:
                files = level.get('file_evidence', [])
                if len(files) != 2 or set(record.get('path') for record in files) != set(level.get('files', [])):
                    raise RuntimeError('El nivel LOD carece de evidencia para ambos formatos')
                for record in files:
                    relative = record['path']
                    file_path = (directory / relative).resolve()
                    try:
                        file_path.relative_to(directory.resolve())
                    except ValueError as exc:
                        raise RuntimeError('Ruta LOD fuera del asset: ' + relative) from exc
                    if (not file_path.is_file() or file_path.stat().st_size != record['bytes'] or
                            file_hash(file_path) != record['sha256']):
                        raise RuntimeError('Evidencia LOD no coincide con archivo: ' + relative)
                    expected_files.add(relative)
            if expected_files != set(name for name in outputs if name != 'exports/lods/lods.json'):
                raise RuntimeError('El conjunto de archivos LOD no coincide con los outputs declarados')
            lod_root = directory / 'exports' / 'lods'
            expected_levels = {'lod-{}'.format(index)
                               for index in range(1, len(expected_ratios) + 1)}
            for child in lod_root.iterdir():
                if (child.is_dir() and re.fullmatch(r'lod-[1-9][0-9]*', child.name) and
                        child.name not in expected_levels):
                    shutil.rmtree(child)
        if operation == 'export':
            manifest_path = output_paths['exports/roblox-import-manifest.json']
            manifest = json.loads(manifest_path.read_text())
            declared_mechanism = metadata.get('mechanism_motion')
            mechanism_record = manifest.get('mechanism_motion')
            if declared_mechanism is None:
                if mechanism_record is not None:
                    raise RuntimeError('El manifest declara runtime de mecanismos ausente en asset.json')
            else:
                if not isinstance(mechanism_record, dict):
                    raise RuntimeError('El manifest omite el runtime de mecanismos declarado')
                module_name = mechanism_record.get('module')
                config_name = mechanism_record.get('configuration')
                config_module_name = mechanism_record.get('configuration_module')
                if (module_name != 'motion-runtime.luau' or config_name != 'motion-runtime.json' or
                        config_module_name != 'motion-runtime-config.luau' or
                        not (stage / module_name).is_file() or not (stage / config_name).is_file() or
                        not (stage / config_module_name).is_file()):
                    raise RuntimeError('El runtime de mecanismos del manifest no existe en el paquete staged')
                runtime_config = json.loads((stage / config_name).read_text())
                import importlib.util
                config_module_path = ROOT / 'library' / 'blender' / 'roblox_mechanism.py'
                config_module_spec = importlib.util.spec_from_file_location(
                    'assetgenerator_mechanism_config', config_module_path)
                config_module = importlib.util.module_from_spec(config_module_spec)
                config_module_spec.loader.exec_module(config_module)
                expected_config_module = config_module.mechanism_config_source(runtime_config)
                if (stage / config_module_name).read_text(encoding='utf-8') != expected_config_module:
                    raise RuntimeError('motion-runtime-config.luau no corresponde al JSON canónico')
                expected_clip_bindings = config_module.mechanism_clip_bindings
                expected_runtime = copy.deepcopy(declared_mechanism)
                export_scale = manifest.get('profile', {}).get('export_scale')
                if isinstance(export_scale, bool) or not isinstance(export_scale, (int, float)) or export_scale <= 0:
                    raise RuntimeError('El perfil del manifest carece de export_scale válido')
                for clip in expected_runtime.get('clips', {}).values():
                    for root_channels in clip.get('roots', {}).values():
                        for key in root_channels.get('translation', {}).get('keys', []):
                            x, y, z = key[1]
                            key[1] = [float(x) * export_scale, float(z) * export_scale,
                                      -float(y) * export_scale]
                if runtime_config != expected_runtime:
                    raise RuntimeError('motion-runtime.json no coincide con MotionSpec y la conversión declarada')
                runtime_root_ids = [binding.get('id') for binding in runtime_config.get('roots', {}).values()
                                    if isinstance(binding, dict)]
                assembly_root = manifest.get('rigid_assembly', {}).get('root_part')
                if runtime_root_ids and (len(runtime_root_ids) != 1 or
                                         runtime_root_ids[0] != assembly_root):
                    raise RuntimeError('motion-runtime.json root no coincide con rigid_assembly.root_part')
                has_root_tracks = any(clip.get('roots') for clip in runtime_config['clips'].values())
                has_root_yaw = any('yaw' in channels for clip in runtime_config['clips'].values()
                                   for channels in clip.get('roots', {}).values())
                has_root_rotation = any('rotation' in channels for clip in runtime_config['clips'].values()
                                        for channels in clip.get('roots', {}).values())
                has_joint_bindings = bool(runtime_config.get('joints'))
                expected_conversion = ({
                    'source_space': 'blender_local_z_up',
                    'runtime_space': 'roblox_local_y_up_studs',
                    'axis_mapping': 'Blender (x,y,z) -> Roblox (x,z,-y)',
                    **({'root_yaw_mapping': 'Blender +Z -> Roblox +Y; radians'}
                       if has_root_yaw else {}),
                    **({'root_rotation_mapping': 'Blender Euler XYZ Rz*Ry*Rx -> CFrame.Angles(0, yaw+Z, 0) * CFrame.Angles(0, 0, -Y) * CFrame.Angles(X, 0, 0); radians'}
                       if has_root_rotation else {}),
                    'export_scale': export_scale,
                    'status': 'converted_in_motion_runtime_json'} if has_root_tracks or has_joint_bindings else None)
                preview_clip_ids = {clip.get('id') for clip in metadata.get('motion_preview', {}).get('clips', [])
                                    if isinstance(clip, dict)}
                preview_clips_by_id = {clip.get('id'): clip for clip in metadata.get('motion_preview', {}).get('clips', [])
                                       if isinstance(clip, dict)}
                fbx_records_by_name = {record.get('name'): record
                                       for record in manifest.get('animations', [])
                                       if record.get('format') == 'fbx'}
                preview_fbx_clip_ids = {clip.get('id') for clip in
                    metadata.get('motion_preview', {}).get('clips', [])
                    if isinstance(clip, dict) and clip.get('export_fbx', True)}
                if any(name in preview_fbx_clip_ids and name not in fbx_records_by_name
                       for name in runtime_config['clips']):
                    raise RuntimeError('Un clip MotionSpec skeletal con export FBX solicitado no está en el handoff')
                expected_motion_record = {
                    'module': module_name,
                    'configuration': config_name,
                    'configuration_module': config_module_name,
                    'backend': 'luau_mechanism_runtime',
                    'root_part': assembly_root if runtime_config.get('roots') else None,
                    'coordinate_conversion': expected_conversion,
                    'clips': [{
                        'name': name,
                        'duration_seconds': clip['duration_s'],
                        'looped': clip.get('loop', False),
                        'root_motion': clip.get('root_motion', 'none'),
                        'joint_targets': sorted(clip.get('targets', {})),
                        'root_targets': sorted(clip.get('roots', {})),
                        'effect_targets': sorted(clip.get('effects', {})),
                        'bindings': expected_clip_bindings(runtime_config, clip),
                        'events': clip.get('events', []),
                        'event_count': len(clip.get('events', [])),
                        'preview_bindings': ([{
                            'target': track['target'],
                            'source_object': track['object'],
                            'track_type': track['type'],
                            'axis': track.get('axis')}
                            for track in preview_clips_by_id[name].get('tracks', [])]
                            if name in preview_clip_ids else []),
                        'preview_file': (fbx_records_by_name[name]['file']
                                         if name in preview_clip_ids and name in fbx_records_by_name else None),
                        'preview_export_status': ('generated' if name in preview_clip_ids and
                                                  name in fbx_records_by_name else 'not_requested'),
                        'fbx_round_trip_status': (
                            fbx_records_by_name[name].get('round_trip_status', 'not_checked')
                            if name in preview_clip_ids and name in fbx_records_by_name else 'not_present'),
                        'studio_playback_status': 'pending_studio_verification',
                        'studio_evidence_files': [],
                        'studio_notes': ''}
                        for name, clip in runtime_config['clips'].items()],
                    'studio_verification': {
                        'status': 'pending',
                        'studio_version': None,
                        'place_version': None,
                        'verified_at': None,
                        'evidence_files': []},
                    'status': 'generated_pending_studio_verification'}
                if mechanism_record != expected_motion_record:
                    raise RuntimeError('El resumen mechanism_motion no coincide con motion-runtime.json')
            glb_inspection_path = stage / 'glb-inspection.json'
            glb_inspection = json.loads(glb_inspection_path.read_text())
            static_fbx_inspection = json.loads((stage / 'fbx-inspection.json').read_text())
            declared_clips = metadata.get('fbx_clips', [])
            expected_base_frame = metadata.get('rest_pose_frame', 1) if declared_clips else None
            base_pose = manifest.get('base_pose')
            expected_base_pose = {
                'frame': expected_base_frame, 'file': 'model.fbx',
                'glb_scene_frame': expected_base_frame,
                'status': ('declared_pose_round_trip_pass' if declared_clips else 'not_applicable'),
                'evidence_file': 'fbx-inspection.json'}
            if (base_pose != expected_base_pose or
                    static_fbx_inspection.get('status') != 'pass' or
                    static_fbx_inspection.get('source_frame') != expected_base_frame):
                raise RuntimeError('El FBX base no fue exportado/reimportado en el frame base declarado')
            capability_rows = manifest.get('capability_matrix')
            expected_capabilities = {
                'static_mesh_geometry', 'skinned_deformation', 'morph_target_deformation',
                'node_transform_animation', 'rigid_joint_runtime_setup',
                'collider_collision_configuration', 'blender_constraints',
                'blender_drivers', 'roblox_effect_runtime'}
            if (not isinstance(capability_rows, list) or
                    any(not isinstance(row, dict) for row in capability_rows)):
                raise RuntimeError('El handoff carece de capability_matrix estructurada')
            capabilities = {row.get('feature'): row for row in capability_rows}
            if (len(capabilities) != len(capability_rows) or
                    set(capabilities) != expected_capabilities):
                raise RuntimeError('capability_matrix tiene filas duplicadas o incompletas')
            glb_meshes = glb_inspection.get('meshes', [])
            expected_morph_targets = sum(mesh.get('morph_targets', 0)
                                         for mesh in glb_meshes)
            expected_glb_channels = [channel
                for animation in glb_inspection.get('animations', [])
                for channel in animation.get('channels', [])]
            expected_transform_channels = sum(
                channel.get('path') in ('translation', 'rotation', 'scale')
                for channel in expected_glb_channels)
            effects_payload_path = stage / 'roblox-effects.json'
            effects_payload = json.loads(effects_payload_path.read_text())
            expected_evidence = {
                'static_mesh_geometry': ('glb_mesh_nodes', len(glb_meshes)),
                'skinned_deformation': ('skin_count', len(glb_inspection.get('skins', []))),
                'morph_target_deformation': ('glb_morph_target_count', expected_morph_targets),
                'node_transform_animation': ('glb_transform_channels', expected_transform_channels),
                'rigid_joint_runtime_setup': ('joint_count', len(manifest.get('rigid_joints', []))),
                'collider_collision_configuration': (
                    'collider_nodes', [row.get('id') for row in manifest.get('colliders', [])]),
                'roblox_effect_runtime': ('effect_records', len(effects_payload.get('effects', [])))
            }
            observed_capability_presence = {
                'static_mesh_geometry': bool(glb_meshes),
                'skinned_deformation': bool(glb_inspection.get('skins')) or
                    metadata.get('rig_mode') in ('skinned', 'hybrid'),
                'morph_target_deformation': bool(expected_morph_targets) or
                    bool(capabilities['morph_target_deformation'].get(
                        'source_evidence', {}).get('source_shape_key_count')),
                'node_transform_animation': bool(expected_transform_channels or
                    capabilities['node_transform_animation'].get(
                        'source_evidence', {}).get('clip_count')),
                'rigid_joint_runtime_setup': bool(manifest.get('rigid_joints')),
                'collider_collision_configuration': bool(manifest.get('colliders')),
                'roblox_effect_runtime': bool(effects_payload.get('effects') or
                    effects_payload.get('neon_parts'))}
            for feature, (evidence_key, observed) in expected_evidence.items():
                row = capabilities[feature]
                record = row.get('format_evidence') if feature in (
                    'morph_target_deformation', 'node_transform_animation') else row.get('source_evidence')
                if not isinstance(record, dict) or record.get(evidence_key) != observed:
                    raise RuntimeError('capability_matrix no coincide con evidencia exportada: ' + feature)
                if row.get('present') != observed_capability_presence[feature]:
                    raise RuntimeError('La presencia de {} contradice la inspección del paquete'.format(feature))
                if row.get('present') and row.get('roblox_status') != 'pending_studio_verification':
                    raise RuntimeError('La capacidad {} no conserva estado de revisión Studio'.format(feature))
                if not row.get('present') and (row.get('classification') != 'not_present' or
                                               row.get('roblox_status') != 'not_applicable'):
                    raise RuntimeError('La capacidad ausente {} tiene clasificación contradictoria'.format(feature))
            expected_skin_count = len(glb_inspection.get('skins', []))
            if capabilities['skinned_deformation'].get('source_evidence', {}).get('skin_count') != expected_skin_count:
                raise RuntimeError('El inventario de skin difiere de la inspección GLB')
            collider_capability = capabilities['collider_collision_configuration']
            if manifest.get('colliders'):
                expected_visual_nodes = [
                    row.get('node') for row in manifest.get('meshes', [])
                    if 'visual' in row.get('roblox_mapping', {}).get('roles', [])]
                if (collider_capability.get('classification') != 'luau_reimplementation' or
                        collider_capability.get('status') != 'generated_sidecar_pending_studio' or
                        collider_capability.get('format_evidence', {}).get('can_collide_on_apply') is not True or
                        collider_capability.get('format_evidence', {}).get('visual_nodes') != expected_visual_nodes or
                        collider_capability.get('format_evidence', {}).get('visual_can_collide_on_apply') is not False or
                        collider_capability.get('format_evidence', {}).get(
                            'original_can_collide_restored_on_remove') is not True):
                    raise RuntimeError('La política runtime de collider no coincide con roblox-assembly.luau')
                if any(row.get('can_collide') is not True or
                       row.get('status') != 'generated_collision_setup_pending_studio'
                       for row in manifest.get('colliders', []) if isinstance(row, dict)):
                    raise RuntimeError('Los registros de collider discrepan de la política runtime')
            morph_source = capabilities['morph_target_deformation'].get('source_evidence', {})
            if (morph_source.get('source_shape_key_count', 0) < 0 or
                    capabilities['node_transform_animation'].get('source_evidence', {}).get(
                        'clip_count') != sum(1 for animation in manifest.get('animations', [])
                                             if animation.get('format') == 'fbx') or
                    capabilities['node_transform_animation'].get('source_evidence', {}).get(
                        'interchange_animation_count') != len(glb_inspection.get('animations', [])) or
                    capabilities['roblox_effect_runtime'].get('source_evidence', {}).get(
                        'neon_parts') != len(effects_payload.get('neon_parts', []))):
                raise RuntimeError('La capability_matrix no conserva conteos fuente del handoff')
            for feature in ('blender_constraints', 'blender_drivers'):
                row = capabilities[feature]
                source_objects = row.get('source_evidence', {}).get('objects')
                if not isinstance(source_objects, list) or row.get('present') != bool(source_objects):
                    raise RuntimeError('La detección fuente de {} está mal formada'.format(feature))
                expected_classification = 'bake_required' if source_objects else 'not_present'
                expected_status = ('source_controls_not_proven_baked' if source_objects
                                   else 'not_present')
                if (row.get('classification') != expected_classification or
                        row.get('status') != expected_status):
                    raise RuntimeError('{} se clasifica sin evidencia de bake'.format(feature))
            glb_skins = glb_inspection.get('skins', [])
            manifest_rigs = manifest.get('rigs', [])
            if len(glb_skins) != len(manifest_rigs):
                raise RuntimeError('La tabla de rigs del handoff no coincide con la inspección GLB')
            for inspected_skin, rig_record in zip(glb_skins, manifest_rigs):
                if (inspected_skin.get('index') != rig_record.get('index') or
                        inspected_skin.get('root_influence_check') !=
                        rig_record.get('root_influence_check')):
                    raise RuntimeError('La evidencia root del handoff no coincide con la inspección GLB')
                if (metadata.get('target') == 'roblox' and
                        inspected_skin.get('root_influence_check', {}).get('status') != 'pass'):
                    raise RuntimeError('El skin GLB no acredita un root sin influencias para Roblox')
            declared_attachments = [
                {'id': item['id'], 'source_node': item['node'],
                 'kind': item.get('kind', 'generic'),
                 'source_anchor': item.get('blender_anchor'),
                 'blender_frame': item.get('blender_frame')}
                for item in metadata.get('attachments', [])]
            exported_attachments = [
                {key: item.get(key) for key in
                 ('id', 'source_node', 'kind', 'source_anchor', 'blender_frame')}
                for item in manifest.get('attachments', [])]
            if exported_attachments != declared_attachments:
                raise RuntimeError('Los attachments del handoff no conservan la declaración de asset.json')
            attachment_rows = manifest.get('attachments', [])
            declared_attachment_by_id = {item['id']: item for item in declared_attachments}
            exported_attachment_by_id = {
                item.get('id'): item for item in attachment_rows
                if isinstance(item, dict)}
            for joint in metadata.get('roblox_joints', []):
                if joint.get('class') != 'Motor6D':
                    continue
                for attachment_id in (joint.get('attachment0'), joint.get('attachment1')):
                    source = declared_attachment_by_id.get(attachment_id)
                    exported = exported_attachment_by_id.get(attachment_id)
                    if source is None or exported is None:
                        raise RuntimeError('Motor6D refiere attachment ausente en el paquete staged')
                    if (exported.get('position_studs') is None or
                            exported.get('rotation_quaternion_xyzw') is None or
                            exported.get('transform_status') not in (
                                'explicit_roblox_local_frame',
                                'derived_from_blender_anchor_pending_studio')):
                        raise RuntimeError('Motor6D carece de frame local exportable: ' + attachment_id)
                    if source.get('blender_anchor') and exported.get('transform_status') != (
                            'derived_from_blender_anchor_pending_studio'):
                        raise RuntimeError('El estado del frame derivado no coincide: ' + attachment_id)
                    if ('position_studs' in source and
                            (exported.get('position_studs') != source.get('position_studs') or
                             exported.get('rotation_quaternion_xyzw') !=
                             source.get('rotation_quaternion_xyzw'))):
                        raise RuntimeError('El frame explícito cambió durante el export: ' + attachment_id)
            if metadata.get('rig_mode') in ('rigid', 'hybrid'):
                assembly = manifest.get('rigid_assembly', {})
                assembly_file = assembly.get('luau') if isinstance(assembly, dict) else None
                if (not assembly_file or not (stage / assembly_file).is_file() or
                        len(manifest.get('rigid_joints', [])) !=
                        len(metadata.get('roblox_joints', []))):
                    raise RuntimeError('El paquete staged no contiene el ensamblaje rígido completo')
            declared_colliders = metadata.get('collision_meshes', [])
            exported_colliders = [row.get('id') for row in manifest.get('colliders', [])
                                  if isinstance(row, dict)]
            if declared_colliders:
                assembly = manifest.get('rigid_assembly', {})
                assembly_file = assembly.get('luau') if isinstance(assembly, dict) else None
                if (exported_colliders != declared_colliders or not assembly_file or
                        not (stage / assembly_file).is_file() or
                        any(row.get('can_collide') is not True or
                            row.get('status') != 'generated_collision_setup_pending_studio'
                            for row in manifest.get('colliders', []) if isinstance(row, dict))):
                    raise RuntimeError('El paquete staged no configura todos los colliders declarados')
            export_validation = manifest.get('export_validation')
            if not isinstance(export_validation, dict):
                raise RuntimeError('El import manifest carece de export_validation estructurado')
            rig_contract = manifest.get('rig_contract')
            if not isinstance(rig_contract, dict):
                raise RuntimeError('El import manifest carece de rig_contract estructurado')
            if (rig_contract.get('declared_mode') != metadata.get('rig_mode') or
                    rig_contract.get('status') != ('pass' if metadata.get('rig_mode') else 'not_declared') or
                    rig_contract.get('skinned_resources') != len(manifest.get('rigs', [])) or
                    rig_contract.get('rigid_joints') != len(manifest.get('rigid_joints', []))):
                raise RuntimeError('rig_contract no coincide con asset.json y el handoff exportado')
            declared_joints = metadata.get('roblox_joints', [])
            exported_joints = manifest.get('rigid_joints', [])
            joint_fields = ('id', 'class', 'part0', 'part1', 'attachment0',
                            'attachment1', 'animation_node')
            expected_joints = [
                {key: joint[key] for key in joint_fields if key in joint}
                for joint in declared_joints]
            observed_joints = [
                {key: joint[key] for key in joint_fields if key in joint}
                for joint in exported_joints if isinstance(joint, dict)]
            if len(observed_joints) != len(exported_joints) or observed_joints != expected_joints:
                raise RuntimeError('Los joints del handoff no conservan la declaración de asset.json')
            regional_required = bool(metadata.get('skinning_check', {}).get(
                'require_region_validation', False))
            staged_validation = manifest.get('validation')
            if not isinstance(staged_validation, dict):
                staged_validation = {}
            expected_regional_skinning = (
                'not_required' if not regional_required else
                'verified_in_blender_source' if isinstance(staged_validation.get('skinning_check'), dict) and
                isinstance(staged_validation['skinning_check'].get('region_validation'), dict) and
                staged_validation['skinning_check']['region_validation'].get('status') == 'pass'
                else 'failed_in_blender_source' if isinstance(staged_validation.get('skinning_check'), dict) and
                isinstance(staged_validation['skinning_check'].get('region_validation'), dict) and
                staged_validation['skinning_check']['region_validation'].get('status') == 'fail'
                else 'unavailable')
            if (rig_contract.get('regional_skinning') != expected_regional_skinning or
                    rig_contract.get('regional_skinning_scope') !=
                    'blender_source_validation_only'):
                raise RuntimeError('La evidencia regional del rig contradice validation.json/asset.json')
            export_diagnostics = export_validation.get('diagnostics', [])
            export_warnings = export_validation.get('warnings', [])
            if not isinstance(export_warnings, list) or not isinstance(export_diagnostics, list):
                raise RuntimeError('El import manifest tiene warnings de exportación mal formados')
            validation_path = directory / 'validation.json'
            validation_report = json.loads(validation_path.read_text()) if validation_path.is_file() else {}
            expected_validation_hash = (file_hash(validation_path)
                                        if validation_path.is_file() else None)
            staged_validation_path = stage / 'validation.json'
            if (not staged_validation_path.is_file() or
                    file_hash(staged_validation_path) != expected_validation_hash or
                    staged_validation.get('file') != 'validation.json'):
                raise RuntimeError('El reporte de validación no se incluyó intacto en el paquete staged')
            if (staged_validation.get('status') != validation_report.get('status', 'not_run') or
                    staged_validation.get('skinning_check') != validation_report.get('skinning_check')):
                raise RuntimeError('La evidencia de validación del manifest difiere de validation.json')
            if (staged_validation.get('report_sha256') != expected_validation_hash or
                    staged_validation.get('dimension_check') != validation_report.get('dimension_check') or
                    staged_validation.get('material_validation') !=
                    validation_report.get('material_validation', []) or
                    staged_validation.get('mesh_topology') !=
                    validation_report.get('mesh_topology', []) or
                    staged_validation.get('geometry_generation_reports') !=
                    validation_report.get('geometry_generation_reports', []) or
                    staged_validation.get('diagnostics') != validation_report.get('diagnostics', []) or
                    staged_validation.get('warnings') != validation_report.get('warnings', [])):
                raise RuntimeError('El resumen de validación del manifest no coincide con validation.json')
            topology_codes = {'MESH_BOUNDARY_EDGES', 'MESH_NONMANIFOLD_EDGES',
                              'MESH_WIRE_EDGES', 'MESH_LOOSE_VERTICES',
                              'MESH_INCONSISTENT_WINDING', 'MESH_DEGENERATE_TRIANGLES',
                              'MESH_NONFINITE_TRIANGLES',
                              'MESH_TOPOLOGY_THRESHOLD_EXCEEDED',
                              'MESH_COMPONENTS_EXCEEDED',
                              'MESH_SURFACE_POLICY_REQUIRED',
                              'MESH_SHELL_INWARD', 'MESH_SHELL_ZERO_VOLUME',
                              'MESH_SHELL_ORIENTATION_INDETERMINATE',
                              'SWEEP_ADAPTIVE_TOLERANCE_CAPPED'}
            expected_topology_warnings = [
                {**item, 'source': 'validation.json'}
                for item in validation_report.get('diagnostics', [])
                if isinstance(item, dict) and item.get('code') in topology_codes and
                item.get('severity') == 'warning']
            expected_topology_errors = [
                {**item, 'source': 'validation.json'}
                for item in validation_report.get('diagnostics', [])
                if isinstance(item, dict) and item.get('code') in topology_codes and
                item.get('severity') == 'error']
            observed_topology_warnings = [
                item for item in export_warnings
                if isinstance(item, dict) and item.get('source') == 'validation.json']
            observed_topology_errors = [
                item for item in export_diagnostics
                if isinstance(item, dict) and item.get('source') == 'validation.json']
            if (observed_topology_warnings != expected_topology_warnings or
                    observed_topology_errors != expected_topology_errors):
                raise RuntimeError('Los diagnósticos topológicos exportados no coinciden con validation.json')
            evidence = manifest.get('evidence')
            if (export_validation.get('status') != 'pass' or
                    not isinstance(evidence, dict) or evidence.get('export_validation') != 'pass' or
                    not isinstance(export_diagnostics, list) or
                    any(item.get('severity') == 'error' for item in export_diagnostics
                        if isinstance(item, dict))):
                raise RuntimeError('El import manifest contiene una exportación fallida o evidencia inconsistente')
            metrics = manifest.get('metrics', {})
            mesh_rows = manifest.get('meshes', [])
            if not isinstance(metrics, dict) or not isinstance(mesh_rows, list) or any(
                    not isinstance(row, dict) for row in mesh_rows):
                raise RuntimeError('El manifest tiene métricas o filas de mesh mal formadas')
            node_triangle_counts = [row.get('triangles') for row in mesh_rows]
            if any(not isinstance(count, int) or isinstance(count, bool) or count < 0
                   for count in node_triangle_counts):
                raise RuntimeError('Conteo de triángulos de nodo GLB inválido')
            if (metrics.get('mesh_nodes') != len(mesh_rows) or
                    metrics.get('triangles') != sum(node_triangle_counts)):
                raise RuntimeError('Los totales GLB del manifest no coinciden con sus filas de nodo mesh')
            inspected_nodes = glb_inspection.get('nodes', [])
            inspected_meshes = glb_inspection.get('meshes', [])
            nodes_by_index = {row.get('index'): row for row in inspected_nodes
                              if isinstance(row, dict)}
            if len(nodes_by_index) != len(inspected_nodes):
                raise RuntimeError('La inspección GLB tiene índices de nodo ausentes o duplicados')
            meshes_by_node = {}
            for inspected_mesh in inspected_meshes:
                node_index = inspected_mesh.get('node_index')
                if (not isinstance(node_index, int) or isinstance(node_index, bool) or
                        node_index in meshes_by_node):
                    raise RuntimeError('La inspección GLB tiene node_index de mesh inválido o repetido')
                meshes_by_node[node_index] = inspected_mesh
            manifest_mesh_nodes = set()
            for row in mesh_rows:
                node_index = row.get('node_index')
                mapping = row.get('roblox_mapping')
                node = nodes_by_index.get(node_index)
                inspected_mesh = meshes_by_node.get(node_index)
                if (not isinstance(node_index, int) or isinstance(node_index, bool) or
                        node_index in manifest_mesh_nodes or node is None or
                        inspected_mesh is None or not isinstance(mapping, dict) or
                        mapping.get('instance') != 'MeshPart' or
                        mapping.get('node_index') != node_index or
                        mapping.get('source_path') != node.get('identity_path') or
                        row.get('node') != node.get('name') or
                        row.get('mesh_resource_index') != inspected_mesh.get('mesh_index') or
                        row.get('mesh') != inspected_mesh.get('mesh')):
                    raise RuntimeError('La fila de malla/Mapping Roblox no coincide con su nodo GLB único')
                manifest_mesh_nodes.add(node_index)
            if manifest_mesh_nodes != set(meshes_by_node):
                raise RuntimeError('El manifest omite o añade nodos mesh respecto a la inspección GLB')
            bone_check = metrics.get('bone_budget_check')
            configured_bones = metadata.get('max_bones')
            inspected_bones = (glb_inspection.get('metrics', {}).get('unique_skin_joint_nodes')
                               if isinstance(glb_inspection.get('metrics'), dict) else None)
            if (not isinstance(bone_check, dict) or
                    isinstance(inspected_bones, bool) or not isinstance(inspected_bones, int) or
                    not isinstance(manifest.get('profile'), dict) or
                    manifest['profile'].get('max_bones') != configured_bones or
                    bone_check.get('configured_limit') != configured_bones or
                    bone_check.get('observed_unique_glb_joint_nodes') != inspected_bones or
                    metrics.get('unique_skin_joint_nodes') != inspected_bones or
                    bone_check.get('count_basis') != 'unique_joint_node_indices_across_glb_skins' or
                    bone_check.get('verification') != 'binary_glb_skin_joint_hierarchy'):
                raise RuntimeError('La evidencia del presupuesto de huesos no coincide con la inspección binaria GLB')
            expected_bone_status = (
                'not_configured' if configured_bones is None else
                'invalid_configuration' if isinstance(configured_bones, bool) or
                not isinstance(configured_bones, int) or configured_bones <= 0 else
                'exceeds_budget' if inspected_bones > configured_bones else 'within_budget')
            if bone_check.get('status') != expected_bone_status:
                raise RuntimeError('El estado de max_bones contradice el conteo de joints GLB')
            bone_budget_diagnostics = [
                item for item in export_diagnostics
                if isinstance(item, dict) and item.get('code') == 'PROJECT_BONE_BUDGET_EXCEEDED']
            if len(bone_budget_diagnostics) != (1 if expected_bone_status == 'exceeds_budget' else 0):
                raise RuntimeError('Los diagnósticos de max_bones no concuerdan con el conteo de joints GLB')
            if bone_budget_diagnostics and (
                    bone_budget_diagnostics[0].get('observed') != inspected_bones or
                    bone_budget_diagnostics[0].get('limit') != configured_bones or
                    bone_budget_diagnostics[0].get('count_basis') !=
                    'unique_joint_node_indices_across_glb_skins'):
                raise RuntimeError('El diagnóstico max_bones no conserva la medición GLB')
            triangle_check = metrics.get('total_triangle_budget_check', {})
            if not isinstance(triangle_check, dict):
                raise RuntimeError('La evidencia del presupuesto total GLB está mal formada')
            if (triangle_check.get('observed') != metrics.get('triangles') or
                    triangle_check.get('count_basis') != metrics.get('triangle_count_basis')):
                raise RuntimeError('La evidencia del límite total de triángulos no coincide con GLB')
            configured_triangle_limit = triangle_check.get('configured_limit')
            asset_triangle_limit = metadata.get('max_triangles')
            if configured_triangle_limit != asset_triangle_limit:
                raise RuntimeError('El límite total del manifest no coincide con asset.json')
            expected_triangle_status = (
                'not_configured' if configured_triangle_limit is None else
                'within_budget' if metrics['triangles'] <= configured_triangle_limit else
                'exceeds_budget')
            if triangle_check.get('status') != expected_triangle_status:
                raise RuntimeError('El estado del presupuesto total de triángulos no concuerda con GLB')
            total_budget_diagnostics = [
                item for item in export_diagnostics
                if isinstance(item, dict) and item.get('code') == 'PROJECT_TRIANGLE_BUDGET_EXCEEDED']
            expected_diagnostic_count = 1 if expected_triangle_status == 'exceeds_budget' else 0
            if len(total_budget_diagnostics) != expected_diagnostic_count:
                raise RuntimeError('Los diagnósticos de max_triangles no concuerdan con el gate de presupuesto')
            if total_budget_diagnostics and any(
                    item.get('observed') != metrics['triangles'] or
                    item.get('limit') != configured_triangle_limit or
                    item.get('scope') != 'project_profile'
                    for item in total_budget_diagnostics):
                raise RuntimeError('El diagnóstico del presupuesto total contradice sus métricas')
            vertex_check = metrics.get('vertex_budget_check')
            if not isinstance(vertex_check, dict):
                raise RuntimeError('El manifest carece de evidencia estructurada del presupuesto de vértices')
            if (vertex_check.get('observed') != metrics.get('vertices_per_primitive') or
                    vertex_check.get('count_basis') != metrics.get('vertex_count_basis') or
                    vertex_check.get('configured_limit') != metadata.get('max_vertices')):
                raise RuntimeError('La evidencia del presupuesto de vértices no coincide con GLB/asset.json')
            configured_vertex_limit = vertex_check.get('configured_limit')
            expected_vertex_status = (
                'not_configured' if configured_vertex_limit is None else
                'within_budget' if metrics['vertices_per_primitive'] <= configured_vertex_limit else
                'exceeds_budget')
            if vertex_check.get('status') != expected_vertex_status:
                raise RuntimeError('El estado del presupuesto de vértices no concuerda con GLB')
            vertex_budget_diagnostics = [
                item for item in export_diagnostics
                if isinstance(item, dict) and item.get('code') == 'PROJECT_VERTEX_BUDGET_EXCEEDED']
            expected_vertex_diagnostic_count = 1 if expected_vertex_status == 'exceeds_budget' else 0
            if len(vertex_budget_diagnostics) != expected_vertex_diagnostic_count:
                raise RuntimeError('Los diagnósticos de max_vertices no concuerdan con el gate de presupuesto')
            if vertex_budget_diagnostics and any(
                    item.get('observed') != metrics['vertices_per_primitive'] or
                    item.get('limit') != configured_vertex_limit or
                    item.get('scope') != 'project_profile'
                    for item in vertex_budget_diagnostics):
                raise RuntimeError('El diagnóstico del presupuesto de vértices contradice sus métricas')
            mesh_part_check = metrics.get('mesh_part_budget_check')
            configured_mesh_part_limit = metadata.get('max_mesh_parts')
            if (not isinstance(mesh_part_check, dict) or
                    mesh_part_check.get('configured_limit') != configured_mesh_part_limit or
                    mesh_part_check.get('observed_glb_mesh_nodes') != metrics.get('mesh_nodes') or
                    mesh_part_check.get('count_basis') != 'glb_mesh_nodes_proxy' or
                    metrics.get('mesh_part_count_basis') !=
                    'glb_mesh_nodes_proxy_pending_studio' or
                    manifest.get('profile', {}).get('max_mesh_parts') != configured_mesh_part_limit):
                raise RuntimeError('La evidencia de MeshParts no coincide con asset.json y los nodos GLB')
            if configured_mesh_part_limit is not None and (
                    isinstance(configured_mesh_part_limit, bool) or
                    not isinstance(configured_mesh_part_limit, int) or configured_mesh_part_limit <= 0):
                raise RuntimeError('max_mesh_parts inválido en el handoff staged')
            mesh_part_proxy_exceeded = (
                configured_mesh_part_limit is not None and
                metrics['mesh_nodes'] > configured_mesh_part_limit)
            expected_mesh_part_status = (
                'not_configured' if configured_mesh_part_limit is None else
                'proxy_exceeds_budget_pending_studio' if mesh_part_proxy_exceeded and
                metadata.get('target') == 'roblox' else
                'proxy_exceeds_budget' if mesh_part_proxy_exceeded else
                'proxy_within_budget_pending_studio' if metadata.get('target') == 'roblox' else
                'proxy_within_budget_not_applicable')
            expected_mesh_part_verification = (
                'pending_studio_import' if metadata.get('target') == 'roblox' else 'not_applicable')
            if (mesh_part_check.get('status') != expected_mesh_part_status or
                    mesh_part_check.get('verification') != expected_mesh_part_verification):
                raise RuntimeError('El estado del proxy MeshParts no concuerda con GLB/target')
            mesh_part_warnings = [
                item for item in export_warnings
                if isinstance(item, dict) and
                item.get('code') == 'PROJECT_MESHPART_PROXY_OVER_BUDGET']
            if len(mesh_part_warnings) != (1 if mesh_part_proxy_exceeded else 0):
                raise RuntimeError('La advertencia del proxy MeshParts contradice su límite y conteo')
            if mesh_part_warnings and (
                    mesh_part_warnings[0].get('observed') != metrics['mesh_nodes'] or
                    mesh_part_warnings[0].get('limit') != configured_mesh_part_limit or
                    mesh_part_warnings[0].get('scope') != 'project_profile' or
                    mesh_part_warnings[0].get('policy') !=
                    'glb_mesh_nodes_proxy_pending_studio_import'):
                raise RuntimeError('La advertencia MeshParts no conserva las métricas del proxy GLB')
            texture_check = metrics.get('texture_budget_check')
            if not isinstance(texture_check, dict):
                raise RuntimeError('El manifest carece de evidencia estructurada del presupuesto de texturas')
            texture_rows = manifest.get('textures', [])
            if not isinstance(texture_rows, list):
                raise RuntimeError('El inventario de texturas del manifest debe ser una lista')
            inspected_texture_rows = glb_inspection.get('image_resources')
            if (not isinstance(inspected_texture_rows, list) or
                    len(inspected_texture_rows) != len(texture_rows)):
                raise RuntimeError('El inventario de texturas del manifest no coincide en cardinalidad con GLB')
            texture_fields = ('index', 'name', 'sha256', 'content_id',
                              'content_unique', 'duplicate_of_index', 'bytes',
                              'embedded', 'mime_type', 'dimensions')
            for row, inspected in zip(texture_rows, inspected_texture_rows):
                if not isinstance(row, dict) or not isinstance(inspected, dict):
                    raise RuntimeError('La inspección GLB contiene un recurso de textura inválido')
                if any(row.get(field) != inspected.get(field) for field in texture_fields):
                    raise RuntimeError('El manifest de textura diverge de la inspección GLB en índice {}'.format(
                        inspected.get('index')))
                if row.get('source_uri') != inspected.get('uri'):
                    raise RuntimeError('La URI fuente de textura diverge de la inspección GLB')
                if row.get('resource_id') is not None:
                    raise RuntimeError('Una textura aún no subida no debe declarar resource_id')
                if not inspected.get('embedded'):
                    uri = inspected.get('uri')
                    parsed_uri = urlsplit(uri or '')
                    decoded_uri = unquote(parsed_uri.path)
                    relative_uri = PurePosixPath(decoded_uri)
                    if (not uri or parsed_uri.scheme or parsed_uri.netloc or parsed_uri.query or
                            parsed_uri.fragment or relative_uri.is_absolute() or '\\' in decoded_uri or
                            any(part in ('', '.', '..') for part in relative_uri.parts)):
                        raise RuntimeError('La textura GLB externa tiene una URI no empaquetable')
                    resource_record = inventory_by_path.get(relative_uri.as_posix())
                    if (resource_record is None or
                            resource_record.get('sha256') != inspected.get('sha256') or
                            resource_record.get('bytes') != inspected.get('bytes')):
                        raise RuntimeError('La textura GLB externa no coincide con su archivo empaquetado')
            texture_indices = [row.get('index') for row in texture_rows
                               if isinstance(row, dict)]
            if (len(texture_indices) != len(texture_rows) or
                    any(isinstance(index, bool) or not isinstance(index, int) or index < 0
                        for index in texture_indices) or
                    len(set(texture_indices)) != len(texture_indices)):
                raise RuntimeError('Los índices de textura deben ser enteros únicos no negativos')
            first_texture_by_hash = {}
            unique_texture_rows = []
            for row in texture_rows:
                digest = row.get('sha256')
                byte_count = row.get('bytes')
                if (byte_count is not None and
                        (isinstance(byte_count, bool) or not isinstance(byte_count, int) or
                         byte_count < 0)):
                    raise RuntimeError('El tamaño fuente de una textura es inválido')
                if digest:
                    if (not isinstance(digest, str) or len(digest) != 64 or
                            any(character not in '0123456789abcdef' for character in digest)):
                        raise RuntimeError('El SHA-256 de una textura no tiene formato válido')
                    first_index = first_texture_by_hash.get(digest)
                    if first_index is None:
                        first_texture_by_hash[digest] = row.get('index')
                        expected_duplicate, expected_unique = None, True
                    else:
                        expected_duplicate, expected_unique = first_index, False
                    primary = next((item for item in texture_rows
                                    if item.get('index') == first_index), None)
                    if (row.get('duplicate_of_index') != expected_duplicate or
                            row.get('content_unique') is not expected_unique or
                            row.get('content_id') != 'sha256:' + digest or
                            (primary is not None and row.get('logical_id') != primary.get('logical_id'))):
                        raise RuntimeError('La deduplicación de texturas por SHA-256 es inconsistente')
                else:
                    expected_unresolved_id = 'unresolved-image-index:{}'.format(row['index'])
                    if (row.get('duplicate_of_index') is not None or
                            row.get('content_unique') is not True or
                            row.get('content_id') not in (None, expected_unresolved_id)):
                        raise RuntimeError('Una textura sin hash no debe declararse deduplicada')
                    expected_unique = True
                if expected_unique:
                    unique_texture_rows.append(row)
            known_dimensions = [row.get('dimensions') for row in unique_texture_rows]
            expected_unique_source_bytes = sum(
                row.get('bytes') or 0 for row in unique_texture_rows)
            unresolved_dimensions = sum(
                not isinstance(dimensions, list) or len(dimensions) != 2 or
                any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
                    for value in dimensions)
                for dimensions in known_dimensions)
            configured_texture_limit = metadata.get('max_texture_decoded_bytes')
            observed_texture_bytes = metrics.get('texture_decoded_rgba_bytes_estimate')
            observed_mip_chain_bytes = metrics.get('texture_rgba8_mip_chain_bytes_estimate')
            unique_texture_bytes = metrics.get('texture_unique_source_bytes')
            if (metrics.get('texture_unique_count') != len(unique_texture_rows) or
                    metrics.get('texture_duplicate_references') !=
                    len(texture_rows) - len(unique_texture_rows) or
                    (all('bytes' in row for row in texture_rows) and
                     unique_texture_bytes != expected_unique_source_bytes)):
                raise RuntimeError('Las métricas de deduplicación de texturas no coinciden con el manifest')
            expected_mip_chain_bytes = sum(
                int(dimensions[0] * dimensions[1] * 4 * (4.0 / 3.0) + 0.999999)
                for dimensions in known_dimensions
                if isinstance(dimensions, list) and len(dimensions) == 2 and
                all(isinstance(value, int) and not isinstance(value, bool) and value > 0
                    for value in dimensions))
            if (texture_check.get('configured_limit') != configured_texture_limit or
                    texture_check.get('observed_rgba8_bytes_estimate') != observed_texture_bytes or
                    texture_check.get('observed_rgba8_mip_chain_bytes_estimate') != observed_mip_chain_bytes or
                    texture_check.get('unique_texture_count') != len(unique_texture_rows) or
                    texture_check.get('duplicate_texture_references') !=
                    len(texture_rows) - len(unique_texture_rows) or
                    texture_check.get('unique_texture_source_bytes', unique_texture_bytes) !=
                    unique_texture_bytes or
                    observed_mip_chain_bytes != expected_mip_chain_bytes or
                    texture_check.get('mip_chain_estimate_basis') !=
                    'rgba8_full_mip_chain_approx_four_thirds_base_level' or
                    texture_check.get('texture_count') != len(texture_rows) or
                    texture_check.get('unresolved_dimensions') != unresolved_dimensions or
                    texture_check.get('scope') != 'asset' or
                    texture_check.get('count_basis') !=
                    'unique_sha256_content;unresolved_images_counted_per_index'):
                raise RuntimeError('La evidencia del presupuesto de texturas contradice el manifest/asset.json')
            expected_texture_status = (
                'not_configured' if configured_texture_limit is None else
                'invalid_configuration' if isinstance(configured_texture_limit, bool) or
                not isinstance(configured_texture_limit, int) or configured_texture_limit <= 0 else
                'exceeds_budget' if observed_texture_bytes > configured_texture_limit else
                'incomplete' if unresolved_dimensions else 'within_budget')
            if texture_check.get('status') != expected_texture_status:
                raise RuntimeError('El estado del presupuesto de texturas no concuerda con sus métricas')
            texture_budget_diagnostics = [
                item for item in export_diagnostics
                if isinstance(item, dict) and item.get('code') == 'TEXTURE_DECODED_BUDGET_EXCEEDED']
            texture_budget_warnings = [
                item for item in export_warnings
                if isinstance(item, dict) and item.get('code') == 'TEXTURE_DECODED_BUDGET_INCOMPLETE']
            if len(texture_budget_diagnostics) != (1 if expected_texture_status == 'exceeds_budget' else 0):
                raise RuntimeError('El diagnóstico del presupuesto de texturas contradice su estado')
            if len(texture_budget_warnings) != (1 if expected_texture_status == 'incomplete' else 0):
                raise RuntimeError('El aviso del presupuesto de texturas contradice su estado')
            for item in texture_budget_diagnostics + texture_budget_warnings:
                if (item.get('observed') != observed_texture_bytes or
                        item.get('limit') != configured_texture_limit or
                        item.get('scope') != 'project_profile'):
                    raise RuntimeError('El diagnóstico de texturas contradice sus métricas')
            effect_checks = metrics.get('runtime_effect_budget_checks')
            if not isinstance(effect_checks, dict):
                raise RuntimeError('El manifest no incluye budgets de efectos estructurados')
            effect_rows = effects_payload.get('effects', [])
            neon_rows = effects_payload.get('neon_parts', [])
            effect_counts = {
                'max_roblox_lights': sum(row.get('kind') == 'light'
                                         for row in effect_rows if isinstance(row, dict)),
                'max_roblox_effects': len(effect_rows),
                'max_neon_parts': len(neon_rows)}
            effect_budget_diagnostics = [item for item in export_diagnostics
                if isinstance(item, dict) and item.get('code') ==
                'ROBLOX_RUNTIME_EFFECT_BUDGET_EXCEEDED']
            expected_effect_budget_diagnostics = []
            for budget_key, observed in effect_counts.items():
                limit = metadata.get(budget_key)
                check = effect_checks.get(budget_key)
                if (not isinstance(check, dict) or check.get('configured_limit') != limit or
                        check.get('observed') != observed or check.get('scope') != 'asset' or
                        manifest.get('profile', {}).get(budget_key) != limit):
                    raise RuntimeError('El budget {} no coincide con sidecar y asset.json'.format(budget_key))
                expected_status = ('not_configured' if limit is None else
                    'invalid_configuration' if isinstance(limit, bool) or
                        not isinstance(limit, int) or limit < 0 else
                    'exceeds_budget' if observed > limit else 'within_budget')
                if check.get('status') != expected_status:
                    raise RuntimeError('El estado del budget {} contradice sus conteos'.format(budget_key))
                if expected_status == 'exceeds_budget':
                    expected_effect_budget_diagnostics.append((budget_key, observed, limit))
            actual_effect_budget_diagnostics = [
                (item.get('metric'), item.get('observed'), item.get('limit'))
                for item in effect_budget_diagnostics]
            if sorted(actual_effect_budget_diagnostics) != sorted(expected_effect_budget_diagnostics):
                raise RuntimeError('Los errores de budget de efectos no coinciden con sus conteos')
            triangles_by_resource = {}
            vertices_by_resource = {}
            for row in mesh_rows:
                resource_index = row.get('mesh_resource_index')
                if not isinstance(resource_index, int) or isinstance(resource_index, bool):
                    raise RuntimeError('Fila mesh sin mesh_resource_index entero')
                resource_triangles = row.get('resource_triangles')
                if (not isinstance(resource_triangles, int) or isinstance(resource_triangles, bool) or
                        resource_triangles < 0):
                    raise RuntimeError('Conteo de triángulos del recurso GLB inválido')
                previous = triangles_by_resource.setdefault(resource_index, resource_triangles)
                if previous != resource_triangles:
                    raise RuntimeError('Instancias del mismo recurso GLB declaran conteos diferentes')
                resource_vertices = row.get('resource_vertices')
                node_vertices = row.get('vertices_per_primitive')
                if (not isinstance(resource_vertices, int) or isinstance(resource_vertices, bool) or
                        resource_vertices < 0 or not isinstance(node_vertices, int) or
                        isinstance(node_vertices, bool) or node_vertices < 0):
                    raise RuntimeError('Conteo de vértices del recurso GLB inválido')
                if resource_vertices != node_vertices:
                    raise RuntimeError('resource_vertices contradice vertices_per_primitive del nodo')
                previous_vertices = vertices_by_resource.setdefault(resource_index, resource_vertices)
                if previous_vertices != resource_vertices:
                    raise RuntimeError('Instancias del mismo recurso GLB declaran vértices diferentes')
            if (metrics.get('mesh_resources') != len(triangles_by_resource) or
                    set(triangles_by_resource) != set(range(len(triangles_by_resource))) or
                    metrics.get('max_resource_triangles') != max(triangles_by_resource.values(), default=0) or
                    set(vertices_by_resource) != set(triangles_by_resource) or
                    sum(vertices_by_resource.values()) != metrics.get('vertices_per_primitive') or
                    metrics.get('resource_vertex_count_basis') !=
                    'sum_mesh_resource_primitive_positions;resource_once;instances_not_multiplied'):
                raise RuntimeError('Los totales por recurso GLB no coinciden con las filas mesh')
            if metadata.get('design_plan'):
                validation_report = json.loads((directory / 'validation.json').read_text())
                if manifest.get('design_plan_check') != validation_report.get('design_plan_check'):
                    raise RuntimeError('El design_plan_check del manifest no coincide con validation.json vigente')
            asset_relative = directory.relative_to(ROOT).as_posix()
            build_inputs_snapshot = build_state.get('inputs', {})
            source_relative = asset_relative + '/source.py'
            metadata_relative = asset_relative + '/asset.json'
            if source_relative not in build_inputs_snapshot or metadata_relative not in build_inputs_snapshot:
                raise RuntimeError('La construcción carece de hashes de fuente o asset.json')
            metadata = json.loads((directory / 'asset.json').read_text())
            asset_provenance_path = directory / 'provenance.json'
            asset_provenance = (json.loads(asset_provenance_path.read_text())
                                if asset_provenance_path.is_file() else {})
            blender_version = benchmark_blender_version()
            blender_compatibility = blender_compatibility_report(blender_version)
            environment_report_path = stage / 'environment.json'
            if not environment_report_path.is_file():
                raise RuntimeError('El pipeline no produjo exports/environment.json')
            environment_report = json.loads(environment_report_path.read_text())
            if environment_report.get('compatibility_matrix_sha256') != blender_compatibility['matrix_sha256']:
                raise RuntimeError('La matriz de compatibilidad difiere entre export y empaquetado')
            if environment_report.get('compatibility_supported') is not blender_compatibility['supported']:
                raise RuntimeError('El estado supported no coincide con la matriz actual')
            render_report_path = directory / 'renders' / 'render-report.json'
            render_report = (json.loads(render_report_path.read_text())
                             if render_report_is_current and render_report_path.is_file() else {})
            render_version = render_report.get('blender_version')
            environment_version = environment_report.get('blender_version')
            expected_version_number = blender_compatibility['version']
            if (blender_version_number(environment_version) != expected_version_number or
                    (render_version and blender_version_number(render_version) != expected_version_number)):
                raise RuntimeError('Las versiones Blender de export, render y doctor no coinciden')
            environment_report['compatibility_status'] = blender_compatibility['declared_status']
            environment_report['compatibility_supported'] = blender_compatibility['supported']
            environment_report['compatibility_matrix_sha256'] = blender_compatibility['matrix_sha256']
            environment_report['render_engine'] = render_report.get('engine')
            environment_report['render_device'] = render_report.get('device')
            environment_report['render_fallback_requested'] = render_report.get('render_fallback_requested')
            environment_report['render_material_lighting_validated'] = render_report.get('material_lighting_validated')
            environment_report['render_emission_lighting_validated'] = render_report.get('emission_lighting_validated')
            environment_report_path.write_text(json.dumps(
                environment_report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
            validate_schema(environment_report, 'environment.schema.json', 'environment.json')
            if 'environment' not in manifest:
                raise RuntimeError('El manifest de importación carece del entorno Blender exportado')
            if manifest['environment'].get('blender_version') != environment_version:
                raise RuntimeError('El manifiesto y environment.json declaran distintas versiones Blender')
            if manifest['environment'].get('compatibility_matrix_sha256') != environment_report['compatibility_matrix_sha256']:
                raise RuntimeError('El manifiesto y environment.json difieren en la matriz Blender')
            manifest['environment'] = {
                'blender_version': environment_version,
                'blender_version_tuple': environment_report['blender_version_tuple'],
                'python_version': environment_report['python_version'],
                'platform': environment_report['platform'],
                'export_scale': environment_report['export_scale'],
                'source_up_axis': environment_report['source_up_axis'],
                'roblox_axis_mapping': environment_report['roblox_axis_mapping'],
                'render_report': 'renders/render-report.json',
                'compatibility_status': blender_compatibility['declared_status'],
                'compatibility_matrix_sha256': blender_compatibility['matrix_sha256'],
                'render_engine': render_report.get('engine'),
                'render_device': render_report.get('device'),
            }
            if manifest['environment']['render_engine'] != environment_report['render_engine'] or manifest['environment']['render_device'] != environment_report['render_device']:
                raise RuntimeError('El manifiesto y environment.json discrepan sobre motor/dispositivo')
            staged_environment = stage / 'environment.json'
            environment_inventory = [record for record in manifest.get('files', [])
                                     if record.get('path') == 'environment.json']
            if len(environment_inventory) != 1:
                raise RuntimeError('El inventario debe declarar environment.json exactamente una vez')
            environment_inventory[0]['bytes'] = staged_environment.stat().st_size
            environment_inventory[0]['sha256'] = file_hash(staged_environment)
            manifest['provenance'] = {
                'schema_version': 1,
                'exported_utc': datetime.now(timezone.utc).isoformat(),
                'repository_revision': benchmark_revision(),
                'repository_worktree': repository_worktree_status(),
                'platform': platform.platform(),
                'source_sha256': build_inputs_snapshot[source_relative],
                'asset_metadata_sha256': build_inputs_snapshot[metadata_relative],
                'asset_provenance': asset_provenance,
                'asset_provenance_sha256': (file_hash(asset_provenance_path)
                                            if asset_provenance_path.is_file() else None),
                'model_blend_sha256': build_state['model_sha256'],
                'build_input_sha256': build_inputs_snapshot,
                'blender': {**build_state['blender'],
                            'version': blender_version,
                            'compatibility_status': blender_compatibility['declared_status'],
                            'compatibility_supported': blender_compatibility['supported'],
                            'compatibility_matrix_sha256': blender_compatibility['matrix_sha256']},
                'export_pipeline_sha256': pipeline_hash,
                'export_tools_sha256': export_tool_hashes,
                'target_profile_sha256': metadata.get('target_profile_sha256'),
                'target_profile_values': metadata.get('target_profile_values', {}),
                'import_manifest_schema_sha256': import_manifest_schema_hash,
            }
            manifest_path.write_text(json.dumps(manifest, indent=2,
                                                ensure_ascii=False, allow_nan=False) + '\n')
            validate_schema(manifest,
                            'roblox-import-manifest.schema.json', 'roblox-import-manifest.json')
            staged_files = {relative: digest for relative, digest in
                            export_tree_snapshot(stage).items()
                            if not relative.endswith('/') and
                            relative != 'roblox-import-manifest.json'}
            declared_files = {record['path']: record['sha256']
                              for record in manifest.get('files', [])}
            declared_sizes = {record['path']: record['bytes']
                              for record in manifest.get('files', [])}
            if (len(declared_files) != len(manifest.get('files', [])) or
                    any(staged_files.get(path) != digest
                        for path, digest in declared_files.items()) or
                    not set(declared_files).issubset(staged_files) or
                    not (set(staged_files) - set(declared_files)).issubset(
                        preserved_package_files)):
                missing = sorted(set(declared_files) - set(staged_files))
                unexpected = sorted(set(staged_files) - set(declared_files))
                changed = sorted(path for path in set(staged_files).intersection(declared_files)
                                 if staged_files[path] != declared_files[path])
                raise RuntimeError('El manifest no coincide con los archivos staged: missing={}, '
                                   'unexpected={}, changed={}, staged_extra={}, preserved={}'.format(
                                       missing, unexpected, changed,
                                       sorted(set(staged_files) - set(declared_files)),
                                       sorted(preserved_package_files)))
            size_mismatches = sorted(path for path, expected_size in declared_sizes.items()
                                     if (stage / path).stat().st_size != expected_size)
            if size_mismatches:
                raise RuntimeError('Tamaños de archivos staged no coinciden con el manifest: ' +
                                   ', '.join(size_mismatches))
            inventory_by_path = {record['path']: record for record in manifest.get('files', [])}
            environment_record = inventory_by_path.get('environment.json')
            environment_manifest = json.loads((stage / 'environment.json').read_text())
            validate_schema(environment_manifest, 'environment.schema.json', 'environment.json')
            if (environment_record is None or
                    environment_record.get('sha256') != file_hash(stage / 'environment.json') or
                    environment_record.get('bytes') != (stage / 'environment.json').stat().st_size):
                raise RuntimeError('environment.json falta del inventario íntegro del paquete')
            animation_manifest_path = stage / 'animations' / 'manifest.json'
            if not animation_manifest_path.is_file():
                raise RuntimeError('El paquete staged carece de animations/manifest.json')
            animation_manifest = json.loads(animation_manifest_path.read_text())
            validate_schema(animation_manifest, 'animation-manifest.schema.json',
                            'animations/manifest.json')
            player_module = stage / 'animations' / 'animation-player.luau'
            if (animation_manifest.get('player_module') != 'animation-player.luau' or
                    not player_module.is_file() or player_module.stat().st_size <= 0 or
                    manifest.get('animation_player') != {
                        'module': 'animations/animation-player.luau',
                        'status': 'generated_pending_uploaded_ids'}):
                raise RuntimeError('El harness Luau de animación falta o contradice el import manifest')
            expected_animation_status = (
                'pending_studio_upload' if manifest.get('animations') else 'no_animations')
            animation_sidecar_records = animation_manifest.get('animations')
            player_animations = [animation for animation in manifest.get('animations', [])
                                 if animation.get('format') == 'fbx']
            expected_animation_records = [
                {key: animation[key] for key in (
                    'logical_id', 'name', 'format', 'file', 'file_bytes', 'file_sha256',
                    'duration_seconds', 'looped', 'resource_id', 'status')}
                for animation in player_animations]
            for record, animation in zip(expected_animation_records, player_animations):
                if 'priority' in animation:
                    record['priority'] = animation['priority']
                if 'active_joints' in animation:
                    record['active_joints'] = animation['active_joints']
                for key in ('channels', 'fps_expected', 'time_origin_seconds', 'time_range_seconds'):
                    if key in animation:
                        record[key] = animation[key]
                bindings = animation.get('bindings', [])
                verified_statuses = {'verified_in_glb', 'verified_in_fbx_round_trip'}
                record['verification'] = {
                    'round_trip_status': animation.get(
                        'round_trip_status',
                        'verified_in_glb' if animation.get('format') == 'glb' else 'not_checked'),
                    'binding_count': len(bindings),
                    'verified_binding_count': sum(
                        binding.get('round_trip_status') in verified_statuses
                        for binding in bindings if isinstance(binding, dict)),
                    'bindings': [{'source_node': binding.get('source_node'),
                                  'source_node_index': binding.get('source_node_index'),
                                  'path': binding.get('path'),
                                  'round_trip_status': binding.get('round_trip_status')}
                                 for binding in bindings if isinstance(binding, dict)],
                    'frame_range': animation.get('frame_range'),
                }
                validate_animation_verification(record)
            if (animation_manifest.get('asset_id') != manifest.get('asset_id') or
                    animation_manifest.get('status') != expected_animation_status or
                    animation_sidecar_records != expected_animation_records or
                    not isinstance(animation_manifest.get('interchange_animations', []), list)):
                raise RuntimeError('animations/manifest.json no coincide con los clips del handoff')
            texture_bake = metadata.get('texture_bake')
            if texture_bake:
                texture_manifest_path = stage / 'textures' / 'manifest.json'
                if not texture_manifest_path.is_file():
                    raise RuntimeError('El export staged carece de textures/manifest.json')
                texture_manifest = json.loads(texture_manifest_path.read_text())
                validate_schema(texture_manifest, 'texture-bake-manifest.schema.json',
                                'textures/manifest.json')
                texture_objects = texture_manifest.get('objects', [])
                expected_object_names = texture_bake.get('objects', [])
                if ([record.get('object') for record in texture_objects] != expected_object_names or
                        texture_manifest.get('resolution') != texture_bake.get('resolution') or
                        texture_manifest.get('margin_pixels') != texture_bake.get('margin', 8) or
                        any(record.get('uv_angle_limit_degrees', 66.0) !=
                            texture_bake.get('uv_angle_limit_degrees', 66.0)
                            for record in texture_objects) or
                        texture_manifest.get('maps') != texture_bake.get('maps')):
                    raise RuntimeError('El manifest de bake UV/materiales no coincide con asset.json')
                expected_slots = {'base_color': 'base_color', 'roughness': 'metallic_roughness',
                                  'metallic': 'metallic_roughness', 'normal': 'normal'}
                for index, record in enumerate(texture_objects, 1):
                    uv_check = record.get('uv_validation', {})
                    uv_min, uv_max = uv_check.get('uv_min'), uv_check.get('uv_max')
                    island_count = uv_check.get('island_count')
                    island_padding = uv_check.get('minimum_island_padding_pixels')
                    island_padding_status = uv_check.get('island_padding_status')
                    island_padding_valid = (
                        isinstance(island_count, int) and not isinstance(island_count, bool) and
                        island_count >= 1 and
                        ((island_count == 1 and island_padding_status == 'not_applicable' and
                          island_padding is None) or
                         (island_count > 1 and island_padding_status == 'measured' and
                          isinstance(island_padding, (int, float)) and
                          not isinstance(island_padding, bool) and
                          math.isfinite(island_padding) and
                          island_padding + 1e-4 >= texture_bake.get('margin', 8))))
                    uv_texcoord_index = record.get('uv_texcoord_index')
                    observed_padding = (min(uv_min[0], uv_min[1], 1 - uv_max[0], 1 - uv_max[1]) *
                                        texture_bake['resolution']
                                        if isinstance(uv_min, list) and len(uv_min) == 2 and
                                        isinstance(uv_max, list) and len(uv_max) == 2 else None)
                    if (record.get('atlas_index') != index or
                            isinstance(uv_texcoord_index, bool) or
                            not isinstance(uv_texcoord_index, int) or uv_texcoord_index < 0 or
                            record.get('resolution') != [texture_bake['resolution']] * 2 or
                            record.get('uv_angle_limit_degrees', 66.0) !=
                            texture_bake.get('uv_angle_limit_degrees', 66.0) or
                            record.get('margin_pixels') != texture_bake.get('margin', 8) or
                            set(record.get('maps', {})) != set(texture_bake['maps']) or
                            uv_check.get('status') != 'pass' or
                            observed_padding is None or observed_padding < 0 or
                            (isinstance(uv_min, list) and isinstance(uv_max, list) and
                             any(low > high for low, high in zip(uv_min, uv_max))) or
                            abs(uv_check.get('minimum_border_padding_pixels', -1) - observed_padding) > 1e-3 or
                            uv_check.get('nonfinite_loops') != 0 or
                            uv_check.get('out_of_bounds_loops') != 0 or
                            uv_check.get('degenerate_faces') != 0 or
                            uv_check.get('requested_margin_pixels') != texture_bake.get('margin', 8) or
                            not island_padding_valid):
                        raise RuntimeError('UV atlas inválido o contradictorio para ' +
                                           str(record.get('object')))
                    for map_name in texture_bake['maps']:
                        map_record = record.get('maps', {}).get(map_name)
                        if not isinstance(map_record, dict):
                            raise RuntimeError('Falta mapa {} del objeto {}'.format(
                                map_name, record.get('object')))
                        expected_filename = 'mesh-{:03d}-{}.png'.format(index, map_name)
                        packaged_map = inventory_by_path.get('textures/' + expected_filename)
                        binding = map_record.get('glb_binding')
                        validate_baked_texture_binding(
                            record, map_record, packaged_map, expected_filename,
                            expected_slots[map_name])
            animation_mismatches = []
            for animation in player_animations:
                file_record = inventory_by_path.get(animation.get('file'))
                if (file_record is None or
                        animation.get('file_sha256') != file_record.get('sha256') or
                        animation.get('file_bytes') != file_record.get('bytes') or
                        staged_files.get(animation.get('file')) != animation.get('file_sha256')):
                    animation_mismatches.append(animation.get('logical_id', animation.get('file')))
                if animation.get('format') == 'fbx':
                    bindings = animation.get('bindings')
                    if not isinstance(bindings, list):
                        raise RuntimeError('Clip FBX sin bindings estructurados: ' + str(animation.get('name')))
                    all_bindings_verified = bool(bindings) and all(
                        isinstance(binding, dict) and
                        binding.get('round_trip_status') == 'verified_in_fbx_round_trip'
                        for binding in bindings)
                    expected_status = 'pass' if all_bindings_verified else 'partial'
                    if animation.get('round_trip_status') != expected_status:
                        raise RuntimeError('Estado round-trip del clip FBX contradice sus bindings: ' +
                                            str(animation.get('name')))
            if animation_mismatches:
                raise RuntimeError('Las referencias de animación no coinciden con los archivos staged: ' +
                                   ', '.join(map(str, animation_mismatches)))
        hashes = {name: file_hash(path) for name, path in output_paths.items()}
        if any(path.stat().st_size == 0 for path in output_paths.values()):
            raise RuntimeError('La operación produjo un archivo vacío')
        if (not _build_inputs_match(build_state['inputs'], build_inputs(directory)) or
                blender_identity() != build_state['blender'] or
                file_hash(model) != build_state['model_sha256'] or
                file_hash(ROOT / 'tools' / 'blender' / 'pipeline.py') != pipeline_hash or
                (operation == 'export' and {relative: file_hash(ROOT / relative)
                                            for relative in EXPORT_TOOL_PATHS} != export_tool_hashes) or
                (operation == 'export' and file_hash(import_manifest_schema) != import_manifest_schema_hash) or
                (operation == 'export' and
                 (file_hash(asset_provenance_path) if asset_provenance_path.is_file() else None) !=
                 asset_provenance_hash) or
                (operation == 'export' and design_validation_hash is not None and
                 file_hash(directory / 'validation.json') != design_validation_hash) or
                (operation == 'export' and export_validation_hash is not None and
                 file_hash(directory / 'validation.json') != export_validation_hash) or
                (operation in ('render', 'export') and
                 file_hash(compatibility_path) != compatibility_hash)):
            raise RuntimeError('Las entradas cambiaron durante la operación')
        if transactional:
            if export_tree_snapshot(package_dir) != before:
                raise RuntimeError(package_name + ' cambió durante la operación; no se reemplazó')
            final_stage_snapshot = export_tree_snapshot(stage)  # Reject links/special files at commit time.
            if operation == 'export':
                final_stage_files = {relative: digest for relative, digest in
                                     final_stage_snapshot.items()
                                     if not relative.endswith('/') and
                                     relative != 'roblox-import-manifest.json'}
                expected_stage_files = dict(declared_files)
                expected_stage_files.update(preserved_package_files)
                if final_stage_files != expected_stage_files:
                    missing = sorted(set(expected_stage_files) - set(final_stage_files))
                    extra = sorted(set(final_stage_files) - set(expected_stage_files))
                    changed = sorted(path for path in set(final_stage_files) & set(expected_stage_files)
                                     if final_stage_files[path] != expected_stage_files[path])
                    raise RuntimeError('El paquete staged cambió después de validar el manifest; '
                                       'faltantes={}, extras={}, hashes_distintos={}'.format(
                                           missing, extra, changed))
                manifest_relative = 'roblox-import-manifest.json'
                if (final_stage_snapshot.get(manifest_relative) !=
                        hashes.get('exports/' + manifest_relative)):
                    raise RuntimeError('El manifest staged cambió después de validar su schema')
            backup = directory / ('.' + package_name + '-backup-' + uuid.uuid4().hex)
            committed = False
            if before is not None:
                package_dir.rename(backup)
            try:
                stage.rename(package_dir)
                stage = None
                record = {
                    'status': 'success', 'model_sha256': build_state['model_sha256'],
                    'pipeline_sha256': pipeline_hash, 'outputs': hashes}
                if compatibility_hash is not None:
                    record['compatibility_sha256'] = compatibility_hash
                if import_manifest_schema_hash is not None:
                    record['import_manifest_schema_sha256'] = import_manifest_schema_hash
                if export_tool_hashes is not None:
                    record['export_tool_sha256'] = export_tool_hashes
                if operation == 'export':
                    record['asset_provenance_sha256'] = asset_provenance_hash
                state['operations'][operation] = record
                write_state(directory, state)
                committed = True
            except Exception:
                failed_package = None
                rollback_error = None
                if package_dir.exists():
                    failed_package = directory / ('.' + package_name + '-failed-' + uuid.uuid4().hex)
                    try:
                        package_dir.rename(failed_package)
                    except OSError as exc:
                        rollback_error = exc
                if before is not None and backup.exists():
                    try:
                        backup.rename(package_dir)
                    except OSError as exc:
                        rollback_error = rollback_error or exc
                if failed_package is not None:
                    shutil.rmtree(failed_package, ignore_errors=True)
                if rollback_error:
                    raise RuntimeError('Falló el commit y también la restauración del paquete; '
                                        'backup conservado en ' + str(backup)) from rollback_error
                raise
            if before is not None:
                shutil.rmtree(backup, ignore_errors=True)
            if committed:
                return 0
        record = {'status': 'success', 'model_sha256': build_state['model_sha256'],
                  'pipeline_sha256': pipeline_hash, 'outputs': hashes}
        if compatibility_hash is not None:
            record['compatibility_sha256'] = compatibility_hash
        if import_manifest_schema_hash is not None:
            record['import_manifest_schema_sha256'] = import_manifest_schema_hash
        if export_tool_hashes is not None:
            record['export_tool_sha256'] = export_tool_hashes
        if operation == 'export':
            record['asset_provenance_sha256'] = asset_provenance_hash
        operations[operation] = record
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        operations[operation] = {'status': 'failed'}
        write_state(directory, state)
        raise
    finally:
        if stage and stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
    write_state(directory, state)
    return 0

def run_quality(directory, target=None, force_target=False):
    apply_requested_target(directory, target, force=force_target)
    os.environ['STUDIO_QUIET'] = '1'
    current = inspect_status(directory)
    if current['build'] != 'current':
        build(directory)
    operations = ['validate', 'render', 'export']
    if 'lod' in supported_operations(directory):
        operations.append('lod')
    for operation in operations:
        current = inspect_status(directory)
        if current['operations'].get(operation) == 'current':
            continue
        execute_operation(directory, operation)
        record = json.loads((directory / 'pipeline-state.json').read_text()).get(
            'operations', {}).get(operation, {})
        if record.get('status') != 'success':
            raise RuntimeError('Quality gate falló en {}: {}'.format(
                operation, json.dumps(record)))
    validation = json.loads((directory / 'validation.json').read_text())
    if validation.get('warnings'):
        print(json.dumps({'event': 'quality_warnings', 'warnings': validation['warnings']},
                         ensure_ascii=False), file=sys.stderr)
    if validation.get('status') != 'pass':
        raise RuntimeError('Quality gate rechazó la validación: {}'.format(
            json.dumps(validation.get('errors', []))))
    status = inspect_status(directory)
    if status['build'] != 'current' or any(
            value != 'current' for value in status['operations'].values()):
        raise RuntimeError('Quality gate incompleta: ' + json.dumps(status))
    compatibility = blender_compatibility_report(benchmark_blender_version())
    status['compatibility'] = compatibility
    status['technical_status'] = 'pass'
    status['status'] = ('pass' if compatibility['supported']
                        else 'pass_unverified_compatibility')
    return status

def run_blender_compatibility_smoke(report_path=None, keep_project=False, timeout=1800):
    """Run doctor plus a fresh generated asset through build/validate/render/export.

    A passing smoke is evidence for manual matrix review; it never edits the
    declared compatibility status automatically.
    """
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 60 <= timeout <= 7200:
        raise ValueError('timeout debe estar entre 60 y 7200 segundos')
    started = datetime.now(timezone.utc)
    run_id = started.strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:8]
    project_name = 'blender-smoke-' + uuid.uuid4().hex[:10]
    project_path = ROOT / 'projects' / project_name
    report_path = (Path(report_path).expanduser().resolve() if report_path else
                   ROOT / 'blender-smoke-reports' / (run_id + '.json'))
    if report_path.exists():
        raise FileExistsError('No se sobrescribe un reporte existente: ' + str(report_path))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    commands = []

    def run_step(label, arguments, step_timeout=60):
        command = [sys.executable, str(ROOT / 'tools' / 'studio.py'), *arguments]
        record = {'name': label, 'command': command, 'started_utc': datetime.now(timezone.utc).isoformat()}
        try:
            result = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True,
                                    timeout=step_timeout)
            record.update({'exit_code': result.returncode,
                           'status': 'pass' if result.returncode == 0 else 'fail',
                           'stdout': result.stdout[-12000:], 'stderr': result.stderr[-12000:]})
        except subprocess.TimeoutExpired as exc:
            record.update({'exit_code': None, 'status': 'timeout',
                           'stdout': str(exc.stdout or '')[-12000:],
                           'stderr': str(exc.stderr or '')[-12000:]})
        except OSError as exc:
            record.update({'exit_code': None, 'status': 'error',
                           'error': '{}: {}'.format(type(exc).__name__, str(exc)[:1000])})
        record['finished_utc'] = datetime.now(timezone.utc).isoformat()
        commands.append(record)
        return record

    run_step('doctor', ['doctor'])
    doctor_result = None
    generation_result = None
    try:
        doctor_result = json.loads(commands[-1].get('stdout', '{}'))
    except (ValueError, TypeError):
        pass
    if commands[-1]['status'] == 'pass':
        run_step('project_init', ['project', 'init', project_name])
        if commands[-1]['status'] == 'pass':
            run_step('build_validate_render_export', [
                'generate', 'smoke-frame', '--project', project_name,
                '--generator', 'structural-frame', '--seed', '71821',
                '--parameters', json.dumps({'width': 2.0, 'depth': 1.5, 'height': 1.8,
                                            'bays': 1, 'levels': 1, 'thickness': 0.12})],
                step_timeout=timeout)
            try:
                generation_result = json.loads(commands[-1].get('stdout', '{}'))
            except (ValueError, TypeError):
                generation_result = None

    asset_path = project_path / 'assets' / 'smoke-frame'
    pipeline_state = None
    operation_evidence = {}
    render_report = None
    if asset_path.is_dir():
        state_path = asset_path / 'pipeline-state.json'
        if state_path.is_file():
            try:
                pipeline_state = json.loads(state_path.read_text())
            except (OSError, ValueError):
                pipeline_state = None
        for operation in ('build', 'validate', 'render', 'export'):
            summary_path = asset_path / 'logs' / (operation + '.json')
            if summary_path.is_file():
                try:
                    summary = json.loads(summary_path.read_text())
                    log_path = asset_path / summary.get('log', '')
                    summary['log_sha256'] = file_hash(log_path) if log_path.is_file() else None
                    operation_evidence[operation] = summary
                except (OSError, ValueError, TypeError) as exc:
                    operation_evidence[operation] = {
                        'status': 'unreadable_summary',
                        'error': '{}: {}'.format(type(exc).__name__, str(exc)[:500])}
        render_report_path = asset_path / 'renders' / 'render-report.json'
        if render_report_path.is_file():
            try:
                render_report = json.loads(render_report_path.read_text())
            except (OSError, ValueError):
                render_report = None
        doctor_compatibility = (doctor_result.get('compatibility')
                                if isinstance(doctor_result, dict) else None)
        if not isinstance(doctor_compatibility, dict):
            doctor_compatibility = {}
        expected_version = doctor_compatibility.get('version')
        observed_versions = {'doctor': expected_version,
                             **{operation: None for operation in
                                ('build', 'validate', 'render', 'export')}}
        for operation, summary in operation_evidence.items():
            raw_version = (summary.get('environment') or {}).get('blender_version')
            match = re.search(r'\b(\d+\.\d+\.\d+)\b', raw_version or '')
            observed_versions[operation] = match.group(1) if match else None
        report_tuple = (render_report or {}).get('blender_version_tuple')
        observed_versions['render_report'] = (
            '.'.join(str(value) for value in report_tuple)
            if isinstance(report_tuple, list) and len(report_tuple) >= 3 else None)
        version_consistency = (
            'pass' if expected_version and all(
                version == expected_version for version in observed_versions.values()) else
            'unverified' if any(version is None for version in observed_versions.values()) else
            'mismatch')
        artifact_checks = {}
        artifact_evidence = {}
        for key, relative in (
                ('validation', 'validation.json'),
                ('render', 'renders/render-report.json'),
                ('glb_inspection', 'exports/glb-inspection.json'),
                ('fbx_inspection', 'exports/fbx-inspection.json'),
                ('import_manifest', 'exports/roblox-import-manifest.json')):
            path = asset_path / relative
            try:
                artifact_checks[key] = json.loads(path.read_text()) if path.is_file() else None
            except (OSError, ValueError):
                artifact_checks[key] = None
            if path.is_file():
                try:
                    artifact_evidence[key] = {
                        'path': relative,
                        'bytes': path.stat().st_size,
                        'sha256': file_hash(path),
                    }
                except OSError:
                    artifact_evidence[key] = None
            else:
                artifact_evidence[key] = None
        def nested_dict(value, key):
            child = value.get(key) if isinstance(value, dict) else None
            return child if isinstance(child, dict) else {}

        manifest_check = artifact_checks['import_manifest']
        artifact_statuses_ok = (
            isinstance(artifact_checks['validation'], dict) and
            artifact_checks['validation'].get('status') == 'pass' and
            isinstance(artifact_checks['render'], dict) and
            artifact_checks['render'].get('status') == 'success' and
            artifact_checks['render'].get('engine') in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE', 'CYCLES') and
            artifact_checks['render'].get('material_lighting_validated') is True and
            artifact_checks['render'].get('emission_lighting_validated') is True and
            artifact_checks['render'].get('device_status') in (
                'forced_cpu', 'render_succeeded_backend_unverified') and
            isinstance(artifact_checks['glb_inspection'], dict) and
            artifact_checks['glb_inspection'].get('inspection_level') == 'binary' and
            isinstance(artifact_checks['fbx_inspection'], dict) and
            artifact_checks['fbx_inspection'].get('status') == 'pass' and
            nested_dict(manifest_check, 'evidence').get('exchange_valid') == 'pass' and
            nested_dict(manifest_check, 'export_validation').get('status') == 'pass')
        operation_summaries_ok = all(
            operation_evidence.get(operation, {}).get('status') == 'success' and
            operation_evidence[operation].get('exit_code') == 0
            for operation in ('build', 'validate', 'render', 'export'))
        required_ok = (commands and commands[0]['status'] == 'pass' and
                       any(step['name'] == 'build_validate_render_export' and step['status'] == 'pass'
                           for step in commands) and
                       isinstance(generation_result, dict) and generation_result.get('status') == 'pass' and
                       isinstance(pipeline_state, dict) and
                       nested_dict(pipeline_state, 'build').get('status') == 'success' and
                       all(nested_dict(nested_dict(pipeline_state, 'operations'), op).get('status') == 'success'
                           for op in ('validate', 'render', 'export')) and
                       version_consistency == 'pass' and
                       operation_summaries_ok and artifact_statuses_ok and
                       all(isinstance(artifact_evidence.get(key), dict) and
                           artifact_evidence[key].get('sha256') and
                           artifact_evidence[key].get('bytes', 0) > 0
                           for key in artifact_evidence) and
                       all((asset_path / relative).is_file()
                           for relative in ('model.blend', 'validation.json', 'renders/render-report.json',
                                            'exports/model.glb', 'exports/model.fbx',
                                            'exports/roblox-import-manifest.json')))
    else:
        required_ok = False
        version_consistency = 'unverified'
        doctor_compatibility = (doctor_result.get('compatibility')
                                if isinstance(doctor_result, dict) else None)
        observed_versions = {'doctor': (doctor_compatibility.get('version')
                                        if isinstance(doctor_compatibility, dict) else None)}
        artifact_checks = {key: None for key in
                           ('validation', 'render', 'glb_inspection', 'fbx_inspection', 'import_manifest')}
    report = {
        'schema_version': 1,
        'run_id': run_id,
        'repository': {
            'head': benchmark_revision(),
            'worktree': repository_worktree_status(),
            'compatibility_matrix_sha256': (doctor_compatibility.get('matrix_sha256')
                                            if isinstance(doctor_compatibility, dict) else None),
        },
        'status': 'pass' if required_ok else 'fail',
        'started_utc': started.isoformat(),
        'finished_utc': datetime.now(timezone.utc).isoformat(),
        'host_python': sys.version.split()[0],
        'platform': platform.platform(),
        'doctor': doctor_result,
        'compatibility_matrix_status': (doctor_result.get('compatibility_status')
                                        if isinstance(doctor_result, dict) else None),
        'version_consistency': version_consistency,
        'observed_versions': observed_versions,
        'compatibility_matrix_updated': False,
        'matrix_review': 'required_manual_review' if required_ok else 'not_eligible',
        'required_operations': ['doctor', 'build', 'validate', 'render', 'export'],
        'commands': commands,
        'pipeline_state': pipeline_state,
        'operation_evidence': operation_evidence,
        'artifact_evidence': artifact_evidence,
        'artifact_checks': {
            key: ('pass' if key == 'glb_inspection' and isinstance(value, dict) and
                  value.get('inspection_level') == 'binary' else
                  (value or {}).get('status') if isinstance(value, dict) else None)
            for key, value in artifact_checks.items()},
        'asset': (str(asset_path.relative_to(ROOT)) if asset_path.is_relative_to(ROOT) else None),
        'report_path': str(report_path),
        'project_preserved': bool(project_path.exists() and (keep_project or not required_ok)),
        'limitations': [
            'Un smoke aprobado acredita este flujo local en la versión observada; no verifica importación en Roblox Studio.',
            'La matriz de compatibilidad no se actualiza automáticamente; revisar el reporte antes de declarar soporte.',
            'El asset de prueba es un structural-frame generado y no cubre geometría, rigging o materiales de todos los perfiles.'
        ],
    }
    validate_schema(report, 'blender-smoke.schema.json', 'reporte de Blender smoke')
    if project_path.exists() and required_ok and not keep_project:
        shutil.rmtree(project_path)
        report['project_preserved'] = False
    validate_schema(report, 'blender-smoke.schema.json', 'reporte de Blender smoke')
    temporary_report = report_path.with_name('.' + report_path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary_report.open('x', encoding='utf-8') as stream:
            stream.write(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary_report, report_path)
        except FileExistsError:
            raise FileExistsError('No se sobrescribe un reporte existente: ' + str(report_path))
    finally:
        if temporary_report.exists():
            temporary_report.unlink()
    return report

def inspect_status(directory):
    """Comprueba huellas sin ejecutar Blender ni modificar archivos."""
    if not directory.is_dir():
        raise FileNotFoundError('No existe el asset: ' + str(directory))
    path = directory / 'pipeline-state.json'
    outputs_by_operation = supported_operations(directory)
    result = {'build': 'not_built', 'operations': {key: 'not_run' for key in outputs_by_operation},
              'visual_review': 'not_reviewed'}
    if not path.is_file():
        return result
    state = json.loads(path.read_text())
    build_state = state.get('build', {})
    previous = build_state.get('status')
    if previous != 'success':
        result['build'] = previous if previous in ('failed', 'running') else 'unknown'
    else:
        model = directory / 'model.blend'
        try:
            current = (_build_inputs_match(build_state.get('inputs'), build_inputs(directory)) and
                       blender_identity() == build_state.get('blender') and
                       model.is_file() and file_hash(model) == build_state.get('model_sha256'))
        except (OSError, RuntimeError):
            current = False
        result['build'] = 'current' if current else 'stale'
    for operation, expected in outputs_by_operation.items():
        record = state.get('operations', {}).get(operation)
        if not record:
            continue
        previous = record.get('status')
        if previous != 'success':
            result['operations'][operation] = previous if previous in ('failed', 'running') else 'unknown'
            continue
        if result['build'] != 'current' or record.get('model_sha256') != build_state.get('model_sha256'):
            result['operations'][operation] = 'stale'
            continue
        try:
            pipeline_current = file_hash(ROOT / 'tools' / 'blender' / 'pipeline.py') == record.get('pipeline_sha256')
        except OSError:
            pipeline_current = False
        if not pipeline_current:
            result['operations'][operation] = 'stale'
            continue
        if operation == 'export':
            try:
                manifest_schema_current = (
                    file_hash(ROOT / 'schemas' / 'roblox-import-manifest.schema.json') ==
                    record.get('import_manifest_schema_sha256'))
                export_tools_current = ({relative: file_hash(ROOT / relative)
                                         for relative in EXPORT_TOOL_PATHS} ==
                                        record.get('export_tool_sha256'))
                current_provenance_hash = (file_hash(directory / 'provenance.json')
                                           if (directory / 'provenance.json').is_file() else None)
                asset_provenance_current = (
                    current_provenance_hash == record.get('asset_provenance_sha256'))
            except OSError:
                manifest_schema_current = False
                export_tools_current = False
                asset_provenance_current = False
            if (not manifest_schema_current or not export_tools_current or
                    not asset_provenance_current):
                result['operations'][operation] = 'stale'
                continue
        if operation == 'render':
            try:
                compatibility_current = (
                    file_hash(ROOT / 'config' / 'blender-compatibility.json') ==
                    record.get('compatibility_sha256'))
            except OSError:
                compatibility_current = False
            if not compatibility_current:
                result['operations'][operation] = 'stale'
                continue
        hashes = record.get('outputs', {})
        if set(hashes) != set(expected):
            result['operations'][operation] = 'stale'
            continue
        if any(not (directory / name).is_file() for name in expected):
            result['operations'][operation] = 'missing'
            continue
        result['operations'][operation] = ('current' if all(file_hash(directory / name) == hashes[name] for name in expected) else 'stale')
    result['visual_review'] = visual_review_status(directory, result)
    return result

VISUAL_REVIEW_CRITERIA = ('recognition', 'silhouette', 'proportions', 'materials',
                          'connections', 'multi_angle', 'readability')

def visual_review_status(directory, pipeline_status):
    review_path = directory / 'visual-review.json'
    if not review_path.is_file():
        return 'not_reviewed'
    image_names = ('renders/contact-sheet.png', 'renders/thumbnail.png')
    if any(not (directory / relative).is_file() for relative in image_names):
        return 'missing'
    if pipeline_status.get('build') != 'current' or pipeline_status.get(
            'operations', {}).get('render') != 'current':
        return 'stale'
    try:
        review = json.loads(review_path.read_text())
        scores = review.get('scores')
        expected_images = review.get('render_sha256', {})
        findings = review.get('findings')
        if (review.get('schema_version') != 1 or
                not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip() or
                not isinstance(review.get('summary'), str) or not review['summary'].strip() or
                not isinstance(scores, dict) or not scores or
                any(key not in VISUAL_REVIEW_CRITERIA or isinstance(score, bool) or
                    not isinstance(score, int) or not 1 <= score <= 5
                    for key, score in scores.items()) or
                not isinstance(findings, list) or
                any(not isinstance(item, str) or not item.strip() for item in findings) or
                not isinstance(expected_images, dict) or set(expected_images) != set(image_names) or
                any(not isinstance(digest, str) or len(digest) != 64
                    for digest in expected_images.values())):
            return 'stale'
        current_images = {relative: file_hash(directory / relative) for relative in image_names}
        return 'current' if expected_images == current_images else 'stale'
    except (OSError, ValueError, AttributeError):
        return 'stale'

def parse_visual_scores(specifications):
    scores = {}
    for specification in specifications:
        key, separator, raw_score = specification.partition('=')
        if not separator or key not in VISUAL_REVIEW_CRITERIA or key in scores:
            raise ValueError('score debe ser CRITERIO=1..5 sin repetir; criterios: ' +
                             ', '.join(VISUAL_REVIEW_CRITERIA))
        try:
            score = int(raw_score)
        except ValueError:
            raise ValueError('La puntuación visual debe ser un entero entre 1 y 5')
        if not 1 <= score <= 5:
            raise ValueError('La puntuación visual debe ser un entero entre 1 y 5')
        scores[key] = score
    if not scores:
        raise ValueError('Registra al menos una puntuación visual')
    return scores

def record_visual_review(directory, reviewer, summary, scores, findings=()):
    reviewer = reviewer.strip() if isinstance(reviewer, str) else ''
    summary = summary.strip() if isinstance(summary, str) else ''
    if not reviewer or not summary:
        raise ValueError('reviewer y summary deben contener texto')
    if not isinstance(findings, (list, tuple)) or any(
            not isinstance(item, str) or not item.strip() for item in findings):
        raise ValueError('findings debe contener textos no vacíos')
    if (not isinstance(scores, dict) or not scores or
            any(key not in VISUAL_REVIEW_CRITERIA or isinstance(score, bool) or
                not isinstance(score, int) or not 1 <= score <= 5
                for key, score in scores.items())):
        raise ValueError('scores debe contener criterios visuales con valores enteros entre 1 y 5')
    status = inspect_status(directory)
    if status.get('build') != 'current' or status.get('operations', {}).get('render') != 'current':
        raise RuntimeError('La revisión requiere build y renders actuales')
    images = ('renders/contact-sheet.png', 'renders/thumbnail.png')
    hashes = {}
    for relative in images:
        image_path = directory / relative
        if not image_path.is_file():
            raise FileNotFoundError('Falta imagen para revisar: ' + relative)
        hashes[relative] = file_hash(image_path)
    record = {'schema_version': 1,
              'reviewed_utc': datetime.now(timezone.utc).isoformat(),
              'reviewer': reviewer,
              'summary': summary,
              'scores': scores,
              'findings': [item.strip() for item in findings],
              'render_sha256': hashes}
    (directory / 'visual-review.json').write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    return record

def inspect_asset(directory):
    metadata_path = directory / 'asset.json'
    metadata = json.loads(metadata_path.read_text())
    artifacts = ['asset.json', 'source.py', 'provenance.json', 'CHANGELOG.md',
                 'model.blend', 'validation.json',
                 'renders/contact-sheet.png', 'renders/thumbnail.png',
                 'exports/model.glb', 'exports/model.fbx', 'exports/glb-inspection.json',
                 'exports/fbx-inspection.json', 'exports/roblox-import-manifest.json', 'pipeline-state.json',
                 'visual-review.json']
    artifacts.extend(operation_outputs(directory, 'lod')
                     if 'lod' in supported_operations(directory) else [])
    files = {}
    for relative in artifacts:
        path = directory / relative
        files[relative] = {'exists': path.is_file(),
                           'bytes': path.stat().st_size if path.is_file() else None}
    return {'manifest': metadata, 'pipeline': inspect_status(directory), 'artifacts': files}

def dimension_fit_percent(entry, dimensions_m):
    actual = entry.get('dimensions_m')
    if actual is None:
        actual = entry.get('nominal_dimensions_m')
    if (not isinstance(actual, list) or len(actual) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or value <= 0 for value in actual)):
        return None
    expected = sorted(dimensions_m)
    measured = sorted(actual)
    return max(abs(value - target) / target for value, target in zip(measured, expected)) * 100.0

def matches(entry, category=None, tag=None, query=None, approval=None,
            dimensions_m=None, dimension_tolerance=0.15):
    """Filtra metadatos sin asumir que los campos opcionales existen."""
    if category and entry.get('category') != category:
        return False
    if approval and entry.get('approval') != approval:
        return False
    tags = entry.get('tags', [])
    if not isinstance(tags, list):
        tags = []
    if tag and normalize_search_text(tag) not in [normalize_search_text(t) for t in tags if isinstance(t, str)]:
        return False
    fields = [entry.get(key, '') for key in ('id', 'name', 'description', 'category', 'style', 'symbol', 'kind')]
    fields.extend(tags if isinstance(tags, list) else [])
    searchable = ' '.join(str(value) for value in fields if value is not None)
    if query and normalize_search_text(query) not in normalize_search_text(searchable):
        return False
    if dimensions_m is not None:
        fit = dimension_fit_percent(entry, dimensions_m)
        if fit is None or fit > dimension_tolerance * 100.0:
            return False
    return True

def benchmark_blender_version():
    result = subprocess.run([blender(), '--version'], capture_output=True, text=True,
                            check=True, timeout=20)
    return result.stdout.splitlines()[0]

def blender_version_number(value):
    match = re.search(r'\b(\d+\.\d+\.\d+)\b', value or '')
    return match.group(1) if match else None

def blender_compatibility_report(version_text):
    match = re.search(r'\b(\d+\.\d+\.\d+)\b', version_text or '')
    version = match.group(1) if match else None
    matrix_path = ROOT / 'config' / 'blender-compatibility.json'
    matrix = json.loads(matrix_path.read_text())
    required = matrix.get('required_smoke_operations', [])
    entry = next((item for item in matrix.get('matrix', [])
                  if item.get('version') == version), None)
    verified = entry.get('verified_operations', []) if entry else []
    pending = [operation for operation in required if operation not in verified]
    declared_status = entry.get('status') if entry else 'not_in_matrix'
    supported = declared_status == 'verified_current_tree' and not pending
    return {'version': version, 'declared_status': declared_status,
            'supported': supported, 'required_operations': required,
            'verified_operations': verified, 'pending_operations': pending,
            'matrix': str(matrix_path.relative_to(ROOT)),
            'matrix_sha256': file_hash(matrix_path)}

def benchmark_revision():
    try:
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(ROOT),
                                capture_output=True, text=True, check=True, timeout=5)
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None

def repository_worktree_status():
    try:
        result = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=all'],
                                cwd=str(ROOT), capture_output=True, text=True,
                                check=True, timeout=5)
        changed = [line[3:].strip() for line in result.stdout.splitlines() if line.strip()]
        return {'dirty': bool(changed), 'changed_paths': changed}
    except (OSError, subprocess.SubprocessError):
        return {'dirty': None, 'changed_paths': []}

def repository_worktree_fingerprint():
    """Hash tracked diffs and untracked file contents for benchmark isolation."""
    digest = hashlib.sha256()
    process = None
    try:
        process = subprocess.Popen(
            ['git', 'diff', '--binary', 'HEAD'], cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with process.stdout:
            while True:
                chunk = process.stdout.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        if process.wait(timeout=30) != 0:
            return None
        listing = subprocess.run(
            ['git', 'ls-files', '--others', '--exclude-standard', '-z'], cwd=str(ROOT),
            capture_output=True, check=True, timeout=10)
        for raw_path in sorted(item for item in listing.stdout.split(b'\0') if item):
            path = ROOT / raw_path.decode('utf-8', errors='surrogateescape')
            digest.update(b'untracked\0' + raw_path + b'\0')
            if path.is_symlink():
                digest.update(b'link\0' + os.readlink(path).encode('utf-8', errors='surrogateescape'))
            elif path.is_file():
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(chunk)
            else:
                digest.update(b'missing-or-special')
        return digest.hexdigest()
    except (OSError, subprocess.SubprocessError):
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        return None

def benchmark_start(task_id, condition, prompt_file, model, replicate_id=None):
    task_id = name(task_id)
    if condition not in ('A', 'B', 'C', 'D'):
        raise ValueError('condition debe ser A, B, C o D')
    if not isinstance(model, str) or not model.strip():
        raise ValueError('model debe identificar el modelo usado')
    if replicate_id is not None:
        replicate_id = name(replicate_id)
        if len(replicate_id) > 80:
            raise ValueError('replicate_id no puede superar 80 caracteres')
    prompt_path = Path(prompt_file).expanduser().resolve()
    if not prompt_path.is_file():
        raise FileNotFoundError('No existe el prompt: ' + str(prompt_path))
    template = json.loads((ROOT / 'benchmarks' / 'record.template.json').read_text())
    started = datetime.now(timezone.utc)
    version = benchmark_blender_version()
    revision = benchmark_revision()
    if replicate_id is not None:
        for existing_path in (ROOT / 'benchmarks' / 'runs').glob('*/record.json'):
            try:
                existing = json.loads(existing_path.read_text())
            except (OSError, ValueError):
                continue
            if (existing.get('task_id') == task_id and
                    existing.get('condition') == condition and
                    existing.get('replicate_id') == replicate_id):
                raise ValueError('replicate_id ya existe para esta tarea/condición: ' + replicate_id)
    run_id = '{}-{}-{}'.format(task_id, condition.lower(), uuid.uuid4().hex[:8])
    run_dir = ROOT / 'benchmarks' / 'runs' / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    record = template
    record.update({
        'run_id': run_id,
        'task_id': task_id,
        'condition': condition,
        'replicate_id': replicate_id,
        'prompt_sha256': file_hash(prompt_path),
        'prompt_file': str(prompt_path),
        'model': model.strip(),
        'started_utc': started.isoformat(),
        'machine': platform.platform(),
        'blender_version': version,
        'repository_revision': revision,
        'repository_worktree_sha256': repository_worktree_fingerprint(),
    })
    (run_dir / 'record.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    return {'run_id': run_id, 'record': str((run_dir / 'record.json').relative_to(ROOT))}

def benchmark_finish(run_id, project, asset, iterations=None, tokens_in=None,
                     tokens_out=None, human_interventions=None,
                     visual_reviewed=None, reviewers_blinded=None):
    run_id = name(run_id)
    project = name(project)
    asset = name(asset)
    record_path = ROOT / 'benchmarks' / 'runs' / run_id / 'record.json'
    if not record_path.is_file():
        raise FileNotFoundError('No existe la ejecución: ' + run_id)
    record = json.loads(record_path.read_text())
    if record.get('finished_utc'):
        raise ValueError('La ejecución ya fue cerrada: ' + run_id)
    for field, value in (('iteration_count', iterations), ('tokens_in', tokens_in),
                         ('tokens_out', tokens_out), ('human_interventions', human_interventions)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError(field + ' debe ser entero no negativo')
        record[field] = value
    record['visual_review']['available'] = visual_reviewed
    record['visual_review']['reviewers_blinded'] = reviewers_blinded
    finished = datetime.now(timezone.utc)
    started = datetime.fromisoformat(record['started_utc'])
    record['finished_utc'] = finished.isoformat()
    record['time_seconds'] = round(max(0.0, (finished - started).total_seconds()), 3)

    directory = asset_dir(project, asset)
    if not directory.is_dir():
        raise FileNotFoundError('No existe el asset del benchmark: ' + str(directory))
    status = inspect_status(directory)
    record['technical']['pipeline_status'] = status
    metadata_path = directory / 'asset.json'
    metadata = json.loads(metadata_path.read_text()) if metadata_path.is_file() else {}
    validation_path = directory / 'validation.json'
    if validation_path.is_file():
        validation = json.loads(validation_path.read_text())
        dimensions_target_met = None
        target = metadata.get('dimensions_m')
        if target is None:
            target = metadata.get('design_dimensions_m')
        actual = validation.get('dimensions')
        if target is not None:
            try:
                dimensions_target_met = bool(
                    isinstance(actual, list) and len(actual) == 3 and
                    isinstance(target, list) and len(target) == 3 and
                    all(isinstance(a, (int, float)) and math.isfinite(a) and
                        isinstance(b, (int, float)) and math.isfinite(b) and
                        abs(a - b) <= max(b * 0.05, 0.001) for a, b in zip(actual, target)))
            except TypeError:
                dimensions_target_met = False
        technical = record['technical']
        technical.update({
            'validation_status': validation.get('status', ''),
            'dimensions_target_met': dimensions_target_met,
            'vertices': validation.get('vertices'),
            'triangles': validation.get('triangles'),
            'objects': validation.get('objects'),
            'errors': validation.get('errors', []),
            'warnings': validation.get('warnings', []),
        })
        technical['accepted'] = (validation.get('status') == 'pass' and dimensions_target_met is not False)

    durations = []
    pipeline_operations = ['build', 'validate', 'render', 'export']
    if 'lod' in supported_operations(directory):
        pipeline_operations.append('lod')
    for operation in pipeline_operations:
        summary_path = directory / 'logs' / (operation + '.json')
        if summary_path.is_file():
            summary = json.loads(summary_path.read_text())
            operation_started = summary.get('started_utc')
            fresh = False
            if isinstance(operation_started, str):
                try:
                    fresh = datetime.fromisoformat(operation_started) >= started
                except ValueError:
                    fresh = False
            if fresh and isinstance(summary.get('duration_seconds'), (int, float)):
                durations.append(float(summary['duration_seconds']))
    record['pipeline_seconds'] = round(sum(durations), 3) if durations else None
    artifact_names = ['asset.json', 'source.py', 'provenance.json', 'CHANGELOG.md',
                      'model.blend', 'validation.json', 'visual-review.json',
                      'renders/contact-sheet.png', 'renders/thumbnail.png',
                      'exports/model.glb', 'exports/model.fbx']
    if 'lod' in supported_operations(directory):
        artifact_names.extend(operation_outputs(directory, 'lod'))
    artifact_files = [directory / relative for relative in artifact_names]
    project_root = directory.parents[1].resolve()
    dependencies = metadata.get('dependencies', [])
    if isinstance(dependencies, list):
        for dependency in dependencies:
            if not isinstance(dependency, str) or not dependency:
                continue
            candidate = (project_root / dependency).resolve()
            try:
                candidate.relative_to(project_root)
            except ValueError:
                continue
            artifact_files.append(candidate)
    for operation in pipeline_operations:
        artifact_files.extend((directory / 'logs' / (operation + '.json'),
                               directory / 'logs' / (operation + '.log')))
    history = directory / 'logs' / 'history'
    if history.is_dir():
        artifact_files.extend(path for path in history.rglob('*') if path.is_file())
    artifacts = {}
    for path in artifact_files:
        if path.is_file():
            root_relative = str(path.relative_to(ROOT))
            if root_relative not in record['artifact_paths']:
                record['artifact_paths'].append(root_relative)
            artifacts[root_relative] = file_hash(path)
    record['artifact_sha256'] = artifacts
    temporary = record_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(record_path)
    return record

def _benchmark_range(values):
    if not values:
        return {'n': 0, 'median': None, 'min': None, 'max': None}
    return {'n': len(values), 'median': statistics.median(values),
            'min': min(values), 'max': max(values)}

BENCHMARK_SERIES_FIELDS = ('prompt_sha256', 'model', 'machine',
                           'blender_version', 'repository_revision',
                           'repository_worktree_sha256')
BENCHMARK_SERIES_REQUIRED = ('prompt_sha256', 'model', 'machine', 'blender_version',
                             'repository_worktree_sha256')

def benchmark_series(record):
    """Return a stable compatibility identity and metadata for one run."""
    metadata = {field: record.get(field) for field in BENCHMARK_SERIES_FIELDS}
    encoded = json.dumps(metadata, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    series_id = hashlib.sha256(encoded).hexdigest()[:16]
    eligible = all(isinstance(metadata[field], str) and metadata[field].strip()
                   for field in BENCHMARK_SERIES_REQUIRED)
    return series_id, metadata, eligible

def benchmark_summary(task_id=None, condition=None):
    if task_id is not None:
        task_id = name(task_id)
    if condition is not None and condition not in ('A', 'B', 'C', 'D'):
        raise ValueError('condition debe ser A, B, C o D')
    groups = {}
    runs = ROOT / 'benchmarks' / 'runs'
    if not runs.is_dir():
        return []
    for path in sorted(runs.glob('*/record.json')):
        record = json.loads(path.read_text())
        if not record.get('finished_utc'):
            continue
        if task_id and record.get('task_id') != task_id:
            continue
        if condition and record.get('condition') != condition:
            continue
        series_id, _series, _eligible = benchmark_series(record)
        key = (record.get('task_id'), record.get('condition'), series_id)
        groups.setdefault(key, []).append(record)
    result = []
    metric_fields = ('time_seconds', 'pipeline_seconds', 'iteration_count', 'tokens_in', 'tokens_out', 'human_interventions')
    score_fields = ('recognition_silhouette', 'proportions', 'style_fit',
                    'construction_components', 'render_legibility')
    series_coverage = {}
    for (task, variant, series_id), records in groups.items():
        series_coverage.setdefault((task, series_id), {})[variant] = len(records)
    comparison_coverage = {}
    for (task, _variant, series_id), records in groups.items():
        row = comparison_coverage.setdefault((task, series_id), {})
        row[_variant] = len(records)
    comparisons = {}
    for (task, series_id), coverage in comparison_coverage.items():
        variants = sorted(coverage)
        for left_index, left in enumerate(variants):
            for right in variants[left_index + 1:]:
                left_records = groups[(task, left, series_id)]
                right_records = groups[(task, right, series_id)]
                paired_metrics = {}
                for field in metric_fields:
                    left_values = [record[field] for record in left_records
                                   if isinstance(record.get(field), (int, float)) and
                                   not isinstance(record[field], bool) and math.isfinite(record[field])]
                    right_values = [record[field] for record in right_records
                                    if isinstance(record.get(field), (int, float)) and
                                    not isinstance(record[field], bool) and math.isfinite(record[field])]
                    left_median = statistics.median(left_values) if left_values else None
                    right_median = statistics.median(right_values) if right_values else None
                    paired_metrics[field] = {
                        'left_median': left_median, 'right_median': right_median,
                        'median_difference_right_minus_left': (
                            right_median - left_median
                            if left_median is not None and right_median is not None else None),
                        'left_n': len(left_values), 'right_n': len(right_values),
                    }
                def replicate_map(records):
                    grouped = {}
                    for record in records:
                        replicate = record.get('replicate_id')
                        if isinstance(replicate, str) and replicate:
                            grouped.setdefault(replicate, []).append(record)
                    unique = {key: values[0] for key, values in grouped.items()
                              if len(values) == 1}
                    conflicts = sorted(key for key, values in grouped.items() if len(values) != 1)
                    return unique, conflicts

                left_by_replicate, left_conflicts = replicate_map(left_records)
                right_by_replicate, right_conflicts = replicate_map(right_records)
                common_replicates = sorted(set(left_by_replicate) & set(right_by_replicate))
                paired_differences = {}
                for field in metric_fields:
                    differences = []
                    for replicate in common_replicates:
                        left_value = left_by_replicate[replicate].get(field)
                        right_value = right_by_replicate[replicate].get(field)
                        if (isinstance(left_value, (int, float)) and not isinstance(left_value, bool) and
                                math.isfinite(left_value) and isinstance(right_value, (int, float)) and
                                not isinstance(right_value, bool) and math.isfinite(right_value)):
                            differences.append(right_value - left_value)
                    paired_differences[field] = _benchmark_range(differences)
                comparisons[(task, series_id, left, right)] = {
                    'method': 'unpaired_median_difference',
                    'metrics': paired_metrics,
                    'paired_replicates': common_replicates,
                    'replicate_id_conflicts': {'left': left_conflicts,
                                               'right': right_conflicts},
                    'paired_differences_right_minus_left': paired_differences,
                    'evidence_level': 'exploratory',
                }
    for (task, variant, series_id), records in sorted(groups.items()):
        _identity, series_metadata, series_eligible = benchmark_series(records[0])
        entry = {'task_id': task, 'condition': variant, 'runs': len(records),
                 'series_id': series_id, 'series': series_metadata,
                 'series_eligible': series_eligible,
                 'series_coverage': series_coverage[(task, series_id)], 'metrics': {}}
        entry['comparisons'] = {}
        for (comparison_task, comparison_series, left, right), comparison in comparisons.items():
            if comparison_task == task and comparison_series == series_id and variant in (left, right):
                entry['comparisons'][left + '_vs_' + right] = comparison
        for field in metric_fields:
            values = [record[field] for record in records
                      if isinstance(record.get(field), (int, float))
                      and not isinstance(record[field], bool)
                      and math.isfinite(record[field])]
            entry['metrics'][field] = _benchmark_range(values)
        decisions = [record.get('technical', {}).get('accepted') for record in records
                     if isinstance(record.get('technical', {}).get('accepted'), bool)]
        entry['technical_acceptance'] = {
            'n': len(decisions),
            'accepted': sum(decisions),
            'rate': (sum(decisions) / len(decisions)) if decisions else None,
        }
        entry['visual_scores'] = {}
        for field in score_fields:
            values = []
            for record in records:
                raw = record.get('visual_review', {}).get('scores', {}).get(field, [])
                if isinstance(raw, list):
                    values.extend(value for value in raw if isinstance(value, (int, float)) and
                                  not isinstance(value, bool) and math.isfinite(value) and 1 <= value <= 5)
            entry['visual_scores'][field] = _benchmark_range(values)
        result.append(entry)
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor')
    smoke = sub.add_parser('smoke', help='Registra smoke reproducible de Blender sin cambiar la matriz de soporte')
    smoke.add_argument('--report', help='Ruta nueva para el reporte JSON; no sobrescribe archivos')
    smoke.add_argument('--keep-project', action='store_true',
                       help='Conserva el proyecto de smoke aunque el flujo pase')
    smoke.add_argument('--timeout', type=int, default=1800,
                       help='Timeout del flujo build/validate/render/export (60–7200 s)')
    project_parser = sub.add_parser('project', help='Administra proyectos artísticos locales')
    project_commands = project_parser.add_subparsers(dest='project_command', required=True)
    project_init = project_commands.add_parser('init', help='Crea un proyecto independiente con un perfil artístico')
    project_init.add_argument('project')
    project_init.add_argument('--style-file', help='JSON de estilo propio; por defecto usa config/styles/generic.json')
    generate = sub.add_parser('generate', help='Crea un asset editable con un generador registrado y ejecuta quality')
    generate.add_argument('asset')
    generate.add_argument('--project', default='stone-tycoon')
    generate.add_argument('--generator', required=True,
                          help='ID o símbolo de un generador en library/index.json')
    parameters_group = generate.add_mutually_exclusive_group()
    parameters_group.add_argument('--parameters', default='{}',
                                  help='Parámetros del generador como objeto JSON')
    parameters_group.add_argument('--parameters-file',
                                  help='Archivo JSON con parámetros del generador')
    generate.add_argument('--seed', type=int, default=0)
    generate.add_argument('--category')
    generate.add_argument('--target')
    generate.add_argument('--design', help='Brief validado del proyecto que guía este asset')
    design = sub.add_parser('design', help='Valida y contextualiza un brief antes de modelar')
    design.add_argument('asset')
    design.add_argument('--project', default='stone-tycoon')
    design.add_argument('--file', required=True, help='Brief JSON interpretado por Codex')
    design.add_argument('--force', action='store_true', help='Reemplaza el brief existente')
    animate = sub.add_parser(
        'animate',
        help='Compila MotionSpec para preview Blender, clips FBX y runtime Roblox compatible')
    animate.add_argument('asset')
    animate.add_argument('--project', default='stone-tycoon')
    animate.add_argument('--spec', help='JSON de motion dentro del proyecto (default: assets/<asset>/motion.json)')
    animate.add_argument('--quality', action='store_true',
                         help='Compila el movimiento y ejecuta build/validate/render/export')
    animate.add_argument('--package-roblox', action='store_true',
                         help='Empaqueta los ModuleScripts del export vigente en RBXMX; requiere --quality y Rojo 7')
    animate.add_argument('--rojo', default='rojo',
                         help='Ejecutable Rojo usado con --package-roblox (default: PATH/rojo)')
    animate.add_argument('--studio-script', action='append', default=[], metavar='RUTA',
                         help='Añade un Script .server.luau/.client.luau relativo a projects/<proyecto>; requiere --package-roblox')
    benchmark = sub.add_parser('benchmark', help='Registra ejecuciones del benchmark A/B/C/D')
    benchmark_commands = benchmark.add_subparsers(dest='benchmark_command', required=True)
    bench_start = benchmark_commands.add_parser('start')
    bench_start.add_argument('--task-id', required=True)
    bench_start.add_argument('--condition', choices=('A', 'B', 'C', 'D'), required=True)
    bench_start.add_argument('--prompt-file', required=True)
    bench_start.add_argument('--model', required=True)
    bench_start.add_argument('--replicate-id',
                             help='ID común entre condiciones para una repetición emparejada')
    bench_finish = benchmark_commands.add_parser('finish')
    bench_finish.add_argument('run_id')
    bench_finish.add_argument('--project', required=True)
    bench_finish.add_argument('--asset', required=True)
    bench_finish.add_argument('--iterations', type=int)
    bench_finish.add_argument('--tokens-in', type=int)
    bench_finish.add_argument('--tokens-out', type=int)
    bench_finish.add_argument('--human-interventions', type=int)
    bench_finish.add_argument('--visual-reviewed', action='store_true', default=None)
    bench_finish.add_argument('--reviewers-blinded', action='store_true', default=None)
    bench_summary = benchmark_commands.add_parser('summary')
    bench_summary.add_argument('--task-id')
    bench_summary.add_argument('--condition', choices=('A', 'B', 'C', 'D'))
    catalog = sub.add_parser('catalog')
    catalog.add_argument('--category')
    catalog.add_argument('--project')
    library_parser = sub.add_parser('library')
    library_parser.add_argument('--describe', help='Muestra firmas, defaults y docstrings de una entrada')
    for parser in (catalog, library_parser):
        parser.add_argument('--tag')
        parser.add_argument('--query')
        parser.add_argument('--approval')
        parser.add_argument('--dimensions-m', nargs=3, type=float, metavar=('X', 'Y', 'Z'),
                            help='Filtra dimensiones físicas (rotación de ejes permitida)')
        parser.add_argument('--dimension-tolerance', type=float, default=0.15,
                            help='Desviación máxima por eje, como proporción (default: 0.15)')
        if parser is not catalog:
            parser.add_argument('--category')
    for cmd in ('new', 'check', 'build', 'validate', 'render', 'export', 'lod', 'quality', 'status', 'inspect', 'review'):
        q = sub.add_parser(cmd)
        q.add_argument('asset')
        q.add_argument('--project', default='stone-tycoon')
        if cmd == 'review':
            q.add_argument('--reviewer', required=True)
            q.add_argument('--summary', required=True)
            q.add_argument('--score', action='append', default=[], metavar='CRITERIO=1..5')
            q.add_argument('--finding', action='append', default=[])
        if cmd in ('new', 'quality'):
            q.add_argument('--target')
        if cmd == 'quality':
            q.add_argument('--force-target', action='store_true')
    variants = sub.add_parser('variants')
    variants.add_argument('asset')
    variants.add_argument('--project', default='stone-tycoon')
    variants.add_argument('--count', type=int, required=True)
    variants.add_argument('--quality', action='store_true',
                          help='ejecuta validate, render y export para cada variante')
    args = p.parse_args()
    if getattr(args, 'dimensions_m', None) is not None and any(
            not math.isfinite(value) or value <= 0 for value in args.dimensions_m):
        raise ValueError('--dimensions-m requiere tres valores positivos y finitos')
    if getattr(args, 'dimension_tolerance', 0.15) < 0 or not math.isfinite(
            getattr(args, 'dimension_tolerance', 0.15)):
        raise ValueError('--dimension-tolerance debe ser finita y no negativa')
    if args.command == 'doctor':
        exe = blender()
        v = subprocess.run([exe, '--version'], capture_output=True, text=True, check=True, timeout=20).stdout.splitlines()[0]
        compatibility = blender_compatibility_report(v)
        print(json.dumps({'blender': exe, 'version': v,
                          'version_tuple': compatibility['version'],
                          'compatibility_status': compatibility['declared_status'],
                          'supported': compatibility['supported'],
                          'compatibility': compatibility,
                          'python': sys.version.split()[0]}))
        return 0
    if args.command == 'smoke':
        report = run_blender_compatibility_smoke(
            report_path=args.report, keep_project=args.keep_project, timeout=args.timeout)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['status'] == 'pass' else 1
    if args.command == 'project':
        directory, style = initialize_project(args.project, args.style_file)
        print(json.dumps({'status': 'pass', 'project': str(directory.relative_to(ROOT)),
                          'style': style['id']}, ensure_ascii=False))
        return 0
    if args.command == 'benchmark':
        if args.benchmark_command == 'start':
            result = benchmark_start(args.task_id, args.condition, args.prompt_file, args.model,
                                     replicate_id=args.replicate_id)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.benchmark_command == 'summary':
            print(json.dumps(benchmark_summary(args.task_id, args.condition), ensure_ascii=False, indent=2))
            return 0
        record = benchmark_finish(args.run_id, args.project, args.asset,
                                  iterations=args.iterations, tokens_in=args.tokens_in,
                                  tokens_out=args.tokens_out,
                                  human_interventions=args.human_interventions,
                                  visual_reviewed=args.visual_reviewed,
                                  reviewers_blinded=args.reviewers_blinded)
        print(json.dumps({'run_id': record['run_id'], 'record': 'benchmarks/runs/{}/record.json'.format(record['run_id']),
                          'time_seconds': record['time_seconds'], 'pipeline_seconds': record['pipeline_seconds'],
                          'technical': record['technical']}, ensure_ascii=False))
        return 0
    if args.command == 'catalog':
        entries = []
        for path in sorted((ROOT / 'projects').glob('*/assets/*/asset.json')):
            try:
                entry = json.loads(path.read_text())
                if not isinstance(entry, dict):
                    raise ValueError('Se esperaba un objeto JSON')
                if args.project and entry.get('project') != args.project:
                    continue
                if not matches(entry, args.category, args.tag, args.query, args.approval,
                               args.dimensions_m, args.dimension_tolerance):
                    continue
                result = {**entry, 'path': str(path.parent.relative_to(ROOT))}
                if args.dimensions_m is not None:
                    result['dimension_fit_percent'] = round(
                        dimension_fit_percent(entry, args.dimensions_m), 4)
                entries.append(result)
            except (ValueError, OSError) as exc:
                print('Metadata inválida: {}: {}'.format(path, exc), file=sys.stderr)
        if args.dimensions_m is not None:
            entries.sort(key=lambda entry: entry['dimension_fit_percent'])
        print(json.dumps(entries, ensure_ascii=False, indent=2))
        return 0
    if args.command == 'library':
        if args.describe:
            print(json.dumps(describe_generator(args.describe), ensure_ascii=False, indent=2))
            return 0
        entries = json.loads((ROOT / 'library' / 'index.json').read_text())
        if not isinstance(entries, list):
            raise ValueError('El índice de biblioteca debe ser una lista')
        selected = [entry for entry in entries if isinstance(entry, dict) and matches(
            entry, args.category, args.tag, args.query, args.approval,
            args.dimensions_m, args.dimension_tolerance)]
        if args.dimensions_m is not None:
            selected = [{**entry, 'dimension_fit_percent': round(
                dimension_fit_percent(entry, args.dimensions_m), 4)} for entry in selected]
            selected.sort(key=lambda entry: entry['dimension_fit_percent'])
        print(json.dumps(selected, ensure_ascii=False, indent=2))
        return 0
    if args.command == 'generate':
        raw_parameters = (Path(args.parameters_file).read_text()
                          if args.parameters_file else args.parameters)
        parameters = json.loads(raw_parameters)
        directory, entry = create_generated_asset(
            args.project, args.asset, args.generator, parameters,
            seed=args.seed, category=args.category, target=args.target,
            design_id=args.design)
        status = run_quality(directory, target=args.target)
        print(json.dumps({'status': 'pass', 'asset': str(directory.relative_to(ROOT)),
                          'generator': entry['id'], 'source': str(
                              (directory / 'source.py').relative_to(ROOT)),
                          **status}, ensure_ascii=False, indent=2))
        return 0
    if args.command == 'design':
        output, brief = prepare_design(args.project, args.asset, args.file, force=args.force)
        print(json.dumps({'status': brief['status'], 'design': str(output.relative_to(ROOT)),
                          'style': brief['style']['id'],
                          'generator_candidates': brief['generator_candidates']},
                         ensure_ascii=False, indent=2))
        return 0
    directory = asset_dir(args.project, args.asset)
    if args.command == 'animate':
        import importlib.util
        project_dir = (ROOT / 'projects' / name(args.project)).resolve()
        if args.package_roblox and not args.quality:
            raise ValueError('--package-roblox requiere --quality para empaquetar exports recién generados')
        if args.studio_script and not args.package_roblox:
            raise ValueError('--studio-script requiere --package-roblox')
        if args.package_roblox:
            executable = shutil.which(str(args.rojo))
            if executable is None and Path(str(args.rojo)).is_file():
                executable = str(Path(str(args.rojo)).resolve())
            if executable is None:
                raise FileNotFoundError('No se encontró Rojo; instala Rojo 7 o pasa --rojo')
            for relative_script in args.studio_script:
                candidate = (project_dir / relative_script).resolve()
                if not candidate.is_relative_to(project_dir) or not candidate.is_file():
                    raise FileNotFoundError('Script de Studio fuera del proyecto o inexistente: ' +
                                            str(relative_script))
                if not (candidate.name.endswith('.server.luau') or
                        candidate.name.endswith('.client.luau')):
                    raise ValueError('Los scripts de Studio deben terminar en .server.luau o .client.luau: ' +
                                     candidate.name)
        spec_path = (Path(args.spec).expanduser().resolve() if args.spec else
                     (directory / 'motion.json').resolve())
        if not spec_path.is_relative_to(project_dir) or not spec_path.is_file():
            raise ValueError('MotionSpec debe ser un archivo dentro del proyecto')
        metadata_path = directory / 'asset.json'
        metadata = json.loads(metadata_path.read_text())
        spec = json.loads(spec_path.read_text())
        validate_schema(spec, 'motion.schema.json', 'MotionSpec')
        if spec.get('asset') != args.asset:
            raise ValueError('El asset de MotionSpec no coincide')
        module_spec = importlib.util.spec_from_file_location('assetgenerator_motion', ROOT / 'library/blender/motion.py')
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        compiled_motion = module.compile_motion(spec)
        # Effect IDs are authored from generated host IDs in Blender. Their exact
        # existence is checked against the fresh roblox-effects.json during export,
        # not against stale or absent metadata in asset.json here.
        mechanism = module.compile_mechanism(spec, spec.get('axes'))
        preview = module.compile_blender_preview(spec)
        joint_ids = {joint['id'] for joint in metadata.get('roblox_joints', [])
                     if joint.get('class') == 'Motor6D'}
        if any(binding['id'] not in joint_ids for binding in mechanism['joints'].values()):
            raise ValueError('MotionSpec refiere Motor6D no declarado en asset.json')
        if mechanism['roots']:
            root_ids = [part.get('id') for part in metadata.get('parts', [])
                        if isinstance(part, dict) and part.get('role') == 'root']
            if (len(root_ids) != 1 or
                    any(binding['id'] != root_ids[0] for binding in mechanism['roots'].values())):
                raise ValueError('MotionSpec root debe enlazar el único parts[].role=root de asset.json')
        if mechanism['clips']:
            metadata['mechanism_motion'] = mechanism
        else:
            metadata.pop('mechanism_motion', None)
        previous_preview = metadata.get('motion_preview', {})
        fbx_clips = replace_motion_generated_fbx_clips(
            metadata.get('fbx_clips', []), previous_preview)
        existing_names = {clip.get('name') for clip in fbx_clips}
        for clip in preview['clips']:
            if not clip.get('export_fbx', True):
                continue
            if clip['id'] in existing_names:
                raise ValueError('MotionSpec clip ya existe en fbx_clips: ' + clip['id'])
            fbx_clips.append({'name': clip['id'], 'start': clip['start'], 'end': clip['end'],
                              'root_motion': 'preserve', 'action': clip['actions'],
                              'loop': clip['loop']})
        if fbx_clips:
            metadata['fbx_clips'] = fbx_clips
        else:
            metadata.pop('fbx_clips', None)
        metadata['motion_preview'] = preview
        metadata['motion_source'] = {'path': spec_path.relative_to(project_dir).as_posix(),
                                     'sha256': file_hash(spec_path)}
        dependencies = metadata.setdefault('dependencies', [])
        relative = spec_path.relative_to(project_dir).as_posix()
        if relative not in dependencies:
            dependencies.append(relative)
        serialized = json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        descriptor, temporary = tempfile.mkstemp(prefix='.asset.motion-', dir=str(directory))
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                stream.write(serialized)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, metadata_path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        result = {'status': 'compiled', 'asset': args.asset,
                  'clips': list(mechanism['clips']),
                  'runtime_clips': list(mechanism['clips']),
                  'fbx_clips': [clip['name'] for clip in fbx_clips],
                  'preview_clips': [clip['id'] for clip in preview['clips']],
                  'tracks': sum(len(c['targets']) +
                                sum(len(channels) for channels in c.get('roots', {}).values()) +
                                len(c.get('effects', {})) for c in mechanism['clips'].values()),
                  'events': sum(len(c.get('events', [])) for c in mechanism['clips'].values())}
        if args.quality:
            result['quality'] = run_quality(directory)
            result['next'] = 'revisión visual y reproducción en Roblox Studio'
            if args.package_roblox:
                from roblox_package import build_roblox_script_package
                package = build_roblox_script_package(
                    directory, args.asset, rojo=args.rojo,
                    studio_scripts=args.studio_script)
                package['package'] = str(Path(package['package']).relative_to(ROOT))
                package['manifest'] = str(Path(package['manifest']).relative_to(ROOT))
                result['roblox_package'] = package
                result['next'] = 'importa exports/model.glb y el RBXMX en Roblox Studio; revisa manifest y ejecuta el smoke'
        else:
            result['next'] = 'build/validate/render/export; o añade --quality para ejecutarlos ahora'
        print(json.dumps(result, ensure_ascii=False))
        return 0
    if args.command == 'check':
        check_metadata(directory)
        print(json.dumps({'status': 'pass', 'asset': args.asset, 'project': args.project}))
        return 0
    if args.command == 'status':
        print(json.dumps(inspect_status(directory), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'inspect':
        print(json.dumps(inspect_asset(directory), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'review':
        record = record_visual_review(directory, args.reviewer, args.summary,
                                      parse_visual_scores(args.score), args.finding)
        print(json.dumps({'status': inspect_status(directory)['visual_review'],
                          'review': record}, ensure_ascii=False, indent=2))
        return 0
    if args.command == 'new':
        style = project_style(args.project)
        directory.mkdir(parents=True, exist_ok=False)
        metadata = {'id': args.asset, 'project': args.project, 'category': 'unspecified', 'description': '', 'strategy': 'code', 'dimensions_m': None, 'seed': 0, 'parameters': {}, 'parts': [], 'tags': [], 'style': style.get('id') if style else None, 'approval': 'draft', 'provenance': {'origin': 'unspecified', 'license': None}}
        (directory / 'asset.json').write_text(json.dumps(metadata, indent=2) + '\n')
        if args.target:
            apply_target(directory, args.target)
        shutil.copyfile(ROOT / 'tools/blender/source_template.py', directory / 'source.py')
        write_scaffold_records(directory, metadata)
        print(json.dumps({'created': str(directory), 'next': 'Edita asset.json y source.py'}))
        return 0
    if args.command == 'variants':
        if not 1 <= args.count <= 100:
            raise ValueError('count debe estar entre 1 y 100')
        # Keep stdout machine-readable; Blender details remain in per-asset logs.
        os.environ['STUDIO_QUIET'] = '1'
        source = directory / 'source.py'
        metadata = check_metadata(directory)
        seed = metadata.get('seed', 0)
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ValueError('seed debe ser un entero')
        if not source.is_file():
            raise FileNotFoundError('No existe source.py')
        destinations = [directory.parent / (args.asset + '-v' + str(i + 1).zfill(3)) for i in range(args.count)]
        if any(path.exists() for path in destinations):
            raise FileExistsError('Ya existe al menos una variante; no se sobrescribirá')
        variant_results = []
        for index, destination in enumerate(destinations):
            variant_seed = seed + index + 1
            destination.mkdir()
            shutil.copyfile(source, destination / 'source.py')
            variant = dict(metadata, id=destination.name, seed=variant_seed,
                           derived_from=args.asset, approval='draft')
            (destination / 'asset.json').write_text(json.dumps(variant, indent=2, ensure_ascii=False) + '\n')
            write_scaffold_records(destination, variant, derived_from=args.asset)
            if args.quality:
                status = run_quality(destination, target=variant.get('target'))
            else:
                build(destination)
                status = {'build': 'current'}
            variant_results.append({'asset': destination.name, 'seed': variant_seed, **status})
        print(json.dumps({'variants': variant_results}, ensure_ascii=False))
        return 0
    if not (directory / 'source.py').is_file():
        raise FileNotFoundError('No existe source.py en ' + str(directory))
    if args.command == 'build':
        return build(directory)
    if args.command == 'quality':
        status = run_quality(directory, target=args.target,
                             force_target=args.force_target)
        print(json.dumps({'status': 'pass', **status}, ensure_ascii=False))
        return 0
    if not (directory / 'model.blend').is_file():
        raise FileNotFoundError('Primero ejecuta build: no existe model.blend')
    return execute_operation(directory, args.command)

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
