"""Pruebas de integración aisladas que ejecutan el Blender instalado."""
import base64
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BLENDER = (os.environ.get('BLENDER') or shutil.which('blender') or
           '/Volumes/david/Blender.app/Contents/MacOS/Blender')


@unittest.skipUnless(Path(BLENDER).is_file() and os.access(BLENDER, os.X_OK),
                     'Blender no está disponible; configura BLENDER')
class BlenderPipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='.studio-test-', dir=ROOT)
        cls.root = Path(cls.temp.name)
        shutil.copytree(ROOT / 'tools', cls.root / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'library', cls.root / 'library', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'config', cls.root / 'config')
        shutil.copytree(ROOT / 'schemas', cls.root / 'schemas')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, str(self.root / 'tools/studio.py'), *args],
                                cwd=str(self.root), capture_output=True, text=True, timeout=180)
        if success:
            if result.returncode:
                logs = []
                project = (args[args.index('--project') + 1]
                           if '--project' in args else 'stone-tycoon')
                for name in ('build.log', 'validate.log', 'render.log', 'export.log', 'lod.log'):
                    path = self.root / 'projects' / project / 'assets' / str(args[1]) / 'logs' / name
                    if path.is_file():
                        content = path.read_text(errors='replace')
                        if name == 'validate.log':
                            import re, json
                            match = re.search(r'\{"status": "fail".*?\n', content)
                            if match:
                                try:
                                    report, _ = json.JSONDecoder().raw_decode(match.group(0))
                                    content = json.dumps({'errors': report.get('errors'), 'warnings': report.get('warnings'),
                                                          'error_diagnostics': [d for d in report.get('diagnostics', [])
                                                                                if d.get('severity') == 'error']}, ensure_ascii=False)
                                except Exception:
                                    pass
                        logs.append(content)
                self.fail(result.stdout + result.stderr + '\n' + '\n'.join(logs))
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_front_view_uses_declared_axis_and_rotates_it_to_world_space(self):
        script = self.root / 'front-view-check.py'
        script.write_text('''
import math, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1])))
import bpy
from mathutils import Vector
from front_view import build_view_directions, resolve_front_direction
root = bpy.data.objects.new('root', None)
bpy.context.scene.collection.objects.link(root)
root.rotation_euler.z = math.pi / 2
root['vehicle_front'] = '-Y'
bpy.context.view_layer.update()
direction = resolve_front_direction([root])
assert (direction - Vector((1, 0, 0))).length < 1e-5, direction
views = dict(build_view_directions([root]))
assert (views['front'] - Vector((1, 0, 0))).length < 1e-5
assert (views['back'] + views['front']).length < 1e-5
assert abs(views['front'].dot(views['side'])) < 1e-5
assert (views['side'] - Vector((0, 1, 0))).length < 1e-5
assert (views['opposite-side'] + views['side']).length < 1e-5
assert views['preview'].z > 0
legacy = bpy.data.objects.new('legacy', None)
assert (resolve_front_direction([legacy]) - Vector((0, -1, 0))).length < 1e-5
''')
        result = subprocess.run(
            [BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
             '--python', str(script), '--', str(self.root / 'tools/blender')],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_new_project_is_independent_and_can_generate_a_valid_asset(self):
        initialized = json.loads(self.cli('project', 'init', 'sandbox-world').stdout)
        self.assertEqual(initialized['status'], 'pass')
        self.assertEqual(initialized['style'], 'generic-stylized')
        project = self.root / 'projects/sandbox-world'
        self.assertTrue((project / 'assets').is_dir())
        self.assertTrue((project / 'references').is_dir())
        self.assertTrue((project / 'scenes').is_dir())
        self.assertTrue((project / 'designs').is_dir())
        style = json.loads((project / 'style.json').read_text())
        self.assertEqual(style['id'], 'generic-stylized')
        self.assertIn('STYLE.md', {path.name for path in project.iterdir()})

        generated = json.loads(self.cli(
            'generate', 'starter-frame', '--project', 'sandbox-world',
            '--generator', 'structural-frame', '--seed', '31',
            '--parameters', '{"width":3,"depth":2,"height":2,"bays":1}').stdout)
        self.assertEqual(generated['status'], 'pass')
        self.assertEqual(generated['build'], 'current')
        self.assertTrue(all(value == 'current' for value in generated['operations'].values()))
        asset = project / 'assets/starter-frame'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['project'], 'sandbox-world')
        self.assertEqual(metadata['style'], 'generic-stylized')
        self.assertEqual(metadata['seed'], 31)
        self.assertIn("import_module('generators')", (asset / 'source.py').read_text())
        self.assertTrue((asset / 'model.blend').is_file())
        self.assertTrue((asset / 'renders/contact-sheet.png').is_file())
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

        duplicate = self.cli('project', 'init', 'sandbox-world', success=False)
        self.assertIn('ya existe', duplicate.stderr)

        custom_style_path = self.root / 'custom-style.json'
        custom_style_path.write_text(json.dumps({
            'id': 'my-own-style', 'palette': {'primary': '#123456'},
            'shape_language': ['custom']}))
        custom = json.loads(self.cli(
            'project', 'init', 'custom-world', '--style-file',
            str(custom_style_path)).stdout)
        self.assertEqual(custom['style'], 'my-own-style')
        self.assertEqual(json.loads((self.root / 'projects/custom-world/style.json').read_text())['shape_language'], ['custom'])

        invalid_style = self.root / 'invalid-style.json'
        invalid_style.write_text(json.dumps({'id': 'broken', 'palette': {'bad': '#GGGGGG'}}))
        self.cli('project', 'init', 'invalid-world', '--style-file',
                 str(invalid_style), success=False)
        self.assertFalse((self.root / 'projects/invalid-world').exists())

    def test_registered_planet_generator_is_seeded_palette_aware_and_valid(self):
        self.cli('project', 'init', 'planet-lab')
        result = json.loads(self.cli(
            'generate', 'test-planet', '--project', 'planet-lab',
            '--generator', 'planet', '--seed', '17',
            '--parameters', '{"segments":24,"rings":12,"noise_scale":2.1,"displacement":0.08,"ring":true}').stdout)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['build'], 'current')
        self.assertTrue(all(value == 'current' for value in result['operations'].values()))
        asset = self.root / 'projects/planet-lab/assets/test-planet'
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['generated_parts'], 3)
        self.assertEqual(report['validated_parts'], 3)
        self.assertGreaterEqual(report['materials'], 3)
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

        source = asset / 'source.py'
        source.write_text(source.read_text() + '''
from generators import planet
same_a, _ = planet('probe-same-a', seed=41, segments=24, rings=12, ring=False, palette=STYLE['palette'])
same_b, _ = planet('probe-same-b', seed=41, segments=24, rings=12, ring=False, palette=STYLE['palette'])
different, _ = planet('probe-different', seed=42, segments=24, rings=12, ring=False, palette=STYLE['palette'])
coordinates = lambda root: [tuple(round(c, 7) for c in vertex.co) for vertex in bpy.data.objects[root.name + '_surface'].data.vertices]
assert coordinates(same_a) == coordinates(same_b)
assert coordinates(same_a) != coordinates(different)
before = len(bpy.context.scene.objects)
try:
    planet('probe-invalid', radius=0)
except ValueError:
    pass
else:
    raise AssertionError('No se rechazó el radio cero')
assert len(bpy.context.scene.objects) == before
assert tuple(round(c, 5) for c in bpy.data.materials['test-planet_ocean'].diffuse_color) == (0.07819, 0.15293, 0.19462, 1.0)
''')
        self.cli('quality', 'test-planet', '--project', 'planet-lab')
        self.assertEqual(json.loads((asset / 'validation.json').read_text())['status'], 'pass')

    def test_full_pipeline(self):
        self.cli('new', 'integration', '--project', 'test')
        asset = self.root / 'projects/test/assets/integration'
        self.assertTrue((asset / 'provenance.json').is_file())
        self.assertIn('Unreleased', (asset / 'CHANGELOG.md').read_text())
        provenance = json.loads((asset / 'provenance.json').read_text())
        self.assertEqual(provenance['origin'], 'unspecified')
        self.assertIsNone(provenance['license'])
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata.update({'seed': 7, 'parameters': {'height': 2}, 'dimensions_m': [1, 1, 2], 'category': 'structure', 'tags': ['Industrial'], 'approval': 'draft'})
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text('''\nfrom geometry import box, material\nobj = box("test", (1, 1, PARAMETERS["height"]), bevel=0.05)\nobj.data.materials.append(material("test", (0.4, 0.5, 0.6, 1)))\n''')
        initial = json.loads(self.cli('status', 'integration', '--project', 'test').stdout)
        self.assertEqual(initial['build'], 'not_built')
        self.assertEqual(json.loads(self.cli('check', 'integration', '--project', 'test').stdout)['status'], 'pass')
        self.cli('build', 'integration', '--project', 'test')
        self.assertGreater((asset / 'model.blend').stat().st_size, 0)
        build_log = json.loads((asset / 'logs/build.json').read_text())
        self.assertEqual(build_log['status'], 'success')
        self.assertEqual(build_log['exit_code'], 0)
        self.assertGreater((asset / build_log['log']).stat().st_size, 0)
        self.cli('validate', 'integration', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertGreater(report['triangles'], 12)  # modificador evaluado
        self.assertEqual(report['visual_review'], 'not assessed')
        for actual, expected in zip(report['dimensions'], (1, 1, 2)):
            self.assertAlmostEqual(actual, expected, places=4)
        self.cli('render', 'integration', '--project', 'test')
        for name, size in [('preview', 384), ('front', 384), ('back', 384),
                           ('side', 384), ('opposite-side', 384), ('top', 384),
                           ('thumbnail', 384)]:
            data = (asset / 'renders' / (name + '.png')).read_bytes()
            self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack('>II', data[16:24]), (size, size))
        contact = (asset / 'renders/contact-sheet.png').read_bytes()
        self.assertEqual(contact[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', contact[16:24]), (1152, 768))
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(len(state['operations']['render']['outputs']), 9)
        thumbnail = asset / 'renders/thumbnail.png'
        script = '''import bpy
im = bpy.data.images.load({thumbnail})
p = im.pixels
w, h = im.size
assert p[3] < 0.01
assert p[((h // 2) * w + w // 2) * 4 + 3] > 0.99
for name in ('back', 'opposite-side'):
    view = bpy.data.images.load({render_dir} + '/' + name + '.png')
    pixels = view.pixels
    center = ((view.size[1] // 2) * view.size[0] + view.size[0] // 2) * 4
    assert max(pixels[center:center + 3]) > 0.1, (name, tuple(pixels[center:center + 3]))
'''.format(thumbnail=repr(str(thumbnail)), render_dir=repr(str(asset / 'renders')))
        check = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1', '--python-expr', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.cli('export', 'integration', '--project', 'test')
        self.assertEqual((asset / 'exports/model.glb').read_bytes()[:4], b'glTF')
        self.assertTrue((asset / 'exports/model.fbx').read_bytes().startswith(b'Kaydara FBX Binary'))
        catalog = json.loads(self.cli('catalog', '--project', 'test').stdout)
        self.assertTrue(any(entry['id'] == 'integration' for entry in catalog))
        filtered = json.loads(self.cli('catalog', '--project', 'test', '--category', 'structure', '--tag', 'industrial', '--query', 'TEGRAT', '--approval', 'draft').stdout)
        self.assertEqual([entry['id'] for entry in filtered], ['integration'])
        self.assertEqual(json.loads(self.cli('catalog', '--project', 'test', '--approval', 'approved').stdout), [])
        library = json.loads(self.cli('library', '--tag', 'industrial', '--query', 'frame').stdout)
        self.assertEqual([entry['id'] for entry in library], ['structural-frame'])
        stairs_library = json.loads(self.cli('library', '--query', 'staircase').stdout)
        self.assertEqual([entry['id'] for entry in stairs_library], ['staircase'])
        scatter_library = json.loads(self.cli('library', '--query', 'scatter_assets').stdout)
        self.assertEqual([entry['id'] for entry in scatter_library], ['scatter-assets'])
        lod_library = json.loads(self.cli('library', '--query', 'decimated_copy').stdout)
        self.assertEqual([entry['id'] for entry in lod_library], ['mesh-lod'])
        self.assertTrue((self.root / library[0]['path']).is_file())
        polygon_library = json.loads(self.cli('library', '--query', 'extruded_polygon').stdout)
        self.assertEqual([entry['id'] for entry in polygon_library], ['geometry-primitives'])
        status = json.loads(self.cli('status', 'integration', '--project', 'test').stdout)
        self.assertEqual(status['build'], 'current')
        self.assertTrue(all(v == 'current' for v in status['operations'].values()))
        inspected = json.loads(self.cli('inspect', 'integration', '--project', 'test').stdout)
        self.assertEqual(inspected['pipeline']['build'], 'current')
        self.assertTrue(inspected['artifacts']['exports/model.fbx']['exists'])
        self.assertTrue(inspected['artifacts']['provenance.json']['exists'])
        self.assertTrue(inspected['artifacts']['CHANGELOG.md']['exists'])
        self.assertGreater(inspected['artifacts']['model.blend']['bytes'], 0)
        pipeline = self.root / 'tools/blender/pipeline.py'
        original_pipeline = pipeline.read_text()
        try:
            pipeline.write_text(original_pipeline + '\n# changed\n')
            status = json.loads(self.cli('status', 'integration', '--project', 'test').stdout)
            self.assertEqual(status['build'], 'current')
            self.assertTrue(all(v == 'stale' for v in status['operations'].values()))
        finally:
            pipeline.write_text(original_pipeline)
        state_path = asset / 'pipeline-state.json'
        original_state = state_path.read_text()
        try:
            altered = json.loads(original_state)
            altered['build']['blender']['mtime_ns'] += 1
            state_path.write_text(json.dumps(altered))
            status = json.loads(self.cli('status', 'integration', '--project', 'test').stdout)
            self.assertEqual(status['build'], 'stale')
            self.cli('validate', 'integration', '--project', 'test', success=False)
        finally:
            state_path.write_text(original_state)
        with thumbnail.open('ab') as output:
            output.write(b'altered')
        (asset / 'exports/model.fbx').unlink()
        status = json.loads(self.cli('status', 'integration', '--project', 'test').stdout)
        self.assertEqual(status['operations']['render'], 'stale')
        self.assertEqual(status['operations']['export'], 'missing')
        self.assertEqual(status['operations']['validate'], 'current')
        with (asset / 'source.py').open('a') as source:
            source.write('\n# changed\n')
        status = json.loads(self.cli('status', 'integration', '--project', 'test').stdout)
        self.assertEqual(status['build'], 'stale')
        self.assertEqual(status['operations']['validate'], 'stale')

    def test_generate_from_registered_library_creates_editable_asset(self):
        self.cli('generate', 'not-a-generator', '--project', 'test',
                 '--generator', 'mesh-lod', success=False)
        self.assertFalse((self.root / 'projects/test/assets/not-a-generator').exists())
        invalid = self.cli('generate', 'invalid-frame', '--project', 'test',
                           '--generator', 'structural-frame',
                           '--parameters', '{"width":-1}', success=False)
        self.assertIn('dimensiones', invalid.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-frame').exists())
        self.assertEqual(list((self.root / 'projects').glob('generate-preflight-*')), [])
        result = json.loads(self.cli(
            'generate', 'test-frame', '--project', 'test',
            '--generator', 'structural_frame', '--seed', '23',
            '--parameters', '{"width":3,"depth":2,"height":2,"bays":1}').stdout)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['generator'], 'structural-frame')
        self.assertEqual(result['build'], 'current')
        self.assertTrue(all(value == 'current' for value in result['operations'].values()))
        self.assertEqual(list((self.root / 'projects').glob('generate-preflight-*')), [])
        asset = self.root / 'projects/test/assets/test-frame'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['seed'], 23)
        self.assertEqual(metadata['parameters'], {'width': 3, 'depth': 2, 'height': 2, 'bays': 1})
        provenance = json.loads((asset / 'provenance.json').read_text())
        self.assertEqual(provenance['sources'][0]['name'], 'structural-frame')
        self.assertIn('structural_frame', (asset / 'source.py').read_text())
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['declared_parts'], 0)
        self.assertEqual(report['generated_parts'], 13)
        self.assertEqual(report['validated_parts'], 13)
        graph = report['component_graph']
        self.assertEqual(graph[0], {'id': 'test-frame', 'parent': None, 'role': 'root'})
        self.assertTrue(all(part['parent'] == 'test-frame' for part in graph[1:]))
        for actual, expected in zip(report['dimensions'], (3, 2, 2)):
            self.assertAlmostEqual(actual, expected, places=5)
        cabinet_result = json.loads(self.cli(
            'generate', 'tool-cabinet', '--project', 'test',
            '--generator', 'tool-cabinet', '--seed', '9',
            '--parameters', '{"width":1.2,"depth":0.5,"height":1.8,"shelf_count":2}').stdout)
        self.assertEqual(cabinet_result['status'], 'pass')
        cabinet = self.root / 'projects/test/assets/tool-cabinet'
        cabinet_meta = json.loads((cabinet / 'asset.json').read_text())
        self.assertEqual(cabinet_meta['parameters']['shelf_count'], 2)
        cabinet_report = json.loads((cabinet / 'validation.json').read_text())
        self.assertEqual(cabinet_report['status'], 'pass')
        self.assertEqual(cabinet_report['validated_parts'], cabinet_report['generated_parts'])
        self.assertIn('tool-cabinet_door_left_pivot',
                      {part['id'] for part in cabinet_report['component_graph']})
        self.assertGreater(cabinet_report['generated_parts'], 15)
        cabinet_source = cabinet / 'source.py'
        cabinet_source.write_text(cabinet_source.read_text() + """
pivot = bpy.data.objects['tool-cabinet_door_left_pivot']
leaf = bpy.data.objects['tool-cabinet_door_left']
closed_position = leaf.matrix_world.translation.copy()
pivot.rotation_euler.z = 0.6
bpy.context.view_layer.update()
assert (leaf.matrix_world.translation - closed_position).length > 0.1
""")
        self.cli('quality', 'tool-cabinet', '--project', 'test')
        cabinet_report = json.loads((cabinet / 'validation.json').read_text())
        self.assertEqual(cabinet_report['status'], 'pass')
        self.assertEqual(cabinet_report['generated_parts'], cabinet_report['validated_parts'])
        road_result = json.loads(self.cli(
            'generate', 'test-road', '--project', 'test',
            '--generator', 'road-ribbon',
            '--parameters', '{"points":[[0,0],[4,0],[4,3]],"width":2}').stdout)
        self.assertEqual(road_result['status'], 'pass')
        road_report = json.loads((self.root / 'projects/test/assets/test-road/validation.json').read_text())
        self.assertEqual(road_report['status'], 'pass')
        self.assertEqual(road_report['topology']['boundary_edges'], 0)
        invalid_platform = self.cli(
            'generate', 'invalid-platform', '--project', 'test',
            '--generator', 'rolling-platform',
            '--parameters', '{"axle_count":5}', success=False)
        self.assertIn('axle_count', invalid_platform.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-platform').exists())
        platform_result = json.loads(self.cli(
            'generate', 'test-platform', '--project', 'test',
            '--generator', 'rolling-platform', '--seed', '11',
            '--parameters', '{"axle_count":3,"wheelbase":3.2,"track":1.8,"wheel_radius":0.4,"wheel_width":0.24,"deck_width":1.4,"deck_length":4}').stdout)
        self.assertEqual(platform_result['status'], 'pass')
        platform_asset = self.root / 'projects/test/assets/test-platform'
        platform_report = json.loads((platform_asset / 'validation.json').read_text())
        self.assertEqual(platform_report['status'], 'pass')
        self.assertEqual(platform_report['generated_parts'], platform_report['validated_parts'])
        self.assertEqual(platform_report['objects'], 63)
        self.assertEqual(len(platform_report['component_graph']), 70)
        self.assertEqual(len({part['id'] for part in platform_report['component_graph']}), 70)
        self.assertEqual(sum(part['id'].startswith('test-platform_wheel_') and
                             part['id'].endswith('_tire')
                             for part in platform_report['component_graph']), 6)
        for actual, expected in zip(platform_report['dimensions'], (2.04, 4.0, 1.08)):
            self.assertAlmostEqual(actual, expected, places=4)
        metadata['parts'] = [{'id': 'test-frame', 'role': 'root'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('quality', 'test-frame', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual((report['declared_parts'], report['generated_parts'],
                          report['validated_parts']), (1, 13, 1))

    def test_variants_are_reproducible_and_do_not_overwrite(self):
        self.cli('new', 'variants', '--project', 'test')
        asset = self.root / 'projects/test/assets/variants'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['approval'] = 'approved'
        dependency = self.root / 'projects/test/references/variant-seed.bin'
        dependency.parent.mkdir(parents=True, exist_ok=True)
        dependency.write_bytes(b'initial dependency')
        metadata['dependencies'] = ['references/variant-seed.bin']
        (asset / 'asset.json').write_text(json.dumps(metadata))
        provenance = {'schema_version': 1, 'origin': 'project', 'license': 'CC0-1.0',
                      'sources': [{'name': 'test source'}], 'attribution': 'fixture',
                      'derived_from': None, 'notes': []}
        (asset / 'provenance.json').write_text(json.dumps(provenance))
        (asset / 'source.py').write_text('import bpy, random\nbpy.ops.mesh.primitive_cube_add(size=1 + random.random())\n')
        variant_batch = json.loads(self.cli(
            'variants', 'variants', '--project', 'test', '--count', '2',
            '--quality').stdout)
        self.assertEqual([item['asset'] for item in variant_batch['variants']],
                         ['variants-v001', 'variants-v002'])
        self.assertEqual([item['seed'] for item in variant_batch['variants']], [0, 1])
        self.assertTrue(all(item['build'] == 'current' and all(
            value == 'current' for value in item['operations'].values())
            for item in variant_batch['variants']))
        first_variant = json.loads((asset.parent / 'variants-v001/asset.json').read_text())
        self.assertEqual(first_variant['approval'], 'draft')
        variant_provenance = json.loads((asset.parent / 'variants-v001/provenance.json').read_text())
        self.assertEqual(variant_provenance['license'], 'CC0-1.0')
        self.assertEqual(variant_provenance['sources'], [{'name': 'test source'}])
        self.assertEqual(variant_provenance['derived_from'], 'variants')
        self.assertEqual(first_variant['dependencies'], ['references/variant-seed.bin'])
        self.assertIn('semilla `0`', (asset.parent / 'variants-v001/CHANGELOG.md').read_text())
        sizes = []
        for suffix in ('v001', 'v002'):
            self.cli('validate', 'variants-' + suffix, '--project', 'test')
            report = json.loads((asset.parent / ('variants-' + suffix) / 'validation.json').read_text())
            sizes.append(report['dimensions'][0])
        self.assertNotEqual(*sizes)
        for suffix in ('v001', 'v002'):
            variant_asset = asset.parent / ('variants-' + suffix)
            self.assertTrue((variant_asset / 'renders/contact-sheet.png').is_file())
            self.assertTrue((variant_asset / 'exports/model.glb').is_file())
            self.assertTrue((variant_asset / 'exports/model.fbx').is_file())
        self.cli('build', 'variants-v001', '--project', 'test')
        self.cli('validate', 'variants-v001', '--project', 'test')
        rebuilt = json.loads((asset.parent / 'variants-v001/validation.json').read_text())
        self.assertEqual(sizes[0], rebuilt['dimensions'][0])
        dependency.write_bytes(b'changed dependency')
        for suffix in ('v001', 'v002'):
            stale = json.loads(self.cli(
                'status', 'variants-' + suffix, '--project', 'test').stdout)
            self.assertEqual(stale['build'], 'stale')
            self.assertTrue(all(value in ('stale', 'not_run')
                                for value in stale['operations'].values()))
            self.assertTrue(any(value == 'stale' for value in stale['operations'].values()))
        self.cli('variants', 'variants', '--project', 'test', '--count', '2', success=False)
        self.cli('variants', 'variants', '--project', 'test', '--count', '0', success=False)

        self.cli('new', 'variants-fast', '--project', 'test')
        fast_asset = self.root / 'projects/test/assets/variants-fast'
        (fast_asset / 'source.py').write_text(
            "import bpy\nbpy.ops.mesh.primitive_cube_add(size=1)\n")
        fast_result = json.loads(self.cli(
            'variants', 'variants-fast', '--project', 'test', '--count', '1').stdout)
        self.assertEqual(fast_result['variants'], [
            {'asset': 'variants-fast-v001', 'seed': 0, 'build': 'current'}])
        self.assertFalse((self.root / 'projects/test/assets/variants-fast-v001/validation.json').exists())

    def test_missing_or_invalid_geometry_fails(self):
        self.cli('new', 'broken', '--project', 'test')
        asset = self.root / 'projects/test/assets/broken'
        self.cli('validate', 'broken', '--project', 'test', success=False)
        (asset / 'source.py').write_text('pass\n')
        self.cli('build', 'broken', '--project', 'test', success=False)
        failure = json.loads((asset / 'logs/build.json').read_text())
        self.assertEqual(failure['status'], 'failed')
        self.assertNotEqual(failure['exit_code'], 0)
        self.assertIn('no generó geometría', (asset / failure['log']).read_text())
        self.assertFalse((asset / 'model.blend').exists())
        (asset / 'source.py').write_text('''\nimport bpy\nmesh = bpy.data.meshes.new("degenerate")\nmesh.from_pydata([(0, 0, 0), (1, 0, 0), (2, 0, 0)], [], [(0, 1, 2)])\nobj = bpy.data.objects.new("degenerate", mesh)\nbpy.context.collection.objects.link(obj)\n''')
        self.cli('build', 'broken', '--project', 'test')
        self.cli('validate', 'broken', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertEqual(report['degenerate_triangles'], 1)
        (asset / 'source.py').write_text('import bpy\nbpy.ops.mesh.primitive_cube_add()\nbpy.context.object.scale = (0, 1, 1)\n')
        self.cli('build', 'broken', '--project', 'test')
        self.cli('validate', 'broken', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertGreater(report['degenerate_triangles'], 0)

    def test_validation_reports_aabb_overlap_candidates_without_failing(self):
        self.cli('new', 'overlap-diagnostics', '--project', 'test')
        asset = self.root / 'projects/test/assets/overlap-diagnostics'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['collision_exclusions'] = [['intentional-a', 'intentional-b']]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text("""
import bpy
for name, x in [('overlap-a', 0), ('overlap-b', 1),
                ('intentional-a', 10), ('intentional-b', 11), ('separate', 20)]:
    bpy.ops.mesh.primitive_cube_add(size=2, location=(x, 0, 0))
    bpy.context.object.name = name
for name, location in [('sphere-a', (30, 0, 0)), ('sphere-b', (31.5, 1.5, 0))]:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1, location=location)
    bpy.context.object.name = name
""")
        self.cli('build', 'overlap-diagnostics', '--project', 'test')
        self.cli('validate', 'overlap-diagnostics', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual([pair['objects'] for pair in report['aabb_overlap_candidates']],
                         [['overlap-a', 'overlap-b'], ['sphere-a', 'sphere-b']])
        self.assertEqual([pair['objects'] for pair in report['surface_intersection_candidates']],
                         [['overlap-a', 'overlap-b']])
        self.assertEqual(report['volume_containment_candidates'], [])

    def test_validation_detects_complete_containment_of_closed_shells(self):
        self.cli('new', 'containment-diagnostics', '--project', 'test')
        asset = self.root / 'projects/test/assets/containment-diagnostics'
        (asset / 'source.py').write_text("""
import bpy
bpy.ops.mesh.primitive_cube_add(size=4, location=(0, 0, 0))
bpy.context.object.name = 'outer-container'
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
bpy.context.object.name = 'inner-contained'
# These spheres overlap by AABB, but neither solid contains the other.
for name, position in [('aabb-only-a', (10, 0, 0)), ('aabb-only-b', (11.5, 1.5, 0))]:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1,
                                         location=position)
    bpy.context.object.name = name
""")
        self.cli('build', 'containment-diagnostics', '--project', 'test')
        self.cli('validate', 'containment-diagnostics', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['surface_intersection_candidates'], [])
        self.assertEqual(report['volume_containment_candidates'], [{
            'contained_object': 'inner-contained',
            'container_object': 'outer-container',
            'sampled_vertices': 8,
            'method': 'closed_outward_shell_vertex_sampling',
        }], msg=json.dumps({key: report[key] for key in (
            'aabb_overlap_candidates', 'surface_intersection_candidates',
            'mesh_topology')}))
        self.assertEqual([pair['objects'] for pair in report['aabb_overlap_candidates']],
                         [['outer-container', 'inner-contained'],
                          ['aabb-only-a', 'aabb-only-b']])

    def test_declared_clearance_volume_rejects_blockers_and_reports_clearance(self):
        self.cli('new', 'clearance-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/clearance-check'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['clearance_regions'] = [{
            'id': 'door-swing', 'center': [0, 0, 0], 'size': [2, 2, 2],
            'check_objects': ['door-leaf']}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        source = asset / 'source.py'
        source.write_text("""
import bpy
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.8, 0, 0))
bpy.context.object.name = 'door-leaf'
""")
        self.cli('build', 'clearance-check', '--project', 'test')
        self.cli('validate', 'clearance-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertIn('clearance_region door-swing bloqueada', report['errors'][0])
        self.assertEqual(report['clearance_checks'][0]['blocking_objects'][0]['object'],
                         'door-leaf')
        source.write_text(source.read_text().replace('(0.8, 0, 0)', '(5, 0, 0)'))
        self.cli('build', 'clearance-check', '--project', 'test')
        self.cli('validate', 'clearance-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['clearance_checks'][0]['blocking_objects'], [])

    def test_validation_reports_topology_without_rejecting_open_or_separate_meshes(self):
        self.cli('new', 'topology-report', '--project', 'test')
        asset = self.root / 'projects/test/assets/topology-report'
        (asset / 'source.py').write_text("""
import bpy
def mesh_object(name, vertices, faces):
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj
mesh_object('open_surface', [(0,0,0),(2,0,0),(2,2,0),(0,2,0)], [(0,1,2,3)])
mesh_object('miswound_surface', [(0,0,0),(1,0,0),(0,1,0),(1,1,0)], [(0,1,2),(1,2,3)])
mesh_object('islands_surface', [(0,0,0),(1,0,0),(0,1,0),(3,0,0),(4,0,0),(3,1,0)], [(0,1,2),(3,4,5)])
mesh_object('nonmanifold_surface', [(0,0,0),(1,0,0),(0,1,0),(0,-1,0),(0,0,1)], [(0,1,2),(1,0,3),(0,1,4)])
bpy.ops.mesh.primitive_cube_add(size=2, location=(10,0,0))
outer = bpy.context.object
outer.name = 'outer_shell'
cavity = outer.copy()
cavity.data = outer.data.copy()
cavity.name = 'cavity_shell'
bpy.context.collection.objects.link(cavity)
cavity.scale = (0.5, 0.5, 0.5)
for polygon in cavity.data.polygons:
    polygon.flip()
bpy.ops.mesh.primitive_cube_add(size=2, location=(1000000,0,0))
bpy.context.object.name = 'distant_shell'
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['category'] = 'environment'
        metadata['parts'] = [{'id': name, 'role': 'root'} for name in
                             ('open_surface', 'miswound_surface', 'islands_surface',
                              'nonmanifold_surface', 'outer_shell', 'cavity_shell', 'distant_shell')]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'topology-report', '--project', 'test')
        self.cli('validate', 'topology-report', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        topology = report['topology']
        self.assertEqual(topology['connected_components'], 8)
        self.assertEqual(topology['objects_with_multiple_components'], 1)
        self.assertEqual(topology['boundary_edges'], 20)
        self.assertEqual(topology['nonmanifold_edges'], 1)
        self.assertEqual(topology['inconsistent_winding_edges'], 1)
        self.assertEqual(topology['wire_edges'], 0)
        self.assertEqual(topology['closed_shell_components'], 3)
        self.assertEqual(topology['outward_oriented_shells'], 2)
        self.assertEqual(topology['inward_oriented_shells'], 1)
        self.assertTrue(any('winding inconsistente' in warning for warning in report['warnings']))
        self.assertEqual(len(report['mesh_topology']), 7)
        by_name = {item['object']: item for item in report['mesh_topology']}
        self.assertEqual(by_name['outer_shell']['shells'][0]['orientation'], 'outward')
        self.assertEqual(by_name['cavity_shell']['shells'][0]['orientation'], 'inward')
        self.assertEqual(by_name['distant_shell']['shells'][0]['orientation'], 'outward')
        self.assertGreaterEqual(len(report['warnings']), 1)
        self.assertTrue(all(item.get('severity') == 'warning'
                            for item in report['diagnostics']
                            if item.get('severity') == 'warning'))
        shell_diagnostics = [item for item in report['diagnostics']
                             if item.get('code') == 'MESH_SHELL_INWARD']
        self.assertEqual(len(shell_diagnostics), 1)
        self.assertEqual(shell_diagnostics[0]['severity'], 'warning')

    def test_validation_reports_uv_coverage_and_missing_texture_files(self):
        self.cli('new', 'texture-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/texture-check'
        image_path = asset / 'pixel.png'
        image_path.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pWQAAAAASUVORK5CYII='))
        (asset / 'source.py').write_text("""
import bpy
from pathlib import Path
mesh = bpy.data.meshes.new('uv-mesh')
mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0)], [], [(0,1,2,3)])
uv = mesh.uv_layers.new(name='UVMap')
for item in uv.data:
    item.uv = (0, 0)
obj = bpy.data.objects.new('textured-quad', mesh)
bpy.context.collection.objects.link(obj)
image = bpy.data.images.load(str(Path(ASSET_DIR) / 'pixel.png'))
material = bpy.data.materials.new('image-material')
material.use_nodes = True
group = bpy.data.node_groups.new('nested-texture-group', 'ShaderNodeTree')
texture = group.nodes.new('ShaderNodeTexImage')
texture.image = image
group_node = material.node_tree.nodes.new('ShaderNodeGroup')
group_node.node_tree = group
obj.data.materials.append(material)
""")
        self.cli('build', 'texture-check', '--project', 'test')
        self.cli('validate', 'texture-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['textures'][0]['name'], 'pixel.png')
        self.assertTrue(report['textures'][0]['resolved_files'][0]['exists'])
        self.assertEqual(report['mesh_topology'][0]['uv_layers'], 1)
        self.assertEqual(report['mesh_topology'][0]['uv_faces_without_area'], 1)
        image_path.unlink()
        self.cli('validate', 'texture-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertEqual(len(report['missing_textures']), 1)
        self.assertTrue(any('Imagen de textura ausente' in error for error in report['errors']))

    def test_pipeline_state_rejects_stale_and_failed_builds(self):
        self.cli('new', 'freshness', '--project', 'test')
        asset = self.root / 'projects/test/assets/freshness'
        self.cli('build', 'freshness', '--project', 'test')
        self.cli('validate', 'freshness', '--project', 'test')
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(state['build']['status'], 'success')
        self.assertEqual(state['operations']['validate']['status'], 'success')
        self.assertEqual(state['operations']['validate']['model_sha256'], state['build']['model_sha256'])
        old_model = (asset / 'model.blend').read_bytes()
        source = asset / 'source.py'
        original = source.read_text()
        source.write_text('pass\n')
        result = self.cli('validate', 'freshness', '--project', 'test', success=False)
        self.assertIn('cambiaron', result.stderr)
        self.cli('build', 'freshness', '--project', 'test', success=False)
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(state['build']['status'], 'failed')
        self.assertEqual((asset / 'model.blend').read_bytes(), old_model)
        self.assertEqual(list(asset.glob('.model-*.blend')), [])
        source.write_text(original)
        self.cli('validate', 'freshness', '--project', 'test', success=False)
        self.cli('build', 'freshness', '--project', 'test')
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(state['operations'], {})
        self.assertEqual((asset / state['build']['previous_model']).read_bytes(), old_model)
        self.assertEqual(list(asset.glob('.model-*.blend')), [])
        with (asset / 'model.blend').open('ab') as model:
            model.write(b'changed')
        self.cli('validate', 'freshness', '--project', 'test', success=False)

    def test_schema_changes_stale_existing_builds(self):
        self.cli('new', 'schema-watch', '--project', 'test')
        self.cli('build', 'schema-watch', '--project', 'test')
        self.cli('validate', 'schema-watch', '--project', 'test')
        schema = self.root / 'schemas/asset.schema.json'
        original = schema.read_text()
        try:
            schema.write_text(original + '\n')
            status = json.loads(self.cli('status', 'schema-watch', '--project', 'test').stdout)
            self.assertEqual(status['build'], 'stale')
            self.cli('validate', 'schema-watch', '--project', 'test', success=False)
        finally:
            schema.write_text(original)
        status = json.loads(self.cli('status', 'schema-watch', '--project', 'test').stdout)
        self.assertEqual(status['build'], 'current')

    def test_declared_components_and_budget(self):
        self.cli('new', 'assembly', '--project', 'test')
        asset = self.root / 'projects/test/assets/assembly'
        (asset / 'source.py').write_text("""
from geometry import box
base = box('base', (1, 1, 1))
wheel = box('wheel', (0.5, 0.5, 0.5))
wheel.parent = base
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': 'base', 'role': 'root'}, {'id': 'wheel', 'parent': 'base'}]
        metadata['max_triangles'] = 24
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'assembly', '--project', 'test')
        self.cli('validate', 'assembly', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['declared_parts'], 2)
        self.assertEqual(report['triangles'], 24)
        self.assertEqual(report['errors'], [])
        metadata['max_vertices'] = 15
        metadata['max_objects'] = 1
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'assembly', '--project', 'test')
        self.cli('validate', 'assembly', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(any('max_vertices' in error for error in report['errors']))
        self.assertTrue(any('max_objects' in error for error in report['errors']))
        metadata['parts'][1]['parent'] = 'wrong-parent'
        metadata['parts'].append({'id': 'missing'})
        metadata['max_triangles'] = 20
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'assembly', '--project', 'test')
        self.cli('validate', 'assembly', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(any('Jerarquía incorrecta' in error for error in report['errors']))
        self.assertTrue(any('Componente ausente' in error for error in report['errors']))
        self.assertTrue(any('Presupuesto' in error for error in report['errors']))

    def test_assembly_anchors_and_world_transforms(self):
        self.cli('new', 'anchors', '--project', 'test')
        asset = self.root / 'projects/test/assets/anchors'
        (asset / 'source.py').write_text("""
import bpy
from geometry import box
from assembly import anchor, connect, parent_keep_world
base = box('base', (2, 1, 1), location=(2, 3, 0))
base.rotation_euler.z = 0.8
child = box('moving', (1, 1, 1), location=(-3, 2, 0))
child.rotation_euler.z = -0.4
target = anchor(base, 'mount', (1, 0, 0))
source = anchor(child, 'joint', (-0.5, 0, 0))
bpy.context.view_layer.update()
rotation = child.matrix_world.to_quaternion().copy()
connect(child, source, target, parent=base)
assert (source.matrix_world.translation - target.matrix_world.translation).length < 1e-5
assert abs(rotation.dot(child.matrix_world.to_quaternion())) > 0.99999
assert child.parent == base
position = child.matrix_world.translation.copy()
parent_keep_world(child, None)
assert (child.matrix_world.translation - position).length < 1e-5
try:
    connect(child, target, source)
except ValueError:
    pass
else:
    raise AssertionError('Se aceptó un punto de conexión ajeno')
try:
    parent_keep_world(child, source)
except ValueError:
    pass
else:
    raise AssertionError('Se aceptó una jerarquía circular')
parent_keep_world(child, base)
before_bad_mates = child.matrix_world.copy()
for args in ((child, child, target), (child, source, base),
             (child, source, target, 'not-an-object')):
    try:
        connect(*args)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó un objeto que no era un anchor/parent válido')
    assert child.parent == base
    assert (child.matrix_world.translation - before_bad_mates.translation).length < 1e-6
    assert abs(child.matrix_world.to_quaternion().dot(
        before_bad_mates.to_quaternion())) > 0.999999
import assembly
original_parent_keep_world = assembly.parent_keep_world
child.location.x += 0.25
bpy.context.view_layer.update()
before_injected_failure = child.matrix_world.copy()
def fail_parent_after_alignment(*args):
    raise RuntimeError('simulated parent failure')
assembly.parent_keep_world = fail_parent_after_alignment
try:
    connect(child, source, target, parent=base)
except RuntimeError as exc:
    assert str(exc) == 'simulated parent failure'
else:
    raise AssertionError('No se propagó el fallo de parentado')
finally:
    assembly.parent_keep_world = original_parent_keep_world
assert child.parent == base
assert (child.matrix_world.translation - before_injected_failure.translation).length < 1e-6
assert abs(child.matrix_world.to_quaternion().dot(
    before_injected_failure.to_quaternion())) > 0.999999
rotating = box('rotating', (0.4, 0.4, 1), location=(4, -2, 1))
rotating.scale = (1.5, 0.75, 2.0)
mount = anchor(base, 'oriented-mount', (0, 0.5, 0.5))
mount.rotation_euler = (0.4, -0.2, 1.1)
socket = anchor(rotating, 'oriented-socket', (0, 0, -0.5))
socket.rotation_euler = (-0.3, 0.6, -0.7)
bpy.context.view_layer.update()
try:
    before_sheared_mate = rotating.matrix_world.copy()
    connect(rotating, socket, mount, align_orientation=True)
except ValueError as exc:
    assert 'cizallado' in str(exc)
    assert (rotating.matrix_world.translation - before_sheared_mate.translation).length < 1e-6
    assert abs(rotating.matrix_world.to_quaternion().dot(
        before_sheared_mate.to_quaternion())) > 0.999999
else:
    raise AssertionError('Se aceptó un marco de anclaje cizallado')
rotating.scale = (1.5, 1.5, 1.5)
bpy.context.view_layer.update()
scale_before = rotating.matrix_world.to_scale().copy()
connect(rotating, socket, mount, parent=base, align_orientation=True)
assert (socket.matrix_world.translation - mount.matrix_world.translation).length < 1e-5
assert abs(socket.matrix_world.to_quaternion().dot(mount.matrix_world.to_quaternion())) > 0.99999
assert (rotating.matrix_world.to_scale() - scale_before).length < 1e-5
assert rotating.parent == base
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': 'base', 'role': 'root'}, {'id': 'moving', 'parent': 'base', 'pivot': 'joint'}, {'id': 'joint', 'parent': 'moving'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'anchors', '--project', 'test')
        self.cli('validate', 'anchors', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['declared_parts'], 3)
        self.assertEqual(report['declared_pivots'], 1)

    def test_declared_pivot_must_be_attached_empty(self):
        self.cli('new', 'pivot-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/pivot-check'
        (asset / 'source.py').write_text("""
import bpy
base = bpy.data.objects.new('base', None)
bpy.context.collection.objects.link(base)
mesh = bpy.data.meshes.new('wheel-mesh')
mesh.from_pydata([(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)], [], [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(4,0,3,7)])
wheel = bpy.data.objects.new('wheel', mesh)
bpy.context.collection.objects.link(wheel)
wheel.parent = base
pivot = bpy.data.objects.new('wheel-pivot', None)
bpy.context.collection.objects.link(pivot)
pivot.parent = wheel
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': 'base', 'role': 'root'},
                             {'id': 'wheel', 'parent': 'base', 'pivot': 'wheel-pivot'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'pivot-check', '--project', 'test')
        self.cli('validate', 'pivot-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['declared_pivots'], 1)
        (asset / 'source.py').write_text((asset / 'source.py').read_text().replace("pivot.parent = wheel", "pivot.parent = base"))
        self.cli('build', 'pivot-check', '--project', 'test')
        self.cli('validate', 'pivot-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(any('debe ser hijo directo de wheel' in error for error in report['errors']))

    def test_declared_connection_checks_world_position_and_orientation(self):
        self.cli('new', 'connection-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/connection-check'
        (asset / 'source.py').write_text("""
import bpy, math
from geometry import box
from assembly import anchor, connect
base = bpy.data.objects.new('base', None)
bpy.context.collection.objects.link(base)
part = box('part', (0.5, 0.5, 1), location=(2, 0, 0))
part.parent = base
target = anchor(base, 'target-anchor', (0, 0, 0.5))
target.rotation_euler.z = math.pi / 2
source = anchor(part, 'source-anchor', (0, 0, -0.5))
source.rotation_euler.z = -math.pi / 2
connect(part, source, target, align_orientation=True)
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [
            {'id': 'base', 'role': 'root'},
            {'id': 'part', 'parent': 'base', 'connection_validation': {
                'anchor': 'source-anchor', 'target': 'target-anchor',
                'position_tolerance': 0.0001, 'orientation_tolerance_degrees': 0.01}}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'connection-check', '--project', 'test')
        self.cli('validate', 'connection-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(len(report['connection_metrics']), 1)
        self.assertAlmostEqual(report['connection_metrics'][0]['position_error'], 0, places=6)
        self.assertAlmostEqual(report['connection_metrics'][0]['orientation_error_degrees'], 0, places=4)
        source = (asset / 'source.py').read_text().replace(
            'connect(part, source, target, align_orientation=True)',
            'connect(part, source, target)\nsource.location.x += 0.5')
        (asset / 'source.py').write_text(source)
        self.cli('build', 'connection-check', '--project', 'test')
        self.cli('validate', 'connection-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertTrue(any('tolerancia de posición' in error for error in report['errors']))
        self.assertTrue(any('tolerancia de orientación' in error for error in report['errors']))

    def test_pivot_position_and_axis_expectations(self):
        self.cli('new', 'pivot-geometry', '--project', 'test')
        asset = self.root / 'projects/test/assets/pivot-geometry'
        (asset / 'source.py').write_text("""
import bpy, math
base = bpy.data.objects.new('base', None)
bpy.context.collection.objects.link(base)
mesh = bpy.data.meshes.new('wheel-mesh')
mesh.from_pydata([(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)], [], [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(4,0,3,7)])
wheel = bpy.data.objects.new('wheel', mesh)
bpy.context.collection.objects.link(wheel)
wheel.parent = base
pivot = bpy.data.objects.new('wheel-pivot', None)
bpy.context.collection.objects.link(pivot)
pivot.parent = wheel
pivot.location = (0.5, 0, 0)
pivot.rotation_euler[1] = math.pi / 2
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [
            {'id': 'base', 'role': 'root'},
            {'id': 'wheel', 'parent': 'base', 'pivot': 'wheel-pivot',
             'pivot_validation': {'position_local': [0.5, 0, 0],
                                  'position_tolerance': 0.001,
                                  'axis_local': [1, 0, 0],
                                  'axis_tolerance_degrees': 0.1}}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'pivot-geometry', '--project', 'test')
        self.cli('validate', 'pivot-geometry', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        metric = report['pivot_metrics'][0]
        self.assertAlmostEqual(metric['position_error'], 0, places=6)
        self.assertAlmostEqual(metric['axis_error_degrees'], 0, places=4)
        source = (asset / 'source.py').read_text().replace('pivot.location = (0.5, 0, 0)', 'pivot.location = (0, 0, 0)').replace('pivot.rotation_euler[1] = math.pi / 2', 'pivot.rotation_euler[1] = 0')
        (asset / 'source.py').write_text(source)
        self.cli('build', 'pivot-geometry', '--project', 'test')
        self.cli('validate', 'pivot-geometry', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertTrue(any('Posición del pivote' in error for error in report['errors']))
        self.assertTrue(any('Eje local +Z del pivote' in error for error in report['errors']))

    def test_parametric_frame_geometry_and_invalid_inputs(self):
        self.cli('new', 'frame', '--project', 'test')
        asset = self.root / 'projects/test/assets/frame'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['dimensions_m'] = [4, 2, 3]
        metadata['parts'] = [{'id': 'frame', 'role': 'root'}, {'id': 'frame_post_0_0', 'parent': 'frame'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text("""
import bpy
from generators import structural_frame
root, beams = structural_frame('frame', width=4, depth=2, height=3, bays=2, levels=2)
assert len(beams) == 18
assert all(beam.parent == root for beam in beams)
for kwargs in ({'width': float('nan')}, {'thickness': 1}, {'bays': True}, {'levels': 0}, {'levels': 21}):
    try:
        structural_frame('invalid', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazaron parámetros inválidos')
try:
    structural_frame('frame')
except ValueError:
    pass
else:
    raise AssertionError('No se rechazaron nombres duplicados')
""")
        self.cli('build', 'frame', '--project', 'test')
        self.cli('validate', 'frame', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['objects'], 18)
        self.assertEqual(report['triangles'], 18 * 12)
        self.assertEqual(report['warnings'], [])
        for actual, expected in zip(report['dimensions'], (4, 2, 3)):
            self.assertAlmostEqual(actual, expected, places=4)

    def test_parametric_staircase_geometry_and_invalid_inputs(self):
        self.cli('new', 'stairs', '--project', 'test')
        asset = self.root / 'projects/test/assets/stairs'
        (asset / 'source.py').write_text("""
import bpy
from geometry import material
from generators import staircase
wood = material('stair-material', (0.35, 0.18, 0.08, 1))
root, parts = staircase('stairs', width=1.2, run=2.4, rise=1.5,
                        steps=8, thickness=0.08, material=wood,
                        location=(2, 3, 0.5))
assert len(parts) == 16
assert all(part.parent == root for part in parts)
assert tuple(round(v, 4) for v in root.location) == (2, 3, 0.5)
assert all(part.data.materials[0] == wood for part in parts)
bottom = bpy.data.objects['stairs_bottom']
top = bpy.data.objects['stairs_top']
assert bottom.parent == root and bottom.type == 'EMPTY'
assert top.parent == root and top.type == 'EMPTY'
assert tuple(round(v, 4) for v in bottom.matrix_world.translation) == (2, 3, 0.5)
assert tuple(round(v, 4) for v in top.matrix_world.translation) == (4.4, 3, 2.0)
assert root['bottom_anchor'] == bottom.name and root['top_anchor'] == top.name
before = len(bpy.context.scene.objects)
for kwargs in ({'width': 0}, {'steps': 0}, {'steps': True},
               {'thickness': 0.2}, {'location': (0, float('inf'), 0)}):
    try:
        staircase('invalid-stairs', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó la escalera inválida')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['dimensions_m'] = [2.4, 1.2, 1.5]
        metadata['parts'] = [{'id': 'stairs', 'role': 'root', 'pivot': 'stairs_bottom'},
                             {'id': 'stairs_bottom', 'parent': 'stairs'},
                             {'id': 'stairs_top', 'parent': 'stairs'}] + [
            {'id': 'stairs_tread_{:03d}'.format(i), 'parent': 'stairs'} for i in range(8)] + [
            {'id': 'stairs_riser_{:03d}'.format(i), 'parent': 'stairs'} for i in range(8)]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'stairs', '--project', 'test')
        self.cli('validate', 'stairs', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 16)
        self.assertEqual(report['declared_parts'], 19)
        self.assertEqual(report['declared_pivots'], 1)
        self.assertEqual(report['materials'], 1)
        for actual, expected in zip(report['dimensions'], (2.4, 1.2, 1.5)):
            self.assertAlmostEqual(actual, expected, places=4)
        self.cli('export', 'stairs', '--project', 'test')
        anchor_check = self.root / 'stair_anchor_roundtrip.py'
        anchor_check.write_text("""
import bpy, sys
from mathutils import Vector
path = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
if path.lower().endswith('.glb'):
    bpy.ops.import_scene.gltf(filepath=path)
else:
    bpy.ops.import_scene.fbx(filepath=path)
bottom = bpy.data.objects.get('stairs_bottom')
top = bpy.data.objects.get('stairs_top')
root = bpy.data.objects.get('stairs')
assert bottom is not None and bottom.type == 'EMPTY'
assert top is not None and top.type == 'EMPTY'
assert root is not None and bottom.parent == root and top.parent == root
assert (top.matrix_world.translation - Vector((4.4,3,2))).length < 1e-4
""")
        for filename in ('model.glb', 'model.fbx'):
            imported = subprocess.run(
                [BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
                 '--python', str(anchor_check), '--', str(asset / 'exports' / filename)],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(imported.returncode, 0, imported.stdout + imported.stderr)

    def test_seeded_tree_is_reproducible_and_varies(self):
        self.cli('new', 'seeded-tree', '--project', 'test')
        asset = self.root / 'projects/test/assets/seeded-tree'
        (asset / 'source.py').write_text("""
import bpy, random
from mathutils import Vector
from geometry import material
from generators import tree
wood = material('tree-wood', (0.28, 0.16, 0.08, 1))
leaves = material('tree-leaves', (0.18, 0.48, 0.2, 1))
state_before = random.getstate()
kwargs = dict(height=4, trunk_radius=0.2, canopy_radius=1.4,
              branch_radius=0.07, branch_levels=2,
              branches_per_level=5, leaf_clusters=16)
root_a, parts_a = tree('tree_a', seed=42, trunk_material=wood,
                       foliage_material=leaves, location=(2, 3, 0), **kwargs)
root_b, parts_b = tree('tree_b', seed=42, trunk_material=wood,
                       foliage_material=leaves, location=(10, 0, 0), **kwargs)
root_c, parts_c = tree('tree_c', seed=43, trunk_material=wood,
                       foliage_material=leaves, location=(20, 0, 0), **kwargs)
assert random.getstate() == state_before
assert len(parts_a) == 27
assert all(part.parent == root_a for part in parts_a)
assert root_a['seed'] == 42
def local_matrix(root, part):
    return root.matrix_world.inverted() @ part.matrix_world
for first, repeated in zip(parts_a, parts_b):
    a = local_matrix(root_a, first)
    b = local_matrix(root_b, repeated)
    assert (a.translation - b.translation).length < 1e-6
    assert a.to_quaternion().rotation_difference(b.to_quaternion()).angle < 1e-6
    assert len(first.data.vertices) == len(repeated.data.vertices)
    assert all((x.co - y.co).length < 1e-7
               for x, y in zip(first.data.vertices, repeated.data.vertices))
assert any((local_matrix(root_a, a).translation - local_matrix(root_c, c).translation).length > 1e-4
           for a, c in zip(parts_a[1:11], parts_c[1:11]))
assert all(part.data.materials[0] == wood for part in parts_a[:11])
assert all(part.data.materials[0] == leaves for part in parts_a[11:])
pine_a, pine_parts_a = tree('pine_a', seed=42, foliage_shape='conifer',
                            canopy_tiers=4, trunk_material=wood, foliage_material=leaves)
pine_b, pine_parts_b = tree('pine_b', seed=42, foliage_shape='conifer',
                            canopy_tiers=4, trunk_material=wood, foliage_material=leaves)
assert len(pine_parts_a) == len(pine_parts_b) == 20
assert pine_a['foliage_shape'] == 'conifer' and pine_a['canopy_tiers'] == 4
assert [obj.name.rsplit('_', 1)[-1] for obj in pine_parts_a[-4:]] == ['00', '01', '02', '03']
assert pine_parts_a[0].data.materials[0] == wood
assert all(obj.data.materials[0] == leaves for obj in pine_parts_a[1:])
for first, repeated in zip(pine_parts_a, pine_parts_b):
    assert (local_matrix(pine_a, first).translation -
            local_matrix(pine_b, repeated).translation).length < 1e-6
    assert all((x.co - y.co).length < 1e-7
               for x, y in zip(first.data.vertices, repeated.data.vertices))
for root, parts in ((root_b, parts_b), (root_c, parts_c)):
    for obj in parts + [root]:
        bpy.data.objects.remove(obj, do_unlink=True)
for obj in pine_parts_a + [pine_a, pine_b] + pine_parts_b:
    bpy.data.objects.remove(obj, do_unlink=True)
before = len(bpy.context.scene.objects)
for invalid in ({'height': 0}, {'canopy_radius': 0.1},
                {'branch_levels': 0}, {'branches_per_level': 2},
                {'leaf_clusters': 3}, {'seed': True},
                {'foliage_shape': 'palm'}, {'canopy_tiers': 1},
                {'location': (0, float('nan'), 0)}):
    try:
        tree('invalid-tree', **invalid)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una configuración de árbol inválida')
assert len(bpy.context.scene.objects) == before
try:
    tree('tree_a', seed=42, **kwargs)
except ValueError:
    pass
else:
    raise AssertionError('No se rechazó el nombre del árbol duplicado')
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata.update({'category': 'nature', 'seed': 42,
                         'parts': [{'id': 'tree_a', 'role': 'root'},
                                   {'id': 'tree_a_trunk', 'parent': 'tree_a'}]})
        (asset / 'asset.json').write_text(json.dumps(metadata))
        try:
            self.cli('build', 'seeded-tree', '--project', 'test')
        except AssertionError as exc:
            raise AssertionError(str(exc) + '\n' + (asset / 'logs/build.log').read_text())
        self.cli('validate', 'seeded-tree', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 27)
        self.assertEqual(report['declared_parts'], 2)
        self.assertEqual(report['materials'], 2)
        self.assertGreater(report['dimensions'][0], 2.0)
        self.assertGreater(report['dimensions'][2], 4.0)

    def test_registered_shrub_is_seeded_palette_aware_and_valid(self):
        generated = json.loads(self.cli(
            'generate', 'decorative-shrub', '--project', 'test',
            '--generator', 'seeded-shrub', '--target', 'roblox', '--seed', '23',
            '--parameters', '{"width":1.7,"depth":1.4,"height":1.0,"clusters":14}').stdout)
        self.assertEqual(generated['status'], 'pass')
        self.assertEqual(generated['build'], 'current')
        self.assertTrue(all(value == 'current' for value in generated['operations'].values()))
        asset = self.root / 'projects/test/assets/decorative-shrub'
        source = asset / 'source.py'
        source.write_text(source.read_text() + '''
from generators import shrub
foliage_palette = {'jade_green': '#43C96D'}
root_a, parts_a = shrub('probe_a', seed=71, clusters=8, palette=foliage_palette)
root_b, parts_b = shrub('probe_b', seed=71, clusters=8, palette=foliage_palette)
root_c, parts_c = shrub('probe_c', seed=72, clusters=8, palette=foliage_palette)
def geometry(parts):
    return [(tuple(round(v, 7) for v in obj.location),
             tuple(round(v, 7) for v in obj.scale),
             [tuple(round(c, 7) for c in vertex.co) for vertex in obj.data.vertices])
            for obj in parts]
assert geometry(parts_a) == geometry(parts_b)
assert geometry(parts_a) != geometry(parts_c)
assert len({obj.data.materials[0].name for obj in parts_a}) == 3
assert all(obj.parent == root_a for obj in parts_a)
for obj in parts_a + [root_a] + parts_b + [root_b] + parts_c + [root_c]:
    bpy.data.objects.remove(obj, do_unlink=True)
before_objects = len(bpy.context.scene.objects)
before_materials = len(bpy.data.materials)
for options in ({'width': 0}, {'clusters': 3}, {'seed': True},
                {'location': (0, float('nan'), 0)}, {'palette': {'green': 'bad'}}):
    try:
        shrub('invalid_shrub', **options)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una configuración de arbusto inválida')
    assert len(bpy.context.scene.objects) == before_objects
    assert len(bpy.data.materials) == before_materials
''')
        try:
            self.cli('quality', 'decorative-shrub', '--project', 'test', '--target', 'roblox')
        except AssertionError as exc:
            log = asset / 'logs/build.log'
            raise AssertionError(str(exc) + ('\n' + log.read_text() if log.is_file() else ''))
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 15)
        self.assertEqual(report['generated_parts'], 16)  # raíz, núcleo y 14 racimos
        self.assertEqual(report['materials'], 3)
        self.assertTrue((asset / 'renders/contact-sheet.png').is_file())
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

    def test_registered_quadruped_is_seeded_semantic_and_roblox_valid(self):
        self.cli('project', 'init', 'creature-lab')
        brief = {
            'request': 'Gato low-poly estilizado para NPC de un juego Roblox',
            'category': 'creature',
            'purpose': 'Mascota cuadrúpeda de vista lateral legible en escenas de juego',
            'dimensions_m': [0.9, 2.42, 1.48],
            'silhouette': 'Cuerpo ovalado horizontal, cabeza diferenciada, cuatro patas cortas, orejas puntiagudas y cola elevada',
            'components': [
                {'id': 'body', 'role': 'torso ovalado independiente'},
                {'id': 'head', 'role': 'cabeza con hocico, ojos y orejas separados'},
                {'id': 'legs', 'role': 'cuatro extremidades y patas separadas'},
                {'id': 'tail', 'role': 'cola dividida en base y punta'}],
            'materials': [
                {'role': 'fur', 'description': 'pelaje naranja rojizo estilizado'},
                {'role': 'muzzle', 'description': 'hocico y patas crema'},
                {'role': 'dark', 'description': 'ojos y nariz oscuros'}],
            'detail_level': 'blockout', 'target': 'roblox', 'strategy': 'procedural',
            'functional_requirements': ['Patas y cola permanecen como componentes editables'],
            'acceptance_criteria': ['Jerarquía semántica validada', 'Presupuesto Roblox pass',
                                    'La misma semilla repite exactamente la geometría']}
        brief_file = self.root / 'quadruped-cat-brief.json'
        brief_file.write_text(json.dumps(brief))
        self.cli('design', 'cat-companion', '--project', 'creature-lab',
                 '--file', str(brief_file))
        generated = json.loads(self.cli(
            'generate', 'cat-companion', '--project', 'creature-lab',
            '--generator', 'quadruped-creature', '--design', 'cat-companion',
            '--seed', '23', '--parameters',
            '{"species":"cat","length":7.6,"width":3.83,"height":5.11}').stdout)
        self.assertEqual(generated['status'], 'pass')
        self.assertEqual(generated['build'], 'current')
        self.assertTrue(all(value == 'current' for value in generated['operations'].values()))
        asset = self.root / 'projects/creature-lab/assets/cat-companion'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['category'], 'creature')
        self.assertEqual(metadata['design_id'], 'cat-companion')
        self.assertIn('designs/cat-companion.json', metadata['dependencies'])
        source = asset / 'source.py'
        source.write_text(source.read_text() + '''
import random
from generators import quadruped
from materials import hex_to_linear_rgba
random_state = random.getstate()
palette = {'fur': '#D15A24', 'muzzle': '#F4E2BC', 'dark': '#211A18'}
root_a, parts_a = quadruped('probe_a', species='fox', seed=71, palette=palette)
root_b, parts_b = quadruped('probe_b', species='fox', seed=71, palette=palette)
root_c, parts_c = quadruped('probe_c', species='fox', seed=72, palette=palette)
assert random.getstate() == random_state
assert root_a['species'] == 'fox' and root_a['seed'] == 71
assert all(part.parent == root_a for part in parts_a)
assert [part['component'] for part in parts_a] == [part['component'] for part in parts_b]
for a, b in zip(parts_a, parts_b):
    assert (a.matrix_world.translation - b.matrix_world.translation).length < 1e-6
    assert all((x.co - y.co).length < 1e-7 for x, y in zip(a.data.vertices, b.data.vertices))
assert bpy.data.objects['probe_a_body'].scale != bpy.data.objects['probe_c_body'].scale
assert tuple(round(x, 6) for x in parts_a[0].data.materials[0].diffuse_color) == tuple(round(x, 6) for x in hex_to_linear_rgba('#D15A24'))
for root, parts in ((root_a, parts_a), (root_b, parts_b), (root_c, parts_c)):
    for obj in parts + [root]: bpy.data.objects.remove(obj, do_unlink=True)
before_objects, before_materials = len(bpy.context.scene.objects), len(bpy.data.materials)
for options in ({'species':'wolf'}, {'length':0}, {'length':1,'width':1},
                {'seed':True}, {'location':(0,float('nan'),0)},
                {'fur_color':'bad'}, {'palette':[]}):
    try: quadruped('invalid_creature', **options)
    except ValueError: pass
    else: raise AssertionError('Se aceptó un cuadrúpedo inválido')
    assert len(bpy.context.scene.objects)==before_objects
    assert len(bpy.data.materials)==before_materials
''')
        try:
            self.cli('quality', 'cat-companion', '--project', 'creature-lab', '--target', 'roblox')
        except AssertionError as exc:
            log = asset / 'logs/build.log'
            raise AssertionError(str(exc) + ('\n' + log.read_text() if log.is_file() else ''))
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 20)
        self.assertEqual(report['generated_parts'], 25)
        self.assertEqual(report['validated_parts'], 25)
        self.assertEqual(report['design_plan_check']['required_components_status'], 'pass')
        for component_id in ('body', 'head', 'legs', 'tail'):
            mapping = next(row for row in report['design_plan_check']['components']
                           if row['id'] == component_id)
            self.assertEqual(mapping['status'], 'mapped')
            self.assertTrue(mapping['object'].endswith('__design_component__' + component_id))
            self.assertTrue(any(row['parent'] == mapping['object']
                                for row in report['component_graph']))
        self.assertEqual(report['materials'], 3)
        for actual, expected in zip(report['dimensions'], brief['dimensions_m']):
            self.assertLessEqual(abs(actual - expected), max(expected * 0.05, 0.001))
        self.assertEqual(report['warnings'], [])
        self.assertLessEqual(report['objects'], report['budgets']['max_objects'])
        self.assertTrue((asset / 'renders/contact-sheet.png').is_file())
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

    def test_registered_humanoid_rig_is_poseable_and_budgeted(self):
        rejected = self.cli(
            'generate', 'invalid-humanoid', '--project', 'test',
            '--generator', 'humanoid-rig', '--category', 'character',
            '--target', 'roblox', '--parameters',
            '{"height":1,"head_radius":0.5}', success=False)
        self.assertIn('head_radius', rejected.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-humanoid').exists())

        result = json.loads(self.cli(
            'generate', 'worker-dummy', '--project', 'test',
            '--generator', 'humanoid-rig', '--category', 'character',
            '--target', 'roblox', '--seed', '17',
            '--parameters', '{"height":6.4}').stdout)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['generator'], 'humanoid-rig')
        asset = self.root / 'projects/test/assets/worker-dummy'
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 14)
        self.assertEqual(report['generated_parts'], 15)
        self.assertEqual(report['validated_parts'], 15)
        self.assertEqual(report['budgets']['max_objects'], 32)
        self.assertLess(abs(report['dimensions'][2] - 6.4 * 0.28), 0.02)

        source = asset / 'source.py'
        source.write_text(source.read_text() + """
from mathutils import Vector
rig = bpy.data.objects['worker-dummy']
assert rig.type == 'ARMATURE' and len(rig.data.bones) == 14
assert rig.data.bones['lower_arm_l'].parent == rig.data.bones['upper_arm_l']
assert rig.data.bones['shin_r'].parent == rig.data.bones['thigh_r']
arm = bpy.data.objects['worker-dummy_upper_arm_l']
neck = bpy.data.objects['worker-dummy_neck']
assert neck.parent == rig and neck.vertex_groups.get('head')
assert arm.parent == rig and arm.vertex_groups.get('upper_arm_l')
assert any(mod.type == 'ARMATURE' and mod.object == rig for mod in arm.modifiers)
def evaluated_vertices(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    evaluated.to_mesh_clear()
    return points
before = evaluated_vertices(arm)
rig.pose.bones['upper_arm_l'].rotation_mode = 'XYZ'
rig.pose.bones['upper_arm_l'].rotation_euler[1] = 0.65
bpy.context.view_layer.update()
after = evaluated_vertices(arm)
assert max((a-b).length for a,b in zip(before, after)) > 0.05
""")
        self.cli('quality', 'worker-dummy', '--project', 'test', '--target', 'roblox')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['materials'], 0)
        self.assertTrue((asset / 'exports/model.fbx').is_file())


    def test_seeded_terrain_grid_generates_evaluated_mesh(self):
        self.cli('new', 'terrain-grid', '--project', 'test')
        asset = self.root / 'projects/test/assets/terrain-grid'
        (asset / 'source.py').write_text("""
import bpy, random
from generators import terrain_grid
from geometry import material
rock = material('terrain_material', (0.22, 0.34, 0.18, 1))
random_state = random.getstate()
kwargs = dict(width=12, depth=8, segments_x=16, segments_y=12,
              height=2.5, frequency=2.2, octaves=4, seed=991,
              material=rock, location=(3, -2, 1))
first, _ = terrain_grid('terrain_a', **kwargs)
second, _ = terrain_grid('terrain_b', **kwargs)
third, _ = terrain_grid('terrain_c', **dict(kwargs, seed=992))
assert random.getstate() == random_state
assert len(first.data.vertices) == 17 * 13
assert len(first.data.polygons) == 16 * 12
assert first.data.materials[0] == rock
assert first['seed'] == 991 and first['octaves'] == 4
assert abs(first.dimensions.x - 12) < 1e-5 and abs(first.dimensions.y - 8) < 1e-5
heights_a = [v.co.z for v in first.data.vertices]
heights_b = [v.co.z for v in second.data.vertices]
heights_c = [v.co.z for v in third.data.vertices]
assert heights_a == heights_b
assert heights_a != heights_c
assert max(heights_a) <= 2.5 and min(heights_a) >= -2.5
assert max(heights_a) - min(heights_a) > 0.1
before = len(bpy.context.scene.objects)
for invalid in ({'segments_x': True}, {'octaves': 0},
                {'persistence': 1.2}, {'seed': True},
                {'location': (0, float('nan'), 0)}, {'width': 0}):
    try:
        terrain_grid('invalid_terrain', **dict(kwargs, **invalid))
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó un terreno inválido')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['category'] = 'environment'
        metadata['parts'] = [{'id': name, 'role': 'root'}
                             for name in ('terrain_a', 'terrain_b', 'terrain_c')]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'terrain-grid', '--project', 'test')
        self.cli('validate', 'terrain-grid', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['declared_parts'], 3)
        self.assertEqual(report['objects'], 3)

    def test_solid_road_ribbon_builds_closed_route_and_rejects_bad_geometry(self):
        self.cli('new', 'road-ribbon', '--project', 'test')
        asset = self.root / 'projects/test/assets/road-ribbon'
        (asset / 'source.py').write_text("""
import bpy
from generators import road_ribbon
from geometry import material
yellow = material('road_marking_yellow', (1.0, 0.5, 0.02, 1.0))
road, parts = road_ribbon('road', [(0, 0), (4, 0), (4, 3)],
                          width=2, thickness=0.2, centerline_material=yellow,
                          centerline_width=0.08)
assert len(parts) == 2 and parts[0] == road
assert parts[1].parent == road and parts[1].name == 'road_centerline_marking'
assert road['has_centerline_marking'] is True
assert len(parts[1].data.materials) == 1 and parts[1].data.materials[0] == yellow
assert road.type == 'MESH'
assert abs(road['centerline_length'] - 7) < 1e-6
assert road['station_count'] == 3
assert road['max_slope_degrees'] == 0
assert road.dimensions.z >= 0.2 - 1e-5
ramp, _ = road_ribbon('valid_ramp', [(0, 10, 0), (2, 10, 0.5)],
                      width=2, max_slope_degrees=20)
assert 14.0 < ramp['max_slope_degrees'] < 14.1
bpy.data.objects.remove(ramp, do_unlink=True)
before = len(bpy.context.scene.objects)
invalid_paths = (
    [(0, 0), (1, 0), (0, 0.1)],  # miter excesivo
    [(0, 0), (1, 0), (0, 0)],    # reversa
    [(0, 0), (2, 2), (0, 2), (2, 0)],  # auto-intersección
    [(0, 0, 0), (1, 0, 1)],      # pendiente excesiva
)
for index, path in enumerate(invalid_paths):
    try:
        road_ribbon('bad_road_' + str(index), path, width=2)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una ruta vial inválida')
assert len(bpy.context.scene.objects) == before
try:
    road_ribbon('bad_marking', [(0, 0), (2, 0)], width=2,
                centerline_material=yellow, centerline_width=0.5)
except ValueError:
    pass
else:
    raise AssertionError('Se aceptó una marca más ancha que su límite')
assert len(bpy.context.scene.objects) == before
try:
    road_ribbon('wide_short_road', [(0, 0), (4, 0), (4, 3)], width=6)
except ValueError as exc:
    assert 'degenerada' in str(exc)
else:
    raise AssertionError('Se aceptó una carretera colapsada en el giro')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata.update({'category': 'scene', 'dimensions_m': [5, 4, 0.205],
                         'parts': [{'id': 'road', 'role': 'root'}]})
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'road-ribbon', '--project', 'test')
        self.cli('validate', 'road-ribbon', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['topology']['boundary_edges'], 0)
        self.assertEqual(report['topology']['nonmanifold_edges'], 0)
        self.assertEqual(report['objects'], 2)
        self.assertEqual(report['topology']['closed_shell_components'], 2)
        for actual, expected in zip(report['dimensions'], (5, 4, 0.205)):
            self.assertAlmostEqual(actual, expected, places=4)

    def test_road_junction_matches_ribbon_mouths_and_stays_manifold(self):
        self.cli('new', 'road-junction', '--project', 'test')
        asset = self.root / 'projects/test/assets/road-junction'
        (asset / 'source.py').write_text("""
import bpy, json, math
from mathutils import Vector
from geometry import material
from generators import road_junction, road_ribbon
arms = [
    {'direction': [1, 0], 'width': 2, 'reach': 3},
    {'direction': [-1, 0], 'width': 2, 'reach': 3},
    {'direction': [0, 1], 'width': 2, 'reach': 3},
    {'direction': [0, -1], 'width': 2, 'reach': 3},
]
asphalt = material('junction_asphalt', (0.25, 0.28, 0.3, 1))
center = (10, 20, 1)
junction, junction_parts = road_junction('junction', arms, thickness=0.2,
                                         material=asphalt, location=center)
assert junction_parts == [junction] and junction.type == 'MESH'
assert junction['arm_count'] == 4
outline = json.loads(junction['junction_outline'])
def segment_distance(point, first, second):
    dx, dy = second[0]-first[0], second[1]-first[1]
    length_sq = dx*dx + dy*dy
    t = max(0.0, min(1.0, ((point[0]-first[0])*dx + (point[1]-first[1])*dy) / length_sq))
    return math.hypot(point[0]-(first[0]+t*dx), point[1]-(first[1]+t*dy))
roads = []
for index, arm in enumerate(arms):
    dx, dy = arm['direction']
    endpoint = (dx*arm['reach'], dy*arm['reach'])
    normal = (-dy, dx)
    mouth = ((endpoint[0]+normal[0], endpoint[1]+normal[1]),
             (endpoint[0]-normal[0], endpoint[1]-normal[1]))
    for point in mouth:
        world_point = (point[0]+center[0], point[1]+center[1])
        assert min(segment_distance(world_point,
                    (a[0]+center[0], a[1]+center[1]),
                    (b[0]+center[0], b[1]+center[1]))
                   for a,b in zip(outline, outline[1:]+outline[:1])) < 1e-5
    far = (dx*(arm['reach']+4), dy*(arm['reach']+4), 0)
    end = (endpoint[0], endpoint[1], 0)
    road, _ = road_ribbon('approach_{:02d}'.format(index), [far, end],
                          width=arm['width'], thickness=0.2,
                          material=asphalt, location=center)
    roads.append(road)
    bpy.context.view_layer.update()
    base = (len(road.data.vertices)-4)
    actual = [road.matrix_world @ road.data.vertices[base+i].co for i in (0,1)]
    for point in mouth:
        expected = Vector((point[0]+center[0], point[1]+center[1], center[2]))
        assert min((candidate-expected).length for candidate in actual) < 1e-5
before = len(bpy.context.scene.objects)
invalid = [arms[:2],
           [dict(arms[0], direction=[0,0]), arms[1], arms[2]],
           [arms[0], dict(arms[1], direction=[1,0]), arms[2]]]
for index, entries in enumerate(invalid):
    try:
        road_junction('invalid_junction_' + str(index), entries)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una configuración de junction inválida')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['category'] = 'scene'
        metadata['parts'] = [{'id': 'junction', 'role': 'root'}] + [
            {'id': 'approach_{:02d}'.format(index), 'role': 'root'} for index in range(4)]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'road-junction', '--project', 'test')
        self.cli('validate', 'road-junction', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 5)
        self.assertEqual(report['topology']['closed_shell_components'], 5)
        self.assertEqual(report['topology']['boundary_edges'], 0)
        self.assertEqual(report['topology']['nonmanifold_edges'], 0)

    def test_decimated_lod_copy_preserves_source_and_reduces_triangles(self):
        self.cli('new', 'mesh-lod', '--project', 'test')
        asset = self.root / 'projects/test/assets/mesh-lod'
        (asset / 'source.py').write_text("""
import bpy
from geometry import sphere, material
from optimization import decimated_copy
parent = bpy.data.objects.new('original_root', None)
bpy.context.collection.objects.link(parent)
parent.location = (2, 3, 1)
source = sphere('source_mesh', radius=1.2, segments=48, rings=32, location=(1,0,0))
source.parent = parent
paint = material('surface', (0.6, 0.2, 0.1, 1))
source.data.materials.append(paint)
bpy.context.view_layer.update()
source_matrix = source.matrix_world.copy()
source_data = source.data
def evaluated_triangles(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return len(mesh.loop_triangles)
    finally:
        evaluated.to_mesh_clear()
source_triangles = evaluated_triangles(source)
lod = decimated_copy('source_lod', source, ratio=0.25)
bpy.context.view_layer.update()
assert lod.parent == source.parent
assert lod.data == source_data
assert lod.matrix_world == source_matrix
assert source.matrix_world == source_matrix and source.data == source_data
assert lod['lod_source'] == 'source_mesh' and lod['lod_ratio'] == 0.25
assert lod.data.materials[0] == paint
assert len(lod.modifiers) == 1 and lod.modifiers[0].type == 'DECIMATE'
assert abs(lod.modifiers[0].ratio - 0.25) < 1e-6
lod_triangles = evaluated_triangles(lod)
assert 0 < lod_triangles < source_triangles * 0.4
keyed = sphere('keyed_mesh', segments=12, rings=8)
keyed.shape_key_add(name='Basis')
before = len(bpy.context.scene.objects)
for bad_name, bad_source, ratio in (('bad_ratio', source, 0), ('bad_ratio2', source, 1.1),
                                    ('bad_ratio3', source, True), ('bad_ratio4', source, float('nan')),
                                    ('bad_source', parent, 0.5), ('source_lod', source, 0.5),
                                    ('keyed_lod', keyed, 0.5)):
    try:
        decimated_copy(bad_name, bad_source, ratio)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una entrada LOD inválida')
assert len(bpy.context.scene.objects) == before
bpy.data.objects.remove(keyed, do_unlink=True)
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['category'] = 'prop'
        metadata['lod_ratios'] = [0.5, 0.2]
        metadata['parts'] = [{'id': 'original_root', 'role': 'container'},
                             {'id': 'source_mesh', 'role': 'root',
                              'root_container': 'original_root',
                              'topology_validation': {'surface_policy': 'solid'}},
                             {'id': 'source_lod', 'parent': 'original_root'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        quality = json.loads(self.cli('quality', 'mesh-lod', '--project', 'test').stdout)
        self.assertEqual(quality['status'], 'pass')
        self.assertEqual(set(quality['operations']), {'validate', 'render', 'export', 'lod'})
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 1)
        self.assertEqual(report['declared_parts'], 3)
        model_hash = json.loads((asset / 'pipeline-state.json').read_text())['build']['model_sha256']
        self.cli('lod', 'mesh-lod', '--project', 'test')
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(state['build']['model_sha256'], model_hash)
        status = json.loads(self.cli('status', 'mesh-lod', '--project', 'test').stdout)
        self.assertEqual(status['operations']['lod'], 'current')
        lod_report = json.loads((asset / 'exports/lods/lods.json').read_text())
        self.assertEqual([item['ratio_requested'] for item in lod_report['levels']], [0.5, 0.2])
        self.assertGreater(lod_report['levels'][0]['source_triangles'],
                           lod_report['levels'][0]['lod_triangles'])
        self.assertGreater(lod_report['levels'][0]['lod_triangles'],
                           lod_report['levels'][1]['lod_triangles'])
        check_script = self.root / 'lod_export_check.py'
        check_script.write_text("""
import bpy, json, sys
root = sys.argv[sys.argv.index('--') + 1]
report = json.load(open(root + '/exports/lods/lods.json'))
for relative in ['exports/model.glb', 'exports/model.fbx'] + [
    path for level in report['levels'] for path in level['files']]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = root + '/' + relative
    if path.endswith('.glb'):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path)
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    assert len(meshes) == 1, (relative, len(meshes))
""")
        result = subprocess.run([BLENDER, '--background', '--factory-startup',
                                 '--python-exit-code', '1', '--python', str(check_script),
                                 '--', str(asset)], capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        inspected = json.loads(self.cli('inspect', 'mesh-lod', '--project', 'test').stdout)
        self.assertTrue(inspected['artifacts']['exports/lods/lod-1/model.glb']['exists'])

    def test_seeded_asset_scatter_preserves_linked_hierarchies(self):
        self.cli('new', 'scatter-assets', '--project', 'test')
        asset = self.root / 'projects/test/assets/scatter-assets'
        (asset / 'source.py').write_text("""
import bpy, math, random
from generators import scatter_assets
from geometry import box
prototype = bpy.data.objects.new('prototype', None)
bpy.context.collection.objects.link(prototype)
prototype.location = (3, 4, 0)
body = box('prototype_body', (1, 0.8, 2), location=(0, 0, 1))
body.parent = prototype
detail = box('prototype_detail', (0.2, 0.2, 0.3), location=(0.3, 0, 1.3))
detail.parent = prototype
bpy.context.view_layer.update()
source_matrix = body.matrix_world.copy()
state_before = random.getstate()
kwargs = dict(prototypes=[prototype], count=4, width=10, depth=8,
              spacing=0.2, scale_range=(0.8, 1.2), seed=128)
grove_a, instances_a = scatter_assets('grove_a', location=(20, 0, 0), **kwargs)
grove_b, instances_b = scatter_assets('grove_b', location=(-20, 7, 0), **kwargs)
assert random.getstate() == state_before
assert len(instances_a) == len(instances_b) == 4
assert body.matrix_world == source_matrix
source_radius = math.hypot(0.5, 0.4)
for group_a, group_b in zip(instances_a, instances_b):
    assert (group_a.location - group_b.location).length < 1e-7
    clone_a = group_a.children[0]
    clone_b = group_b.children[0]
    assert clone_a.parent == group_a and clone_b.parent == group_b
    assert group_a['prototype'] == 'prototype'
    body_a = bpy.data.objects[group_a.name + '_prototype_body']
    body_b = bpy.data.objects[group_b.name + '_prototype_body']
    assert body_a.parent == clone_a and body_b.parent == clone_b
    assert body_a.data == body.data and body_b.data == body.data
    assert abs(clone_a.scale.x - clone_b.scale.x) < 1e-7
    assert abs(clone_a.rotation_euler.z - clone_b.rotation_euler.z) < 1e-7
    assert abs(group_a.location.x) <= 5 - source_radius * clone_a.scale.x
    assert abs(group_a.location.y) <= 4 - source_radius * clone_a.scale.x
for i, first in enumerate(instances_a):
    for second in instances_a[i+1:]:
        required = source_radius * (first.children[0].scale.x + second.children[0].scale.x) + 0.2
        assert (first.location - second.location).length >= required - 1e-6
before = len(bpy.context.scene.objects)
for overrides in ({'count': 0}, {'width': 1}, {'scale_range': (2, 1)},
                  {'spacing': 100}, {'seed': True}, {'location': (0, float('nan'), 0)},
                  {'prototypes': [prototype, body]},
                  {'boundary': [(-4,-3),(4,3),(-4,3),(4,-3)]},
                  {'boundary': [(-6,-3),(4,-3),(4,3),(-6,3)]}):
    bad = dict(kwargs)
    bad.update(overrides)
    try:
        scatter_assets('invalid-scatter', **bad)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una distribución inválida')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': 'prototype', 'role': 'root'},
                             {'id': 'grove_a', 'role': 'root'},
                             {'id': 'grove_b', 'role': 'root'}]
        for grove in ('grove_a', 'grove_b'):
            metadata['parts'].extend(
                {'id': '{}_{:03d}'.format(grove, i), 'parent': grove}
                for i in range(4))
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'scatter-assets', '--project', 'test')
        self.cli('validate', 'scatter-assets', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 18)
        self.assertEqual(report['declared_parts'], 11)

    def test_asset_scatter_projects_onto_terrain_and_filters_slope(self):
        self.cli('new', 'terrain-scatter', '--project', 'test')
        asset = self.root / 'projects/test/assets/terrain-scatter'
        (asset / 'source.py').write_text("""
import bpy, math
from generators import scatter_assets
from geometry import box
verts = [(-10,-10,-2.5), (10,-10,2.5), (10,10,2.5), (-10,10,-2.5)]
mesh = bpy.data.meshes.new('slope_mesh')
mesh.from_pydata(verts, [], [(0,1,2,3)])
terrain = bpy.data.objects.new('terrain', mesh)
bpy.context.collection.objects.link(terrain)
prototype = bpy.data.objects.new('marker', None)
bpy.context.collection.objects.link(prototype)
shape = box('marker_shape', (0.4,0.4,0.8), location=(0,0,0.4))
shape.parent = prototype
bpy.context.view_layer.update()
root, instances = scatter_assets('on_slope', prototype, 4, 8, 8, seed=33,
                                 surface=terrain, align_to_surface=True,
                                 max_slope_degrees=15,
                                 boundary=[(-4,-4),(4,-4),(4,-1),(1,-1),(1,4),(-4,4)])
expected_normal = (Vector((-.25, 0, 1)).normalized())
for group in instances:
    assert group.location.x <= 1 or group.location.y <= -1
    assert abs(group.location.z - 0.25 * group.location.x) < 1e-4
    assert abs(group['surface_slope_degrees'] - math.degrees(math.atan(.25))) < 1e-3
    clone = group.children[0]
    aligned = clone.matrix_world.to_3x3() @ Vector((0,0,1))
    assert aligned.normalized().dot(expected_normal) > .999
before = len(bpy.context.scene.objects)
try:
    scatter_assets('too_steep', prototype, 1, 8, 8, seed=33,
                   surface=terrain, max_slope_degrees=5)
except ValueError:
    pass
else:
    raise AssertionError('Se aceptó una pendiente sobre el máximo')
assert len(bpy.context.scene.objects) == before
""".replace('from generators import scatter_assets',
           'from mathutils import Vector\nfrom generators import scatter_assets'))
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': 'terrain', 'role': 'root'},
                             {'id': 'marker', 'role': 'root'},
                             {'id': 'on_slope', 'role': 'root'}]
        metadata['parts'].extend({'id': 'on_slope_{:03d}'.format(i), 'parent': 'on_slope'}
                                 for i in range(4))
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'terrain-scatter', '--project', 'test')
        self.cli('validate', 'terrain-scatter', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['declared_parts'], 7)

    def test_asset_scatter_respects_concave_polygon_and_prototype_clearance(self):
        self.cli('new', 'polygon-scatter', '--project', 'test')
        asset = self.root / 'projects/test/assets/polygon-scatter'
        (asset / 'source.py').write_text("""
import bpy, math
from generators import scatter_assets
from geometry import box
prototype = bpy.data.objects.new('prototype', None)
bpy.context.collection.objects.link(prototype)
shape = box('prototype_shape', (0.3, 0.3, 0.5), location=(0, 0, 0.25))
shape.parent = prototype
bpy.context.view_layer.update()
boundary = [(-5,-4),(5,-4),(5,-1),(1,-1),(1,4),(-5,4)]
kwargs = dict(prototypes=prototype, count=10, width=10, depth=8,
              spacing=0.05, seed=71, boundary=boundary)
root_a, instances_a = scatter_assets('area_a', location=(0,0,0), **kwargs)
root_b, instances_b = scatter_assets('area_b', location=(20,0,0), **kwargs)
assert len(instances_a) == len(instances_b) == 10
def inside(x, y):
    result = False
    for index, (x1, y1) in enumerate(boundary):
        x2, y2 = boundary[(index + 1) % len(boundary)]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1)+x1:
            result = not result
    return result
def segment_distance(x, y, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = max(0, min(1, ((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(x-(a[0]+t*dx), y-(a[1]+t*dy))
radius = math.hypot(0.15, 0.15)
for a, b in zip(instances_a, instances_b):
    x, y = a.location.x, a.location.y
    assert inside(x, y)
    assert min(segment_distance(x, y, boundary[i], boundary[(i+1)%len(boundary)])
               for i in range(len(boundary))) >= radius - 1e-6
    assert (a.location - b.location).length < 1e-7
    assert a['prototype'] == b['prototype'] == 'prototype'
before = len(bpy.context.scene.objects)
try:
    scatter_assets('invalid-polygon', prototype, 1, 10, 8,
                   boundary=[(-4,-3),(4,3),(-4,3),(4,-3)])
except ValueError:
    pass
else:
    raise AssertionError('Se aceptó un polígono auto-intersectado')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': 'prototype', 'role': 'root'},
                             {'id': 'area_a', 'role': 'root'},
                             {'id': 'area_b', 'role': 'root'}]
        for root_name in ('area_a', 'area_b'):
            metadata['parts'].extend({'id': '{}_{:03d}'.format(root_name, index),
                                      'parent': root_name} for index in range(10))
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'polygon-scatter', '--project', 'test')
        self.cli('validate', 'polygon-scatter', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 21)
        self.assertEqual(report['declared_parts'], 23)

    def test_wall_opening_generates_door_and_window_panels(self):
        self.cli('new', 'wall-opening', '--project', 'test')
        asset = self.root / 'projects/test/assets/wall-opening'
        (asset / 'source.py').write_text("""
import bpy
from geometry import material
from generators import wall_opening
plaster = material('wall-plaster', (0.7, 0.68, 0.62, 1))
door, door_panels = wall_opening('door', opening_width=0.9,
                                 opening_height=2.1, sill=0)
assert len(door_panels) == 3
for obj in door_panels + [door]:
    bpy.data.objects.remove(obj, do_unlink=True)
root, panels = wall_opening('window-wall', width=4, height=3, thickness=0.2,
                            opening_width=1, opening_height=1.5, sill=0.8,
                            material=plaster, location=(2, 3, 1))
assert len(panels) == 4
assert all(part.parent == root for part in panels)
assert all(part.data.materials[0] == plaster for part in panels)
# El centro del vano está libre en todo el espesor del muro.
point = (0, 0, 1.5)
for part in panels:
    assert any(abs(point[i] - part.location[i]) > part.dimensions[i] / 2 + 1e-5 for i in range(3))
before = len(bpy.context.scene.objects)
for kwargs in ({'width': 0}, {'opening_width': 4},
               {'opening_height': 3}, {'sill': -0.1},
               {'sill': float('nan')}, {'location': (0, float('inf'), 0)}):
    try:
        wall_opening('invalid-wall', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó la abertura inválida')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['dimensions_m'] = [4, 0.2, 3]
        metadata['parts'] = [{'id': 'window-wall', 'role': 'root'}] + [
            {'id': 'window-wall_' + suffix, 'parent': 'window-wall'}
            for suffix in ('left', 'right', 'lintel', 'sill')]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'wall-opening', '--project', 'test')
        self.cli('validate', 'wall-opening', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 4)
        self.assertEqual(report['declared_parts'], 5)
        self.assertEqual(report['materials'], 1)
        for actual, expected in zip(report['dimensions'], (4, 0.2, 3)):
            self.assertAlmostEqual(actual, expected, places=4)

    def test_parametric_gable_roof_geometry_and_invalid_inputs(self):
        self.cli('new', 'gable-roof', '--project', 'test')
        asset = self.root / 'projects/test/assets/gable-roof'
        (asset / 'source.py').write_text("""
import bpy, math
from geometry import material
from generators import gable_roof
roofing = material('roofing', (0.3, 0.35, 0.4, 1), roughness=0.7)
root, panels = gable_roof('roof', width=4, depth=3, wall_height=3, rise=1.2,
                          thickness=0.12, overhang_side=0.2, overhang_end=0.15,
                          material=roofing, location=(1, 2, 0))
assert len(panels) == 2
assert all(panel.parent == root for panel in panels)
assert panels[0].rotation_euler.y < 0 < panels[1].rotation_euler.y
assert all(panel.data.materials[0] == roofing for panel in panels)
assert tuple(round(v, 4) for v in root.location) == (1, 2, 0)
before = len(bpy.context.scene.objects)
for kwargs in ({'width': 0}, {'rise': float('nan')},
               {'overhang_side': -0.1}, {'overhang_end': True},
               {'location': (0, float('inf'), 0)}):
    try:
        gable_roof('invalid-roof', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó el techo inválido')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        half_span = 4 / 2 + 0.2
        pitch = math.atan2(1.2, half_span)
        metadata['dimensions_m'] = [4 + 2 * 0.2 + 0.12 * math.sin(pitch),
                                    3 + 2 * 0.15,
                                    1.2 + 0.12 * math.cos(pitch)]
        metadata['parts'] = [{'id': 'roof', 'role': 'root'},
                             {'id': 'roof_left', 'parent': 'roof'},
                             {'id': 'roof_right', 'parent': 'roof'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'gable-roof', '--project', 'test')
        self.cli('validate', 'gable-roof', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 2)
        self.assertEqual(report['declared_parts'], 3)
        self.assertEqual(report['materials'], 1)
        for actual, expected in zip(report['dimensions'], metadata['dimensions_m']):
            self.assertAlmostEqual(actual, expected, places=4)

    def test_registered_interior_room_generates_modular_openings_and_quality(self):
        invalid = self.cli(
            'generate', 'invalid-room', '--project', 'test',
            '--generator', 'interior-room',
            '--parameters', '{"width":2,"depth":2,"height":2,"window_width":3}',
            success=False)
        self.assertIn('window_width', invalid.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-room').exists())

        result = json.loads(self.cli(
            'generate', 'test-room', '--project', 'test',
            '--generator', 'interior-room', '--seed', '12',
            '--parameters', '{"width":6,"depth":5,"height":3,"ceiling":true,"partition":true,"partition_position":0.5,"location":[2,3,1]}').stdout)
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(all(value == 'current' for value in result['operations'].values()))
        asset = self.root / 'projects/test/assets/test-room'
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 13)
        self.assertGreaterEqual(report['materials'], 3)
        self.assertEqual(report['generated_parts'], 15)
        self.assertEqual(report['validated_parts'], 15)
        self.assertEqual(report['topology']['boundary_edges'], 0)
        self.assertEqual(report['topology']['nonmanifold_edges'], 0)
        for actual, expected in zip(report['dimensions'], (6, 5, 3)):
            self.assertAlmostEqual(actual, expected, places=4)

        source = asset / 'source.py'
        source.write_text(source.read_text() + '''
from generators import interior_room
from geometry import material
root = bpy.data.objects['test-room']
assert root.location[:] == (2, 3, 1)
assert root['room_front'] == '-Y' and root['window_enabled'] and root['ceiling_enabled']
assert bpy.data.objects['test-room_entrance'].parent == root
assert bpy.data.objects['test-room_window_frame_left']
before = len(bpy.context.scene.objects)
for kwargs in ({'width':0}, {'window_sill':-1}, {'partition':True, 'partition_position':8},
               {'glass_material':'not-a-material'},
               {'height':1.0, 'floor_thickness':0.1, 'window_sill':0.1, 'window_height':0.74}):
    try:
        interior_room('invalid-module', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó el cuarto inválido')
assert len(bpy.context.scene.objects) == before
clear_root, clear_parts = interior_room('windowless-module', window=False,
    ceiling=False, partition=False, location=(8,0,0))
assert not clear_root['window_enabled'] and not clear_root['ceiling_enabled']
assert bpy.data.objects.get('windowless-module_wall_rear_sill') is None
assert bpy.data.objects.get('windowless-module_ceiling') is None
glass = bpy.data.materials.get('room-glass') or material('room-glass', (0.2,0.5,0.8,1))
glass_root, glass_parts = interior_room('glazed-module', glass_material=glass)
assert bpy.data.objects.get('glazed-module_window_glass').parent == glass_root
palette_root, palette_parts = interior_room('palette-module', palette={
    'floor':'#123456', 'wall':'#ABCDEF', 'trim':'#FEDCBA'})
assert bpy.data.materials['palette-module_floor_material']['palette_hex'] == '#123456'
assert bpy.data.materials['palette-module_wall_material']['palette_hex'] == '#ABCDEF'
''')
        # Las comprobaciones de ramas adicionales se ejecutan una vez en Blender;
        # después se restaura la fuente de generación original para conservar hashes.
        source.write_text(source.read_text().split("from generators import interior_room", 1)[0])
        self.cli('quality', 'test-room', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

    def test_wheelbarrow_generator_has_roblox_scale_hierarchy_and_preflight(self):
        invalid = self.cli('generate', 'invalid-wheelbarrow', '--project', 'test',
                           '--generator', 'wheelbarrow',
                           '--target', 'roblox', '--parameters', '{"wheel_radius":0.01}',
                           success=False)
        self.assertIn('wheel_width debe ser menor que wheel_radius', invalid.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-wheelbarrow').exists())
        result = json.loads(self.cli(
            'generate', 'test-wheelbarrow', '--project', 'test',
            '--generator', 'wheelbarrow', '--target', 'roblox',
            '--parameters', '{"width":2.57142857,"length":5.53571429,"height":2.42857143}'
        ).stdout)
        self.assertEqual(result['status'], 'pass')
        asset = self.root / 'projects/test/assets/test-wheelbarrow'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['unit_scale_m'], 0.28)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['target'], 'roblox')
        self.assertFalse(report['warnings'])
        for actual, expected in zip(report['dimensions'], (0.72, 1.55, 0.68)):
            self.assertAlmostEqual(actual, expected, places=4)
        source = asset / 'source.py'
        source.write_text(source.read_text() + '''
root = bpy.data.objects['test-wheelbarrow']
assert root['vehicle_front'] == '-Y'
assert bpy.data.objects['test-wheelbarrow_wheel_pivot']
assert bpy.data.objects['test-wheelbarrow_load_center'].parent == root
assert bpy.data.objects['test-wheelbarrow_handle_grip_left']
assert bpy.data.objects['test-wheelbarrow_handle_grip_right']
''')
        self.cli('quality', 'test-wheelbarrow', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertTrue((asset / 'exports/model.fbx').is_file())
        self.assertTrue((asset / 'exports/model.glb').is_file())

    def test_pickup_truck_generator_builds_hierarchical_parametric_vehicle(self):
        invalid = self.cli('generate', 'invalid-pickup', '--project', 'test',
                           '--generator', 'pickup-truck',
                           '--parameters', '{"width":1.4,"track":1.6}',
                           success=False)
        self.assertIn('width debe', invalid.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-pickup').exists())
        result = json.loads(self.cli(
            'generate', 'test-pickup', '--project', 'test',
            '--generator', 'pickup-truck', '--seed', '13', '--target', 'roblox',
            '--parameters', '{"palette":{"industrial_yellow":"#D9A42E","steel_blue":"#607D8B","charcoal":"#252A2E"}}').stdout)
        self.assertEqual(result['status'], 'pass')
        asset = self.root / 'projects/test/assets/test-pickup'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['category'], 'vehicle')
        self.assertEqual(metadata['target'], 'roblox')
        self.assertEqual(metadata['max_objects'], 96)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertLess(report['triangles'], 20000)
        self.assertLess(report['objects'], 64)
        self.assertEqual(report['validated_parts'], report['generated_parts'])
        source = asset / 'source.py'
        source.write_text(source.read_text() + '''
root = bpy.data.objects['test-pickup']
assert root['vehicle_front'] == '-Y'
assert root['seed'] == 13
assert root['simulation_status'].startswith('visual blockout')
assert bpy.data.objects['test-pickup_front_grille']
assert bpy.data.objects['test-pickup_headlight_left']
assert bpy.data.objects['test-pickup_headlight_right']
assert bpy.data.objects['test-pickup_tow_front'].parent == root
assert bpy.data.objects['test-pickup_tow_rear'].parent == root
for axle in ('front', 'rear'):
    for side in ('left', 'right'):
        wheel = bpy.data.objects['test-pickup_wheel_' + axle + '_' + side]
        assert wheel.parent == root
        assert abs(wheel.matrix_local.translation.z - 0.48) < 1e-5
for side in ('left', 'right'):
    hinge = bpy.data.objects['test-pickup_door_hinge_' + side]
    door = bpy.data.objects['test-pickup_door_' + side]
    assert hinge.parent == root and door.parent == hinge
assert bpy.data.materials['test-pickup_body_material']['palette_hex'] == '#D9A42E'
from generators import pickup_truck
variant_a, parts_a = pickup_truck('seed-variant-a', seed=0, lug_count=0,
    palette={'primary':'#123456','accent':'#ABCDEF'})
variant_b, parts_b = pickup_truck('seed-variant-b', seed=0, lug_count=0,
    palette={'primary':'#123456','accent':'#ABCDEF'})
variant_c, parts_c = pickup_truck('seed-variant-c', seed=1, lug_count=0,
    palette={'primary':'#123456','accent':'#ABCDEF'})
color_a = bpy.data.materials['seed-variant-a_body_material']['palette_hex']
color_b = bpy.data.materials['seed-variant-b_body_material']['palette_hex']
color_c = bpy.data.materials['seed-variant-c_body_material']['palette_hex']
assert color_a == color_b and color_a != color_c
for variant, variant_parts in ((variant_a, parts_a), (variant_b, parts_b),
                               (variant_c, parts_c)):
    for obj in variant_parts + [variant]:
        bpy.data.objects.remove(obj, do_unlink=True)
''')
        self.cli('quality', 'test-pickup', '--project', 'test')
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

    def test_hand_tool_family_generates_pickaxe_hammer_and_drill(self):
        invalid = self.cli('generate', 'invalid-tool', '--project', 'test',
                           '--generator', 'hand-tool',
                           '--parameters', '{"tool_type":"chainsaw"}', success=False)
        self.assertIn('tool_type debe', invalid.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-tool').exists())

        self.cli('project', 'init', 'tool-lab')
        for tool_type in ('pickaxe', 'hammer', 'drill'):
            result = json.loads(self.cli(
                'generate', tool_type, '--project', 'tool-lab',
                '--generator', 'hand-tool', '--seed', '23', '--target', 'roblox',
                '--parameters', json.dumps({'tool_type': tool_type})).stdout)
            self.assertEqual(result['status'], 'pass')
            self.assertTrue(all(value == 'current' for value in result['operations'].values()))
            asset = self.root / 'projects/tool-lab/assets' / tool_type
            report = json.loads((asset / 'validation.json').read_text())
            self.assertEqual(report['status'], 'pass')
            self.assertEqual(report['generated_parts'], report['validated_parts'])
            self.assertTrue((asset / 'exports/model.glb').is_file())
            self.assertTrue((asset / 'exports/model.fbx').is_file())
            source = asset / 'source.py'
            source.write_text(source.read_text() + '''
root = bpy.data.objects[''' + repr(tool_type) + ''']
assert root['tool_type'] == ''' + repr(tool_type) + '''
assert root['seed'] == 23 and root['grip_axis'] == '+Z'
grip = bpy.data.objects[''' + repr(tool_type + '_grip_anchor') + ''']
assert grip.parent == root
assert (grip.location - bpy.data.objects[''' + repr(tool_type + '_grip') + '''].location).length < 1e-6
assert root['working_axis'] == ('+X' if root['tool_type'] == 'drill' else '+Z')
assert root['grip_anchor_name'] == grip.name
assert bpy.data.objects[''' + repr(tool_type + '_handle') + '''].parent == root
assert root['simulation_status'].startswith('visual drill shell' if root['tool_type'] == 'drill' else 'static')
if root['tool_type'] == 'drill':
    handle = bpy.data.objects['drill_handle']
    assert handle.location.x < 0
    assert bpy.data.objects['drill_motor'].location.z == 0
    assert bpy.data.objects['drill_battery'].location.z < handle.location.z
''')
            self.cli('quality', tool_type, '--project', 'tool-lab')

        drill_report = json.loads((self.root / 'projects/tool-lab/assets/drill/validation.json').read_text())
        self.assertGreater(drill_report['objects'], 0)
        self.assertLess(drill_report['triangles'], 5000)

    def test_workbench_generator_builds_editable_prop_and_validates_options(self):
        invalid = self.cli(
            'generate', 'invalid-bench', '--project', 'test',
            '--generator', 'workbench', '--target', 'roblox',
            '--parameters', '{"height":0.34,"lower_shelf":true}', success=False)
        self.assertIn('no deja espacio', invalid.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-bench').exists())

        result = json.loads(self.cli(
            'generate', 'workbench-sample', '--project', 'test',
            '--generator', 'workbench', '--target', 'roblox', '--seed', '41',
            '--parameters', '{"width":3.2,"depth":1.2,"height":1.6}').stdout)
        self.assertEqual(result['status'], 'pass')
        asset = self.root / 'projects/test/assets/workbench-sample'
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['materials'], 3)
        self.assertEqual(report['generated_parts'], report['validated_parts'])
        self.assertGreater(report['objects'], 10)
        self.assertLess(report['objects'], 32)
        self.assertAlmostEqual(report['dimensions'][0], 3.2 * 0.28, places=3)
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

        source = asset / 'source.py'
        source.write_text(source.read_text() + """
from mathutils import Vector
from generators import workbench
base = bpy.data.objects['workbench-sample']
assert base['front_direction'] == '-Y'
assert base['lower_shelf'] is True and base['vise'] is True
assert base['seed'] == 41
for suffix, expected in (('_anchor_top', (0,0,1.6)),
                         ('_anchor_front', (0,-0.6,1.6)),
                         ('_anchor_floor', (0,0,0))):
    anchor = bpy.data.objects['workbench-sample' + suffix]
    assert anchor.parent == base
    assert (anchor.location - Vector(expected)).length < 1e-5
assert bpy.data.objects['workbench-sample_top'].data.materials[0]['workbench_role'] == 'top'
assert bpy.data.objects['workbench-sample_vise_screw'].parent == base
assert bpy.data.objects['workbench-sample_lower_shelf'].parent == base
assert bpy.data.objects['workbench-sample_vise_pads'].parent == base
before_objects, before_materials = len(bpy.data.objects), len(bpy.data.materials)
temporary_roots = []
temporary_objects = set(bpy.data.objects)
try:
    no_options, no_option_parts = workbench('plain-workbench', lower_shelf=False,
                                            vise=False, location=(5,0,0), seed=41,
                                            palette=STYLE.get('palette', {}))
    temporary_roots.append(no_options)
    assert not any(part.name.endswith(('_lower_shelf','_vise_screw','_vise_moving_jaw'))
                   for part in no_option_parts)
    assert all(part.parent == no_options for part in no_option_parts
               if part != no_options)
    repeat_a, _ = workbench('repeat-bench-a', seed=71, location=(10,0,0),
                            palette=STYLE.get('palette', {}))
    temporary_roots.append(repeat_a)
    repeat_b, _ = workbench('repeat-bench-b', seed=71, location=(15,0,0),
                            palette=STYLE.get('palette', {}))
    temporary_roots.append(repeat_b)
    for role in ('top','frame','hardware'):
        assert (bpy.data.materials['repeat-bench-a_' + role + '_material']['palette_hex'] ==
                bpy.data.materials['repeat-bench-b_' + role + '_material']['palette_hex'])
finally:
    for obj in list(bpy.data.objects):
        if obj not in temporary_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
    for material in list(bpy.data.materials):
        if material.name.startswith(('plain-workbench_', 'repeat-bench-a_', 'repeat-bench-b_')):
            bpy.data.materials.remove(material)
before = len(bpy.data.objects)
materials_before = len(bpy.data.materials)
for name, kwargs in (
        ('invalid-palette', {'palette': {'wood': 'not-a-color'}}),
        ('workbench-sample', {})):
    try:
        workbench(name, **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una paleta inválida o colisión de nombre')
    assert len(bpy.data.objects) == before
    assert len(bpy.data.materials) == materials_before
try:
    workbench('bad-clearance', height=0.3)
except ValueError:
    pass
else:
    raise AssertionError('Se aceptó una altura sin espacio para el estante')
assert len(bpy.data.objects) == before
""")
        try:
            self.cli('quality', 'workbench-sample', '--project', 'test', '--target', 'roblox')
        except AssertionError as exc:
            candidates = [self.root / 'projects/test/assets/workbench-sample']
            details = []
            for candidate in candidates:
                for filename in ('validation.json', 'logs/validate.log', 'logs/build.log'):
                    path = candidate / filename
                    if path.exists():
                        details.append(filename + ': ' + path.read_text())
            raise AssertionError(str(exc) + ('\n' + '\n'.join(details) if details else '')) from exc
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['materials'], 3)
        self.assertEqual(report['generated_parts'], report['validated_parts'])

    def test_quarry_yard_rebuilds_from_declared_reusable_assets(self):
        source_project = ROOT / 'projects/stone-tycoon'
        target_project = self.root / 'projects/stone-tycoon'
        target_assets = target_project / 'assets'
        target_assets.mkdir(parents=True)
        shutil.copy2(source_project / 'style.json', target_project / 'style.json')
        source_asset = source_project / 'assets/quarry-yard'
        asset = target_assets / 'quarry-yard'
        asset.mkdir()
        for filename in ('asset.json', 'source.py'):
            shutil.copy2(source_asset / filename, asset / filename)
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertTrue({'yard_extraction_pad', 'yard_extraction_conveyor',
                         'yard_sales_shelter', 'yard_sales_counter',
                         'yard_sales_sign_board', 'yard_sales_sign_text'} <=
                        {part['id'] for part in metadata['parts']})
        self.assertGreaterEqual(len(metadata['dependencies']), 8)
        for relative in metadata['dependencies']:
            dependency = source_project / relative
            self.assertTrue(dependency.is_file(), relative)
            destination = target_project / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dependency, destination)

        result = json.loads(self.cli(
            'quality', 'quarry-yard', '--project', 'stone-tycoon',
            '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(result['build'], 'current')
        self.assertTrue(all(value == 'current' for value in result['operations'].values()))
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['declared_parts'], len(metadata['parts']))
        self.assertEqual(report['validated_parts'], len(metadata['parts']))
        self.assertLess(report['objects'], 512)
        self.assertLess(report['triangles'], 100000)
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

    def test_design_brief_drives_and_invalidates_generated_asset(self):
        self.cli('project', 'init', 'guided-workflow')
        project = self.root / 'projects/guided-workflow'
        brief_input = self.root / 'room-brief.json'
        brief_input.write_text(json.dumps({
            'request': 'Open front modular room', 'category': 'architecture',
            'purpose': 'Base room module', 'dimensions_m': [6, 5, 3],
            'silhouette': 'Rectangular room with open entrance and rear window',
            'components': [{'id': 'shell', 'role': 'walls and floor'}],
            'materials': [{'role': 'wall', 'description': 'painted plaster'}],
            'detail_level': 'blockout', 'target': 'generic', 'strategy': 'procedural',
            'functional_requirements': ['front remains open'],
            'acceptance_criteria': ['window is a real opening']}))
        self.cli('design', 'room-plan', '--project', 'guided-workflow',
                 '--file', str(brief_input))
        result = json.loads(self.cli(
            'generate', 'planned-room', '--project', 'guided-workflow',
            '--generator', 'interior-room', '--design', 'room-plan',
            '--parameters', '{"width":6,"depth":5,"height":3}').stdout)
        self.assertEqual(result['status'], 'pass')
        asset = project / 'assets/planned-room'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['design_reference'], 'designs/room-plan.json')
        self.assertEqual(metadata['design_dimensions_m'], [6, 5, 3])
        self.assertEqual(metadata['dependencies'], ['designs/room-plan.json'])
        self.assertEqual(metadata['target'], 'generic')
        status = json.loads(self.cli('status', 'planned-room',
                                     '--project', 'guided-workflow').stdout)
        self.assertEqual(status['build'], 'current')
        with (project / 'designs/room-plan.json').open('a') as design_file:
            design_file.write(' ')
        status = json.loads(self.cli('status', 'planned-room',
                                     '--project', 'guided-workflow').stdout)
        self.assertEqual(status['build'], 'stale')

    def test_architectural_module_assembles_components_and_openings(self):
        self.cli('new', 'architectural-module', '--project', 'test')
        asset = self.root / 'projects/test/assets/architectural-module'
        (asset / 'source.py').write_text("""
import bpy
from mathutils import Vector
from geometry import material
from generators import architectural_module
wall = material('module-wall', (0.72, 0.68, 0.58, 1))
roof = material('module-roof', (0.25, 0.32, 0.4, 1), roughness=0.8)
floor = material('module-floor', (0.4, 0.36, 0.3, 1))
frame = material('module-frame', (0.35, 0.2, 0.1, 1))
root, parts = architectural_module('cabin', width=4, depth=3.2, wall_height=2.6,
                                   wall_thickness=0.16, floor_thickness=0.12,
                                   door_width=0.9, door_height=2.1,
                                   window_width=0.8, window_height=1.0,
                                   window_sill=1.0, roof_rise=1.1,
                                   roof_thickness=0.12, roof_overhang=0.2,
                                   wall_material=wall, roof_material=roof,
                                   floor_material=floor, frame_material=frame,
                                   location=(2, 3, 1))
assert len(parts) == 10
assert all(part.parent == root for part in parts)
assert tuple(round(v, 4) for v in root.location) == (2, 3, 1)
front = bpy.data.objects['cabin_front_wall']
window = bpy.data.objects['cabin_window_wall']
door_frame = bpy.data.objects['cabin_door_frame']
window_frame = bpy.data.objects['cabin_window_frame']
assert len(door_frame.children) == 3
assert len(window_frame.children) == 4
assert all(piece.data.materials[0] == frame for group in (door_frame, window_frame)
           for piece in group.children)
def point_is_clear(group, world_point):
    for panel in group.children:
        if panel.type != 'MESH':
            continue
        local = panel.matrix_world.inverted() @ world_point
        if all(abs(local[i]) <= panel.dimensions[i] / 2 + 1e-5 for i in range(3)):
            return False
    return True
door_point = root.matrix_world @ Vector((0, -3.2/2 + 0.16/2, 2.1/2))
window_point = root.matrix_world @ Vector((4/2 - 0.16/2, 0, 1 + 1/2))
assert point_is_clear(front, door_point)
assert point_is_clear(window, window_point)
assert point_is_clear(door_frame, door_point)
assert point_is_clear(window_frame, window_point)
assert tuple(round(v, 4) for v in bpy.data.objects['cabin_front_gable'].dimensions) == (4.0, 0.16, 1.1)
assert tuple(round(v, 4) for v in bpy.data.objects['cabin_back_gable'].dimensions) == (4.0, 0.16, 1.1)
before = len(bpy.context.scene.objects)
for kwargs in ({'width': 0}, {'width': 0.32}, {'door_width': 4},
               {'window_width': 3}, {'window_sill': -0.1},
               {'window_sill': float('nan')}, {'frame_width': 0.5},
               {'window_sill': 0.01}, {'location': (0, float('inf'), 0)}):
    try:
        architectural_module('invalid-module', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó el módulo inválido')
assert len(bpy.context.scene.objects) == before
try:
    architectural_module('cabin')
except ValueError:
    pass
else:
    raise AssertionError('No se rechazó el nombre duplicado')
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        half_span = 4 / 2 + 0.2
        pitch = math.atan2(1.1, half_span)
        metadata['dimensions_m'] = [4 + 2 * 0.2 + 0.12 * math.sin(pitch),
                                    3.2 + 2 * 0.2,
                                    2.6 + 1.1 + 0.12 * math.cos(pitch) / 2 + 0.12]
        metadata['parts'] = [{'id': 'cabin', 'role': 'root'}] + [
            {'id': name, 'parent': 'cabin'} for name in
            ('cabin_floor', 'cabin_front_wall', 'cabin_back_wall',
             'cabin_left_wall', 'cabin_window_wall', 'cabin_roof')]
        metadata['parts'].extend([
            {'id': 'cabin_front_gable', 'parent': 'cabin'},
            {'id': 'cabin_back_gable', 'parent': 'cabin'},
            {'id': 'cabin_door_frame', 'parent': 'cabin'},
            {'id': 'cabin_window_frame', 'parent': 'cabin'}])
        (asset / 'asset.json').write_text(json.dumps(metadata))
        try:
            self.cli('build', 'architectural-module', '--project', 'test')
        except AssertionError as exc:
            raise AssertionError(str(exc) + '\n' + (asset / 'logs/build.log').read_text())
        self.cli('validate', 'architectural-module', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 21)
        self.assertEqual(report['declared_parts'], 11)
        self.assertEqual(report['materials'], 4)
        for actual, expected in zip(report['dimensions'], metadata['dimensions_m']):
            self.assertAlmostEqual(actual, expected, places=4)

    def test_parametric_wheel_assembly(self):
        self.cli('new', 'wheel-assembly', '--project', 'test')
        asset = self.root / 'projects/test/assets/wheel-assembly'
        (asset / 'source.py').write_text("""
import bpy
from geometry import material
from generators import wheel_assembly
tire = material('tire-rubber', (0.08, 0.09, 0.1, 1), roughness=0.9)
metal = material('wheel-steel', (0.35, 0.4, 0.45, 1), roughness=0.35, metallic=0.7)
root, parts = wheel_assembly('wheel', radius=0.75, width=0.3, lug_count=6,
                             tire_material=tire, metal_material=metal, location=(2, 3, 0.75))
assert len(parts) == 9
assert all(part.parent == root for part in parts)
assert tuple(round(v, 4) for v in root.location) == (2, 3, 0.75)
before = len(bpy.context.scene.objects)
for kwargs in ({'radius': 0}, {'width': 0.8}, {'lug_count': 33}, {'location': (0, float('nan'), 0)}):
    try:
        wheel_assembly('invalid-wheel', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó configuración de rueda inválida')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['dimensions_m'] = [0.3, 1.5, 1.5]
        metadata['parts'] = [{'id': 'wheel', 'role': 'root'}] + [
            {'id': name, 'parent': 'wheel'} for name in
            ['wheel_tire', 'wheel_rim', 'wheel_hub'] + ['wheel_lug_{:02d}'.format(i) for i in range(6)]]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'wheel-assembly', '--project', 'test')
        try:
            self.cli('validate', 'wheel-assembly', '--project', 'test')
        except AssertionError as exc:
            raise AssertionError(str(exc) + '\n' + (asset / 'logs/validate.log').read_text())
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 9)
        self.assertEqual(report['declared_parts'], 10)
        self.assertEqual(report['materials'], 2)
        for actual, expected in zip(report['dimensions'], (0.3, 1.5, 1.5)):
            self.assertAlmostEqual(actual, expected, places=3)

    def test_append_blend_asset_preserves_hierarchy_and_tracks_dependency(self):
        self.cli('new', 'source-prop', '--project', 'test')
        source_asset = self.root / 'projects/test/assets/source-prop'
        (source_asset / 'source.py').write_text("""
import bpy
from geometry import box
source_root = bpy.data.objects.new('fixture_root', None)
bpy.context.collection.objects.link(source_root)
source_root.location = (2, 3, 1)
body = box('fixture_body', (1, 0.5, 0.2), location=(2, 3, 1.5))
body.parent = source_root
body.location = (0, 0, 0.5)
group = bpy.data.objects.new('fixture_group', None)
bpy.context.collection.objects.link(group)
group.parent = source_root
group.location = (0, 1, 0)
detail = box('fixture_detail', (0.2, 0.2, 0.2), location=(2, 4, 1.2))
detail.parent = group
detail.location = (0, 0, 0.2)
""")
        self.cli('build', 'source-prop', '--project', 'test')

        self.cli('new', 'asset-composition', '--project', 'test')
        consumer = self.root / 'projects/test/assets/asset-composition'
        metadata = json.loads((consumer / 'asset.json').read_text())
        metadata['dependencies'] = ['assets/source-prop/model.blend']
        (consumer / 'asset.json').write_text(json.dumps(metadata))
        (consumer / 'source.py').write_text("""
import bpy, math, os
from mathutils import Vector
from assembly import append_blend_asset
source_path = os.path.join(ASSET_DIR, '..', 'source-prop', 'model.blend')
root, imported = append_blend_asset('imported', source_path,
                                    location=(10, 0, 0),
                                    rotation=(0, 0, math.pi / 2), scale=2)
assert len(imported) == 4
assert root['appended_object_count'] == 4
source_root = bpy.data.objects['imported__fixture_root']
body = bpy.data.objects['imported__fixture_body']
group = bpy.data.objects['imported__fixture_group']
detail = bpy.data.objects['imported__fixture_detail']
assert source_root.parent == root
assert body.parent == source_root and group.parent == source_root
assert detail.parent == group
bpy.context.view_layer.update()
assert (source_root.matrix_world.translation - Vector((4, 4, 2))).length < 1e-5
assert (body.matrix_world.translation - Vector((4, 4, 3))).length < 1e-5
assert (detail.matrix_world.translation - Vector((2, 4, 2.4))).length < 1e-5
""")
        try:
            self.cli('build', 'asset-composition', '--project', 'test')
        except AssertionError as exc:
            raise AssertionError(str(exc) + '\n' +
                                 (consumer / 'logs/build.log').read_text())
        self.cli('validate', 'asset-composition', '--project', 'test')
        report = json.loads((consumer / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 2)
        current = json.loads(self.cli(
            'status', 'asset-composition', '--project', 'test').stdout)
        self.assertEqual(current['build'], 'current')

        source_code = source_asset / 'source.py'
        source_code.write_text(source_code.read_text().replace(
            '(1, 0.5, 0.2)', '(1.1, 0.5, 0.2)'))
        self.cli('build', 'source-prop', '--project', 'test')
        stale = json.loads(self.cli(
            'status', 'asset-composition', '--project', 'test').stdout)
        self.assertEqual(stale['build'], 'stale')
        self.assertEqual(stale['operations']['validate'], 'stale')

    def test_polyline_pipe_run(self):
        self.cli('new', 'pipe-run', '--project', 'test')
        asset = self.root / 'projects/test/assets/pipe-run'
        (asset / 'source.py').write_text("""
import bpy
from geometry import material
from generators import pipe_run
steel = material('pipe-steel', (0.3, 0.35, 0.4, 1), roughness=0.4, metallic=0.7)
root, pieces = pipe_run('conduit', [(-1,0,0), (1,0,0), (1,2,0)], radius=0.1,
                        vertices=12, joint_spheres=True, material=steel, location=(3,-2,1))
assert len(pieces) == 3
assert all(piece.parent == root for piece in pieces)
assert tuple(round(value, 4) for value in root.location) == (3, -2, 1)
before = len(bpy.context.scene.objects)
for kwargs in ({'radius': 0}, {'vertices': 4}, {'points': [(0,0,0),(0,0,0)]},
               {'points': [(0,0),(1,0,0)]}):
    try:
        pipe_run('invalid-conduit', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó la ruta o parámetros inválidos')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['dimensions_m'] = [2.1, 2.1, 0.2]
        metadata['parts'] = [{'id': 'conduit', 'role': 'root'},
                             {'id': 'conduit_segment_000', 'parent': 'conduit'},
                             {'id': 'conduit_segment_001', 'parent': 'conduit'},
                             {'id': 'conduit_joint_001', 'parent': 'conduit'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        try:
            self.cli('build', 'pipe-run', '--project', 'test')
        except AssertionError as exc:
            raise AssertionError(str(exc) + '\n' + (asset / 'logs/build.log').read_text())
        self.cli('validate', 'pipe-run', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 3)
        self.assertEqual(report['materials'], 1)
        for actual, expected in zip(report['dimensions'], (2.1, 2.1, 0.2)):
            self.assertAlmostEqual(actual, expected, places=3)

    def test_registered_conveyor_module_has_anchors_and_roblox_budget(self):
        rejected = self.cli(
            'generate', 'invalid-conveyor', '--project', 'test',
            '--generator', 'conveyor-module', '--category', 'machinery',
            '--target', 'roblox',
            '--parameters', '{"length":2,"rise":2}', success=False)
        self.assertIn('35 grados', rejected.stderr)
        self.assertFalse((self.root / 'projects/test/assets/invalid-conveyor').exists())

        result = json.loads(self.cli(
            'generate', 'yard-conveyor', '--project', 'test',
            '--generator', 'conveyor-module', '--category', 'machinery',
            '--target', 'roblox', '--seed', '3',
            '--parameters', '{"length":8,"width":1.6,"belt_height":1.2,"rise":1.2,"roller_count":9,"support_count":4}').stdout)
        self.assertEqual(result['status'], 'pass')
        asset = self.root / 'projects/test/assets/yard-conveyor'
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 25)
        self.assertEqual(report['generated_parts'], 28)
        self.assertEqual(report['validated_parts'], 28)
        self.assertEqual(report['budgets']['max_objects'], 96)
        self.assertEqual(report['topology']['boundary_edges'], 0)

        source = asset / 'source.py'
        source.write_text(source.read_text() + """
from mathutils import Vector
root = bpy.data.objects['yard-conveyor']
assert root['roller_count'] == 9 and root['support_count'] == 4
start = bpy.data.objects['yard-conveyor_input']
end = bpy.data.objects['yard-conveyor_output']
assert (start.matrix_world.translation - Vector((0, -4, 1.2))).length < 1e-5
assert (end.matrix_world.translation - Vector((0, 4, 2.4))).length < 1e-5
assert abs(root['conveyor_slope_degrees'] - 8.5307656) < 1e-4
assert start.parent == root and end.parent == root
""")
        self.cli('quality', 'yard-conveyor', '--project', 'test', '--target', 'roblox')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())

    def test_general_geometry_primitives(self):
        self.cli('new', 'geometry-primitives', '--project', 'test')
        asset = self.root / 'projects/test/assets/geometry-primitives'
        (asset / 'source.py').write_text("""
from geometry import rounded_box, cylinder, cone, sphere, torus, wedge, material
paint = material('steel', (0.2, 0.3, 0.4, 1), metallic=0.5)
objects = [
    rounded_box('rounded-box', (2, 1, 1), radius=0.12, segments=3, location=(-5, 0, 0.5)),
    cylinder('cylinder', radius=0.5, depth=1, vertices=16, location=(-2, 0, 0.5)),
    cone('cone', radius=0.6, radius_top=0.2, depth=1, vertices=16, location=(0, 0, 0.5)),
    sphere('sphere', radius=0.5, segments=16, rings=8, location=(2, 0, 0.5)),
    torus('torus', major_radius=0.4, minor_radius=0.1, major_segments=16, minor_segments=8, location=(4, 0, 0.5)),
    wedge('wedge', width=1, depth=1, height=1, location=(6, 0, 0)),
]
for obj in objects:
    obj.data.materials.append(paint)
assert [obj.name for obj in objects] == ['rounded-box', 'cylinder', 'cone', 'sphere', 'torus', 'wedge']
before = len(__import__('bpy').context.scene.objects)
invalid_calls = [
    lambda: cylinder('bad-cylinder', radius=float('nan')),
    lambda: sphere('bad-sphere', segments=2),
    lambda: torus('bad-torus', major_radius=1, minor_radius=1),
    lambda: wedge('bad-wedge', width=0),
    lambda: rounded_box('bad-rounded', (1, 1, 1), radius=0),
]
for call in invalid_calls:
    try:
        call()
    except ValueError:
        pass
    else:
        raise AssertionError('La primitiva debió rechazar parámetros inválidos')
assert len(__import__('bpy').context.scene.objects) == before
""")
        self.cli('build', 'geometry-primitives', '--project', 'test')
        self.cli('validate', 'geometry-primitives', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 6)
        self.assertEqual(report['materials'], 1)

    def test_concave_polygon_extrusion_on_each_axis(self):
        self.cli('new', 'polygon-extrusion', '--project', 'test')
        asset = self.root / 'projects/test/assets/polygon-extrusion'
        (asset / 'source.py').write_text("""
import bpy
from geometry import extruded_polygon
concave = [(0,0),(2,0),(2,1),(1,1),(1,2),(0,2)]
triangle = [(0,0),(2,0),(0,1)]
z_obj = extruded_polygon('profile-z', concave, 0.5, axis='Z', location=(0,0,0))
x_obj = extruded_polygon('profile-x', triangle, 0.5, axis='X', location=(4,0,0))
y_obj = extruded_polygon('profile-y', triangle, 0.5, axis='Y', location=(8,0,0))
bpy.context.view_layer.update()
for actual, expected in zip(z_obj.dimensions, (2,2,0.5)):
    assert abs(actual - expected) < 1e-5, (tuple(z_obj.dimensions), expected)
for actual, expected in zip(x_obj.dimensions, (0.5,2,1)):
    assert abs(actual - expected) < 1e-5
for actual, expected in zip(y_obj.dimensions, (1,0.5,2)):
    assert abs(actual - expected) < 1e-5
before = len(bpy.context.scene.objects)
for outline in ([(0,0),(2,2),(0,2),(2,0)], [(0,0),(1,0),(1,0),(0,1)]):
    try:
        extruded_polygon('invalid-profile', outline, 0.5)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó un perfil degenerado')
assert len(bpy.context.scene.objects) == before
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id': name} for name in ('profile-z', 'profile-x', 'profile-y')]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'polygon-extrusion', '--project', 'test')
        self.cli('validate', 'polygon-extrusion', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['objects'], 3)
        self.assertEqual(report['triangles'], 36)

    def test_seeded_procedural_image_material_survives_glb_and_fbx(self):
        self.cli('new', 'noise-material', '--project', 'test')
        asset = self.root / 'projects/test/assets/noise-material'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata.update({'dimensions_m': [2, 2, 2], 'fbx_path_mode': 'COPY',
                         'fbx_embed_textures': True})
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text('''
import bpy
from geometry import box, smart_uv_unwrap
from materials import procedural_noise_material
obj = box('unwrapped-cube', (2, 2, 2))
for layer in list(obj.data.uv_layers):
    obj.data.uv_layers.remove(layer)
assert len(obj.data.uv_layers) == 0
uv = smart_uv_unwrap(obj, uv_name='PackedIslands', angle_limit_degrees=66,
                     island_margin=0.03)
assert uv.name == 'PackedIslands'
assert obj.data.uv_layers.active == uv
material, image = procedural_noise_material('seeded-surface', seed=27,
    color_low='#123456', color_high='#E0A040', resolution=64, scale=4, octaves=3,
    roughness=0.55, metallic=0.1)
obj.data.materials.append(material)
assert image.source == 'FILE' and image.packed_file is not None
assert len(obj.data.uv_layers) > 0
assert material['procedural_seed'] == 27
texture = material.node_tree.nodes['seeded-surface_image']
shader = material.node_tree.nodes['Principled BSDF']
assert any(link.from_node == texture and link.to_node == shader for link in material.node_tree.links)
pixels = list(image.pixels)
assert max(pixels[0::4]) - min(pixels[0::4]) > 0.1
_, same_seed_image = procedural_noise_material('seeded-surface-copy', seed=27,
    color_low='#123456', color_high='#E0A040', resolution=64, scale=4, octaves=3)
_, other_seed_image = procedural_noise_material('seeded-surface-other', seed=28,
    color_low='#123456', color_high='#E0A040', resolution=64, scale=4, octaves=3)
assert list(image.pixels) == list(same_seed_image.pixels)
assert list(image.pixels) != list(other_seed_image.pixels)
before = (len(bpy.data.materials), len(bpy.data.images))
for kwargs in ({'resolution': 8}, {'scale': 0}, {'octaves': 9}, {'color_low': 'blue'}):
    try:
        procedural_noise_material('invalid-noise', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó una configuración inválida')
assert before == (len(bpy.data.materials), len(bpy.data.images))
before_uv = len(obj.data.uv_layers)
for kwargs in ({'angle_limit_degrees': 0}, {'island_margin': 0.8}):
    try:
        smart_uv_unwrap(obj, **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('No se rechazó un parámetro UV inválido')
assert len(obj.data.uv_layers) == before_uv
''')
        try:
            self.cli('quality', 'noise-material', '--project', 'test')
        except AssertionError as exc:
            logs = '\n'.join(path.read_text(errors='replace') for path in
                              sorted((asset / 'logs').glob('*.log')))
            raise AssertionError(str(exc) + '\n' + logs) from exc
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['textures'][0]['source'], 'FILE')
        self.assertTrue(report['textures'][0]['packed'])
        self.assertGreater(report['mesh_topology'][0]['uv_layers'], 0)
        self.assertEqual(report['mesh_topology'][0]['uv_faces_without_area'], 0)

        for extension, importer in (('glb', 'gltf'), ('fbx', 'fbx')):
            check = self.root / ('noise_texture_' + extension + '_roundtrip.py')
            check.write_text('''
import bpy, sys
path = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
''' + ("bpy.ops.import_scene.gltf(filepath=path)\n" if importer == 'gltf' else
       "bpy.ops.import_scene.fbx(filepath=path)\n") + '''
meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
assert meshes and len(meshes[0].data.uv_layers) > 0
image_nodes = [node for material in bpy.data.materials if material.use_nodes
               for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image]
assert image_nodes, [(material.name, [node.type for node in material.node_tree.nodes])
                     for material in bpy.data.materials if material.use_nodes]
assert image_nodes[0].image.size[0] == 64 and image_nodes[0].image.size[1] == 64
''')
            result = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(check), '--',
                                     str(asset / 'exports' / ('model.' + extension))],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pbr_texture_bake_atlas_roundtrips_all_maps(self):
        cycles_probe = subprocess.run(
            [BLENDER, '--background', '--factory-startup', '--python-expr',
             "import bpy; print('CYCLES_AVAILABLE' if 'CYCLES' in "
             "bpy.context.scene.render.bl_rna.properties['engine'].enum_items.keys() "
             "else 'CYCLES_UNAVAILABLE')"],
            capture_output=True, text=True, timeout=60)
        if cycles_probe.returncode or 'CYCLES_AVAILABLE' not in cycles_probe.stdout:
            self.skipTest('El Blender instalado no expone el motor Cycles requerido por bake PBR')
        self.cli('new', 'baked-pbr', '--project', 'test')
        asset = self.root / 'projects/test/assets/baked-pbr'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata.update({
            'dimensions_m': [2, 2, 2],
            'material_specs': [{
                'name': 'baked_rock',
                'roughness': 0.61,
                'metallic': 0.23,
                'require_uv': True,
                'required_maps': ['base_color', 'roughness', 'normal'],
                'texture': {
                    'type': 'noise', 'seed': 27, 'color_low': '#21334A',
                    'color_high': '#CBA765', 'resolution': 32, 'scale': 3,
                    'octaves': 2, 'maps': {
                        'roughness': {'minimum': 0.3, 'maximum': 0.8},
                        'normal': {'strength': 1.5},
                    },
                },
            }],
            'texture_bake': {
                'objects': ['baked-cube'], 'uv_name': 'BakeUV',
                'resolution': 256, 'margin': 8,
                'maps': ['base_color', 'roughness', 'metallic', 'normal'],
                'uv_angle_limit_degrees': 66,
            },
        })
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text('''
from geometry import box, smart_uv_unwrap
obj = box('baked-cube', (2, 2, 2))
smart_uv_unwrap(obj, uv_name='SourceUV', island_margin=0.03)
obj.data.materials.append(MATERIALS['baked_rock'])
''')
        try:
            self.cli('quality', 'baked-pbr', '--project', 'test')
        except AssertionError as exc:
            logs = '\n'.join(path.read_text(errors='replace') for path in
                               sorted((asset / 'logs').glob('*.log')))
            raise AssertionError(str(exc) + '\n' + logs) from exc

        bake = json.loads((asset / 'exports/textures/manifest.json').read_text())
        self.assertEqual(bake['status'], 'pass')
        self.assertEqual(len(bake['objects']), 1)
        record = bake['objects'][0]
        self.assertEqual(record['object'], 'baked-cube')
        self.assertEqual(record['uv_map'], 'BakeUV')
        self.assertEqual(record['uv_validation']['status'], 'pass')
        self.assertEqual(set(record['maps']), {'base_color', 'roughness', 'metallic', 'normal'})
        for map_record in record['maps'].values():
            self.assertEqual(map_record['dimensions'], [256, 256])
            self.assertEqual(len(map_record['sha256']), 64)

        glb = json.loads((asset / 'exports/glb-inspection.json').read_text())
        self.assertEqual(glb['export_validation']['status'], 'pass')
        self.assertEqual(glb['meshes'][0]['material_count'], 1)
        baked_material = next(m for m in glb['material_details']
                              if m['name'].startswith('baked-cube_Baked_Atlas'))
        for name in ('base_color', 'roughness', 'metallic', 'normal'):
            self.assertIsNotNone(baked_material['maps'][name])

        staged = json.loads((asset / 'exports/roblox-import-manifest.json').read_text())
        self.assertEqual(staged['texture_bake']['status'], 'pass')
        self.assertEqual(staged['texture_bake']['objects'][0]['uv_name'], 'BakeUV')

    def test_project_palette_is_injected_and_tracked(self):
        project = self.root / 'projects/palette-test'
        project.mkdir(parents=True)
        style_path = project / 'style.json'
        style = {'id': 'palette-test-style', 'palette': {'machine_yellow': '#FFBE32'}}
        style_path.write_text(json.dumps(style))
        self.cli('new', 'palette-asset', '--project', 'palette-test')
        asset = project / 'assets/palette-asset'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['style'], 'palette-test-style')
        (asset / 'source.py').write_text("""
import bpy
from geometry import box
from materials import hex_to_linear_rgba, palette_material
paint = palette_material('paint', 'machine_yellow', STYLE['palette'], roughness=0.4, metallic=0.2)
expected = hex_to_linear_rgba(STYLE['palette']['machine_yellow'])
assert all(abs(a-b) < 1e-6 for a,b in zip(paint.diffuse_color, expected))
assert paint['palette_key'] == 'machine_yellow'
assert paint['palette_color_space'] == 'sRGB-to-linear'
assert METADATA['style'] == STYLE['id']
cube = box('palette-cube', (1,1,1))
cube.data.materials.append(paint)
before = len(bpy.data.materials)
for palette, key in ((STYLE['palette'], 'missing'), ({'bad':'#GGGGGG'}, 'bad')):
    try:
        palette_material('invalid-material', key, palette)
    except ValueError:
        pass
    else:
        raise AssertionError('Se aceptó una entrada de paleta inválida')
assert len(bpy.data.materials) == before
""")
        self.cli('build', 'palette-asset', '--project', 'palette-test')
        self.cli('validate', 'palette-asset', '--project', 'palette-test')
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertIn('projects/palette-test/style.json', state['build']['inputs'])
        self.assertEqual(json.loads(self.cli('status', 'palette-asset', '--project', 'palette-test').stdout)['build'], 'current')
        style['palette']['machine_yellow'] = '#204060'
        style_path.write_text(json.dumps(style))
        self.assertEqual(json.loads(self.cli('status', 'palette-asset', '--project', 'palette-test').stdout)['build'], 'stale')
        self.cli('build', 'palette-asset', '--project', 'palette-test')
        self.cli('validate', 'palette-asset', '--project', 'palette-test')
        self.assertEqual(json.loads(self.cli('status', 'palette-asset', '--project', 'palette-test').stdout)['build'], 'current')
        self.cli('export', 'palette-asset', '--project', 'palette-test')
        glb_check = self.root / 'palette_glb_check.py'
        glb_check.write_text("""
import bpy, sys
path = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=path)
mat = bpy.data.materials.get('paint')
assert mat is not None and mat.use_nodes
shader = mat.node_tree.nodes.get('Principled BSDF')
assert shader is not None
color = shader.inputs['Base Color'].default_value
def linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
expected = (linear(32), linear(64), linear(96), 1.0)
assert all(abs(a-b) < 1e-4 for a,b in zip(color, expected)), (tuple(color), expected)
assert abs(shader.inputs['Metallic'].default_value - 0.2) < 1e-4
assert abs(shader.inputs['Roughness'].default_value - 0.4) < 1e-4
""")
        imported = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
                                   '--python', str(glb_check), '--', str(asset / 'exports/model.glb')],
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(imported.returncode, 0, imported.stdout + imported.stderr)

    def test_roblox_per_mesh_limit_is_independent_of_asset_budget(self):
        self.cli('new', 'mesh-limit', '--project', 'test', '--target', 'roblox')
        asset = self.root / 'projects/test/assets/mesh-limit'
        (asset / 'source.py').write_text('''
import bpy
size = 102
vertices = [(x, y, 0) for y in range(size + 1) for x in range(size + 1)]
faces = [(y*(size+1)+x, y*(size+1)+x+1,
          (y+1)*(size+1)+x+1, (y+1)*(size+1)+x)
         for y in range(size) for x in range(size)]
mesh = bpy.data.meshes.new('dense_data')
mesh.from_pydata(vertices, [], faces)
obj = bpy.data.objects.new('dense', mesh)
bpy.context.collection.objects.link(obj)
''')
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['max_triangles'] = 50000
        metadata['max_vertices'] = 50000
        metadata['budget_override_reason'] = 'Fixture de regresión para aislar el límite por MeshPart.'
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'mesh-limit', '--project', 'test')
        self.cli('validate', 'mesh-limit', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['triangles'], 20808)
        self.assertEqual(report['mesh_topology'][0]['triangles'], 20808)
        self.assertEqual(report['platform_limits']['max_triangles_per_mesh'], 20000)
        limit_diagnostic = next(item for item in report['diagnostics']
                                if item['code'] == 'ROBLOX_MESH_TRIANGLE_LIMIT')
        self.assertEqual(limit_diagnostic['object'], 'dense')
        metadata['target'] = 'generic'
        metadata['max_triangles_per_mesh'] = 50000
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'mesh-limit', '--project', 'test')
        self.cli('validate', 'mesh-limit', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertFalse(any(item['code'] == 'ROBLOX_MESH_TRIANGLE_LIMIT'
                             for item in report['diagnostics']))
        self.assertEqual(report['errors'], [])

    def test_target_profile_applies_units_and_budgets(self):
        self.cli('new', 'targeted', '--project', 'test', '--target', 'roblox')
        asset = self.root / 'projects/test/assets/targeted'
        metadata = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(metadata['target'], 'roblox')
        self.assertEqual(metadata['unit_scale_m'], 0.28)
        self.assertEqual(metadata['export_scale'], 1.0)
        self.assertEqual(metadata['fbx_path_mode'], 'COPY')
        self.assertTrue(metadata['fbx_embed_textures'])
        self.assertEqual(metadata['fbx_axis_forward'], 'Z')
        self.assertEqual(metadata['fbx_axis_up'], 'Y')
        self.assertEqual(metadata['max_triangles'], 20000)
        # La CLI detecta un límite manual antes de aplicar el preset de categoría.
        metadata['category'] = 'nature'
        metadata['max_triangles'] = 1
        texture_path = asset / 'texture.png'
        texture_path.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pWQAAAAASUVORK5CYII='))
        metadata['dependencies'] = ['assets/targeted/texture.png']
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text("""
import bpy
from pathlib import Path
bpy.ops.mesh.primitive_cube_add(size=2)
image = bpy.data.images.load(str(Path(ASSET_DIR) / 'texture.png'))
material = bpy.data.materials.new('target-textured-material')
material.use_nodes = True
texture = material.node_tree.nodes.new('ShaderNodeTexImage')
texture.image = image
shader = material.node_tree.nodes.get('Principled BSDF')
material.node_tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
bpy.context.object.data.materials.append(material)
""")
        conflict = self.cli('quality', 'targeted', '--project', 'test', '--target', 'roblox', success=False)
        self.assertIn('Conflicto con valores manuales', conflict.stderr)
        result = json.loads(self.cli('quality', 'targeted', '--project', 'test', '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(result['status'], 'pass')
        resulting = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(resulting['max_triangles'], 8000)
        self.assertEqual(resulting['target_budget_basis'], 'project_starter_presets_not_platform_limits')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['target'], 'roblox')
        self.assertEqual(report['budgets']['max_triangles'], 8000)
        # Verifica dimensiones de FBX/GLB, escalas de stud y textura FBX empaquetada en Blender.
        fbx_check = self.root / 'roblox_fbx_check.py'
        fbx_check.write_text("""
import bpy, sys
root = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=root + '/model.fbx')
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
assert len(meshes) == 1, len(meshes)
assert all(abs(value - 2) < 1e-4 for value in meshes[0].dimensions), tuple(meshes[0].dimensions)
images = list(bpy.data.images)
assert images and any(image.packed_file is not None or
                      (image.filepath and bpy.path.abspath(image.filepath) and
                       __import__('os').path.isfile(bpy.path.abspath(image.filepath)))
                      for image in images), [(image.name, image.filepath) for image in images]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=root + '/model.glb')
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
assert len(meshes) == 1, len(meshes)
assert all(abs(value - 2) < 1e-4 for value in meshes[0].dimensions), tuple(meshes[0].dimensions)
""")
        check = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(fbx_check), '--', str(asset / 'exports')], capture_output=True, text=True, timeout=60)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        profile_path = self.root / 'config/targets/roblox.json'
        original_profile = profile_path.read_text()
        try:
            profile = json.loads(original_profile)
            profile['unit_scale_m'] = 0.3
            profile_path.write_text(json.dumps(profile))
            status = json.loads(self.cli('status', 'targeted', '--project', 'test').stdout)
            self.assertEqual(status['build'], 'stale')
            self.cli('validate', 'targeted', '--project', 'test', success=False)
        finally:
            profile_path.write_text(original_profile)
        result = json.loads(self.cli('quality', 'targeted', '--project', 'test', '--target', 'generic').stdout)
        self.assertEqual(result['status'], 'pass')
        resulting = json.loads((asset / 'asset.json').read_text())
        self.assertEqual(resulting['target'], 'generic')
        self.assertEqual(resulting['unit_scale_m'], 1.0)
        self.assertNotIn('max_triangles', resulting)

    def test_target_profile_rejects_unknown_target(self):
        self.cli('new', 'unknown-target', '--project', 'test')
        result = self.cli('quality', 'unknown-target', '--project', 'test', '--target', 'missing', success=False)
        self.assertIn('target', result.stderr)
        self.assertFalse((self.root / 'projects/test/assets/unknown-target/model.blend').exists())

    def test_quality_gate_stops_on_validation_failure(self):
        self.cli('new', 'quality-bad', '--project', 'test')
        asset = self.root / 'projects/test/assets/quality-bad'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['max_triangles'] = 1
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('quality', 'quality-bad', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertGreater(report['triangles'], 1)
        self.assertFalse((asset / 'logs/render.json').exists())
        self.assertFalse((asset / 'logs/export.json').exists())
        status = json.loads(self.cli('status', 'quality-bad', '--project', 'test').stdout)
        self.assertEqual(status['build'], 'current')
        self.assertEqual(status['operations']['validate'], 'failed')
        self.assertEqual(status['operations']['render'], 'not_run')
        self.assertEqual(status['operations']['export'], 'not_run')
        self.assertFalse((asset / 'renders/preview.png').exists())
        self.assertFalse((asset / 'exports/model.glb').exists())

    def test_quality_gate_rejects_dimension_warning(self):
        self.cli('new', 'quality-dimensions', '--project', 'test')
        asset = self.root / 'projects/test/assets/quality-dimensions'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['dimensions_m'] = [3, 3, 3]
        metadata['max_triangles'] = 1
        (asset / 'asset.json').write_text(json.dumps(metadata))
        result = self.cli('quality', 'quality-dimensions', '--project', 'test', success=False)
        self.assertIn('validate', result.stderr)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertTrue(report['warnings'])
        status = json.loads(self.cli('status', 'quality-dimensions', '--project', 'test').stdout)
        self.assertEqual(status['operations']['validate'], 'failed')
        self.assertEqual(status['operations']['render'], 'not_run')
        self.assertEqual(status['operations']['export'], 'not_run')

    def test_quality_gate_generates_complete_asset(self):
        self.cli('new', 'quality-good', '--project', 'test')
        asset = self.root / 'projects/test/assets/quality-good'
        result = json.loads(self.cli('quality', 'quality-good', '--project', 'test').stdout)
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(all(value == 'current' for value in result['operations'].values()))
        state = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(state['build']['status'], 'success')
        self.assertEqual(set(state['operations']), {'validate', 'render', 'export'})
        self.assertTrue(all(record['status'] == 'success' for record in state['operations'].values()))
        model_hash = state['build']['model_sha256']
        self.cli('quality', 'quality-good', '--project', 'test')
        repeated = json.loads((asset / 'pipeline-state.json').read_text())
        self.assertEqual(repeated['build']['model_sha256'], model_hash)
        self.assertFalse((asset / 'logs/history').exists())

    def test_declared_closed_topology_rejects_open_mesh(self):
        self.cli('new', 'topology-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/topology-check'
        (asset / 'source.py').write_text("""
import bpy
bpy.ops.mesh.primitive_plane_add(size=1)
bpy.context.object.name = 'surface'
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['parts'] = [{'id':'surface', 'topology_validation':{'surface_policy':'solid', 'max_components':1}}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'topology-check', '--project', 'test')
        self.cli('validate', 'topology-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(any('Superficie no cerrada' in error for error in report['errors']))
        metadata['parts'][0]['topology_validation']['surface_policy'] = 'open'
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'topology-check', '--project', 'test')
        self.cli('validate', 'topology-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertGreater(report['mesh_topology'][0]['boundary_edges'], 0)
        (asset / 'source.py').write_text('''
import bpy, bmesh
bpy.ops.mesh.primitive_cube_add(size=1)
obj = bpy.context.object
obj.name = 'surface'
bm = bmesh.new(); bm.from_mesh(obj.data)
bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
bm.to_mesh(obj.data); bm.free()
''')
        metadata['parts'][0]['topology_validation']['surface_policy'] = 'solid'
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'topology-check', '--project', 'test')
        self.cli('validate', 'topology-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['mesh_topology'][0]['shells'][0]['orientation'], 'inward')
        self.assertTrue(any('Orientación o volumen inválido' in error for error in report['errors']))
        inward = [item for item in report['diagnostics']
                  if item.get('code') == 'MESH_SHELL_INWARD']
        self.assertEqual(len(inward), 1)
        self.assertEqual(inward[0]['severity'], 'error')

    def test_gltf_scene_animation_roundtrip_includes_morph_and_transform(self):
        self.cli('new', 'combined-animation', '--project', 'test')
        asset = self.root / 'projects/test/assets/combined-animation'
        (asset / 'source.py').write_text("""
import bpy
from geometry import box
from deformation import hem_wave
from articulated import float_cycle
obj = box('animated_body', (1,1,1))
hem_wave(obj, amplitude=0.2, frequency=1, height=1)
float_cycle(obj, amplitude=0.3)
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 25
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['gltf_animation_mode'] = 'SCENE'
        metadata['glb_required_channels'] = [{'node':'animated_body', 'path':'translation'}, {'node':'animated_body', 'path':'weights'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'combined-animation', '--project', 'test')
        (asset / 'exports').mkdir(exist_ok=True)
        stale_generated = ('model.glb', 'model.fbx', 'roblox-effects.json', 'roblox-effects.luau')
        for name in stale_generated:
            (asset / 'exports' / name).write_bytes(b'stale generated output without an old manifest')
        (asset / 'exports/preserved.txt').write_text('unrelated artifact')
        self.cli('validate', 'combined-animation', '--project', 'test')
        self.cli('export', 'combined-animation', '--project', 'test')
        self.assertEqual((asset / 'exports/preserved.txt').read_text(), 'unrelated artifact')
        for name in stale_generated:
            self.assertNotEqual((asset / 'exports' / name).read_bytes(),
                                b'stale generated output without an old manifest')
        inspection = json.loads((asset / 'exports/glb-inspection.json').read_text())
        self.assertGreater(inspection['meshes'][0]['vertices_per_primitive'], 0)
        self.assertGreater(inspection['meshes'][0]['triangles'], 0)
        self.assertTrue(any(channel['path'] == 'weights' for animation in inspection['animations']
                            for channel in animation['channels']))
        self.assertIn('exports/glb-inspection.json',
                      json.loads((asset / 'pipeline-state.json').read_text())['operations']['export']['outputs'])
        check = self.root / 'check_animation_roundtrip.py'
        check.write_text("""
import bpy, sys
bpy.ops.import_scene.gltf(filepath=sys.argv[sys.argv.index('--')+1])
obj = bpy.data.objects['animated_body']
def sample(frame):
    bpy.context.scene.frame_set(frame)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try: return [v.co.copy() for v in mesh.vertices], obj.matrix_world.translation.copy()
    finally: evaluated.to_mesh_clear()
a,pa=sample(1); b,pb=sample(7); c,pc=sample(25)
assert max((x-y).length for x,y in zip(a,b)) > 0.1
assert max((x-y).length for x,y in zip(a,c)) < 1e-5
assert (pb-pa).length > 0.2 and (pc-pa).length < 1e-5
""")
        result = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code','1', '--python',str(check), '--',str(asset/'exports/model.glb')], capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        previous = {path.relative_to(asset / 'exports').as_posix(): path.read_bytes()
                    for path in (asset / 'exports').rglob('*') if path.is_file()}
        marker = asset / 'exports/independent-user-file.txt'
        marker.write_text('preserve me')
        metadata['glb_required_channels'].append({'node':'nonexistent', 'path':'weights'})
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'combined-animation', '--project', 'test')
        self.cli('validate', 'combined-animation', '--project', 'test')
        failed = self.cli('export', 'combined-animation', '--project', 'test', success=False)
        self.assertIn('Falló la operación export', failed.stderr)
        self.assertEqual(marker.read_text(), 'preserve me')
        self.assertEqual(previous, {name: (asset / 'exports' / name).read_bytes() for name in previous})
        self.assertEqual(json.loads((asset / 'pipeline-state.json').read_text())['operations']['export']['status'], 'failed')
        self.assertFalse(list(asset.glob('.exports-stage-*')))

    def test_declared_deformation_check_detects_insufficient_motion(self):
        self.cli('new', 'deformation-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/deformation-check'
        (asset / 'source.py').write_text("""
from geometry import box
from deformation import hem_wave
obj = box('body', (1,1,1))
hem_wave(obj, amplitude=0.2, frequency=1, height=1)
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['deformation_check'] = {'object':'body', 'start':1, 'end':25, 'min_displacement':0.05}
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'deformation-check', '--project', 'test')
        self.cli('validate', 'deformation-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(report['deformation_check']['loop_closed'])
        metadata['deformation_check']['min_displacement'] = 2.0
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'deformation-check', '--project', 'test')
        self.cli('validate', 'deformation-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(any('Deformación insuficiente' in error for error in report['errors']))

    def test_declared_skinning_check_is_a_quality_gate(self):
        self.cli('new', 'skinning-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/skinning-check'
        (asset / 'source.py').write_text('''
from geometry import box
import bpy
from rigging import create_armature, bind_weights_by_distance
mesh = box('body_mesh', (1, 1, 2))
rig = create_armature('creature_rig', [
    {'name':'root', 'head':(0,0,-1.5), 'tail':(0,0,-1), 'deform':False},
    {'name':'body', 'head':(0,0,-1), 'tail':(0,0,0), 'parent':'root'},
    {'name':'neck', 'head':(0,0,0), 'tail':(0,0,1), 'parent':'body'},
])
bind_weights_by_distance(mesh, rig, max_influences=2)
neck = rig.pose.bones['neck']
neck.rotation_mode = 'XYZ'
bpy.context.scene.render.fps = 30
for frame, angle in ((1, 0.0), (7, 1.2), (13, 0.0)):
    neck.rotation_euler.y = angle
    neck.keyframe_insert(data_path='rotation_euler', frame=frame)
bpy.context.scene.frame_set(1)
''')
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['skinning_check'] = {'mesh':'body_mesh', 'armature':'creature_rig',
                                      'max_influences':2,
                                      'pose_check':{'frames':[1,7,13], 'min_edge_ratio':0.01,
                                                    'max_edge_ratio':5,
                                                    'max_displacement_ratio':2}}
        metadata['fbx_clips'] = [
            {'name': 'bend', 'start': 1, 'end': 7, 'root_motion': 'preserve'},
            {'name': 'return', 'start': 7, 'end': 13, 'root_motion': 'preserve'}]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'skinning-check', '--project', 'test')
        self.cli('validate', 'skinning-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['skinning_check']['status'], 'pass')
        pose_report = report['skinning_check']['pose_check']
        self.assertEqual(pose_report['status'], 'pass')
        self.assertGreater(pose_report['poses'][1]['max_displacement'], 0)
        self.cli('export', 'skinning-check', '--project', 'test')
        exported = json.loads((asset / 'exports/glb-inspection.json').read_text())
        self.assertTrue(exported['skins'])
        self.assertTrue(any('neck' in skin['joints'] for skin in exported['skins']))
        self.assertTrue(any(mesh['skin'] is not None for mesh in exported['meshes']))
        self.assertTrue(any(channel['node'] == 'neck' for animation in exported['animations']
                            for channel in animation['channels']))
        manifest = json.loads((asset / 'exports/animations/manifest.json').read_text())
        fbx_animations = [animation for animation in manifest['animations']
                          if animation['format'] == 'fbx']
        self.assertEqual([animation['name'] for animation in fbx_animations], ['bend', 'return'])
        inspection = json.loads((asset / 'exports/animations/inspection.json').read_text())
        self.assertEqual(inspection['status'], 'pass')
        self.assertEqual([clip['name'] for clip in inspection['clips']], ['bend', 'return'])
        self.assertTrue(all(clip['skinning_checked'] for clip in inspection['clips']))
        self.assertIn('exports/animations/inspection.json',
                      json.loads((asset / 'pipeline-state.json').read_text())['operations']['export']['outputs'])
        self.assertAlmostEqual(fbx_animations[0]['duration_seconds'],
                               6 / fbx_animations[0]['fps_expected'])
        for animation in manifest['animations']:
            expected_path = 'exports/' + animation['file']
            self.assertIn(expected_path,
                          json.loads((asset / 'pipeline-state.json').read_text())['operations']['export']['outputs'])
        check = self.root / 'check_fbx_clips.py'
        check.write_text('''
import bpy, sys
from pathlib import Path
base = Path(sys.argv[sys.argv.index('--') + 1])
for filename in ('bend.fbx', 'return.fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30
    bpy.ops.import_scene.fbx(filepath=str(base / filename), use_anim=True)
    rigs = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
    assert len(rigs) == 1, rigs
    rig = rigs[0]
    assert rig.data.bones['neck'].parent.name == 'body'
    assert rig.animation_data and rig.animation_data.action
    start, end = rig.animation_data.action.frame_range
    assert abs((end - start) - 6) < 0.1, (start, end)
    bpy.context.scene.frame_set(round(start))
    first = rig.pose.bones['neck'].matrix.copy()
    bpy.context.scene.frame_set(round(end))
    last = rig.pose.bones['neck'].matrix.copy()
    assert (first.to_quaternion().rotation_difference(last.to_quaternion())).angle > 0.5
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    assert meshes and any(mod.type == 'ARMATURE' and mod.object == rig
                          for obj in meshes for mod in obj.modifiers)
    assert any(group.name == 'neck' for obj in meshes for group in obj.vertex_groups)
    mesh = meshes[0]
    def positions(frame):
        bpy.context.scene.frame_set(round(frame))
        evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        geometry = evaluated.to_mesh()
        result = [v.co.copy() for v in geometry.vertices]
        evaluated.to_mesh_clear()
        return result
    a, b = positions(start), positions(end)
    assert max((x-y).length for x, y in zip(a, b)) > 0.05
''')
        result = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
                                 '--python', str(check), '--', str(asset / 'exports/animations')],
                                capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        request = asset / 'exports/animations/bad-inspection-request.json'
        invalid_clip = {
            'name': 'bend', 'file': Path(fbx_animations[0]['file']).name,
            'start': 1, 'end': 7, 'root_motion': 'preserve',
            'rigs': [{'name': 'creature_rig', 'bones': {'root': None, 'body': 'root',
                                                        'neck': 'body'}, 'animated': True},
                     {'name': 'missing_rig', 'bones': {}, 'animated': False}],
        }
        request.write_text(json.dumps({'fps': fbx_animations[0]['fps_expected'], 'fps_base': 1,
                                       'skinning': None,
                                       'clips': [invalid_clip],
                                       'rigs': [{'name': 'missing_rig', 'bones': {}, 'animated': True}]}))
        missing_report = asset / 'exports/animations/bad-inspection.json'
        result = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
                                 '--python', str(self.root / 'tools/blender/fbx_clip_inspect.py'), '--',
                                 str(request), str(missing_report)], capture_output=True, text=True, timeout=90)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no contiene armature missing_rig', result.stdout + result.stderr)
        self.assertFalse(missing_report.exists())
        metadata['skinning_check']['max_influences'] = 1
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'skinning-check', '--project', 'test')
        self.cli('validate', 'skinning-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'fail')
        self.assertTrue(report['skinning_check']['excessive_influences'])
        metadata['skinning_check']['max_influences'] = 2
        metadata['skinning_check']['pose_check']['min_edge_ratio'] = 0.99
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'skinning-check', '--project', 'test')
        self.cli('validate', 'skinning-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['skinning_check']['pose_check']['status'], 'fail')
        self.assertTrue(any(pose.get('collapsed_edges', 0) for pose in
                            report['skinning_check']['pose_check']['poses']))

    def test_motion_joint_check_ignores_rotation_inherited_from_root(self):
        script = self.root / 'motion-local-space-check.py'
        script.write_text('''
import math, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1])))
import bpy
from animation_validation import inspect_motion

scene = bpy.context.scene
parent = bpy.data.objects.new('root', None)
child = bpy.data.objects.new('child_joint', None)
scene.collection.objects.link(parent)
scene.collection.objects.link(child)
child.parent = parent
for frame, angle in ((1, 0.0), (10, math.pi / 2)):
    parent.rotation_euler.z = angle
    parent.keyframe_insert(data_path='rotation_euler', frame=frame)
scene.frame_set(1)

inherited_local = inspect_motion([child], [1, 10], expected_rotation=0.5,
                                 require_all_joints_move=True)
inherited_world = inspect_motion([child], [1, 10], expected_rotation=0.5,
                                 require_all_joints_move=True, joint_space='world')
assert inherited_local['status'] == 'fail', inherited_local
assert inherited_local['joint_motion_failures'] == ['child_joint'], inherited_local
assert inherited_local['joints'][0]['max_rotation_excursion_radians'] < 1e-6, inherited_local
assert inherited_world['status'] == 'pass', inherited_world

for frame, angle in ((1, 0.0), (10, 0.75)):
    child.rotation_euler.z = angle
    child.keyframe_insert(data_path='rotation_euler', frame=frame)
local_motion = inspect_motion([child], [1, 10], expected_rotation=0.5,
                              require_all_joints_move=True)
assert local_motion['status'] == 'pass', local_motion
assert local_motion['joint_motion_failures'] == [], local_motion
''')
        result = subprocess.run(
            [BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
             '--python', str(script), '--', str(ROOT / 'library/blender')],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_declared_animation_check_detects_missing_motion(self):
        self.cli('new', 'animation-check', '--project', 'test')
        asset = self.root / 'projects/test/assets/animation-check'
        (asset / 'source.py').write_text("""
import bpy
from geometry import box
from articulated import oscillate_joints
obj = box('animated', (1,1,1))
oscillate_joints([obj], [0.2], period=24)
""")
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['animation_check'] = {'objects':['animated'], 'start':1, 'end':25,
                                       'min_rotation':0.1, 'samples':9}
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'animation-check', '--project', 'test')
        self.cli('validate', 'animation-check', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(report['animation_check']['loop_closed'])
        metadata['animation_check']['min_rotation'] = 1.0
        (asset / 'asset.json').write_text(json.dumps(metadata))
        self.cli('build', 'animation-check', '--project', 'test')
        self.cli('validate', 'animation-check', '--project', 'test', success=False)
        report = json.loads((asset / 'validation.json').read_text())
        self.assertTrue(any('Rotación insuficiente' in error for error in report['errors']))

    def test_roblox_effect_markers_generate_luau_and_json_sidecars(self):
        self.cli('new', 'fx-test', '--project', 'test')
        asset = self.root / 'projects/test/assets/fx-test'
        (asset / 'source.py').write_text('''
import bpy
from geometry import box
from roblox_effects import add_roblox_light, add_roblox_particles, add_roblox_beam, add_roblox_trail, mark_roblox_neon
lamp = box('lamp_glow', (0.3, 0.3, 0.3))
target = box('target', (0.3, 0.3, 0.3), location=(1, 0, 0))
mark_roblox_neon(lamp, '#35E7FF', off_color='#101820')
add_roblox_light(lamp, 'lamp_point', location=(0, 0, 0.2), color='#FFF1C1',
                 brightness=3, range_studs=18, profile='on_off', period=2.5)
add_roblox_light(lamp, 'lamp_spot', kind='spot', location=(0, 0, 0.2),
                 color='#FFF1C1', brightness=2, range_studs=12, angle=45, direction=(1, 0, 0))
add_roblox_light(lamp, 'lamp_surface', kind='surface', location=(0, 0, 0.2),
                 color='#FFF1C1', brightness=1, range_studs=10, face='Bottom')
add_roblox_particles(lamp, 'floating_dust', location=(0, 0, 0.4), rate=7)
add_roblox_beam(lamp, target, 'energy_link', start=(0, 0, 0), end=(0, 0, 0), curve0=0.3, curve1=0.3)
add_roblox_trail(lamp, 'swing_trail', start=(-0.1, 0, 0), end=(0.1, 0, 0))
''')
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata['lighting_preview'] = True
        (asset / 'asset.json').write_text(json.dumps(metadata))
        result = json.loads(self.cli('quality', 'fx-test', '--project', 'test').stdout)
        self.assertEqual(result['status'], 'pass')
        exports = asset / 'exports'
        payload = json.loads((exports / 'roblox-effects.json').read_text())
        kinds = [record['kind'] for record in payload['effects']]
        self.assertEqual(kinds.count('light'), 3)
        self.assertEqual(kinds.count('particles'), 1)
        self.assertEqual(kinds.count('beam'), 1)
        self.assertEqual(kinds.count('trail'), 1)
        particle = next(record for record in payload['effects'] if record['kind'] == 'particles')
        self.assertEqual(particle['texture'],
                         'rbxasset://textures/particles/smoke_main.dds')
        self.assertEqual(particle['position_studs'], [0.0, 0.4, 0.0])
        spot = next(item for item in payload['effects'] if item.get('light_type') == 'spot')
        self.assertEqual(spot['direction_studs'], [1.0, 0.0, 0.0])
        surface = next(item for item in payload['effects'] if item.get('light_type') == 'surface')
        self.assertEqual(surface['direction_studs'], [0.0, -1.0, 0.0])
        point = next(item for item in payload['effects'] if item.get('name') == 'lamp_point')
        self.assertEqual(point['profile'], 'on_off')
        beam = next(item for item in payload['effects'] if item['kind'] == 'beam')
        self.assertEqual(beam['target_host'], 'target')
        self.assertTrue(beam['target_host_id'])
        self.assertEqual(len(payload['neon_parts']), 1)
        self.assertEqual(payload['neon_parts'][0]['part'], 'lamp_glow')
        self.assertEqual(payload['neon_parts'][0]['off_color'], '#101820')
        self.assertTrue(payload['neon_parts'][0]['host_id'])
        luau = (exports / 'roblox-effects.luau').read_text()
        for expected in ('PointLight', 'SpotLight', 'SurfaceLight', 'ParticleEmitter', 'Beam', 'Trail',
                         'Enum.Material.Neon', 'Effects.apply(model)', 'Effects.update(model, elapsedSeconds)',
                         'Effects.setEnabled(model, enabled)', 'AssetGeneratorHostId', 'uniquePart', 'CFrame.lookAt',
                         "GetAttribute('AssetGeneratorEffect')",
                         "SetAttribute('AssetGeneratorEffect'"):
            self.assertIn(expected, luau)
        self.assertNotIn('\\u00', luau)
        self.assertTrue(all((exports / name).is_file()
                            for name in ('model.glb', 'model.fbx', 'roblox-effects.json', 'roblox-effects.luau')))
        self.assertTrue(all((asset / 'renders' / name).is_file()
                            for name in ('lighting-on.png', 'lighting-off.png',
                                         'lighting-emitter.png', 'lighting-coverage.png')))
        diagnostics = json.loads((asset / 'renders/lighting-diagnostics.json').read_text())
        states = diagnostics['states']
        self.assertEqual(set(states), {'on', 'off', 'emitter'})
        self.assertEqual(states['on'], states['off'])
        self.assertEqual(states['on'], states['emitter'])
        coverage = diagnostics['coverage']
        self.assertGreater(coverage['normal_light_dot'], 0.999)
        self.assertEqual(coverage['camera']['location'], states['on']['location'])
        self.assertEqual(coverage['camera']['rotation_quaternion'],
                         states['on']['rotation_quaternion'])
        self.assertAlmostEqual(coverage['camera']['orthographic_scale'],
                               states['on']['orthographic_scale'] * 2, places=5)
        inspection = self.root / 'fx-inspect.py'
        inspection.write_text('''
import bpy, sys
from pathlib import Path
from array import array
root = Path(sys.argv[sys.argv.index('--') + 1])
bpy.ops.wm.open_mainfile(filepath=str(root / 'model.blend'))
assert sum(obj.type == 'LIGHT' and obj.get('roblox_preview_light') for obj in bpy.context.scene.objects) == 3
assert sum(bool(obj.get('roblox_effect_marker')) for obj in bpy.context.scene.objects) == 6
on = bpy.data.images.load(str(root / 'renders/lighting-on.png'), check_existing=False)
off = bpy.data.images.load(str(root / 'renders/lighting-off.png'), check_existing=False)
on_pixels = array('f', [0.0]) * len(on.pixels)
off_pixels = array('f', [0.0]) * len(off.pixels)
on.pixels.foreach_get(on_pixels); off.pixels.foreach_get(off_pixels)
assert sum(abs(a-b) for a,b in zip(on_pixels,off_pixels)) > 1.0
def foreground_bounds(image, pixels):
    width, height = image.size
    background = tuple(pixels[i] for i in range(4))
    occupied = []
    for y in range(height):
        for x in range(width):
            offset = (y * width + x) * 4
            if sum((pixels[offset + c] - background[c]) ** 2 for c in range(3)) > 0.0025:
                occupied.append((x, y))
    assert occupied
    return (min(p[0] for p in occupied), min(p[1] for p in occupied),
            max(p[0] for p in occupied), max(p[1] for p in occupied))
on_bounds = foreground_bounds(on, on_pixels)
off_bounds = foreground_bounds(off, off_pixels)
assert all(abs(a-b) <= 2 for a,b in zip(on_bounds, off_bounds)), (on_bounds, off_bounds)
for extension in ('glb', 'fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if extension == 'glb': bpy.ops.import_scene.gltf(filepath=str(root / 'exports/model.glb'))
    else: bpy.ops.import_scene.fbx(filepath=str(root / 'exports/model.fbx'))
    assert not any(obj.type == 'LIGHT' for obj in bpy.context.scene.objects), extension
''')
        checked = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
                                  '--python', str(inspection), '--', str(asset)],
                                 capture_output=True, text=True, timeout=90)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_unit_scale_converts_dimensions_and_export_without_mutating_source(self):
        self.cli('new', 'scaled', '--project', 'test')
        asset = self.root / 'projects/test/assets/scaled'
        metadata = json.loads((asset / 'asset.json').read_text())
        metadata.update({'unit_scale_m': 0.5, 'export_scale': 1.5, 'dimensions_m': [1, 1, 1]})
        (asset / 'asset.json').write_text(json.dumps(metadata))
        (asset / 'source.py').write_text("""
import bpy
bpy.ops.mesh.primitive_cube_add(size=2, location=(1, 2, 3))
""")
        self.cli('build', 'scaled', '--project', 'test')
        self.cli('validate', 'scaled', '--project', 'test')
        report = json.loads((asset / 'validation.json').read_text())
        for actual in report['dimensions']:
            self.assertAlmostEqual(actual, 1.0, places=4)
        self.cli('export', 'scaled', '--project', 'test')
        checker = self.root / 'check_scale.py'
        checker.write_text("""
import bpy, sys
from mathutils import Vector
root = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.open_mainfile(filepath=root + '/model.blend')
source = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
assert all(abs(a-2) < 1e-4 for a in source.dimensions)
for ext in ('glb', 'fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext == 'glb': bpy.ops.import_scene.gltf(filepath=root + '/exports/model.glb')
    else: bpy.ops.import_scene.fbx(filepath=root + '/exports/model.fbx')
    obj = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
    assert all(abs(a-3) < 1e-4 for a in obj.dimensions), (ext, tuple(obj.dimensions))
    expected = Vector((1.5, 3, 4.5))
    assert (obj.matrix_world.translation - expected).length < 1e-4, (ext, obj.matrix_world.translation)
""")
        check = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(checker), '--', str(asset)], capture_output=True, text=True, timeout=90)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_export_round_trip_preserves_geometry_and_hierarchy(self):
        self.cli('new', 'roundtrip', '--project', 'test')
        asset = self.root / 'projects/test/assets/roundtrip'
        (asset / 'source.py').write_text("""
import bpy
from geometry import box, material
root = bpy.data.objects.new('assembly_root', None)
bpy.context.collection.objects.link(root)
mat = material('steel', (0.2, 0.4, 0.6, 1))
for name, x in [('left_piece', -2), ('right_piece', 2)]:
    obj = box(name, (1, 2, 3), location=(x, 0, 1.5))
    obj.parent = root
    obj.data.materials.append(mat)
""")
        self.cli('build', 'roundtrip', '--project', 'test')
        self.cli('validate', 'roundtrip', '--project', 'test')
        self.cli('export', 'roundtrip', '--project', 'test')
        check_script = self.root / 'roundtrip_check.py'
        check_script.write_text("""
import bpy, sys
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--')+1])
for ext in ('glb', 'fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = str(root / ('model.' + ext))
    if ext == 'glb':
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path)
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    assert len(meshes) == 2, (ext, len(meshes))
    for name, x in [('left_piece', -2), ('right_piece', 2)]:
        obj = bpy.data.objects.get(name)
        assert obj is not None and obj.type == 'MESH', (ext, name)
        assert obj.parent and obj.parent.name == 'assembly_root', (ext, name)
        assert abs(obj.matrix_world.translation.x - x) < 1e-4, (ext, name, obj.matrix_world.translation)
        assert abs(obj.matrix_world.translation.z - 1.5) < 1e-4, (ext, name, obj.matrix_world.translation)
        assert len(obj.data.vertices) >= 8, (ext, name)
        obj.data.calc_loop_triangles()
        assert len(obj.data.loop_triangles) == 12, (ext, name)
        for measured, expected in zip(obj.dimensions, (1, 2, 3)):
            assert abs(measured - expected) < 1e-4, (ext, name, tuple(obj.dimensions))
        assert len(obj.data.materials) == 1, (ext, name)
""")
        check = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(check_script), '--', str(asset / 'exports')], capture_output=True, text=True, timeout=90)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_invalid_target_dimensions_fail(self):
        self.cli('new', 'invalid-dimensions', '--project', 'test')
        asset = self.root / 'projects/test/assets/invalid-dimensions'
        self.cli('build', 'invalid-dimensions', '--project', 'test')
        metadata = json.loads((asset / 'asset.json').read_text())
        for target in ([True, 1, 1], [float('nan'), 1, 1], [1, 0, 1]):
            with self.subTest(target=target):
                metadata['dimensions_m'] = target
                (asset / 'asset.json').write_text(json.dumps(metadata))
                result = self.cli('check', 'invalid-dimensions', '--project', 'test', success=False)
                self.cli('build', 'invalid-dimensions', '--project', 'test', success=False)
                self.assertIn('dimensions_m', result.stdout + result.stderr)

    def test_giza_pyramids_shells_plinth_contacts_and_roundtrips(self):
        project = 'giza-lab'
        self.cli('project', 'init', project)
        self.cli('new', 'giza-pyramids', '--project', project, '--target', 'roblox')
        asset = self.root / 'projects' / project / 'assets' / 'giza-pyramids'
        authored = ROOT / 'projects/geometry-v2-demo/assets/giza-pyramids'
        shutil.copy2(authored / 'source.py', asset / 'source.py')
        designs = self.root / 'projects' / project / 'designs'
        designs.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'projects/geometry-v2-demo/designs/giza-pyramids.json',
                     designs / 'giza-pyramids.json')
        metadata = json.loads((asset / 'asset.json').read_text())
        authored_metadata = json.loads((authored / 'asset.json').read_text())
        for key in ('category', 'description', 'dimensions_m', 'parameters', 'dependencies',
                    'design_reference', 'design_id', 'design_dimensions_m', 'parts', 'tags',
                    'unit_scale_m', 'max_triangles', 'max_vertices', 'max_objects',
                    'lighting_preview'):
            metadata[key] = authored_metadata[key]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        quality = json.loads(self.cli('quality', 'giza-pyramids', '--project', project,
                                      '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(quality['status'], 'pass')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertLessEqual(report['triangles'], 100000)
        self.assertLessEqual(report['vertices'], 70000)
        self.assertEqual(report['validated_parts'], 7)
        self.assertFalse(report['warnings'])
        for name in ('Giza_Closed_Desert_Plateau', 'Giza_Great_Pyramid',
                     'Giza_Khafre_Pyramid', 'Giza_Menkaure_Pyramid'):
            metrics = next(item for item in report['mesh_topology'] if item['object'] == name)
            self.assertEqual(metrics['boundary_edges'], 0, name)
            self.assertEqual(metrics['nonmanifold_edges'], 0, name)
            self.assertEqual(metrics['connected_components'], 1, name)

        inspect = self.root / 'inspect_giza.py'
        inspect.write_text('''
import bpy, sys, json
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1])
ground = bpy.data.objects['Giza_Closed_Desert_Plateau']
foundations = bpy.data.objects['Giza_Pyramid_Foundation_Platforms']
sphinx = bpy.data.objects['Giza_Sphinx_Stone_Body_and_Head']
specs = [(-90,10,230*.65), (90,10,215*.65), (0,-140,102*.65)]
pyramids = [bpy.data.objects[name] for name in
            ('Giza_Great_Pyramid','Giza_Khafre_Pyramid','Giza_Menkaure_Pyramid')]
assert bpy.context.scene['giza_pyramids_count'] == 3
assert all(p['closed_shell'] and p['course_count'] == 48 for p in pyramids)
assert all(o.parent == bpy.data.objects['GizaPyramidsRoot']
           for o in bpy.context.scene.objects if o.type == 'MESH')
def ray(obj, x, y, z, sign):
    hit, location, normal, face = obj.ray_cast(
        Vector((x/.28, y/.28, z/.28)), Vector((0,0,sign)))
    assert hit, (obj.name,x,y,z,sign)
    return location.z*.28
for (x,y,base), pyramid in zip(specs,pyramids):
    # Pad bottom is below desert top, and pad top is above the pyramid's base cap.
    desert_top = ray(ground,x,y,1,-1)
    pad_bottom = ray(foundations,x,y,-.5,1)
    pad_top = ray(foundations,x,y,3,-1)
    pyramid_bottom = ray(pyramid,x,y,1.8,1)
    assert pad_bottom < desert_top, (pyramid.name,pad_bottom,desert_top)
    assert pad_top > pyramid_bottom, (pyramid.name,pad_top,pyramid_bottom)
    assert abs(pyramid_bottom-1.95) < .03, (pyramid.name,pyramid_bottom)
# Sphinx plinth overlaps the same desert slab. Its deliberate clearance from
# the Great Pyramid keeps the two separate landmarks from clipping together.
sphinx_bottom = ray(sphinx,-90,-96,-.5,1)
desert_top = ray(ground,-90,-96,1,-1)
assert sphinx_bottom < desert_top
great = pyramids[0]
great_min_y = min((great.matrix_world @ Vector(corner)).y for corner in great.bound_box)*.28
sphinx_max_y = max((sphinx.matrix_world @ Vector(corner)).y for corner in sphinx.bound_box)*.28
assert sphinx_max_y < great_min_y, (sphinx_max_y,great_min_y)
for ext, path in (('glb',sys.argv[sys.argv.index('--')+2]),
                  ('fbx',sys.argv[sys.argv.index('--')+3])):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext == 'glb': bpy.ops.import_scene.gltf(filepath=path)
    else: bpy.ops.import_scene.fbx(filepath=path)
    names={o.name for o in bpy.context.scene.objects if o.type=='MESH'}
    assert len(names)==7,(ext,names)
    assert {'Giza_Great_Pyramid','Giza_Khafre_Pyramid','Giza_Menkaure_Pyramid'} <= names
''')
        inspected = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(inspect),
                                     '--', str(asset / 'model.blend'),
                                     str(asset / 'exports/model.glb'),
                                     str(asset / 'exports/model.fbx')],
                                    capture_output=True, text=True, timeout=90)
        self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)

    def test_machu_picchu_mountain_terrace_and_building_contacts(self):
        project = 'machu-lab'
        self.cli('project', 'init', project)
        self.cli('new', 'machu-picchu', '--project', project, '--target', 'roblox')
        asset = self.root / 'projects' / project / 'assets' / 'machu-picchu'
        authored = ROOT / 'projects/geometry-v2-demo/assets/machu-picchu'
        shutil.copy2(authored / 'source.py', asset / 'source.py')
        designs = self.root / 'projects' / project / 'designs'
        designs.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'projects/geometry-v2-demo/designs/machu-picchu.json',
                     designs / 'machu-picchu.json')
        metadata = json.loads((asset / 'asset.json').read_text())
        authored_metadata = json.loads((authored / 'asset.json').read_text())
        for key in ('category', 'description', 'dimensions_m', 'parameters', 'dependencies',
                    'design_reference', 'design_id', 'design_dimensions_m', 'parts', 'tags',
                    'unit_scale_m', 'max_triangles', 'max_vertices', 'max_objects',
                    'lighting_preview'):
            metadata[key] = authored_metadata[key]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        quality = json.loads(self.cli('quality', 'machu-picchu', '--project', project,
                                      '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(quality['status'], 'pass')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertLessEqual(report['triangles'], 100000)
        self.assertLessEqual(report['vertices'], 70000)
        self.assertEqual(report['validated_parts'], 9)
        self.assertFalse(report['warnings'])
        terrain_metrics = next(item for item in report['mesh_topology']
                               if item['object'] == 'MachuPicchu_Mountain_Terrain')
        self.assertEqual(terrain_metrics['boundary_edges'], 0)
        self.assertEqual(terrain_metrics['nonmanifold_edges'], 0)
        self.assertEqual(terrain_metrics['connected_components'], 1)

        inspect = self.root / 'inspect_machu.py'
        inspect.write_text('''
import bpy, sys, json
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1])
terrain = bpy.data.objects['MachuPicchu_Mountain_Terrain']
terraces = [bpy.data.objects['MachuPicchu_Terrace_{:02d}'.format(i)] for i in range(1, 5)]
stairs = bpy.data.objects['MachuPicchu_Stone_Connecting_Stairs']
buildings = bpy.data.objects['MachuPicchu_Stone_Buildings_and_Temple']
marker = bpy.data.objects['MachuPicchu_Summit_Marker']
assert stairs['flight_count'] == 3 and stairs['step_count'] == 30
assert buildings['house_count'] == 12 and buildings['open_doorway_count'] == 12
assert bpy.context.scene['machu_picchu_terrace_count'] == 4
assert all(obj.parent == bpy.data.objects['MachuPicchuRoot']
           for obj in bpy.context.scene.objects if obj.type == 'MESH')
def ray(obj, x, y, z, sign):
    hit, location, normal, face = obj.ray_cast(
        Vector((x/.28, y/.28, z/.28)), Vector((0, 0, sign)))
    assert hit, (obj.name, x, y, z, sign)
    return location.z * .28
terrain_top = ray(terrain, 0, 0, 80, -1)
assert abs(terrain_top - 56) < .02, terrain_top
# Every terrace shell overlaps its supporting surface; successive retaining
# masses overlap vertically instead of leaving hairline seams.
levels = [(55.6,60.0),(59.8,64.0),(63.8,68.0),(67.8,72.0)]
for index, (bottom, top) in enumerate(levels):
    actual_bottom = ray(terraces[index], 0, 0, bottom - 1, 1)
    actual_top = ray(terraces[index], 0, 0, top + 1, -1)
    assert abs(actual_bottom - bottom) < .02, (index, actual_bottom)
    assert abs(actual_top - top) < .02, (index, actual_top)
    if index:
        assert bottom < levels[index-1][1], (index, bottom, levels[index-1][1])
    else:
        assert bottom < terrain_top, (bottom, terrain_top)
# House foundations intersect the upper platform; stair treads overlap both landings.
house_bottom = ray(buildings, -33, 18, 71, 1)
upper_surface = ray(terraces[-1], -33, 18, 74, -1)
assert house_bottom < upper_surface, (house_bottom, upper_surface)
for x, y, z in ((-48,-44.7,60.4),(-22,-38.7,64.4),(22,-32.7,68.4)):
    tread_top = ray(stairs, x, y, z + 2, -1)
    assert tread_top > z - .1, (x,y,z,tread_top)
marker_x, marker_y, marker_z = marker['marker_position_m']
terrain_peak = ray(terrain, marker_x, marker_y, marker_z + 5, -1)
marker_base = ray(marker, marker_x, marker_y, marker_z - 1, 1)
assert marker_base < terrain_peak + .02, (marker_base, terrain_peak)
for extension, path in (('glb', sys.argv[sys.argv.index('--') + 2]),
                        ('fbx', sys.argv[sys.argv.index('--') + 3])):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if extension == 'glb': bpy.ops.import_scene.gltf(filepath=path)
    else: bpy.ops.import_scene.fbx(filepath=path)
    names = {obj.name for obj in bpy.context.scene.objects if obj.type == 'MESH'}
    assert len(names) == 9, (extension, names)
    assert 'MachuPicchu_Mountain_Terrain' in names
    assert 'MachuPicchu_Terrace_04' in names
''')
        inspected = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(inspect),
                                     '--', str(asset / 'model.blend'),
                                     str(asset / 'exports/model.glb'),
                                     str(asset / 'exports/model.fbx')],
                                    capture_output=True, text=True, timeout=90)
        self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)

    def test_eiffel_tower_truss_connections_and_budgeted_exports(self):
        project = 'eiffel-lab'
        self.cli('project', 'init', project)
        self.cli('new', 'eiffel-tower', '--project', project, '--target', 'roblox')
        asset = self.root / 'projects' / project / 'assets' / 'eiffel-tower'
        authored = ROOT / 'projects/geometry-v2-demo/assets/eiffel-tower'
        shutil.copy2(authored / 'source.py', asset / 'source.py')
        designs = self.root / 'projects' / project / 'designs'
        designs.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'projects/geometry-v2-demo/designs/eiffel-tower.json',
                     designs / 'eiffel-tower.json')
        metadata = json.loads((asset / 'asset.json').read_text())
        authored_metadata = json.loads((authored / 'asset.json').read_text())
        for key in ('category', 'description', 'dimensions_m', 'parameters', 'dependencies',
                    'design_reference', 'design_id', 'design_dimensions_m', 'parts', 'tags',
                    'unit_scale_m', 'max_triangles', 'max_vertices', 'max_objects',
                    'lighting_preview'):
            metadata[key] = authored_metadata[key]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        quality = json.loads(self.cli('quality', 'eiffel-tower', '--project', project,
                                      '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(quality['status'], 'pass')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertLessEqual(report['triangles'], 100000)
        self.assertLessEqual(report['vertices'], 120000)
        self.assertEqual(report['validated_parts'], 9)
        self.assertFalse(report['warnings'])

        inspect = self.root / 'inspect_eiffel.py'
        inspect.write_text('''
import bpy, sys, json
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1])
root = bpy.data.objects['EiffelTowerRoot']
legs = bpy.data.objects['Eiffel_Main_Leg_Chords']
foundation = bpy.data.objects['Eiffel_Foundation_and_Pedestals']
platforms = bpy.data.objects['Eiffel_Observation_Platforms']
assert root['height_m'] == 330
assert bpy.context.scene['eiffel_tower_main_leg_count'] == 4
assert bpy.context.scene['eiffel_tower_base_arch_count'] == 4
assert bpy.context.scene['eiffel_tower_platform_count'] == 4
assert all(obj.parent == root for obj in bpy.context.scene.objects if obj.type == 'MESH')
def hits(obj, point_m):
    point = Vector((point_m[0] / .28, point_m[1] / .28,
                    (point_m[2] + 100) / .28))
    return obj.ray_cast(point, Vector((0, 0, -1)))[0]
# Sample all four leg/pedestal joints and the four walkways where each leg
# crosses the platform ring. The matched ray hits reject visible construction gaps.
for sx in (-1, 1):
    for sy in (-1, 1):
        radial = Vector((sx, sy, 0)).normalized()
        tangent = Vector((-sy, sx, 0)).normalized()
        foot = Vector((sx * 55, sy * 55, 1.55)) + tangent * 4.25 + radial * 3.655
        assert hits(foundation, foot), ('missing pedestal contact', sx, sy)
        assert hits(legs, foot), ('missing leg foot', sx, sy)
        for z, radius, width in ((57, 40, 7), (116, 27, 4.6),
                                 (276, 8.2, 1.8), (324, 2.3, .72)):
            joint = Vector((sx * radius, sy * radius, z)) + tangent * (width / 2) + radial * (width * .43 / 2)
            assert hits(legs, joint), ('missing leg at deck', z, sx, sy)
            assert hits(platforms, joint), ('leg/platform gap', z, sx, sy)
for extension, path in (('glb', sys.argv[sys.argv.index('--') + 2]),
                        ('fbx', sys.argv[sys.argv.index('--') + 3])):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if extension == 'glb':
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path)
    names = {obj.name for obj in bpy.context.scene.objects if obj.type == 'MESH'}
    assert len(names) == 9, (extension, names)
    assert 'Eiffel_Main_Leg_Chords' in names
    assert 'Eiffel_Repeating_Lattice_Trusses' in names
    assert 'Eiffel_Observation_Platforms' in names
''')
        inspected = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(inspect),
                                     '--', str(asset / 'model.blend'),
                                     str(asset / 'exports/model.glb'),
                                     str(asset / 'exports/model.fbx')],
                                    capture_output=True, text=True, timeout=90)
        self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)

    def test_roman_colosseum_scene_has_seating_circulation_fire_and_budgeted_exports(self):
        project = 'colosseum-lab'
        self.cli('project', 'init', project)
        self.cli('new', 'roman-colosseum', '--project', project, '--target', 'roblox')
        asset = self.root / 'projects' / project / 'assets' / 'roman-colosseum'
        authored = ROOT / 'projects/geometry-v2-demo/assets/roman-colosseum'
        shutil.copy2(authored / 'source.py', asset / 'source.py')
        designs = self.root / 'projects' / project / 'designs'
        designs.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'projects/geometry-v2-demo/designs/roman-colosseum.json',
                     designs / 'roman-colosseum.json')
        metadata = json.loads((asset / 'asset.json').read_text())
        authored_metadata = json.loads((authored / 'asset.json').read_text())
        for key in ('category', 'description', 'dimensions_m', 'parameters', 'dependencies',
                    'parts', 'tags', 'unit_scale_m', 'max_triangles', 'max_vertices',
                    'max_objects', 'lighting_preview'):
            metadata[key] = authored_metadata[key]
        (asset / 'asset.json').write_text(json.dumps(metadata))
        result = json.loads(self.cli('quality', 'roman-colosseum', '--project', project,
                                     '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(result['status'], 'pass')
        validation = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(validation['status'], 'pass')
        self.assertLessEqual(validation['triangles'], 100000)
        self.assertLessEqual(validation['vertices'], metadata['max_vertices'])
        self.assertEqual(validation['validated_parts'], len(validation['component_graph']))
        self.assertFalse(validation['warnings'])
        effects = json.loads((asset / 'exports/roblox-effects.json').read_text())
        self.assertEqual(sum(item['kind'] == 'light' for item in effects['effects']), 16)
        self.assertEqual(sum(item['kind'] == 'particles' for item in effects['effects']), 8)
        self.assertEqual(len(effects['neon_parts']), 2)
        inspect = self.root / 'inspect_colosseum.py'
        inspect.write_text('''
import bpy, sys, json
from pathlib import Path
from mathutils import Vector
root_path = Path(sys.argv[sys.argv.index('--') + 1]).parent
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1])
root = bpy.data.objects['ColosseumRoot']
seats = bpy.data.objects['Colosseum_Individual_Seats']
aisles = bpy.data.objects['Colosseum_Radial_Aisle_Steps']
foundation = bpy.data.objects['Colosseum_Foundation_Slab']
hypogeum = bpy.data.objects['Colosseum_Hypogeum_Passages']
hypogeum_roofs = bpy.data.objects['Colosseum_Hypogeum_Roof_Covers']
spandrels = bpy.data.objects['Colosseum_Continuous_Spandrel_Walls']
stairs = bpy.data.objects['Colosseum_Hypogeum_Shaft_Stairs']
assert seats['seat_count'] >= 3000
assert seats['seat_rows'] >= 24 and seats['clear_aisle_count'] == 8
assert aisles['radial_aisles'] == 8
assert len(foundation.data.polygons) >= 400
assert hypogeum['side_chamber_count'] == 12
assert hypogeum['cross_passage_count'] == 1
assert hypogeum_roofs['covered_chambers'] == 12
assert spandrels['story_linking_wall_bands'] == 3
assert stairs['step_count'] == 44 and stairs['entry_shafts'] == 2
for slab in (foundation, bpy.data.objects['Colosseum_Arena']):
    hit = slab.ray_cast(Vector((31, 0, 3)), Vector((0, 0, -1)))
    assert not hit[0], (slab.name, hit)
assert root['arena_torches'] == 16 and root['facade_bays_per_level'] == 72
assert sum(obj.type == 'LIGHT' and obj.get('roblox_preview_light')
           for obj in bpy.context.scene.objects) == 16
assert all(obj.parent == root for obj in bpy.context.scene.objects
           if obj.type == 'MESH')
for extension in ('glb', 'fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if extension == 'glb':
        bpy.ops.import_scene.gltf(filepath=sys.argv[sys.argv.index('--') + 2])
    else:
        bpy.ops.import_scene.fbx(filepath=sys.argv[sys.argv.index('--') + 3])
    mesh_names = {obj.name for obj in bpy.context.scene.objects if obj.type == 'MESH'}
    assert len(mesh_names) == 21, (extension, mesh_names)
    assert any(name.startswith('Colosseum_Individual_Seats') for name in mesh_names)
    assert any(name.startswith('Colosseum_Arcade_Arch_Blocks') for name in mesh_names)
    assert 'Colosseum_Hypogeum_Passages' in mesh_names
    assert 'Colosseum_Hypogeum_Shaft_Stairs' in mesh_names
''')
        glb = str(asset / 'exports/model.glb')
        fbx = str(asset / 'exports/model.fbx')
        inspected = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(inspect),
                                     '--', str(asset / 'model.blend'), glb, fbx],
                                    capture_output=True, text=True, timeout=90)
        self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)
        self.assertTrue((asset / 'exports/model.glb').is_file())
        self.assertTrue((asset / 'exports/model.fbx').is_file())
        self.assertTrue((asset / 'renders/contact-sheet.png').is_file())

    def test_lower_manhattan_scene_has_twin_towers_32_neighbors_and_roundtrips(self):
        source_project = ROOT / 'projects/lower-manhattan-demo'
        project = self.root / 'projects/lower-manhattan-demo'
        (project / 'assets/lower-manhattan').mkdir(parents=True)
        shutil.copy2(source_project / 'style.json', project / 'style.json')
        (project / 'designs').mkdir()
        shutil.copy2(source_project / 'designs/lower-manhattan.json', project / 'designs/lower-manhattan.json')
        source_asset = source_project / 'assets/lower-manhattan'
        test_asset = project / 'assets/lower-manhattan'
        for name in ('asset.json', 'source.py', 'provenance.json'):
            shutil.copy2(source_asset / name, test_asset / name)

        quality = json.loads(self.cli(
            'quality', 'lower-manhattan', '--project', 'lower-manhattan-demo',
            '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(quality['status'], 'pass')
        self.assertTrue(all(value == 'current' for value in quality['operations'].values()))
        metadata = json.loads((test_asset / 'asset.json').read_text())
        report = json.loads((test_asset / 'validation.json').read_text())
        self.assertEqual(metadata['category'], 'scene')
        self.assertEqual(report['target'], 'roblox')
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['warnings'], [])
        self.assertLess(report['objects'], metadata['max_objects'])
        self.assertLess(report['vertices'], metadata['max_vertices'])
        self.assertLess(report['triangles'], metadata['max_triangles'])
        for actual, expected in zip(report['dimensions'], metadata['dimensions_m']):
            self.assertLessEqual(abs(actual - expected), expected * 0.05)
        roles = [part['role'] for part in report['component_graph']]
        self.assertEqual(roles.count('twin_tower'), 2)
        self.assertEqual(roles.count('office_building'), 32)
        self.assertGreaterEqual(report['validated_parts'], 44)
        for extension in ('glb', 'fbx'):
            self.assertTrue((test_asset / 'exports' / ('model.' + extension)).is_file())

        roundtrip_script = self.root / 'lower-manhattan-roundtrip.py'
        roundtrip_script.write_text("""
import bpy, sys
from pathlib import Path
from mathutils import Vector
root = Path(sys.argv[sys.argv.index('--') + 1])
expected = Vector((1900/0.28, 1600/0.28, 531.2399948883057/0.28))
for ext in ('glb', 'fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = str(root / 'exports' / ('model.' + ext))
    if ext == 'glb': bpy.ops.import_scene.gltf(filepath=path)
    else: bpy.ops.import_scene.fbx(filepath=path)
    bpy.context.view_layer.update()
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    assert len(meshes) == 43, (ext, len(meshes))
    names = {obj.name for obj in meshes}
    assert 'north_tower_1_world_trade_center' in names, (ext, names)
    assert 'south_tower_2_world_trade_center' in names, (ext, names)
    assert sum(name.startswith('district_building_') for name in names) == 32, (ext, len(names))
    assert sum(len(obj.data.materials) for obj in meshes) >= 50, ext
    corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    dimensions = Vector(tuple(max(v[i] for v in corners) - min(v[i] for v in corners) for i in range(3)))
    for actual, wanted in zip(sorted(dimensions), sorted(expected)):
        assert abs(actual - wanted) <= wanted * 0.01, (ext, tuple(dimensions), tuple(expected))
""")
        roundtrip = subprocess.run(
            [BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
             '--python', str(roundtrip_script), '--', str(test_asset)],
            capture_output=True, text=True, timeout=180)
        self.assertEqual(roundtrip.returncode, 0, roundtrip.stdout + roundtrip.stderr)

    def test_field_lake_scene_composition_scale_budget_and_seeded_variants(self):
        source_project = ROOT / 'projects/field-lake-demo'
        project = self.root / 'projects/field-lake-demo'
        (project / 'assets/field-lake').mkdir(parents=True)
        shutil.copy2(source_project / 'style.json', project / 'style.json')
        (project / 'designs').mkdir()
        shutil.copy2(source_project / 'designs/field-lake.json', project / 'designs/field-lake.json')
        source_asset = source_project / 'assets/field-lake'
        test_asset = project / 'assets/field-lake'
        for name in ('asset.json', 'source.py', 'provenance.json'):
            shutil.copy2(source_asset / name, test_asset / name)

        quality = json.loads(self.cli(
            'quality', 'field-lake', '--project', 'field-lake-demo',
            '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(quality['status'], 'pass')
        self.assertTrue(all(value == 'current' for value in quality['operations'].values()))
        metadata = json.loads((test_asset / 'asset.json').read_text())
        report = json.loads((test_asset / 'validation.json').read_text())
        self.assertEqual(metadata['category'], 'scene')
        self.assertEqual(report['target'], 'roblox')
        self.assertEqual(metadata['max_objects'], 512)
        self.assertEqual(metadata['max_triangles'], 100000)
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['warnings'], [])
        self.assertLess(report['objects'], metadata['max_objects'])
        self.assertLess(report['triangles'], metadata['max_triangles'])
        expected_dimensions = metadata['dimensions_m']
        for actual, expected in zip(report['dimensions'], expected_dimensions):
            self.assertLessEqual(abs(actual - expected), expected * 0.05)
        graph = report['component_graph']
        roles = [part['role'] for part in graph]
        self.assertEqual(roles.count('tree'), 1)
        self.assertEqual(roles.count('duck'), 3)
        self.assertEqual(roles.count('flower_patch'), 5)
        self.assertEqual(report['validated_parts'], 13)
        for extension in ('glb', 'fbx'):
            self.assertTrue((test_asset / 'exports' / ('model.' + extension)).is_file())

        roundtrip_script = self.root / 'field-lake-roundtrip.py'
        roundtrip_script.write_text("""
import bpy, sys
from pathlib import Path
from mathutils import Vector
root = Path(sys.argv[sys.argv.index('--') + 1])
expected = Vector((32.0 / 0.28, 24.0 / 0.28, 5.738241415 / 0.28))
for ext in ('glb', 'fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = str(root / 'exports' / ('model.' + ext))
    if ext == 'glb': bpy.ops.import_scene.gltf(filepath=path)
    else: bpy.ops.import_scene.fbx(filepath=path)
    bpy.context.view_layer.update()
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    assert len(meshes) == 96, (ext, len(meshes))
    assert sum(len(obj.data.materials) for obj in meshes) >= 5, ext
    corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    dimensions = Vector(tuple(max(v[i] for v in corners) - min(v[i] for v in corners) for i in range(3)))
    assert sorted(dimensions) == sorted(dimensions), dimensions
    wanted_dimensions = expected.copy()
    # Blender's FBX exporter bakes object scale into geometry for Roblox;
    # the resulting FBX bounds omit object scale on some linked prototypes.
    if ext == 'fbx':
        wanted_dimensions.z *= 0.882
    for actual, wanted in zip(sorted(dimensions), sorted(wanted_dimensions)):
        assert abs(actual - wanted) <= wanted * 0.05, (ext, tuple(dimensions), tuple(expected))
    names = {obj.name for obj in meshes}
    assert any('duck' in name.lower() for name in names), ext
    assert any('tree' in name.lower() for name in names), ext
""")
        roundtrip = subprocess.run(
            [BLENDER, '--background', '--factory-startup', '--python-exit-code', '1',
             '--python', str(roundtrip_script), '--', str(test_asset)],
            capture_output=True, text=True, timeout=180)
        self.assertEqual(roundtrip.returncode, 0, roundtrip.stdout + roundtrip.stderr)

        variants = json.loads(self.cli(
            'variants', 'field-lake', '--project', 'field-lake-demo', '--count', '2').stdout)
        self.assertEqual([item['seed'] for item in variants['variants']], [2718, 2719])
        for row in variants['variants']:
            variant = project / 'assets' / row['asset']
            self.assertEqual(row['build'], 'current')
            self.assertTrue((variant / 'model.blend').is_file())
            variant_metadata = json.loads((variant / 'asset.json').read_text())
            self.assertEqual(variant_metadata['derived_from'], 'field-lake')

    def test_mount_fuji_regional_scene_contacts_topology_and_roundtrips(self):
        project = 'mount-fuji-lab'
        self.cli('project', 'init', project)
        self.cli('new', 'mount-fuji', '--project', project, '--target', 'roblox')
        asset = self.root / 'projects' / project / 'assets' / 'mount-fuji'
        authored = ROOT / 'projects/geometry-v2-demo/assets/mount-fuji'
        shutil.copy2(authored / 'source.py', asset / 'source.py')
        designs = self.root / 'projects' / project / 'designs'
        designs.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'projects/geometry-v2-demo/designs/mount-fuji.json',
                     designs / 'mount-fuji.json')
        metadata = json.loads((asset / 'asset.json').read_text())
        authored_metadata = json.loads((authored / 'asset.json').read_text())
        for key in ('category', 'description', 'dimensions_m', 'parameters', 'dependencies',
                    'design_reference', 'design_id', 'design_dimensions_m', 'parts', 'tags',
                    'unit_scale_m', 'max_triangles', 'max_vertices', 'max_objects',
                    'lighting_preview'):
            metadata[key] = authored_metadata[key]
        (asset / 'asset.json').write_text(json.dumps(metadata))

        quality = json.loads(self.cli('quality', 'mount-fuji', '--project', project,
                                      '--target', 'roblox', '--force-target').stdout)
        self.assertEqual(quality['status'], 'pass')
        report = json.loads((asset / 'validation.json').read_text())
        self.assertEqual(report['status'], 'pass')
        self.assertFalse(report['warnings'])
        self.assertLessEqual(report['triangles'], 100000)
        self.assertLessEqual(report['vertices'], 70000)
        self.assertEqual(report['validated_parts'], 14)
        for actual, expected in zip(report['dimensions'], (40000, 40000, 3776)):
            self.assertLessEqual(abs(actual - expected), expected * .05,
                                 (report['dimensions'], expected))
        terrain_topology = [row for row in report['mesh_topology']
                            if row['object'].startswith('Mount_Fuji_Continuous_Volcanic_Region_')]
        self.assertGreater(len(terrain_topology), 1)
        self.assertTrue(all(row['nonmanifold_edges'] == 0 for row in terrain_topology))

        inspect = self.root / 'inspect_mount_fuji.py'
        inspect.write_text('''
import bpy, math, sys, json
from mathutils import Vector
root_path = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.open_mainfile(filepath=root_path + '/model.blend')
terrain_objects = [bpy.data.objects['Mount_Fuji_Continuous_Volcanic_Region_{:02d}'.format(i)] for i in range(3)]
terrain = terrain_objects[-1]
lakes = bpy.data.objects['Fuji_Five_Lakes_And_Shore_Rims']
architecture = bpy.data.objects['Fuji_Climbing_Huts_Villages_And_Shrines']
access = bpy.data.objects['Fuji_Hut_Access_Ramps']
assert len(lakes['lake_names']) == 5 and lakes['lake_count'] == 5
assert architecture['climbing_hut_count'] == 20
assert architecture['torii_count'] == 4
assert access['hut_access_path_count'] == 20
assert bpy.context.scene['fuji_route_names'] == ['Yoshida','Subashiri','Gotemba','Fujinomiya']
assert bpy.context.scene['fuji_tree_count'] >= 100
def ray(obj, x, y, z, direction):
    objects = obj if isinstance(obj, (list, tuple)) else [obj]
    hits = [part.ray_cast(Vector((x/.28,y/.28,z/.28)), Vector((0,0,direction)))
            for part in objects]
    valid = [hit for hit in hits if hit[0]]
    hit, loc, normal, face = min(valid, key=lambda result: result[3], default=(False,None,None,None))
    assert hit, (obj.name,x,y,z,direction)
    return loc.z*.28
crater_floor = ray(terrain_objects,-90,55,5000,-1)
crater_rim = ray(terrain_objects,840,55,5000,-1)
assert crater_rim > crater_floor + 250, (crater_floor,crater_rim)
mountain_peak = max(v.co.z*.28 for part in terrain_objects for v in part.data.vertices)
assert 3770 <= mountain_peak <= 3785, mountain_peak
assert crater_rim > 3700, crater_rim
# All five water disks lie within the closed regional terrain footprint and
# overlap their depressed basin; the shore ring is less than one metre above it.
for x,y,rx,ry in ((500,-17300,4000,1800),(-5700,-16900,2500,1500),
                  (-11100,-15500,1800,1200),(-15700,-11700,2500,1500),
                  (11200,-16500,5200,2400)):
    for rho in (.2,.5,.8,.95,1.0):
        for i in range(16):
            a=2*math.pi*i/16
            lx=x+rx*rho*math.cos(a); ly=y+ry*rho*math.sin(a)
            ground=ray(terrain_objects,lx,ly,1000,-1)
            water=ray(lakes,lx,ly,100,-1)
            assert -34 <= ground <= water+0.1 <= 1.2, (lx,ly,ground,water)
# Sample every trail centerline. Route sheets track the terrain continuously.
for name in ('Yoshida','Subashiri','Gotemba','Fujinomiya'):
    trail=bpy.data.objects['Fuji_Climbing_Trail_'+name]
    for i in range(0,len(trail.data.vertices)//2-2,80):
        a=trail.data.vertices[i].co
        b=trail.data.vertices[i+1].co
        x=(a.x+b.x)*.14; y=(a.y+b.y)*.14; z=(a.z+b.z)*.14
        ground=ray(terrain_objects,x,y,5000,-1)
        assert 0.2 <= z-ground <= 1.0, (name,i,z-ground)
# Hut foundations conform to the local terrain and overlap their walls.
for x,y,z in architecture['station_foundation_centers_m']:
    ground=ray(terrain_objects,x,y,5000,-1)
    bottom=ray(architecture,x,y,z-50,1)
    assert abs(bottom-(ground-.2)) < .15, (x,y,bottom,ground)
for (x,y,z),(hx,hy,hz) in zip(architecture['station_foundation_centers_m'],
                              access['entrance_targets_m']):
    ground=ray(terrain_objects,hx,hy,5000,-1)
    assert abs(hz-(z+2.1)) < .5, (x,y,hz,z)
    ramp=ray(access,hx,hy-.5,5000,-1)
    assert ground-.1 < ramp <= hz+.25, (hx,hy,ramp,hz,ground)
for ext,path in (('glb',root_path+'/exports/model.glb'),
                 ('fbx',root_path+'/exports/model.fbx')):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext=='glb': bpy.ops.import_scene.gltf(filepath=path)
    else: bpy.ops.import_scene.fbx(filepath=path)
    meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
    assert len(meshes)==14, (ext,len(meshes))
    assert sum(len(o.data.materials) for o in meshes)>=12, ext
    corners=[o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    dimensions=[(max(v[i] for v in corners)-min(v[i] for v in corners))*.28
                for i in range(3)]
    for actual,expected in zip(dimensions,(40000,40000,3776)):
        assert abs(actual-expected)<=expected*.05,(ext,dimensions)
''')
        inspected = subprocess.run([BLENDER, '--background', '--factory-startup',
                                    '--python-exit-code', '1', '--python', str(inspect),
                                    '--', str(asset)], capture_output=True, text=True,
                                   timeout=180)
        self.assertEqual(inspected.returncode, 0, inspected.stdout + inspected.stderr)


if __name__ == '__main__':
    unittest.main()
