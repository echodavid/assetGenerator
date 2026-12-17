#!/usr/bin/env python3
"""Inspect a GLB container's mesh and animation metadata without Blender."""
import argparse
import json
from pathlib import Path
import struct


def inspect_glb(path):
    path = Path(path)
    with path.open('rb') as stream:
        header = stream.read(12)
        if len(header) != 12:
            raise ValueError('GLB header truncated')
        magic, version, total = struct.unpack('<4sII', header)
        if magic != b'glTF' or version != 2 or total != path.stat().st_size:
            raise ValueError('Invalid GLB header or length')
        chunk_header = stream.read(8)
        if len(chunk_header) != 8:
            raise ValueError('GLB JSON chunk missing')
        length, kind = struct.unpack('<I4s', chunk_header)
        if kind != b'JSON' or length > total - 20 or length % 4:
            raise ValueError('Invalid GLB JSON chunk')
        raw = stream.read(length)
        if len(raw) != length:
            raise ValueError('GLB JSON chunk truncated')
        document = json.loads(raw.decode('utf-8'))
    nodes = document.get('nodes', [])
    meshes = document.get('meshes', [])
    accessors = document.get('accessors', [])
    mesh_report = []
    for node in nodes:
        index = node.get('mesh')
        if index is None:
            continue
        mesh = meshes[index]
        primitives = mesh.get('primitives', [])
        triangles = 0
        for primitive in primitives:
            if primitive.get('mode', 4) != 4:
                continue
            indices = primitive.get('indices')
            count = accessors[indices]['count'] if indices is not None else accessors[primitive['attributes']['POSITION']]['count']
            triangles += count // 3
        mesh_report.append({'node': node.get('name'), 'mesh': mesh.get('name'),
                            'triangles': triangles, 'morph_targets': max((len(p.get('targets', [])) for p in primitives), default=0)})
    animations = []
    for animation in document.get('animations', []):
        channels = []
        for channel in animation.get('channels', []):
            target = channel.get('target', {})
            node_index = target.get('node')
            channels.append({'node': nodes[node_index].get('name') if node_index is not None else None,
                             'path': target.get('path')})
        animations.append({'name': animation.get('name'), 'channels': channels})
    return {'format':'GLB 2.0', 'bytes':total, 'meshes':mesh_report, 'animations':animations,
            'note':'Container inspection only; engine compatibility and playback require independent verification.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    args = parser.parse_args()
    print(json.dumps(inspect_glb(args.path), indent=2, ensure_ascii=False))
