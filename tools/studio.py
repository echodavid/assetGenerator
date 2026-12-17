#!/usr/bin/env python3
"""CLI local: crea proyectos de asset y ejecuta Blender sin depender de un LLM."""
import argparse
import ast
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

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = {
    'validate': ['validation.json'],
    'render': ['renders/preview.png', 'renders/front.png', 'renders/back.png', 'renders/side.png', 'renders/opposite-side.png', 'renders/top.png', 'renders/contact-sheet.png', 'renders/thumbnail.png'],
    'export': ['exports/model.glb', 'exports/model.fbx',
               'exports/roblox-effects.json', 'exports/roblox-effects.luau'],
}

def operation_outputs(directory, operation):
    if operation == 'render':
        outputs = list(OUTPUTS['render'])
        metadata_path = directory / 'asset.json'
        if metadata_path.is_file() and json.loads(metadata_path.read_text()).get('lighting_preview'):
            outputs.extend(['renders/lighting-on.png', 'renders/lighting-off.png',
                            'renders/lighting-emitter.png', 'renders/lighting-coverage.png',
                            'renders/lighting-diagnostics.json'])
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
    command = [blender(), '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(script), '--'] + extra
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
               'log': str(log.relative_to(directory))}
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
        summary_path.write_text(json.dumps(summary, indent=2) + '\n')
        if not os.environ.get('STUDIO_QUIET'):
            print(json.dumps({'event': 'blender', **summary}, ensure_ascii=False))

def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()

def build_inputs(directory):
    paths = [directory / 'source.py', directory / 'asset.json', ROOT / 'tools' / 'blender' / 'build.py']
    inspector = ROOT / 'tools' / 'glb_inspect.py'
    if inspector.is_file():
        paths.append(inspector)
    paths += sorted((ROOT / 'library' / 'blender').rglob('*.py'))
    paths += sorted((ROOT / 'schemas').glob('*.schema.json'))
    style_path = directory.parent.parent / 'style.json'
    if style_path.is_file():
        paths.append(style_path)
    metadata = json.loads((directory / 'asset.json').read_text())
    project_root = directory.parent.parent.resolve()
    for dependency in metadata.get('dependencies', []):
        relative = PurePosixPath(dependency)
        dependency_path = (project_root / Path(*relative.parts)).resolve()
        if not dependency_path.is_relative_to(project_root):
            raise ValueError('Ruta dependency fuera del proyecto: ' + dependency)
        paths.append(dependency_path)
    target = metadata.get('target')
    if target:
        paths.append(ROOT / 'config' / 'targets' / (name(target) + '.json'))
    return {str(path.relative_to(ROOT)): file_hash(path) for path in paths}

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
    components = data['components']
    if (not isinstance(components, list) or not components or
            any(not isinstance(item, dict) or not isinstance(item.get('id'), str) or
                not item['id'].strip() or not isinstance(item.get('role'), str) or
                not item['role'].strip() for item in components)):
        raise ValueError('components debe contener objetos con id y role')
    if len({item['id'] for item in components}) != len(components):
        raise ValueError('components no puede repetir id')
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
    _objects = [_root] + [obj for obj in _components
                          if isinstance(obj, bpy.types.Object) and obj != _root]
    _rows = [{'id': _root.name, 'role': 'root'}]
    for _obj in _objects[1:]:
        _row = {'id': _obj.name}
        if _obj.parent in _objects:
            _row['parent'] = _obj.parent.name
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
    allowed = ('unit_scale_m', 'export_scale', 'max_triangles', 'max_vertices', 'max_objects',
               'fbx_apply_scale', 'fbx_bake_animation', 'fbx_path_mode',
               'fbx_embed_textures', 'fbx_axis_forward', 'fbx_axis_up')
    result = {key: profile.get(key) for key in allowed}
    budgets = profile.get('budgets', {})
    if budgets:
        if not isinstance(budgets, dict):
            raise ValueError('budgets debe ser un objeto')
        category_budgets = budgets.get(category, budgets.get('default', {}))
        if not isinstance(category_budgets, dict):
            raise ValueError('Presupuesto de categoría inválido: ' + str(category))
        for key in ('max_triangles', 'max_vertices', 'max_objects'):
            if key in category_budgets:
                result[key] = category_budgets[key]
    return result

def apply_target(directory, target, force=False):
    path = directory / 'asset.json'
    metadata = json.loads(path.read_text())
    profile_path = ROOT / 'config' / 'targets' / (name(target) + '.json')
    profile_hash = file_hash(profile_path)
    previous_target = metadata.get('target')
    previous_profile = target_profile(previous_target, metadata.get('category')) if previous_target else None
    previous_values = metadata.get('target_profile_values')
    previous_hash = metadata.get('target_profile_sha256')
    if previous_target and previous_profile and not isinstance(previous_values, dict):
        # Migración de assets antiguos, que no registraban los valores del preset.
        previous_values = {key: metadata[key] for key, value in previous_profile.items() if value is not None and key in metadata}
    conflicts = []
    if previous_values and previous_hash == file_hash(ROOT / 'config' / 'targets' / (name(previous_target) + '.json')):
        conflicts = [key for key, applied in previous_values.items()
                     if key in metadata and metadata[key] != applied]
    if conflicts and not force:
        raise ValueError('Conflicto con valores manuales del perfil {}: {}. Repite con --force-target para reemplazarlos.'.format(previous_target, ', '.join(conflicts)))
    if previous_profile:
        for key in previous_profile:
            metadata.pop(key, None)
    profile = target_profile(target, metadata.get('category'))
    metadata['target'] = target
    for key, value in profile.items():
        if value is None:
            metadata.pop(key, None)
        else:
            metadata[key] = value
    metadata['target_profile_values'] = {key: value for key, value in profile.items() if value is not None}
    metadata['target_profile_sha256'] = profile_hash
    metadata['target_budget_basis'] = ('project_starter_presets_not_platform_limits'
                                       if target == 'roblox' and profile.get('max_triangles') else 'custom_or_unlimited')
    path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n')

def apply_requested_target(directory, target, force=False):
    if target is not None:
        check_metadata(directory)
        apply_target(directory, target, force=force)

def check_metadata(directory):
    """Valida JSON Schema y las invariantes semánticas operativas del asset."""
    data = json.loads((directory / 'asset.json').read_text())
    if not isinstance(data, dict):
        raise ValueError('asset.json debe contener un objeto')
    validate_schema(data, 'asset.schema.json', 'asset.json')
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
    dims = data.get('dimensions_m')
    if dims is not None and (not isinstance(dims, list) or len(dims) != 3 or
            any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in dims)):
        raise ValueError('dimensions_m debe contener tres números positivos y finitos')
    if data.get('fbx_apply_scale', 'FBX_SCALE_NONE') not in ('FBX_SCALE_NONE', 'FBX_SCALE_UNITS', 'FBX_SCALE_CUSTOM', 'FBX_SCALE_ALL'):
        raise ValueError('fbx_apply_scale no es un valor válido de Blender')
    if not isinstance(data.get('fbx_bake_animation', False), bool):
        raise ValueError('fbx_bake_animation debe ser booleano')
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
    for key in ('max_triangles', 'max_vertices', 'max_objects'):
        budget = data.get(key)
        if budget is not None and (isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0):
            raise ValueError('{} debe ser un entero positivo'.format(key))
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
        for field in ('role', 'attachment', 'joint', 'pivot', 'strategy'):
            if field in part and (not isinstance(part[field], str) or not part[field]):
                raise ValueError('{}.{} debe ser texto no vacío'.format(part['id'], field))
        capabilities = part.get('capabilities', [])
        if (not isinstance(capabilities, list) or
                any(not isinstance(value, str) or not value for value in capabilities) or
                len(capabilities) != len(set(capabilities))):
            raise ValueError('{}.capabilities debe contener textos únicos no vacíos'.format(part['id']))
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
    except (OSError, RuntimeError, subprocess.SubprocessError):
        state['build']['status'] = 'failed'
        write_state(directory, state)
        raise
    finally:
        if temporary.exists():
            temporary.unlink()
    write_state(directory, state)
    return 0

def execute_operation(directory, operation):
    outputs_by_operation = supported_operations(directory)
    if operation not in outputs_by_operation:
        raise ValueError('Operación desconocida o sin ratios configurados: ' + operation)
    path = directory / 'pipeline-state.json'
    if not path.is_file():
        raise RuntimeError('Construcción sin registro; ejecuta build antes de continuar')
    state = json.loads(path.read_text())
    build_state = state.get('build', {})
    if build_state.get('status') != 'success':
        raise RuntimeError('La última construcción no terminó correctamente; ejecuta build')
    model = directory / 'model.blend'
    if build_inputs(directory) != build_state.get('inputs') or blender_identity() != build_state.get('blender') or not model.is_file() or file_hash(model) != build_state.get('model_sha256'):
        raise RuntimeError('La fuente, los metadatos, la biblioteca o el modelo cambiaron; ejecuta build')
    pipeline_hash = file_hash(ROOT / 'tools' / 'blender' / 'pipeline.py')
    operations = state.setdefault('operations', {})
    operations[operation] = {'status': 'running'}
    write_state(directory, state)
    try:
        result = run_blender(ROOT / 'tools/blender/pipeline.py', [operation, str(directory)])
        if result:
            raise RuntimeError('Falló la operación ' + operation)
        outputs = outputs_by_operation[operation]
        hashes = {name: file_hash(directory / name) for name in outputs}
        if any((directory / name).stat().st_size == 0 for name in outputs):
            raise RuntimeError('La operación produjo un archivo vacío')
        if build_inputs(directory) != build_state['inputs'] or blender_identity() != build_state['blender'] or file_hash(model) != build_state['model_sha256'] or file_hash(ROOT / 'tools' / 'blender' / 'pipeline.py') != pipeline_hash:
            raise RuntimeError('Las entradas cambiaron durante la operación')
        operations[operation] = {'status': 'success', 'model_sha256': build_state['model_sha256'], 'pipeline_sha256': pipeline_hash, 'outputs': hashes}
    except (OSError, RuntimeError, subprocess.SubprocessError):
        operations[operation] = {'status': 'failed'}
        write_state(directory, state)
        raise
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
    return status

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
            current = (build_inputs(directory) == build_state.get('inputs') and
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
                 'exports/model.glb', 'exports/model.fbx', 'pipeline-state.json',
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

def benchmark_revision():
    try:
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(ROOT),
                                capture_output=True, text=True, check=True, timeout=5)
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None

def benchmark_start(task_id, condition, prompt_file, model):
    task_id = name(task_id)
    if condition not in ('A', 'B', 'C', 'D'):
        raise ValueError('condition debe ser A, B, C o D')
    if not isinstance(model, str) or not model.strip():
        raise ValueError('model debe identificar el modelo usado')
    prompt_path = Path(prompt_file).expanduser().resolve()
    if not prompt_path.is_file():
        raise FileNotFoundError('No existe el prompt: ' + str(prompt_path))
    template = json.loads((ROOT / 'benchmarks' / 'record.template.json').read_text())
    started = datetime.now(timezone.utc)
    version = benchmark_blender_version()
    revision = benchmark_revision()
    run_id = '{}-{}-{}'.format(task_id, condition.lower(), uuid.uuid4().hex[:8])
    run_dir = ROOT / 'benchmarks' / 'runs' / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    record = template
    record.update({
        'run_id': run_id,
        'task_id': task_id,
        'condition': condition,
        'prompt_sha256': file_hash(prompt_path),
        'prompt_file': str(prompt_path),
        'model': model.strip(),
        'started_utc': started.isoformat(),
        'machine': platform.platform(),
        'blender_version': version,
        'repository_revision': revision,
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
                           'blender_version', 'repository_revision')
BENCHMARK_SERIES_REQUIRED = ('prompt_sha256', 'model', 'machine', 'blender_version')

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
    for (task, variant, series_id), records in sorted(groups.items()):
        _identity, series_metadata, series_eligible = benchmark_series(records[0])
        entry = {'task_id': task, 'condition': variant, 'runs': len(records),
                 'series_id': series_id, 'series': series_metadata,
                 'series_eligible': series_eligible,
                 'series_coverage': series_coverage[(task, series_id)], 'metrics': {}}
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
    benchmark = sub.add_parser('benchmark', help='Registra ejecuciones del benchmark A/B/C/D')
    benchmark_commands = benchmark.add_subparsers(dest='benchmark_command', required=True)
    bench_start = benchmark_commands.add_parser('start')
    bench_start.add_argument('--task-id', required=True)
    bench_start.add_argument('--condition', choices=('A', 'B', 'C', 'D'), required=True)
    bench_start.add_argument('--prompt-file', required=True)
    bench_start.add_argument('--model', required=True)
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
        print(json.dumps({'blender': exe, 'version': v, 'python': sys.version.split()[0]}))
        return 0
    if args.command == 'project':
        directory, style = initialize_project(args.project, args.style_file)
        print(json.dumps({'status': 'pass', 'project': str(directory.relative_to(ROOT)),
                          'style': style['id']}, ensure_ascii=False))
        return 0
    if args.command == 'benchmark':
        if args.benchmark_command == 'start':
            result = benchmark_start(args.task_id, args.condition, args.prompt_file, args.model)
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
            variant_seed = seed + index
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
