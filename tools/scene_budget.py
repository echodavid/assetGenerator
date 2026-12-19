#!/usr/bin/env python3
"""Approximate scene budgets by summing current per-asset validation reports."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def summarize(project, asset_ids):
    rows = []
    totals = {'triangles': 0, 'vertices': 0, 'objects': 0, 'materials': 0,
              'unique_assets': 0}
    scene_totals = []
    referenced_assets = set(asset_ids)
    for asset_id in asset_ids:
        folder = ROOT / 'projects' / project / 'assets' / asset_id
        metadata = json.loads((folder / 'asset.json').read_text())
        report_path = folder / 'validation.json'
        report = json.loads(report_path.read_text()) if report_path.is_file() else {}
        if report.get('status') != 'pass':
            raise ValueError('{} has no passing validation.json'.format(asset_id))
        row = {'asset': asset_id, 'triangles': report.get('triangles', 0),
               'vertices': report.get('vertices', 0),
               'objects': report.get('objects', 0),
               'materials': report.get('materials', 0),
               'style': metadata.get('style')}
        rows.append(row)
        for key in ('triangles', 'vertices', 'objects', 'materials'):
            totals[key] += row[key]
        instances = metadata.get('scene_instances', [])
        if instances:
            instance_check = report.get('scene_instance_check', {})
            if instance_check.get('status') != 'pass':
                raise ValueError('{} scene_instances do not match assembled validation'.format(asset_id))
            for instance in instances:
                if isinstance(instance, dict) and isinstance(instance.get('asset'), str):
                    referenced_assets.add(instance['asset'])
            observed_instances = report.get('scene_instances', [])
            scene_totals.append({'scene': asset_id,
                                 'instances': observed_instances,
                                 'instance_count': len(observed_instances),
                                 'scene_blocks': metadata.get('scene_blocks', []),
                                 'block_count': len(metadata.get('scene_blocks', [])),
                                 'declared_counts': instance_check.get('declared_counts', {}),
                                 'observed_counts': instance_check.get('observed_counts', {}),
                                 'aggregate_from_assembled_scene': {
                                     key: report.get(key, 0)
                                     for key in ('triangles', 'vertices', 'objects', 'materials')},
                                 'basis': 'validation of the assembled scene; includes repeated instances'})
    totals['unique_assets'] = len(referenced_assets)
    return {'project': project, 'basis': 'conservative sum of Blender validation reports; duplicate instances count repeatedly',
            'verification': 'scene aggregates come from assembled Blender validation; GLB and Studio import remain authoritative',
            'assets': rows, 'totals': totals, 'scene_aggregates': scene_totals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project')
    parser.add_argument('assets', nargs='+')
    args = parser.parse_args()
    print(json.dumps(summarize(args.project, args.assets), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
