#!/usr/bin/env python3
"""Package current asset ModuleScripts into an RBXMX folder for Studio."""
import argparse
import json
from pathlib import Path
import sys

from studio import ROOT, asset_dir, inspect_status
from roblox_package import build_roblox_script_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('asset')
    parser.add_argument('--project', default='stone-tycoon')
    parser.add_argument('--rojo', default='rojo', help='Rojo 7 executable (default: PATH/rojo)')
    parser.add_argument('--studio-script', action='append', default=[], metavar='RUTA',
                        help='Incluye un .server.luau o .client.luau relativo a projects/<proyecto>; se puede repetir')
    args = parser.parse_args()
    directory = asset_dir(args.project, args.asset)
    status = inspect_status(directory)
    if status.get('operations', {}).get('export') != 'current':
        parser.error('exports must be current; run quality or export first')
    result = build_roblox_script_package(directory, args.asset, rojo=args.rojo,
                                         studio_scripts=args.studio_script)
    result['package'] = str(Path(result['package']).relative_to(ROOT))
    result['manifest'] = str(Path(result['manifest']).relative_to(ROOT))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
