"""Build a Studio-importable Luau bundle from current asset exports."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def _sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _atomic_json(path, value):
    temporary = path.with_name('.' + path.name + '.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n',
                             encoding='utf-8')
        os.replace(str(temporary), str(path))
    finally:
        if temporary.exists():
            temporary.unlink()


def _project_tree(export_dir, asset_id, studio_scripts=()):
    root = {'$className': 'Folder'}
    records = []
    for source in sorted(export_dir.rglob('*.luau')):
        relative = source.relative_to(export_dir)
        current = root
        for folder in relative.parts[:-1]:
            child = current.setdefault(folder, {'$className': 'Folder'})
            if not isinstance(child, dict) or '$path' in child:
                raise ValueError('Ruta Luau en conflicto al construir paquete: ' + relative.as_posix())
            current = child
        module_name = source.stem
        if module_name in current:
            raise ValueError('ModuleScript duplicado en ' + relative.parent.as_posix() + ': ' + module_name)
        current[module_name] = {'$path': relative.as_posix()}
        records.append({'path': relative.as_posix(),
                        'module_path': '/'.join(relative.with_suffix('').parts),
                        'instance_path': '/'.join(relative.with_suffix('').parts),
                        'class': 'ModuleScript',
                        'bytes': source.stat().st_size,
                        'sha256': _sha256(source)})
    if not records:
        raise ValueError('El export no contiene archivos Luau para empaquetar')
    if studio_scripts:
        folder = root.setdefault('StudioSmoke', {'$className': 'Folder'})
        if not isinstance(folder, dict) or '$path' in folder:
            raise ValueError('Ruta StudioSmoke en conflicto al construir paquete')
    for source, rojo_path, project_path in studio_scripts:
        source = Path(source).resolve()
        suffix = '.server.luau' if source.name.endswith('.server.luau') else (
            '.client.luau' if source.name.endswith('.client.luau') else None)
        if suffix is None:
            raise ValueError('Los scripts de Studio deben terminar en .server.luau o .client.luau: ' + source.name)
        name = source.name[:-len(suffix)]
        if name in folder:
            raise ValueError('Script de Studio duplicado: ' + name)
        folder[name] = {'$path': rojo_path}
        class_name = 'Script' if suffix == '.server.luau' else 'LocalScript'
        records.append({'path': project_path,
                        'instance_path': 'StudioSmoke/' + name,
                        'class': class_name,
                        'bytes': source.stat().st_size,
                        'sha256': _sha256(source),
                        'source_path': str(source)})
    return {'name': asset_id, 'tree': root}, records


def _verify_rbxmx(path, export_dir, expected, asset_id):
    try:
        document = ET.parse(str(path)).getroot()
    except (OSError, ET.ParseError) as exc:
        raise RuntimeError('Rojo no produjo un RBXMX XML válido: ' + str(exc))
    top = document.find('Item')
    if document.tag != 'roblox' or top is None or top.get('class') != 'Folder':
        raise RuntimeError('RBXMX no tiene la carpeta de paquete esperada')
    top_properties = top.find('Properties')
    top_name = (next((node.text for node in top_properties or []
                      if node.get('name') == 'Name'), None)
                if top_properties is not None else None)
    if top_name != asset_id:
        raise RuntimeError('RBXMX tiene una carpeta raíz distinta del asset')

    actual = {}

    def visit(item, parents):
        properties = item.find('Properties')
        name_node = (next((node for node in properties or []
                           if node.get('name') == 'Name'), None)
                     if properties is not None else None)
        name = name_node.text if name_node is not None else None
        class_name = item.get('class')
        if class_name in ('ModuleScript', 'Script', 'LocalScript'):
            source_node = (next((node for node in properties or []
                                 if node.get('name') == 'Source'), None)
                           if properties is not None else None)
            if not name or source_node is None:
                raise RuntimeError('RBXMX contiene un script sin Name o Source')
            instance_path = '/'.join(parents + [name])
            actual[instance_path] = (class_name, source_node.text or '')
            return
        child_parents = parents + ([name] if name else [])
        for child in item.findall('Item'):
            visit(child, child_parents)

    for child in top.findall('Item'):
        visit(child, [])
    expected_paths = {record['instance_path'] for record in expected}
    if set(actual) != expected_paths:
        raise RuntimeError('Los scripts del RBXMX difieren del export: ' +
                           json.dumps({'expected': sorted(expected_paths),
                                       'actual': sorted(actual)}, ensure_ascii=False))
    for record in expected:
        source_path = Path(record.get('source_path', export_dir / record['path']))
        source = source_path.read_text(encoding='utf-8')
        class_name, serialized_source = actual[record['instance_path']]
        if class_name != record['class']:
            raise RuntimeError('RBXMX cambió la clase de ' + record['path'])
        if serialized_source != source:
            raise RuntimeError('RBXMX no conserva el código de ' + record['path'])


def build_roblox_script_package(asset_directory, asset_id, rojo='rojo', studio_scripts=()):
    """Write a .rbxmx containing exported modules and optional Studio smoke scripts."""
    export_dir = Path(asset_directory).resolve() / 'exports'
    if not export_dir.is_dir():
        raise FileNotFoundError('Falta el directorio exports del asset')
    executable = shutil.which(str(rojo))
    if executable is None and Path(str(rojo)).is_file():
        executable = str(Path(str(rojo)).resolve())
    if executable is None:
        raise FileNotFoundError('No se encontró Rojo; instala Rojo 7 o pasa --rojo')

    project_root = Path(asset_directory).resolve().parent.parent
    script_records = []
    for relative in studio_scripts:
        relative = Path(relative)
        source = (project_root / relative).resolve()
        if not source.is_relative_to(project_root) or not source.is_file():
            raise FileNotFoundError('Script de Studio fuera del proyecto o inexistente: ' + str(relative))
        rojo_path = os.path.relpath(source, export_dir)
        script_records.append((source, Path(rojo_path).as_posix(), relative.as_posix()))
    project, records = _project_tree(export_dir, asset_id, script_records)
    modules = [record for record in records if record['class'] == 'ModuleScript']
    packaged_scripts = [record for record in records if record['class'] != 'ModuleScript']
    project_path = export_dir / 'roblox-scripts.project.json'
    output_path = export_dir / 'roblox-scripts.rbxmx'
    manifest_path = export_dir / 'roblox-script-package.json'
    version = subprocess.run([executable, '--version'], capture_output=True,
                             text=True, check=True, timeout=15).stdout.strip()
    _atomic_json(project_path, project)
    with tempfile.TemporaryDirectory(prefix='.roblox-package-stage-', dir=export_dir) as temporary:
        staged_output = Path(temporary) / 'roblox-scripts.rbxmx'
        result = subprocess.run([executable, 'build', str(project_path),
                                 '-o', str(staged_output)], capture_output=True,
                                text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError('Rojo falló al empaquetar scripts: ' +
                               (result.stderr.strip() or result.stdout.strip()))
        _verify_rbxmx(staged_output, export_dir, records, asset_id)
        os.replace(str(staged_output), str(output_path))

    package = {'schema_version': 1,
               'asset_id': asset_id,
               'status': 'prepared_pending_studio_import',
               'container': 'roblox-scripts.rbxmx',
               'project': 'roblox-scripts.project.json',
               'includes_model': False,
               'rojo_version': version,
               'serialization_verification': 'module_paths_and_source_text_match',
               'luau_syntax_verification': 'not_performed',
               'studio_import_status': 'pending',
               'modules': modules,
               'studio_scripts': [{key: value for key, value in record.items()
                                   if key != 'source_path'}
                                  for record in packaged_scripts],
               'package_sha256': _sha256(output_path),
               'package_bytes': output_path.stat().st_size}
    _atomic_json(manifest_path, package)
    return {'status': package['status'],
            'package': str(output_path),
            'manifest': str(manifest_path),
            'module_count': len(modules),
            'studio_script_count': len(packaged_scripts),
            'package_bytes': package['package_bytes'],
            'package_sha256': package['package_sha256'],
            'rojo_version': version,
            'includes_model': False,
            'luau_syntax_verification': 'not_performed',
            'studio_import_status': 'pending'}
