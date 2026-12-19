"""Pruebas sin dependencias ni Blender para entradas de la CLI."""
import contextlib
import importlib.util
import io
import json
import tempfile
from unittest import mock
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'tools' / 'studio.py'
spec = importlib.util.spec_from_file_location('studio', path)
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)

surface_policy_path = Path(__file__).resolve().parents[1] / 'tools' / 'blender' / 'surface_policy.py'
surface_policy_spec = importlib.util.spec_from_file_location('surface_policy', surface_policy_path)
surface_policy = importlib.util.module_from_spec(surface_policy_spec)
surface_policy_spec.loader.exec_module(surface_policy)


class SurfacePolicyDiagnosticTest(unittest.TestCase):
    def test_missing_policy_is_warning_until_mesh_is_explicitly_mapped(self):
        warning = surface_policy.missing_surface_policy_diagnostic(
            'roblox', 'surface', 'unclassified', set())
        self.assertEqual(warning['severity'], 'warning')
        error = surface_policy.missing_surface_policy_diagnostic(
            'roblox', 'surface', 'unclassified', {'surface'})
        self.assertEqual(error['severity'], 'error')
        self.assertIsNone(surface_policy.missing_surface_policy_diagnostic(
            'roblox', 'surface', 'open', {'surface'}))
        self.assertIsNone(surface_policy.missing_surface_policy_diagnostic(
            'generic', 'surface', 'unclassified', {'surface'}))

class NamesTest(unittest.TestCase):
    def test_valid_names(self):
        self.assertEqual(studio.name('industrial-01'), 'industrial-01')

    def test_rejects_path_traversal_and_invalid_names(self):
        for value in ('../other', 'a/b', '', 'A', 'a--b'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                studio.name(value)

class BakedTextureBindingTest(unittest.TestCase):
    def setUp(self):
        self.object_record = {'object': 'atlas_mesh', 'uv_texcoord_index': 1}
        self.map_record = {'file': 'mesh-001-base_color.png', 'sha256': 'a' * 64,
                           'gltf_channel': 'base_color',
                           'glb_binding': {'texcoord': 1, 'slot': 'base_color',
                                           'channel': 'base_color'}}
        self.packaged_map = {'sha256': 'a' * 64}

    def test_accepts_the_declared_uv_set_and_glb_slot(self):
        studio.validate_baked_texture_binding(
            self.object_record, self.map_record, self.packaged_map,
            'mesh-001-base_color.png', 'base_color')

    def test_rejects_a_glb_binding_to_a_different_uv_set(self):
        self.map_record['glb_binding']['texcoord'] = 0
        with self.assertRaisesRegex(RuntimeError, 'UV/GLB/inventario'):
            studio.validate_baked_texture_binding(
                self.object_record, self.map_record, self.packaged_map,
                'mesh-001-base_color.png', 'base_color')

class AnimationVerificationTest(unittest.TestCase):
    def test_animate_replaces_prior_motion_generated_fbx_clips_only(self):
        previous = {'clips': [
            {'id': 'float', 'actions': {'root': 'AGMotion_float_0'}},
            {'id': 'wave', 'actions': {'tail': 'AGMotion_wave_0'}},
        ]}
        clips = [
            {'name': 'AGMotion_float_0', 'action': {'root': 'AGMotion_float_0'}},
            {'name': 'AGMotion_wave_0', 'action': {'tail': 'AGMotion_wave_0'}},
            {'name': 'authored-turn', 'action': {'root': 'turn-authored-action'}},
        ]
        remaining = studio.replace_motion_generated_fbx_clips(clips, previous)
        self.assertEqual([clip['name'] for clip in remaining], ['authored-turn'])

    def test_accepts_complete_glb_channel_evidence(self):
        studio.validate_animation_verification({
            'format': 'glb', 'channels': 1, 'time_origin_seconds': 0.25,
            'time_range_seconds': [0.25, 1.25], 'duration_seconds': 1.0,
            'verification': {'binding_count': 1, 'verified_binding_count': 1,
                             'round_trip_status': 'verified_in_glb',
                             'bindings': [{'round_trip_status': 'verified_in_glb'}]}})

    def test_rejects_glb_manifest_that_omits_an_inspected_channel(self):
        with self.assertRaisesRegex(RuntimeError, 'no conserva todos sus canales'):
            studio.validate_animation_verification({
                'format': 'glb', 'channels': 2,
                'verification': {'binding_count': 1, 'verified_binding_count': 1,
                                 'round_trip_status': 'verified_in_glb',
                                 'bindings': [{'round_trip_status': 'verified_in_glb'}]}})

    def test_rejects_glb_duration_that_disagrees_with_source_time_range(self):
        with self.assertRaisesRegex(RuntimeError, 'origen o duración'):
            studio.validate_animation_verification({
                'format': 'glb', 'channels': 1, 'time_origin_seconds': 0.0,
                'time_range_seconds': [0.25, 1.25], 'duration_seconds': 1.0,
                'verification': {'binding_count': 1, 'verified_binding_count': 1,
                                 'round_trip_status': 'verified_in_glb',
                                 'bindings': [{'round_trip_status': 'verified_in_glb'}]}})

    def test_animation_manifest_separates_player_clips_from_glb_interchange(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((path.parents[1] / 'schemas' /
                             'animation-manifest.schema.json').read_text())
        sample = {'schema_version': 1, 'asset_id': 'test',
                  'player_module': 'animation-player.luau',
                  'status': 'pending_studio_upload',
                  'animations': [{'logical_id': 'anim-test', 'name': 'idle', 'format': 'fbx',
                      'file': 'animations/idle.fbx', 'file_bytes': 1, 'file_sha256': 'a' * 64,
                      'duration_seconds': 1, 'looped': False, 'resource_id': None,
                      'status': 'pending_upload', 'priority': 'Movement',
                      'verification': {'round_trip_status': 'pass',
                          'binding_count': 0, 'verified_binding_count': 0,
                          'bindings': [], 'frame_range': None}}],
                  'interchange_animations': [{'logical_id': 'glb-idle', 'name': 'idle',
                      'format': 'glb', 'file': 'model.glb', 'duration_seconds': 1,
                      'looped': False, 'channels': 1, 'bindings': [], 'resource_id': None,
                      'status': 'pending_upload_or_studio_binding'}],
                  'limitations': ['pending Studio']}
        errors = list(Draft202012Validator(schema).iter_errors(sample))
        self.assertEqual(errors, [])

    def test_creature_uses_its_own_roblox_budget(self):
        creature = studio.target_profile('roblox', 'creature')
        generic = studio.target_profile('roblox', 'unknown')
        self.assertEqual(creature['max_objects'], 48)
        self.assertEqual(generic['max_objects'], 64)

class CatalogDimensionTest(unittest.TestCase):
    def test_catalog_search_ignores_diacritics_but_keeps_enye_distinct(self):
        entry = {'id': 'arbol', 'name': 'Arbol estilizado', 'category': 'nature',
                 'kind': 'generator', 'description': 'vegetacion para jardin',
                 'tags': ['vegetacion', 'cesped']}
        self.assertTrue(studio.matches(entry, tag='vegetación'))
        self.assertTrue(studio.matches(entry, query='árbol'))
        self.assertTrue(studio.matches(entry, query='césped'))
        self.assertFalse(studio.matches({'name': 'niño'}, query='nino'))

    def test_catalog_dimension_search_is_axis_rotation_independent_and_ranked(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            root = Path(temp)
            assets = root / 'projects/demo/assets'
            assets.mkdir(parents=True)
            for identifier, dimensions in (('exact-fit', [1.0, 2.0, 3.0]),
                                           ('near-fit', [1.01, 2.0, 3.0]),
                                           ('outside', [1.2, 2.0, 3.0])):
                directory = assets / identifier
                directory.mkdir()
                (directory / 'asset.json').write_text(json.dumps({
                    'id': identifier, 'project': 'demo', 'dimensions_m': dimensions}))
            output = io.StringIO()
            arguments = ['studio.py', 'catalog', '--project', 'demo',
                         '--dimensions-m', '3', '1', '2',
                         '--dimension-tolerance', '0.02']
            with mock.patch.object(studio, 'ROOT', root), \
                 mock.patch.object(studio.sys, 'argv', arguments), \
                 contextlib.redirect_stdout(output):
                studio.main()
            results = json.loads(output.getvalue())
            self.assertEqual([entry['id'] for entry in results], ['exact-fit', 'near-fit'])
            self.assertAlmostEqual(results[0]['dimension_fit_percent'], 0)
            self.assertAlmostEqual(results[1]['dimension_fit_percent'], 1)
            (root / 'library').mkdir()
            (root / 'library/index.json').write_text(json.dumps([
                {'id': 'wheel', 'nominal_dimensions_m': [1.0, 0.32, 1.0],
                 'dimensions_basis': 'default_parameters_reference'},
                {'id': 'pipe', 'nominal_dimensions_m': None}]))
            output = io.StringIO()
            arguments = ['studio.py', 'library', '--dimensions-m', '1', '1', '0.32',
                         '--dimension-tolerance', '0.01']
            with mock.patch.object(studio, 'ROOT', root), \
                 mock.patch.object(studio.sys, 'argv', arguments), \
                 contextlib.redirect_stdout(output):
                studio.main()
            results = json.loads(output.getvalue())
            self.assertEqual([entry['id'] for entry in results], ['wheel'])
            self.assertEqual(results[0]['dimension_fit_percent'], 0)

    def test_registered_generator_resolves_to_safe_editable_source(self):
        entry, module, symbol = studio.library_generator('tree')
        self.assertEqual(entry['id'], 'seeded-tree')
        self.assertEqual((module, symbol), ('generators', 'tree'))
        description = studio.describe_generator('structural-frame')
        signature = {item['name']: item for item in description['parameters']}
        self.assertEqual(signature['width']['default'], 4.0)
        self.assertEqual(signature['bays']['default'], 2)
        self.assertEqual(signature['material']['default'], None)
        self.assertIsNotNone(description['docstring'])
        scatter = studio.describe_generator('scatter-assets')
        scatter_signature = {item['name']: item for item in scatter['parameters']}
        self.assertEqual(scatter['symbol'], 'scatter_assets')
        self.assertEqual(scatter_signature['count']['required'], True)
        self.assertEqual(scatter_signature['seed']['default'], 0)
        self.assertIsNotNone(scatter['docstring'])
        source = studio.generated_source(module, symbol)
        self.assertIn("import_module('generators')", source)
        self.assertIn("'seed' in _signature.parameters", source)
        with self.assertRaises(ValueError):
            studio.library_generator('mesh-lod')

    def test_every_registered_library_callable_is_describable(self):
        entries = json.loads((path.parents[1] / 'library/index.json').read_text())
        registered = [entry for entry in entries if entry.get('kind') in ('generator', 'utility')]
        self.assertGreaterEqual(len(registered), 20)
        for entry in registered:
            with self.subTest(entry=entry['id']):
                description = studio.describe_generator(entry['id'])
                actual = description.get('callables', [description])
                if entry['kind'] == 'generator':
                    expected = [entry['symbol']]
                else:
                    expected = entry.get('symbols')
                    if expected is None:
                        expected = entry.get('symbol', '').split(',')
                self.assertEqual([item['symbol'] for item in actual], expected)
                self.assertTrue(all(item['parameters'] is not None and item['docstring']
                                    for item in actual))
        self.assertEqual(len(studio.describe_generator('assembly-anchors')['callables']), 4)
        self.assertEqual(len(studio.describe_generator('geometry-primitives')['callables']), 8)
        self.assertEqual(len(studio.describe_generator('palette-materials')['callables']), 2)

class DesignBriefTest(unittest.TestCase):
    def setUp(self):
        self.brief = {
            'request': 'módulo de caseta industrial con ventana',
            'category': 'architecture',
            'purpose': 'refugio para operarios',
            'dimensions_m': [5.0, 4.0, 3.2],
            'silhouette': 'volumen compacto con techo a dos aguas',
            'components': [{'id': 'shell', 'role': 'muros y cubierta'},
                           {'id': 'window', 'role': 'ventana enmarcada'}],
            'materials': [{'role': 'muros', 'description': 'estuco crema'},
                          {'role': 'cubierta', 'description': 'acero oscuro'}],
            'detail_level': 'medium',
            'target': 'roblox',
            'strategy': 'procedural',
            'functional_requirements': ['puerta transitable', 'apoyar sobre terreno plano'],
            'acceptance_criteria': ['huella 5 por 4 m', 'vanos no bloqueados'],
        }

    def test_design_brief_validation_and_recommendations(self):
        self.assertIs(studio.validate_design_brief(self.brief), self.brief)
        entries = [
            {'id': 'architectural-module', 'name': 'Architectural module',
             'category': 'architecture', 'kind': 'generator', 'symbol': 'architectural_module',
             'tags': ['window', 'walls', 'roof']},
            {'id': 'unrelated-tree', 'category': 'nature', 'kind': 'generator',
             'tags': ['foliage']},
            {'id': 'planet', 'name': 'Planet', 'category': 'world', 'kind': 'generator',
             'description': 'Procedural ring optional'},
            {'id': 'utility', 'category': 'architecture', 'kind': 'utility', 'tags': []},
        ]
        results = studio.design_recommendations(self.brief, entries)
        self.assertEqual([item['id'] for item in results], ['architectural-module'])
        self.assertTrue(results[0]['category_match'])
        accented_brief = dict(self.brief, request='árbol vegetación césped',
                              category='prop', purpose='raíces', silhouette='árbol',
                              components=[{'id': 'leaves', 'role': 'árbol'}],
                              materials=[{'role': 'vegetación', 'description': 'césped'}])
        accented = studio.design_recommendations(accented_brief, [{
            'id': 'canopy-generator', 'name': 'Canopy', 'category': 'nature',
            'kind': 'generator', 'tags': ['arbol', 'vegetacion', 'cesped', 'raices']}])
        self.assertEqual([item['id'] for item in accented], ['canopy-generator'])
        shelf_brief = dict(self.brief, request='shelf prop', category='prop', purpose='workbench shelf storage',
                           silhouette='shelf', components=[{'id': 'shelf', 'role': 'shelf'}],
                           materials=[{'role': 'wood', 'description': 'wood'}],
                           functional_requirements=['store tools'],
                           acceptance_criteria=['shelf supports tools'])
        tied = [
            {'id': 'z-shelf', 'name': 'Shelf', 'category': 'prop', 'kind': 'generator'},
            {'id': 'a-shelf', 'name': 'Shelf', 'category': 'prop', 'kind': 'generator'},
            {'id': 'irrelevant-prop', 'name': 'Vehicle', 'category': 'prop',
             'kind': 'generator'},
        ]
        limited = studio.design_recommendations(shelf_brief, tied, limit=1)
        self.assertEqual([item['id'] for item in limited], ['a-shelf'])
        self.assertEqual(limited[0]['matched_terms'], ['shelf'])
        self.assertEqual(studio.design_recommendations(shelf_brief, tied, limit=0), [])
        dimension_hints = studio.design_recommendations(shelf_brief, [
            {'id': 'dimension-fit-component', 'name': 'Shelf storage', 'category': 'architecture',
             'kind': 'generator', 'tags': ['shelf', 'storage'],
             'nominal_dimensions_m': shelf_brief['dimensions_m']},
            {'id': 'dimension-only-noise', 'name': 'Shelf', 'category': 'nature',
             'kind': 'generator', 'tags': ['shelf'],
             'nominal_dimensions_m': shelf_brief['dimensions_m']},
        ])
        self.assertEqual([item['id'] for item in dimension_hints], ['dimension-fit-component'])
        self.assertEqual(dimension_hints[0]['dimension_fit_percent'], 0)
        for invalid_limit in (-1, True, 1.5):
            with self.subTest(limit=invalid_limit), self.assertRaises(ValueError):
                studio.design_recommendations(shelf_brief, tied, limit=invalid_limit)
        for key, value in (('dimensions_m', [1, 2]), ('components', []),
                           ('detail_level', {}), ('strategy', 'external-llm')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                studio.validate_design_brief(dict(self.brief, **{key: value}))
        with self.assertRaisesRegex(ValueError, 'design.schema.json'):
            studio.validate_design_brief(dict(self.brief, dimensions_m=[1, 2, 3, 4]))

    def test_design_cli_enriches_brief_and_refuses_unapproved_overwrite(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            root = Path(temp)
            (root / 'projects/demo').mkdir(parents=True)
            (root / 'projects/demo/style.json').write_text(json.dumps({
                'id': 'test-style', 'palette': {'wall': '#ABCDEF'}}))
            (root / 'library').mkdir()
            (root / 'library/index.json').write_text(json.dumps([
                {'id': 'architectural-module', 'name': 'Architectural module',
                 'category': 'architecture', 'kind': 'generator',
                 'symbol': 'architectural_module', 'tags': ['window', 'walls', 'roof']}]))
            (root / 'config/targets').mkdir(parents=True)
            (root / 'config/targets/roblox.json').write_text(json.dumps({
                'id': 'roblox', 'unit_scale_m': 0.28, 'dimensions_unit': 'stud',
                'budget_basis': 'project_starter_presets_not_platform_limits',
                'budgets': {'architecture': {'max_objects': 128}}}))
            schemas = root / 'schemas'
            schemas.mkdir()
            schemas.joinpath('design.schema.json').write_text(
                (path.parents[1] / 'schemas/design.schema.json').read_text())
            brief_file = root / 'brief.json'
            brief_file.write_text(json.dumps(self.brief))
            output = io.StringIO()
            arguments = ['studio.py', 'design', 'operator-shelter', '--project', 'demo',
                         '--file', str(brief_file)]
            with mock.patch.object(studio, 'ROOT', root), \
                 mock.patch.object(studio.sys, 'argv', arguments), \
                 contextlib.redirect_stdout(output):
                studio.main()
            response = json.loads(output.getvalue())
            self.assertEqual(response['status'], 'design-ready')
            saved = json.loads((root / 'projects/demo/designs/operator-shelter.json').read_text())
            self.assertEqual(saved['style']['id'], 'test-style')
            self.assertEqual(saved['target_profile']['budget']['max_objects'], 128)
            self.assertEqual(saved['target_profile']['budget_basis'],
                             'project_starter_presets_not_platform_limits')
            self.assertEqual(saved['generator_candidates'][0]['id'], 'architectural-module')
            with mock.patch.object(studio, 'ROOT', root), \
                 mock.patch.object(studio.sys, 'argv', arguments):
                with self.assertRaises(FileExistsError):
                    studio.main()

class VisualReviewTest(unittest.TestCase):
    def test_review_record_is_bound_to_renders_and_scores_are_validated(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp)
            (asset / 'renders').mkdir()
            contact = asset / 'renders/contact-sheet.png'
            thumbnail = asset / 'renders/thumbnail.png'
            contact.write_bytes(b'contact-v1')
            thumbnail.write_bytes(b'thumbnail-v1')
            scores = studio.parse_visual_scores(['recognition=4', 'silhouette=3'])
            with mock.patch.object(studio, 'inspect_status', return_value={
                    'build': 'current', 'operations': {'render': 'current'}}):
                record = studio.record_visual_review(
                    asset, 'codex', 'Readable silhouette from all views', scores,
                    ['Roof covers the full footprint'])
                self.assertEqual(studio.visual_review_status(asset, {
                    'build': 'current', 'operations': {'render': 'current'}}), 'current')
                review_path = asset / 'visual-review.json'
                review_data = json.loads(review_path.read_text())
                review_data['scores']['recognition'] = 9
                review_path.write_text(json.dumps(review_data))
                self.assertEqual(studio.visual_review_status(asset, {
                    'build': 'current', 'operations': {'render': 'current'}}), 'stale')
                review_path.write_text(json.dumps(record))
                contact.write_bytes(b'contact-v2')
                self.assertEqual(studio.visual_review_status(asset, {
                    'build': 'current', 'operations': {'render': 'current'}}), 'stale')
                contact.unlink()
                self.assertEqual(studio.visual_review_status(asset, {
                    'build': 'current', 'operations': {'render': 'current'}}), 'missing')
            self.assertEqual(record['scores'], {'recognition': 4, 'silhouette': 3})
            contact.write_bytes(b'contact-cli')
            cli_output = io.StringIO()
            arguments = ['studio.py', 'review', 'sample', '--project', 'demo',
                         '--reviewer', 'codex', '--summary', 'Visual check',
                         '--score', 'recognition=4']
            with mock.patch.object(studio, 'asset_dir', return_value=asset), \
                 mock.patch.object(studio, 'inspect_status', return_value={
                     'build': 'current', 'operations': {'render': 'current'},
                     'visual_review': 'current'}), \
                 mock.patch.object(studio.sys, 'argv', arguments), \
                 contextlib.redirect_stdout(cli_output):
                studio.main()
            self.assertEqual(json.loads(cli_output.getvalue())['status'], 'current')
            for invalid in (['unknown=3'], ['recognition=6'],
                            ['recognition=3', 'recognition=4'], ['materials=2.5']):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    studio.parse_visual_scores(invalid)

class MetadataTest(unittest.TestCase):
    def apply_current_profile(self, metadata):
        profile_path = studio.ROOT / 'config' / 'targets' / 'roblox.json'
        profile = studio.target_profile('roblox', metadata.get('category'))
        metadata.update({key: value for key, value in profile.items() if value is not None})
        metadata['target_profile_values'] = {
            key: value for key, value in profile.items() if value is not None}
        metadata['target_profile_sha256'] = studio.file_hash(profile_path)
        metadata['target_profile_key'] = metadata.get('category')
        return metadata

    def test_gltf_animation_mode_is_restricted_to_supported_export_modes(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'thing'
            asset.mkdir(parents=True)
            target = asset / 'asset.json'
            base = {'id': 'thing', 'project': 'project'}
            for mode in ('ACTIONS', 'NLA_TRACKS', 'SCENE'):
                target.write_text(json.dumps(dict(base, gltf_animation_mode=mode)))
                self.assertEqual(studio.check_metadata(asset)['gltf_animation_mode'], mode)
            target.write_text(json.dumps(dict(base, gltf_animation_mode='SPLIT_EVERYTHING')))
            with self.assertRaises(ValueError):
                studio.check_metadata(asset)

    def test_metadata_validation_and_backwards_compatibility(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'thing'
            asset.mkdir(parents=True)
            metadata = {'id': 'thing', 'project': 'project', 'provenance': 'original'}
            target = asset / 'asset.json'
            def check(data):
                target.write_text(json.dumps(data))
                return studio.check_metadata(asset)
            self.assertEqual(check(metadata), metadata)
            invalid = [
                dict(metadata, id='wrong'), dict(metadata, seed=True),
                dict(metadata, parameters=[]), dict(metadata, dimensions_m=[1, 1, float('inf')]),
                dict(metadata, unit_scale_m=0), dict(metadata, export_scale=float('nan')),
                dict(metadata, fbx_embed_textures=True, fbx_path_mode='AUTO'),
                dict(metadata, fbx_axis_forward='X', fbx_axis_up='-X'),
                dict(metadata, fbx_clips=[{'name':'../bad', 'start':1, 'end':7, 'root_motion':'preserve'}]),
                dict(metadata, fbx_clips=[{'name':'idle', 'start':7, 'end':1, 'root_motion':'preserve'}]),
                dict(metadata, fbx_clips=[{'name':'walk', 'start':1, 'end':25,
                                           'root_motion':'preserve', 'priority':'SuperAction'}]),
                dict(metadata, fbx_clips=[{'name':'idle', 'start':1, 'end':7, 'root_motion':'preserve'},
                                          {'name':'idle', 'start':7, 'end':13, 'root_motion':'preserve'}]),
                dict(metadata, max_triangles=0), dict(metadata, max_vertices=True),
                dict(metadata, max_objects=0), dict(metadata, tags=['']),
                dict(metadata, lod_ratios=[0.5, 0.6]),
                dict(metadata, lod_ratios=[0.5, 0.5]),
                dict(metadata, lod_ratios=[True]),
                dict(metadata, category=7),
                dict(metadata, parts=[{'id': 'a'}, {'id': 'a'}]),
                dict(metadata, parts=[{'id': 'a', 'parent': None}]),
                dict(metadata, parts=[{'id': 'a', 'pivot': []}]),
                dict(metadata, parts=[{'id': 'a', 'pivot_validation': {'position_local': [0, 0, 0]}}]),
                dict(metadata, parts=[{'id': 'a', 'pivot': 'p', 'pivot_validation': {'axis_local': [0, 0, 0]}}]),
                dict(metadata, parts=[{'id': 'a', 'pivot': 'p', 'pivot_validation': {'position_local': [0, float('inf'), 0]}}]),
                dict(metadata, parts=[{'id': 'a', 'pivot': 'p', 'pivot_validation': {'axis_local': [1, 0, 0], 'axis_tolerance_degrees': 181}}]),
                dict(metadata, parts=[{'id': 'a', 'connection_validation': {'anchor': 'a'}}]),
                dict(metadata, parts=[{'id': 'a', 'connection_validation': {'anchor': 'a', 'target': 'b', 'position_tolerance': -1}}]),
                dict(metadata, parts=[{'id': 'a', 'connection_validation': {'anchor': 'a', 'target': 'b', 'orientation_tolerance_degrees': 181}}]),
                dict(metadata, parts=[{'id': 'a', 'parent': 'b'}, {'id': 'b', 'parent': 'a'}]),
                dict(metadata, constraints='connected_components'),
                dict(metadata, collision_exclusions=[['a']]),
                dict(metadata, collision_exclusions=[['a', 'a']]),
                dict(metadata, collision_exclusions=[['a', 'b'], ['b', 'a']]),
            ]
            for data in invalid:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    check(data)

    def test_rigid_rig_requires_motion_and_positive_motion_gate(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'rig'
            asset.mkdir(parents=True)
            target = asset / 'asset.json'
            base = self.apply_current_profile({'id': 'rig', 'project': 'project', 'target': 'roblox',
                    'rig_mode': 'rigid',
                    'roblox_joints': [{'id': 'hinge', 'class': 'WeldConstraint',
                                       'part0': 'base', 'part1': 'door'}]})
            valid_motion = {'joints': ['door'], 'frames': [1, 2],
                            'expected_rotation': 0.1,
                            'require_all_joints_move': True}
            target.write_text(json.dumps(dict(base, motion_check=valid_motion)))
            self.assertEqual(studio.check_metadata(asset)['rig_mode'], 'rigid')
            invalid = [
                base,
                dict(base, motion_check=dict(valid_motion, expected_rotation=0)),
                dict(base, motion_check=dict(valid_motion, require_all_joints_move=False)),
            ]
            for data in invalid:
                target.write_text(json.dumps(data))
                with self.subTest(data=data), self.assertRaises(ValueError):
                    studio.check_metadata(asset)

    def test_motor6d_rig_requires_glb_transform_channels_for_endpoints(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'rig'
            asset.mkdir(parents=True)
            target = asset / 'asset.json'
            base = self.apply_current_profile({'id': 'rig', 'project': 'project', 'target': 'roblox',
                    'rig_mode': 'rigid',
                    'roblox_joints': [{'id': 'hinge', 'class': 'Motor6D',
                                       'part0': 'base', 'part1': 'door',
                                       'animation_node': 'door-pivot',
                                       'attachment0': 'base-hinge',
                                       'attachment1': 'door-hinge'}],
                    'attachments': [
                        {'id': 'base-hinge', 'node': 'base', 'position_studs': [0, 0, 0],
                         'rotation_quaternion_xyzw': [0, 0, 0, 1]},
                        {'id': 'door-hinge', 'node': 'door', 'position_studs': [0, 0, 0],
                         'rotation_quaternion_xyzw': [0, 0, 0, 1]}],
                    'motion_check': {'joints': ['door-pivot'], 'frames': [1, 2],
                                     'expected_rotation': 0.1,
                                     'require_all_joints_move': True}})
            valid = dict(base, glb_required_channels=[{'node': 'door-pivot', 'path': 'rotation'}])
            target.write_text(json.dumps(valid))
            self.assertEqual(studio.check_metadata(asset)['rig_mode'], 'rigid')
            target.write_text(json.dumps(base))
            with self.assertRaisesRegex(ValueError, 'glb_required_channels'):
                studio.check_metadata(asset)
            invalid_contracts = [
                dict(base, motion_check=dict(base['motion_check'], joints=['door'])),
                dict(base, glb_required_channels=[{'node': 'door', 'path': 'rotation'}]),
                dict(base, roblox_joints=[dict(base['roblox_joints'][0], animation_node='')]),
            ]
            for data in invalid_contracts:
                target.write_text(json.dumps(data))
                with self.subTest(data=data), self.assertRaises(ValueError):
                    studio.check_metadata(asset)

    def test_roblox_joints_reject_duplicate_part_pairs(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'rig'
            asset.mkdir(parents=True)
            target = asset / 'asset.json'
            metadata = self.apply_current_profile({
                'id': 'rig', 'project': 'project', 'target': 'roblox',
                'roblox_joints': [
                    {'id': 'arm-weld', 'class': 'WeldConstraint',
                     'part0': 'torso', 'part1': 'arm'},
                    {'id': 'arm-motor', 'class': 'WeldConstraint',
                     'part0': 'arm', 'part1': 'torso'},
                ],
            })
            target.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'par de partes'):
                studio.check_metadata(asset)

    def test_motion_expectations_scale_with_asset_parameters(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'rig'
            asset.mkdir(parents=True)
            target = asset / 'asset.json'
            clip = {'name': 'walk', 'start': 1, 'end': 25, 'root_motion': 'preserve',
                    'priority': 'Movement',
                    'root_motion_node': 'root', 'root_motion_delta': [0, -0.22, 0],
                    'root_motion_delta_scale': {'parameter': 'height_studs',
                                                'reference_value': 6}}
            metadata = self.apply_current_profile({
                'id': 'rig', 'project': 'project', 'target': 'roblox',
                'parameters': {'height_studs': 8},
                'dimensions_m': [0.68, 0.31, 1.68],
                'dimensions_scale': {'parameter': 'height_studs', 'reference_value': 6},
                'fbx_clips': [clip],
                'motion_check': {'joints': ['knee'], 'frames': [1, 2], 'contacts': [{
                    'object': 'foot_contact', 'frames': [1, 2],
                    'surface_point': [0.4, -0.2, 0.3],
                    'surface_point_scale': {'parameter': 'height_studs', 'reference_value': 6},
                    'surface_normal': [0, 0, 1], 'position_tolerance': 0.01,
                    'surface_tolerance': 0.01,
                }]},
            })
            target.write_text(json.dumps(metadata))
            self.assertEqual(studio.check_metadata(asset)['fbx_clips'][0], clip)
            invalid = json.loads(json.dumps(metadata))
            invalid['motion_check']['contacts'][0]['surface_point_scale']['parameter'] = 'missing'
            target.write_text(json.dumps(invalid))
            with self.assertRaisesRegex(ValueError, 'surface_point_scale'):
                studio.check_metadata(asset)
            metadata['parameters'] = {}
            target.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'parameters.height_studs'):
                studio.check_metadata(asset)

    def test_animation_check_rejects_invalid_frames_and_tolerances(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project/assets/thing'
            asset.mkdir(parents=True)
            manifest = asset / 'asset.json'
            base = {'id': 'thing', 'project': 'project'}
            for config in (
                {'objects':['pivot'], 'start':5, 'end':5},
                {'objects':['pivot'], 'start':1, 'end':5, 'min_rotation':-1},
                {'objects':['pivot'], 'start':1, 'end':5, 'samples':102},
            ):
                manifest.write_text(json.dumps(dict(base, animation_check=config)))
                with self.subTest(config=config), self.assertRaises(ValueError):
                    studio.check_metadata(asset)

    def test_scene_graph_optional_semantics(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp) / 'project' / 'assets' / 'thing'
            asset.mkdir(parents=True)
            target = asset / 'asset.json'
            metadata = {'id': 'thing', 'project': 'project', 'parts': [
                {'id': 'body', 'role': 'root', 'strategy': 'hybrid', 'capabilities': ['mesh', 'light']},
                {'id': 'wheel', 'parent': 'body', 'pivot': 'wheel-pivot',
                 'joint': 'hinge', 'attachment': 'axle-mount',
                 'connection_validation': {'anchor': 'wheel-axle', 'target': 'chassis-axle'}}],
                'constraints': ['connected_components', 'consistent_scale']}
            target.write_text(json.dumps(metadata))
            self.assertEqual(studio.check_metadata(asset)['parts'][1]['pivot'], 'wheel-pivot')
            self.assertEqual(studio.check_metadata(asset)['parts'][0]['capabilities'], ['mesh', 'light'])
            metadata['parts'][0]['capabilities'] = ['mesh', 'mesh']
            target.write_text(json.dumps(metadata))
            with self.assertRaises(ValueError):
                studio.check_metadata(asset)

    def test_declared_dependencies_are_safe_and_must_exist(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            project = Path(temp) / 'project'
            asset = project / 'assets' / 'thing'
            asset.mkdir(parents=True)
            dependency = project / 'references' / 'surface.png'
            dependency.parent.mkdir()
            dependency.write_bytes(b'image-data')
            target = asset / 'asset.json'
            metadata = {'id': 'thing', 'project': 'project',
                        'dependencies': ['references/surface.png']}
            target.write_text(json.dumps(metadata))
            self.assertEqual(studio.check_metadata(asset)['dependencies'],
                             ['references/surface.png'])
            for invalid in ('../outside.png', '/etc/passwd', 'references\\surface.png',
                            'references/missing.png'):
                with self.subTest(invalid=invalid):
                    target.write_text(json.dumps(dict(metadata, dependencies=[invalid])))
                    with self.assertRaises(ValueError):
                        studio.check_metadata(asset)
            target.write_text(json.dumps(dict(metadata, dependencies='references/surface.png')))
            with self.assertRaisesRegex(ValueError, 'asset.schema.json'):
                studio.check_metadata(asset)

    def test_declared_dependency_content_invalidates_build_inputs(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            project = Path(temp) / 'project'
            asset = project / 'assets' / 'thing'
            asset.mkdir(parents=True)
            (asset / 'source.py').write_text('')
            dependency = project / 'references' / 'palette.bin'
            dependency.parent.mkdir()
            dependency.write_bytes(b'first')
            (asset / 'asset.json').write_text(json.dumps({
                'id': 'thing', 'project': 'project',
                'dependencies': ['references/palette.bin']}))
            studio.check_metadata(asset)
            before = studio.build_inputs(asset)
            legacy_snapshot = dict(before)
            legacy_snapshot['library/blender/unused.py'] = 'unused-module-hash'
            self.assertTrue(studio._build_inputs_match(legacy_snapshot, before))
            model = asset / 'model.blend'
            model.write_bytes(b'model')
            identity = {'path': '/fake/blender'}
            state = {'build': {'status': 'success', 'inputs': before,
                               'blender': identity,
                               'model_sha256': studio.file_hash(model)},
                     'operations': {}}
            (asset / 'pipeline-state.json').write_text(json.dumps(state))
            with mock.patch.object(studio, 'blender_identity', return_value=identity):
                self.assertEqual(studio.inspect_status(asset)['build'], 'current')
            dependency.write_bytes(b'second')
            after = studio.build_inputs(asset)
            self.assertNotEqual(before, after)
            self.assertTrue(any(key.endswith('references/palette.bin') for key in after))
            with mock.patch.object(studio, 'blender_identity', return_value=identity):
                self.assertEqual(studio.inspect_status(asset)['build'], 'stale')

    def test_glb_inspector_is_export_dependency_not_build_dependency(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            asset = root / 'projects/demo/assets/thing'
            asset.mkdir(parents=True)
            (asset / 'source.py').write_text('')
            (asset / 'asset.json').write_text('{}')
            build = root / 'tools/blender/build.py'
            build.parent.mkdir(parents=True)
            build.write_text('')
            inspector = root / 'tools/glb_inspect.py'
            inspector.write_text('version = 1')
            (root / 'schemas').mkdir()
            with mock.patch.object(studio, 'ROOT', root):
                before = studio.build_inputs(asset)
                inspector.write_text('version = 2')
                after = studio.build_inputs(asset)
            self.assertNotIn('tools/glb_inspect.py', before)
            self.assertEqual(before, after)
            self.assertIn('tools/glb_inspect.py', studio.EXPORT_TOOL_PATHS)

    def test_nested_library_module_invalidates_build_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            asset = root / 'projects/demo/assets/thing'
            asset.mkdir(parents=True)
            (asset / 'source.py').write_text('from organic import helpers\n')
            (asset / 'asset.json').write_text('{}')
            build = root / 'tools/blender/build.py'
            build.parent.mkdir(parents=True)
            build.write_text('')
            module = root / 'library/blender/organic/helpers.py'
            module.parent.mkdir(parents=True)
            module.write_text('version = 1')
            unrelated = root / 'library/blender/unrelated.py'
            unrelated.write_text('version = 1')
            (root / 'schemas').mkdir()
            with mock.patch.object(studio, 'ROOT', root):
                before = studio.build_inputs(asset)
                self.assertNotIn('library/blender/unrelated.py', before)
                module.write_text('version = 2')
                after = studio.build_inputs(asset)
            self.assertIn('library/blender/organic/helpers.py', before)
            self.assertNotEqual(before, after)
            (asset / 'pipeline-state.json').write_text(json.dumps({
                'build': {'inputs': after}}))
            module.unlink()
            with mock.patch.object(studio, 'ROOT', root):
                after_delete = studio.build_inputs(asset)
            self.assertEqual(after_delete['library/blender/organic/helpers.py'], 'missing')
            self.assertNotEqual(after, after_delete)

class SchemaContractTest(unittest.TestCase):
    def test_animation_manifest_contract_and_export_output_are_always_declared(self):
        root = path.parents[1]
        schema = json.loads((root / 'schemas/animation-manifest.schema.json').read_text())
        studio.schema_validator('animation-manifest.schema.json',
                                studio.file_hash(root / 'schemas/animation-manifest.schema.json'))
        studio.validate_schema({
            'schema_version': 1, 'asset_id': 'thing',
            'player_module': 'animation-player.luau', 'status': 'no_animations',
            'animations': [], 'limitations': ['No runtime playback is implied.']},
            'animation-manifest.schema.json', 'animation manifest')
        self.assertIn('animations', schema['properties'])
        self.assertIn('interchange_animations', schema['properties'])
        clip_schema = schema['properties']['animations']['items']
        self.assertIn('active_joints', clip_schema['properties'])
        self.assertEqual(clip_schema['properties']['active_joints']['uniqueItems'], True)
        studio.validate_schema({
            'schema_version': 1, 'asset_id': 'thing',
            'player_module': 'animation-player.luau', 'status': 'pending_studio_upload',
            'animations': [{
                'logical_id': 'animation:thing:fbx:idle:1234567890abcdef',
                'name': 'idle', 'format': 'fbx', 'file': 'animations/idle.fbx',
                'file_bytes': 1, 'file_sha256': '0' * 64, 'duration_seconds': 1.0,
                'looped': True, 'active_joints': ['neck', 'left_shoulder'],
                'priority': 'Action',
                'resource_id': None, 'status': 'pending_upload',
                'verification': {'round_trip_status': 'pass', 'binding_count': 0,
                    'verified_binding_count': 0, 'bindings': [], 'frame_range': None}}],
            'limitations': ['No runtime playback is implied.']},
            'animation-manifest.schema.json', 'animation manifest')
        studio.validate_schema({
            'schema_version': 1, 'asset_id': 'thing',
            'player_module': 'animation-player.luau', 'status': 'pending_studio_upload',
            'animations': [], 'interchange_animations': [{
                'logical_id': 'animation:thing:glb:scene:1234567890abcdef',
                'name': 'Scene', 'format': 'glb', 'file': 'model.glb',
                'duration_seconds': 1.0, 'looped': False, 'channels': 1,
                'bindings': [], 'resource_id': None,
                'status': 'pending_upload_or_studio_binding'}],
            'limitations': ['GLB is interchange, not a published clip.']},
            'animation-manifest.schema.json', 'animation manifest')
        with tempfile.TemporaryDirectory() as temp:
            outputs = studio.operation_outputs(Path(temp), 'export')
        self.assertIn('exports/animations/manifest.json', outputs)

    def test_asset_and_provenance_schemas_match_cli_contract(self):
        root = path.parents[1]
        asset_schema = json.loads((root / 'schemas/asset.schema.json').read_text())
        provenance_schema = json.loads((root / 'schemas/provenance.schema.json').read_text())
        design_schema = json.loads((root / 'schemas/design.schema.json').read_text())
        self.assertEqual(asset_schema['$schema'], 'https://json-schema.org/draft/2020-12/schema')
        self.assertEqual(asset_schema['required'], ['id', 'project'])
        self.assertIn('parts', asset_schema['properties'])
        self.assertIn('constraints', asset_schema['properties'])
        self.assertIn('oneOf', asset_schema['properties']['dimensions_m'])
        self.assertEqual(provenance_schema['properties']['schema_version']['const'], 1)
        self.assertEqual(design_schema['$schema'], 'https://json-schema.org/draft/2020-12/schema')
        self.assertEqual(set(design_schema['required']), {
            'request', 'category', 'purpose', 'dimensions_m', 'silhouette', 'components',
            'materials', 'detail_level', 'target', 'strategy',
            'functional_requirements', 'acceptance_criteria'})
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            metadata = {'provenance': {'origin': 'unspecified', 'license': None}}
            studio.write_scaffold_records(directory, metadata)
            record = json.loads((directory / 'provenance.json').read_text())
            self.assertEqual(set(provenance_schema['required']), set(record))
            studio.validate_schema(record, 'provenance.schema.json', 'provenance.json')
            record['schema_version'] = 2
            with self.assertRaisesRegex(ValueError, 'provenance.schema.json'):
                studio.validate_schema(record, 'provenance.schema.json', 'provenance.json')

class LogTest(unittest.TestCase):
    def test_repeated_operation_archives_prior_log_and_summary(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp)
            calls = []
            build_calls = []

            def fake_run(command, *args, **kwargs):
                index = len(calls)
                calls.append(index)
                if '--version' in command:
                    return studio.subprocess.CompletedProcess(
                        command, 0, stdout='Blender 5.2.2\n', stderr='')
                build_index = len(build_calls)
                build_calls.append(build_index)
                stdout = kwargs.get('stdout')
                stdout.write('first successful log\n' if build_index == 0 else 'second failed log\n')
                return studio.subprocess.CompletedProcess(command, 0 if build_index == 0 else 1)

            with mock.patch.object(studio, 'blender', return_value='/fake/blender'), \
                 mock.patch.object(studio.subprocess, 'run', side_effect=fake_run), \
                 mock.patch.object(studio.platform, 'platform', return_value='test-platform'), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(studio.run_blender(Path('build.py'), [str(asset)]), 0)
                self.assertEqual(studio.run_blender(Path('build.py'), [str(asset)]), 1)

            current = json.loads((asset / 'logs/build.json').read_text())
            self.assertEqual(current['status'], 'failed')
            self.assertIn('second failed log', (asset / 'logs/build.log').read_text())
            history = list((asset / 'logs/history').glob('build-*/build.json'))
            self.assertEqual(len(history), 1)
            archived = json.loads(history[0].read_text())
            self.assertEqual(archived['status'], 'success')
            archived_log = asset / archived['log']
            self.assertTrue(archived_log.is_file())
            self.assertIn('first successful log', archived_log.read_text())

    def test_timeout_is_recorded(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            asset = Path(temp)
            with mock.patch.object(studio, 'blender', return_value='/fake/blender'), \
                 mock.patch.object(studio.subprocess, 'run', side_effect=studio.subprocess.TimeoutExpired('blender', 180)), \
                 mock.patch.object(studio.platform, 'platform', return_value='test-platform'), \
                 contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(studio.subprocess.TimeoutExpired):
                    studio.run_blender(Path('build.py'), [str(asset)])
            record = json.loads((asset / 'logs/build.json').read_text())
            self.assertEqual(record['status'], 'timeout')
            self.assertIsNone(record['exit_code'])
            self.assertEqual(record['timeout_seconds'], 180)
            self.assertTrue((asset / record['log']).is_file())

class SearchTest(unittest.TestCase):
    def test_search_filters_and_optional_fields(self):
        entry = {'id': 'steel-frame', 'category': 'structure', 'tags': ['Industrial', 'steel'], 'approval': 'draft'}
        self.assertTrue(studio.matches(entry, category='structure', tag='industrial', query='FRAME', approval='draft'))
        self.assertFalse(studio.matches(entry, tag='wood'))
        self.assertFalse(studio.matches(entry, approval='approved'))
        self.assertFalse(studio.matches({'id': 'x', 'tags': None}, tag='steel'))
        self.assertTrue(studio.matches({'id': 'geometry', 'symbol': 'extruded_polygon'}, query='EXTRUDED_POLYGON'))
        self.assertTrue(studio.matches({'id': 'geometry', 'tags': ['polygon']}, query='polygon'))

class BenchmarkTest(unittest.TestCase):
    def test_summary_separates_runs_with_incompatible_environment(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            root = Path(temp)
            runs = root / 'benchmarks/runs'
            runs.mkdir(parents=True)
            base = {'task_id': 'prop-01', 'prompt_sha256': 'same-prompt',
                    'model': 'model-x', 'machine': 'machine-x',
                    'blender_version': 'Blender 5.2', 'repository_revision': 'rev-x',
                    'repository_worktree_sha256': 'worktree-a'}
            fixtures = [
                ('a1', 'A', 10, base), ('a2', 'A', 20, base),
                ('a3', 'A', 99, dict(base, machine='machine-y')),
                ('a4', 'A', 40, dict(base, repository_worktree_sha256='worktree-b')),
                ('b1', 'B', 30, base),
                ('b2', 'B', 88, dict(base, prompt_sha256='other-prompt')),
            ]
            for run_id, condition, elapsed, series in fixtures:
                run_dir = runs / run_id
                run_dir.mkdir()
                record = dict(series, run_id=run_id, condition=condition,
                              finished_utc='2026-01-01T00:00:00+00:00',
                              time_seconds=elapsed, technical={},
                              visual_review={'scores': {}})
                (run_dir / 'record.json').write_text(json.dumps(record))
            with mock.patch.object(studio, 'ROOT', root):
                summary = studio.benchmark_summary('prop-01')
            baseline = next(row for row in summary
                            if row['condition'] == 'A' and row['series']['machine'] == 'machine-x' and
                            row['series']['repository_worktree_sha256'] == 'worktree-a')
            shifted = next(row for row in summary
                           if row['condition'] == 'A' and row['series']['machine'] == 'machine-y')
            baseline_b = next(row for row in summary
                              if row['condition'] == 'B' and row['series']['prompt_sha256'] == 'same-prompt')
            other_prompt = next(row for row in summary
                                if row['condition'] == 'B' and row['series']['prompt_sha256'] == 'other-prompt')
            self.assertEqual(baseline['runs'], 2)
            self.assertEqual(baseline['metrics']['time_seconds']['median'], 15)
            self.assertNotEqual(baseline['series_id'], shifted['series_id'])
            self.assertNotEqual(baseline['series_id'], next(
                row['series_id'] for row in summary
                if row['condition'] == 'A' and
                row['series']['repository_worktree_sha256'] == 'worktree-b'))
            self.assertEqual(baseline['series_id'], baseline_b['series_id'])
            self.assertEqual(baseline['series_coverage'], {'A': 2, 'B': 1})
            self.assertNotEqual(baseline['series_id'], other_prompt['series_id'])
            self.assertTrue(baseline['series_eligible'])

    def test_summary_ignores_nonfinite_and_boolean_metrics(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            root = Path(temp)
            runs = root / 'benchmarks/runs'
            runs.mkdir(parents=True)
            for run_id, value in (('valid', 5.0), ('nan', float('nan')),
                                  ('infinite', float('inf')), ('boolean', True)):
                run_dir = runs / run_id
                run_dir.mkdir()
                (run_dir / 'record.json').write_text(json.dumps({
                    'run_id': run_id, 'task_id': 'prop-01', 'condition': 'C',
                    'finished_utc': '2026-01-01T00:00:00+00:00',
                    'time_seconds': value, 'visual_review': {'scores': {}},
                    'technical': {},
                }))
            with mock.patch.object(studio, 'ROOT', root):
                summary = studio.benchmark_summary('prop-01', 'C')[0]
            self.assertEqual(summary['runs'], 4)
            self.assertFalse(summary['series_eligible'])
            self.assertEqual(summary['metrics']['time_seconds'],
                             {'n': 1, 'median': 5.0, 'min': 5.0, 'max': 5.0})

    def test_condition_d_records_v2_without_fabricating_results(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'benchmarks/runs').mkdir(parents=True)
            (root / 'benchmarks/record.template.json').write_text(
                (path.parents[1] / 'benchmarks/record.template.json').read_text())
            prompt = root / 'prompt.txt'
            prompt.write_text('Create an articulated entity')
            with mock.patch.object(studio, 'ROOT', root), \
                 mock.patch.object(studio, 'blender', return_value='/fake/blender'), \
                 mock.patch.object(studio, 'benchmark_blender_version', return_value='Blender test'), \
                 mock.patch.object(studio, 'benchmark_revision', return_value=None):
                result = studio.benchmark_start('spider', 'D', prompt, 'model')
                record = json.loads((root / result['record']).read_text())
                self.assertEqual(record['condition'], 'D')
                self.assertEqual(studio.benchmark_summary('spider', 'D'), [])

    def test_start_finish_collects_only_measured_data(self):
        with tempfile.TemporaryDirectory(dir=path.parents[1]) as temp:
            root = Path(temp)
            (root / 'benchmarks').mkdir()
            (root / 'benchmarks/runs').mkdir()
            (root / 'benchmarks/record.template.json').write_text(
                (path.parents[1] / 'benchmarks/record.template.json').read_text())
            (root / 'tools/blender').mkdir(parents=True)
            (root / 'tools/blender/build.py').write_text('# test')
            (root / 'tools/blender/pipeline.py').write_text('# test pipeline')
            (root / 'library/blender').mkdir(parents=True)
            prompt = root / 'prompt.txt'
            prompt.write_text('Build a small reusable prop.')
            blender = root / 'blender'
            blender.write_text('')
            with mock.patch.object(studio, 'ROOT', root), \
                 mock.patch.object(studio, 'blender', return_value=str(blender)), \
                 mock.patch.object(studio, 'benchmark_blender_version', return_value='Blender test'), \
                 mock.patch.object(studio, 'benchmark_revision', return_value=None):
                started = studio.benchmark_start('prop-01', 'D', prompt, 'local-model')
                asset = root / 'projects/bench/assets/prop'
                asset.mkdir(parents=True)
                (asset / 'source.py').write_text('pass\n')
                (asset / 'model.blend').write_bytes(b'blend')
                design = root / 'projects/bench/designs/cabinet.json'
                design.parent.mkdir(parents=True)
                design.write_text('{"dimensions_m":[2,2,2]}')
                metadata = {'id': 'prop', 'project': 'bench', 'dimensions_m': None,
                            'design_dimensions_m': [2, 2, 2],
                            'dependencies': ['designs/cabinet.json']}
                (asset / 'asset.json').write_text(json.dumps(metadata))
                (asset / 'validation.json').write_text(json.dumps({
                    'status': 'pass', 'dimensions': [2, 2, 2], 'vertices': 8,
                    'triangles': 12, 'objects': 1, 'errors': [], 'warnings': []}))
                for relative in studio.OUTPUTS['validate'] + studio.OUTPUTS['render'] + studio.OUTPUTS['export']:
                    if relative == 'validation.json':
                        continue
                    output = asset / relative
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(b'output')
                pipeline_hash = studio.file_hash(root / 'tools/blender/pipeline.py')
                state = {'build': {'status': 'success', 'inputs': studio.build_inputs(asset),
                                   'blender': studio.blender_identity(),
                                   'model_sha256': studio.file_hash(asset / 'model.blend')},
                         'operations': {}}
                for operation, outputs in studio.OUTPUTS.items():
                    state['operations'][operation] = {
                        'status': 'success', 'model_sha256': state['build']['model_sha256'],
                        'pipeline_sha256': pipeline_hash,
                        'outputs': {relative: studio.file_hash(asset / relative) for relative in outputs}}
                (asset / 'pipeline-state.json').write_text(json.dumps(state))
                (asset / 'logs').mkdir()
                benchmark_started = json.loads((root / started['record']).read_text())['started_utc']
                for operation, duration in (('build', 0.1), ('validate', 0.2), ('render', 0.3), ('export', 0.4)):
                    (asset / 'logs' / (operation + '.json')).write_text(json.dumps({
                        'started_utc': benchmark_started, 'duration_seconds': duration}))
                record = studio.benchmark_finish(started['run_id'], 'bench', 'prop',
                                                 iterations=2, human_interventions=1,
                                                 visual_reviewed=True)
            self.assertEqual(record['prompt_sha256'], studio.file_hash(prompt))
            self.assertEqual(record['time_seconds'] >= 0, True)
            self.assertAlmostEqual(record['pipeline_seconds'], 1.0)
            self.assertTrue(record['technical']['accepted'])
            self.assertEqual(record['technical']['dimensions_target_met'], True)
            self.assertEqual(record['technical']['pipeline_status']['build'], 'current')
            self.assertEqual(record['iteration_count'], 2)
            self.assertEqual(record['tokens_in'], None)
            self.assertEqual(record['tokens_out'], None)
            self.assertTrue(record['artifact_sha256'])
            self.assertIn('projects/bench/designs/cabinet.json', record['artifact_paths'])
            self.assertIn('projects/bench/assets/prop/renders/thumbnail.png', record['artifact_paths'])
            self.assertIn('projects/bench/assets/prop/logs/build.json', record['artifact_paths'])
            self.assertTrue(record['visual_review']['available'])
            self.assertIsNone(record['visual_review']['reviewers_blinded'])
            second = json.loads(json.dumps(record))
            second['run_id'] = started['run_id'] + '-repeat'
            second['time_seconds'] = 12.0
            second['tokens_in'] = 200
            second['technical']['accepted'] = False
            second['visual_review']['scores']['recognition_silhouette'] = [4, 5]
            second_dir = root / 'benchmarks/runs' / second['run_id']
            second_dir.mkdir()
            (second_dir / 'record.json').write_text(json.dumps(second))
            with mock.patch.object(studio, 'ROOT', root):
                summary = studio.benchmark_summary('prop-01', 'D')[0]
            self.assertEqual(summary['runs'], 2)
            self.assertEqual(summary['technical_acceptance'], {'n': 2, 'accepted': 1, 'rate': 0.5})
            self.assertEqual(summary['metrics']['tokens_in'], {'n': 1, 'median': 200, 'min': 200, 'max': 200})
            self.assertEqual(summary['visual_scores']['recognition_silhouette']['median'], 4.5)

if __name__ == '__main__':
    unittest.main()
