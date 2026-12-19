#!/usr/bin/env python3
"""Package a current scene export and its Roblox scripts for handoff to Studio."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile

from studio import ROOT, asset_dir, inspect_status
from roblox_package import build_roblox_script_package


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _write_archive_file(archive, name, data=None, source=None):
    entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.external_attr = 0o100644 << 16
    with archive.open(entry, 'w') as destination:
        if source is not None:
            with source.open('rb') as stream:
                shutil.copyfileobj(stream, destination)
        else:
            destination.write(data)


def package_scene(asset, project='stone-tycoon', rojo='rojo'):
    directory = asset_dir(project, asset)
    status = inspect_status(directory)
    if status.get('operations', {}).get('export') != 'current':
        raise ValueError('exports must be current; run quality or export first')
    exports = directory / 'exports'
    model = exports / 'model.fbx'
    if not model.is_file():
        raise FileNotFoundError('Falta exports/model.fbx para importar la escena en Studio')

    script_package = build_roblox_script_package(directory, asset, rojo=rojo)
    script_bundle = Path(script_package['package'])
    files = [model, script_bundle]
    for name in ('roblox-import-manifest.json', 'motion-runtime.json',
                 'roblox-effects.json', 'environment.json'):
        candidate = exports / name
        if candidate.is_file():
            files.append(candidate)

    instructions = '''# {asset} — paquete Roblox Studio

Este paquete reúne el modelo de escena exportado y los módulos Luau generados.
El manifiesto mantiene el estado `prepared_pending_studio_review`: la importación,
las colisiones, el recorrido y el playback todavía deben observarse dentro de Studio.

## Importación

1. Importa `model.fbx` con el importador 3D de Studio y conserva todos sus objetos
   bajo un único `Model` llamado `{asset}`.
2. Importa `roblox-scripts.rbxmx` como carpeta de módulos y colócala junto al modelo.
3. En un Script de servidor, aplica el ensamblaje antes de enlazar motion:

```lua
local package = script.Parent:WaitForChild("{asset}")
local model = workspace:WaitForChild("{asset}")
require(package:WaitForChild("roblox-assembly")).apply(model)
require(package:WaitForChild("roblox-effects")).apply(model)
local controller = require(package:WaitForChild("motion-runtime")).bind(
    model, require(package:WaitForChild("motion-runtime-config")))
controller:Play("open") -- "close" cierra la compuerta
```

4. Comprueba nombres únicos, que la hoja gire desde el pivote, luces y colisiones;
   camina la ruta completa con el personaje. Repite `open`/`close` y registra el
   resultado antes de cambiar el manifiesto a verificado.

El FBX conserva el ensamblaje de la escena en una importación; las piezas no se
publican ni se suben automáticamente. `roblox-import-manifest.json` y
`roblox-script-package.json` conservan inventario y hashes de las fuentes.
'''.format(asset=asset)
    records = [{'path': path.name, 'bytes': path.stat().st_size,
                'sha256': sha256(path)} for path in files]
    manifest = {'schema_version': 1, 'asset_id': asset,
                'status': 'prepared_pending_studio_review',
                'model': 'model.fbx', 'scripts': 'roblox-scripts.rbxmx',
                'studio_import_status': 'pending', 'files': records}
    output = exports / 'roblox-scene-package.zip'
    output_manifest = exports / 'roblox-scene-package.json'
    output_instructions = exports / 'ROBLOX_STUDIO_IMPORT.md'
    with tempfile.NamedTemporaryFile(prefix='.scene-package-', suffix='.zip',
                                     dir=exports, delete=False) as temporary:
        staged = Path(temporary.name)
    try:
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6) as archive:
            _write_archive_file(archive, 'README-STUDIO.md',
                                data=instructions.encode('utf-8'))
            _write_archive_file(archive, 'roblox-scene-package.json',
                                data=(json.dumps(manifest, ensure_ascii=False,
                                                 indent=2) + '\n').encode('utf-8'))
            for path in files:
                _write_archive_file(archive, path.name, source=path)
        os.replace(staged, output)
    finally:
        if staged.exists():
            staged.unlink()
    output_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                               encoding='utf-8')
    output_instructions.write_text(instructions, encoding='utf-8')
    return {'status': manifest['status'], 'package': str(output),
            'manifest': str(output_manifest), 'instructions': str(output_instructions),
            'file_count': len(files), 'package_bytes': output.stat().st_size,
            'studio_import_status': 'pending'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('asset')
    parser.add_argument('--project', default='stone-tycoon')
    parser.add_argument('--rojo', default='rojo')
    args = parser.parse_args()
    try:
        result = package_scene(args.asset, project=args.project, rojo=args.rojo)
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        parser.error(str(exc))
    for key in ('package', 'manifest', 'instructions'):
        result[key] = str(Path(result[key]).relative_to(ROOT))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
