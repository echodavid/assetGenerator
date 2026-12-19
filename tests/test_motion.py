"""Focused contracts for the Blender-independent V4 MotionSpec compiler."""
import importlib.util
import json
import math
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


motion = load_module('motion_v4', 'library/blender/motion.py')
mechanism = load_module('roblox_mechanism_v4', 'library/blender/roblox_mechanism.py')
destruction = load_module('roblox_destruction_v4', 'library/blender/roblox_destruction.py')


class MotionSpecTest(unittest.TestCase):
    def test_physical_release_accepts_bounded_velocity_impulses(self):
        spec = {'fragments': [{'path': ['roof'], 'impulse': [1.0, -2.0, 0.5]}]}
        self.assertEqual(destruction.validate_physical_release_spec(spec, ['roof']), spec)
        for impulse in ([101, 0, 0], [float('nan'), 0, 0], [True, 0, 0], [0, 1]):
            with self.subTest(impulse=impulse):
                invalid = {'fragments': [{'path': ['roof'], 'impulse': impulse}]}
                with self.assertRaisesRegex(ValueError, 'impulse'):
                    destruction.validate_physical_release_spec(invalid, ['roof'])

    def test_retime_rigid_gait_preserves_authored_contact_intent(self):
        spec = {'version': 1, 'period_frames': 24, 'samples_per_cycle': 12,
                'duty_factor': .62, 'stride': (0, -.22, 0), 'lift_height': .12,
                'limbs': [{'role': 'left', 'phase': 0}, {'role': 'right', 'phase': .5}]}
        result = motion.retime_rigid_gait(spec, 4 / 3)
        self.assertEqual(result['period_frames'], 18)
        self.assertEqual(result['samples_per_cycle'], 9)
        self.assertEqual(result['stride'], spec['stride'])
        self.assertEqual(result['duty_factor'], spec['duty_factor'])
        self.assertEqual([x['phase'] for x in result['limbs']], [0, .5])
        self.assertEqual(spec['period_frames'], 24)
        self.assertEqual(spec['samples_per_cycle'], 12)
        self.assertIsNot(result, spec)

    def test_retime_rigid_gait_validates_speed_period_and_sample_count(self):
        spec = {'version': 1, 'period_frames': 24, 'samples_per_cycle': 8}
        with self.assertRaisesRegex(ValueError, 'speed_scale'):
            motion.retime_rigid_gait(spec, 0)
        with self.assertRaisesRegex(ValueError, 'period_frames'):
            motion.retime_rigid_gait(spec, 100)
        with self.assertRaisesRegex(ValueError, 'samples_per_cycle'):
            motion.retime_rigid_gait(dict(spec, samples_per_cycle=True), 1)

    def test_smooth_transition_group_bakes_synchronized_opposed_sliders(self):
        spec = {
            'version': 1, 'asset': 'paired-sliding-doors',
            'bindings': {'left': 'left-slider', 'right': 'right-slider'},
            'axes': {'left': 'x', 'right': 'x'},
            'preview_bindings': {'left': 'left-door', 'right': 'right-door'},
            'clips': [{'id': 'open', 'duration_s': 2.0, 'loop': False, 'backend': 'blender_fbx',
                'tracks': [{'targets': ['left', 'right'], 'type': 'joint_displacement',
                    'value_scales': [1.0, -1.0],
                    'generator': {'type': 'transition', 'start_value': 0.0,
                                  'end_value': 2.5, 'easing': 'smoothstep', 'samples': 5}}]}],
        }
        compiled = motion.compile_motion(spec)['clips']['open']['tracks']
        tracks = {track['target']: track for track in compiled}
        self.assertEqual(tracks['left']['keys'], [(0.0, 0.0), (0.5, 0.390625),
            (1.0, 1.25), (1.5, 2.109375), (2.0, 2.5)])
        self.assertEqual(tracks['right']['keys'][0][1], 0.0)
        self.assertEqual(tracks['right']['keys'][-1][1], -2.5)
        self.assertEqual(motion.compile_mechanism(spec, spec['axes'])['clips'], {})
        preview = motion.compile_blender_preview(spec)['clips'][0]['tracks']
        self.assertEqual(len(preview), 2)

    def test_transition_rejects_loop_and_invalid_easing_or_group_values(self):
        spec = {'version': 1, 'asset': 'door', 'bindings': {'a': 'a', 'b': 'b'},
            'clips': [{'id': 'open', 'duration_s': 1.0, 'loop': False, 'tracks': [
                {'target': 'a', 'type': 'joint_angle', 'generator': {
                    'type': 'transition', 'start_value': 0, 'end_value': 1}}]}]}
        looped = dict(spec['clips'][0], loop=True)
        with self.assertRaisesRegex(ValueError, 'one-shot'):
            motion.compile_motion(dict(spec, clips=[looped]))
        bad_easing = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
            generator={'type': 'transition', 'start_value': 0, 'end_value': 1, 'easing': 'bounce'})])
        with self.assertRaisesRegex(ValueError, 'easing'):
            motion.compile_motion(dict(spec, clips=[bad_easing]))
        group = {'targets': ['a', 'b'], 'type': 'joint_angle', 'value_scales': [1],
            'generator': {'type': 'transition', 'start_value': 0, 'end_value': 1}}
        with self.assertRaisesRegex(ValueError, 'one finite number per target'):
            motion.compile_motion(dict(spec, clips=[dict(spec['clips'][0], tracks=[group])]))

    def test_transition_profile_reaches_runtime_mechanism_as_sampled_one_shot_curve(self):
        spec = {'version': 1, 'asset': 'paired-door',
            'bindings': {'left': 'left-motor', 'right': 'right-motor'},
            'axes': {'left': 'x', 'right': 'x'},
            'clips': [{'id': 'open', 'duration_s': 1.0, 'loop': False,
                'tracks': [{'targets': ['left', 'right'], 'type': 'joint_displacement',
                    'value_scales': [1, -1],
                    'generator': {'type': 'transition', 'start_value': 0,
                                  'end_value': 1.5, 'easing': 'smoothstep', 'samples': 5}}]}]}
        runtime = motion.compile_mechanism(spec, spec['axes'])['clips']['open']['targets']
        self.assertEqual(runtime['left']['interpolation'], 'linear')
        self.assertEqual(runtime['left']['keys'], [(0.0, 0.0), (0.25, 0.234375),
            (0.5, 0.75), (0.75, 1.265625), (1.0, 1.5)])
        self.assertEqual(runtime['right']['keys'][-1][1], -1.5)
        with tempfile.TemporaryDirectory() as temp:
            runtime_path = Path(temp) / 'motion-runtime.luau'
            mechanism.generate_mechanism_runtime(runtime_path)
            source = runtime_path.read_text()
        self.assertIn('one-shot curve requires linear multi-key data', source)
        self.assertIn('elseif type(finish) == "table" then', source)
        self.assertIn('local authoredDelta = authoredEnd - authoredStart', source)
        self.assertIn('local progress = math.abs(authoredDelta) <= 1e-8 and 0 or', source)
        self.assertIn('value = entry + (authoredEnd - entry) * progress * transitionAlpha', source)

    def test_trapezoid_profile_has_constant_speed_cruise_and_exact_endpoints(self):
        spec = {'version': 1, 'asset': 'lift', 'bindings': {'car': 'car-motor'},
            'axes': {'car': 'x'},
            'clips': [{'id': 'raise', 'duration_s': 4.0, 'loop': False,
                'tracks': [{'target': 'car', 'type': 'joint_displacement',
                    'generator': {'type': 'transition', 'start_value': 0, 'end_value': 8,
                                  'easing': 'trapezoid', 'accel_fraction': 0.25,
                                  'samples': 9}}]}]}
        keys = motion.compile_motion(spec)['clips']['raise']['tracks'][0]['keys']
        self.assertEqual(keys[0], (0.0, 0.0))
        self.assertEqual(keys[-1], (4.0, 8.0))
        # At t=1 and t=3 the normalized velocity reaches/leaves the cruise;
        # the central interval advances linearly at constant speed.
        self.assertAlmostEqual(keys[2][1], 1.3333333333333333)
        self.assertAlmostEqual(keys[4][1] - keys[3][1], keys[3][1] - keys[2][1])
        self.assertAlmostEqual(keys[5][1] - keys[4][1], keys[4][1] - keys[3][1])
        self.assertAlmostEqual(keys[6][1], 6.666666666666667)
        runtime = motion.compile_mechanism(spec, spec['axes'])['clips']['raise']['targets']['car']
        self.assertEqual(runtime['interpolation'], 'linear')
        invalid = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
            generator={'type': 'transition', 'start_value': 0, 'end_value': 1,
                       'easing': 'trapezoid', 'accel_fraction': 0})])
        with self.assertRaisesRegex(ValueError, 'accel_fraction'):
            motion.compile_motion(dict(spec, clips=[invalid]))

    def test_sine_intent_expands_to_runtime_and_blender_channels(self):
        spec = {
            'version': 1, 'asset': 'floating-orb', 'fps': 24,
            'bindings': {'root': 'orb-root', 'sway': 'orb-hinge'},
            'axes': {'sway': 'z'},
            'preview_bindings': {'root': 'orb', 'sway': 'sway-pivot'},
            'clips': [{'id': 'float', 'duration_s': 2.0, 'loop': True,
                'root_motion': 'runtime', 'tracks': [
                    {'target': 'root', 'type': 'root_translation',
                     'generator': {'type': 'sine', 'amplitude': [0, 0, 0.22],
                                   'cycles': 1, 'samples': 5}},
                    {'target': 'sway', 'type': 'joint_angle',
                     'generator': {'type': 'sine', 'amplitude': 0.4,
                                   'cycles': 2, 'phase_rad': 1.5707963267948966,
                                   'samples': 9}},
                ]}],
        }
        compiled = motion.compile_motion(spec)
        root, sway = compiled['clips']['float']['tracks']
        self.assertEqual(len(root['keys']), 5)
        self.assertEqual(root['keys'][1][1], (0.0, 0.0, 0.22))
        self.assertEqual(root['keys'][-1][1], root['keys'][0][1])
        self.assertAlmostEqual(sway['keys'][0][1], 0.4)
        self.assertAlmostEqual(sway['keys'][2][1], -0.4, places=12)
        runtime = motion.compile_mechanism(spec, spec['axes'])
        self.assertIn('translation', runtime['clips']['float']['roots']['root'])
        self.assertIn('sway', runtime['clips']['float']['targets'])
        preview = motion.compile_blender_preview(spec)
        self.assertEqual(len(preview['clips'][0]['tracks'][0]['keys']), 5)

    def test_procedural_target_group_expands_ordered_phase_and_amplitude_offsets(self):
        spec = {
            'version': 1, 'asset': 'paired-tentacles',
            'bindings': {'left': 'left-motor', 'right': 'right-motor'},
            'axes': {'left': 'z', 'right': 'z'},
            'preview_bindings': {'left': 'left-pivot', 'right': 'right-pivot'},
            'clips': [{'id': 'pulse', 'duration_s': 1.0, 'loop': True,
                'tracks': [{'targets': ['left', 'right'], 'type': 'joint_angle',
                    'phase_offsets_rad': [0, 1.5707963267948966],
                    'amplitude_scales': [1, 2],
                    'generator': {'type': 'sine', 'amplitude': 0.25,
                                  'cycles': 1, 'samples': 5}}]}],
        }
        compiled = motion.compile_motion(spec)
        tracks = {track['target']: track for track in compiled['clips']['pulse']['tracks']}
        self.assertEqual(set(tracks), {'left', 'right'})
        self.assertAlmostEqual(tracks['left']['keys'][0][1], 0.0)
        self.assertAlmostEqual(tracks['right']['keys'][0][1], 0.5)
        runtime = motion.compile_mechanism(spec, spec['axes'])
        self.assertEqual(set(runtime['clips']['pulse']['targets']), {'left', 'right'})
        self.assertEqual(len(motion.compile_blender_preview(spec)['clips'][0]['tracks']), 2)
        duplicate = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
                                                       targets=['left', 'left'])])
        with self.assertRaisesRegex(ValueError, 'unique list'):
            motion.compile_motion(dict(spec, clips=[duplicate]))
        mismatched = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
                                                         phase_offsets_rad=[0])])
        with self.assertRaisesRegex(ValueError, 'one finite number per target'):
            motion.compile_motion(dict(spec, clips=[mismatched]))

    def test_constant_velocity_group_bakes_explicit_gear_ratio(self):
        spec = {
            'version': 1, 'asset': 'gear-pair',
            'bindings': {'pinion': 'pinion-motor', 'gear': 'gear-motor'},
            'axes': {'pinion': 'z', 'gear': 'z'},
            'preview_bindings': {'pinion': 'pinion-pivot', 'gear': 'gear-pivot'},
            'clips': [{'id': 'engage', 'duration_s': 4.0, 'loop': True,
                'tracks': [{'targets': ['pinion', 'gear'], 'type': 'joint_angle',
                    'phase_offsets_rad': [0.0, 3.141592653589793],
                    'speed_scales': [1.0, -0.5],
                    'generator': {'type': 'constant_velocity', 'speed_rad_s': 3.141592653589793}}]}],
        }
        compiled = motion.compile_motion(spec)['clips']['engage']['tracks']
        tracks = {track['target']: track for track in compiled}
        self.assertAlmostEqual(tracks['pinion']['keys'][-1][1] - tracks['pinion']['keys'][0][1],
                               4.0 * 3.141592653589793)
        self.assertAlmostEqual(tracks['gear']['keys'][-1][1] - tracks['gear']['keys'][0][1],
                               -2.0 * 3.141592653589793)
        runtime = motion.compile_mechanism(spec, spec['axes'])['clips']['engage']['targets']
        self.assertEqual(set(runtime), {'pinion', 'gear'})
        preview = motion.compile_blender_preview(spec)['clips'][0]
        self.assertEqual(len(preview['tracks']), 2)
        invalid = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
            speed_scales=[1.0, -0.25])])
        with self.assertRaisesRegex(ValueError, 'integer number of full turns'):
            motion.compile_motion(dict(spec, clips=[invalid]))
        stopped = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
            speed_scales=[1.0, 0.0])])
        with self.assertRaisesRegex(ValueError, 'speed_scales values must be nonzero'):
            motion.compile_motion(dict(spec, clips=[stopped]))

    def test_sine_generator_rejects_discontinuous_or_invalid_sampling(self):
        def make(loop=True, cycles=1, samples=5, amplitude=0.2):
            return {'version': 1, 'asset': 'test', 'bindings': {'root': 'root'},
                    'clips': [{'id': 'cycle', 'duration_s': 1, 'loop': loop,
                        'tracks': [{'target': 'root', 'type': 'root_yaw',
                            'generator': {'type': 'sine', 'amplitude': amplitude,
                                          'cycles': cycles, 'samples': samples}}]}]}
        with self.assertRaisesRegex(ValueError, 'integer number of cycles'):
            motion.compile_motion(make(cycles=1.5, samples=7))
        with self.assertRaisesRegex(ValueError, 'Nyquist bound'):
            motion.compile_motion(make(samples=4))
        with self.assertRaisesRegex(ValueError, 'finite'):
            motion.compile_motion(make(amplitude=float('inf')))

    def test_damped_oscillator_bakes_one_shot_joints_for_preview_and_runtime(self):
        spec = {
            'version': 1, 'asset': 'jellyfish', 'axes': {'tentacle': 'z'},
            'bindings': {'tentacle': 'tentacle-motor'},
            'preview_bindings': {'tentacle': 'tentacle-pivot'},
            'clips': [{'id': 'settle', 'duration_s': 1.5, 'loop': False,
                'backend': 'blender_fbx',
                'tracks': [{'target': 'tentacle', 'type': 'joint_angle',
                    'generator': {'type': 'damped_oscillator', 'amplitude': 0.3,
                                  'frequency_hz': 3, 'damping_ratio': 0.5,
                                  'phase_rad': 1.5707963267948966}}]}],
        }
        compiled = motion.compile_motion(spec)
        keys = compiled['clips']['settle']['tracks'][0]['keys']
        self.assertGreater(len(keys), 20)
        self.assertAlmostEqual(keys[0][1], 0.3)
        self.assertLess(abs(keys[-1][1]), 0.001)
        runtime = motion.compile_mechanism(spec, spec['axes'])
        self.assertEqual(runtime['clips'], {})
        preview = motion.compile_blender_preview(spec)['clips'][0]
        self.assertTrue(preview['export_fbx'])
        self.assertEqual(preview['backend'], 'blender_fbx')
        looped = dict(spec['clips'][0], loop=True, backend='roblox_mechanism')
        with self.assertRaisesRegex(ValueError, 'one-shot'):
            motion.compile_motion(dict(spec, clips=[looped]))

    def test_coherent_noise_is_seeded_bounded_and_seamless_for_loops(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / 'schemas' / 'motion.schema.json').read_text())
        Draft202012Validator.check_schema(schema)
        spec = {'version': 1, 'asset': 'flexible-prop',
            'bindings': {'left': 'left-motor', 'right': 'right-motor'},
            'axes': {'left': 'z', 'right': 'z'},
            'preview_bindings': {'left': 'left-pivot', 'right': 'right-pivot'},
            'clips': [{'id': 'wave', 'duration_s': 2.0, 'loop': True,
                'tracks': [{'targets': ['left', 'right'], 'type': 'joint_angle',
                    'amplitude_scales': [1.0, -1.0],
                    'seed_offsets': [0, 0],
                    'generator': {'type': 'coherent_noise', 'amplitude': 0.4,
                                  'frequency_hz': 2.0, 'seed': 31, 'samples': 33}}]}]}
        first = motion.compile_motion(spec)['clips']['wave']['tracks']
        repeated = motion.compile_motion(spec)['clips']['wave']['tracks']
        self.assertEqual(first, repeated)
        tracks = {track['target']: track for track in first}
        left, right = tracks['left']['keys'], tracks['right']['keys']
        self.assertEqual(left[0][1], left[-1][1])
        self.assertTrue(all(abs(value) <= 0.4 for _, value in left))
        self.assertEqual([value for _, value in left], [-value for _, value in right])
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(spec)), [])
        runtime = motion.compile_mechanism(spec, spec['axes'])['clips']['wave']
        self.assertEqual(len(runtime['targets']), 2)
        preview = motion.compile_blender_preview(spec)['clips'][0]
        self.assertEqual(len(preview['tracks']), 2)
        decorrelated = dict(spec)
        decorrelated_clip = dict(spec['clips'][0])
        decorrelated_track = dict(spec['clips'][0]['tracks'][0], seed_offsets=[0, 1])
        decorrelated_clip['tracks'] = [decorrelated_track]
        decorrelated['clips'] = [decorrelated_clip]
        separate_tracks = motion.compile_motion(decorrelated)['clips']['wave']['tracks']
        separate = {track['target']: track['keys'] for track in separate_tracks}
        self.assertNotEqual([value for _, value in separate['left']],
                            [-value for _, value in separate['right']])
        changed_seed = dict(spec)
        changed_clip = dict(spec['clips'][0])
        changed_track = dict(spec['clips'][0]['tracks'][0])
        changed_track['generator'] = dict(changed_track['generator'], seed=32)
        changed_clip['tracks'] = [changed_track]
        changed_seed['clips'] = [changed_clip]
        other = motion.compile_motion(changed_seed)['clips']['wave']['tracks'][0]['keys']
        self.assertNotEqual(left, other)
        bad_cycle = dict(spec['clips'][0], duration_s=1.25)
        with self.assertRaisesRegex(ValueError, 'integer number of lattice cycles'):
            motion.compile_motion(dict(spec, clips=[bad_cycle]))
        bad_seed = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
            generator=dict(spec['clips'][0]['tracks'][0]['generator'], seed=True))])
        with self.assertRaisesRegex(ValueError, 'signed 32-bit integer'):
            motion.compile_motion(dict(spec, clips=[bad_seed]))
        self.assertTrue(list(Draft202012Validator(schema).iter_errors(
            dict(spec, clips=[bad_seed]))))
        bad_offsets = dict(spec['clips'][0], tracks=[dict(spec['clips'][0]['tracks'][0],
            generator={'type': 'sine', 'amplitude': 0.4, 'cycles': 2})])
        with self.assertRaisesRegex(ValueError, 'requires a coherent_noise target group'):
            motion.compile_motion(dict(spec, clips=[bad_offsets]))

    def test_path_follow_expands_adaptively_into_runtime_root_channels(self):
        spec = {
            'version': 1, 'asset': 'mine-cart',
            'bindings': {'cart': 'cart-root'},
            'clips': [{'id': 'roll-in', 'duration_s': 2.0,
                'root_motion': 'runtime', 'tracks': [{
                    'target': 'cart', 'type': 'path_follow',
                    'points': [[0, 0, 0], [1, 0, 0], [1, 2, 0], [3, 2, 0]],
                    'spatial_tolerance': 0.005,
                }]}],
        }
        compiled = motion.compile_motion(spec)
        tracks = compiled['clips']['roll-in']['tracks']
        self.assertEqual({track['type'] for track in tracks},
                         {'root_translation', 'root_yaw'})
        translation = next(track for track in tracks if track['type'] == 'root_translation')
        yaw = next(track for track in tracks if track['type'] == 'root_yaw')
        self.assertGreater(len(translation['keys']), 4)
        self.assertEqual(translation['keys'][0][0], 0.0)
        self.assertEqual(translation['keys'][-1][0], 2.0)
        self.assertEqual(translation['keys'][0][1], (0.0, 0.0, 0.0))
        self.assertEqual(translation['keys'][-1][1], (3.0, 2.0, 0.0))
        self.assertTrue(any(abs(value) > 0.2 for _, value in yaw['keys']))
        runtime = motion.compile_mechanism(spec)
        self.assertEqual(set(runtime['clips']['roll-in']['roots']['cart']),
                         {'translation', 'yaw'})
        cart_path = motion.compile_path_follow(
            [[0, 0, 0], [0, 1, 0], [0, 2, 0]], 1.0, forward_axis='+Y')
        self.assertTrue(all(abs(yaw) < 1e-9 for _, yaw in cart_path['yaw_keys']))

    def test_path_follow_is_visible_in_blender_preview_and_rejects_bad_path_budget(self):
        spec = {
            'version': 1, 'asset': 'lift', 'bindings': {'root': 'lift-root'},
            'preview_bindings': {'root': 'lift_model'}, 'fps': 24,
            'clips': [{'id': 'rise', 'duration_s': 1.0,
                'root_motion': 'runtime', 'tracks': [{
                    'target': 'root', 'type': 'path_follow',
                    'points': [[0, 0, 0], [0, 0, 2]],
                }]}],
        }
        compiled = motion.compile_motion(spec)
        self.assertEqual(len(compiled['clips']['rise']['tracks']), 2)
        preview = motion.compile_blender_preview(spec)
        self.assertEqual({track['type'] for track in preview['clips'][0]['tracks']},
                         {'root_translation', 'root_yaw'})
        with self.assertRaisesRegex(ValueError, 'max_keys'):
            motion.compile_path_follow([[0, 0, 0], [1, 0, 0], [1, 1, 0]],
                                       1.0, spatial_tolerance=1e-9, max_keys=3)
        with self.assertRaisesRegex(ValueError, 'endpoints'):
            motion.compile_path_follow([[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                                       1.0, loop=True)

    def test_path_follow_adapts_to_tangent_error_as_well_as_position(self):
        points = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]
        loose = motion.compile_path_follow(points, 2.0, spatial_tolerance=10,
                                           angular_tolerance=math.pi)
        tight = motion.compile_path_follow(points, 2.0, spatial_tolerance=10,
                                           angular_tolerance=0.03)
        self.assertGreater(tight['sample_count'], loose['sample_count'])
        spec = {'version': 1, 'asset': 'cart', 'bindings': {'root': 'cart-root'},
            'clips': [{'id': 'curve', 'duration_s': 2.0, 'root_motion': 'runtime',
                'tracks': [{'target': 'root', 'type': 'path_follow', 'points': points,
                            'spatial_tolerance': 10, 'angular_tolerance': 0.03}]}]}
        tracks = motion.compile_motion(spec)['clips']['curve']['tracks']
        translation = next(track for track in tracks if track['type'] == 'root_translation')
        yaw = next(track for track in tracks if track['type'] == 'root_yaw')
        self.assertEqual(len(translation['keys']), len(yaw['keys']))
        with self.assertRaisesRegex(ValueError, 'angular_tolerance'):
            motion.compile_path_follow(points, 2.0, angular_tolerance=0)

    def test_path_follow_speed_profiles_accelerate_and_keep_timeline_events_fixed(self):
        points = [[0, 0, 0], [0, 2, 0], [0, 10, 0]]
        constant = motion.compile_path_follow(points, 2.0)
        smooth = motion.compile_path_follow(points, 2.0, speed_profile='smoothstep')
        trapezoid = motion.compile_path_follow(points, 2.0,
                                               speed_profile='trapezoid',
                                               accel_fraction=0.2)
        def time_at_waypoint(path, point):
            return next(time_s for time_s, position in path['translation_keys']
                        if all(abs(a - b) < 1e-9 for a, b in zip(position, point)))
        constant_mid = time_at_waypoint(constant, [0, 2, 0])
        smooth_mid = time_at_waypoint(smooth, [0, 2, 0])
        trapezoid_mid = time_at_waypoint(trapezoid, [0, 2, 0])
        self.assertAlmostEqual(constant_mid, 0.4, places=6)
        self.assertGreater(smooth_mid, constant_mid)
        self.assertGreater(trapezoid_mid, constant_mid)
        self.assertAlmostEqual(trapezoid_mid, 0.52, places=6)
        self.assertEqual(smooth['translation_keys'][0][0], 0.0)
        self.assertEqual(smooth['translation_keys'][-1][0], 2.0)
        def segment_speed(keys, index):
            left_t, left_p = keys[index]
            right_t, right_p = keys[index + 1]
            distance = math.sqrt(sum((b - a) ** 2 for a, b in zip(left_p, right_p)))
            return distance / (right_t - left_t)
        cruise_index = next(index for index in range(len(trapezoid['translation_keys']) - 1)
                            if trapezoid['translation_keys'][index][0] <= 1.0 <=
                            trapezoid['translation_keys'][index + 1][0])
        self.assertLess(segment_speed(trapezoid['translation_keys'], 0),
                        segment_speed(trapezoid['translation_keys'], cruise_index) * 0.25)
        self.assertLess(segment_speed(trapezoid['translation_keys'], -2),
                        segment_speed(trapezoid['translation_keys'], cruise_index) * 0.25)
        def expected_trapezoid_distance(time_fraction, accel=.2):
            if time_fraction < accel:
                return 0.5 * time_fraction ** 2 / (accel * (1 - accel))
            if time_fraction <= 1 - accel:
                return (time_fraction - 0.5 * accel) / (1 - accel)
            return 1 - 0.5 * (1 - time_fraction) ** 2 / (accel * (1 - accel))
        def runtime_y(time_s):
            keys = trapezoid['translation_keys']
            for (left_t, left_p), (right_t, right_p) in zip(keys, keys[1:]):
                if time_s <= right_t:
                    alpha = (time_s - left_t) / (right_t - left_t)
                    return left_p[1] + (right_p[1] - left_p[1]) * alpha
            return keys[-1][1][1]
        max_profile_error = max(abs(runtime_y(step / 100 * 2) -
                                    10 * expected_trapezoid_distance(step / 100))
                                for step in range(101))
        self.assertLessEqual(max_profile_error, 0.021)
        spec = {'version': 1, 'asset': 'cart', 'bindings': {'root': 'cart-root'},
            'clips': [{'id': 'drive', 'duration_s': 2.0, 'root_motion': 'runtime',
                'tracks': [{'target': 'root', 'type': 'path_follow', 'points': points,
                            'speed_profile': 'trapezoid', 'accel_fraction': 0.2}],
                'events': [{'id': 'arrival', 'time_s': 1.8,
                            'type': 'state', 'value': 'arrived'}]}]}
        compiled = motion.compile_motion(spec)['clips']['drive']
        self.assertEqual(compiled['events'][0]['time_s'], 1.8)
        self.assertEqual(compiled['duration_s'], 2.0)
        with self.assertRaisesRegex(ValueError, 'accel_fraction requires'):
            motion.compile_motion({'version': 1, 'asset': 'cart',
                'bindings': {'root': 'cart-root'}, 'clips': [{
                    'id': 'drive', 'duration_s': 2.0, 'root_motion': 'runtime',
                    'tracks': [{'target': 'root', 'type': 'path_follow',
                                'points': points, 'accel_fraction': 0.3}]}]})

    def test_root_yaw_composes_with_root_translation_and_previews_on_blender_z(self):
        spec = {
            'version': 1, 'asset': 'turning-platform',
            'bindings': {'root': 'root-part'},
            'preview_bindings': {'root': 'rig_root'}, 'fps': 24,
            'clips': [{'id': 'turn', 'duration_s': 1.0, 'root_motion': 'runtime',
                'tracks': [
                    {'target': 'root', 'type': 'root_translation',
                     'keys': [[0, [0, 0, 0]], [1, [0, 0, 0]]]},
                    {'target': 'root', 'type': 'root_yaw',
                     'keys': [[0, 0.0], [1, 3.141592653589793]]},
                ]}],
        }
        compiled = motion.compile_motion(spec)
        self.assertAlmostEqual(
            motion.evaluate_clip(compiled, 'turn', 0.5)[('root', 'root_yaw')],
            3.141592653589793 / 2)
        runtime = motion.compile_mechanism(spec)
        self.assertEqual(runtime['clips']['turn']['roots']['root'].keys(),
                         {'translation', 'yaw'})
        bindings = mechanism.mechanism_clip_bindings(runtime, runtime['clips']['turn'])
        self.assertEqual(bindings, [{'target': 'root', 'channel': 'root', 'id': 'root-part',
                                     'type': 'root_transform',
                                     'channels': ['translation', 'yaw']}])
        preview = motion.compile_blender_preview(spec)
        self.assertFalse(preview['clips'][0]['export_fbx'])
        yaw_track = next(track for track in preview['clips'][0]['tracks']
                         if track['type'] == 'root_yaw')
        self.assertEqual(yaw_track['axis'], 'z')
        self.assertEqual(yaw_track['object'], 'rig_root')
        loop_spec = {
            'version': 1, 'asset': 'turning-platform',
            'bindings': {'root': 'root-part'},
            'clips': [{'id': 'orbit', 'duration_s': 1.0, 'loop': True,
                'root_motion': 'runtime', 'tracks': [{
                    'target': 'root', 'type': 'root_yaw',
                    'keys': [[0, 0.0], [0.5, 3.141592653589793],
                             [1, 6.283185307179586]],
                }]}],
        }
        self.assertIn('yaw', motion.compile_mechanism(loop_spec, {})['clips']['orbit']['roots']['root'])

    def test_root_rotation_xyz_compiles_to_preview_and_roblox_runtime(self):
        spec = {
            'version': 1, 'asset': 'tilting-platform',
            'bindings': {'root': 'root-part'},
            'preview_bindings': {'root': 'rig_root'}, 'fps': 24,
            'clips': [{'id': 'tip', 'duration_s': 1.0, 'root_motion': 'runtime',
                'tracks': [
                    {'target': 'root', 'type': 'root_translation',
                     'keys': [[0, [0, 0, 0]], [1, [0, 0, 0]]]},
                    {'target': 'root', 'type': 'root_rotation',
                     'keys': [[0, [0, 0, 0]], [0.5, [0.3, -0.2, 0.1]],
                              [1, [0.5, 0.25, -0.15]]]},
                ]}],
        }
        compiled = motion.compile_motion(spec)
        value = motion.evaluate_clip(compiled, 'tip', 0.5)[('root', 'root_rotation')]
        self.assertEqual(value, (0.3, -0.2, 0.1))
        runtime = motion.compile_mechanism(spec, {})
        root = runtime['clips']['tip']['roots']['root']
        self.assertEqual(root.keys(), {'translation', 'rotation'})
        bindings = mechanism.mechanism_clip_bindings(runtime, runtime['clips']['tip'])
        self.assertEqual(bindings[0]['channels'], ['rotation', 'translation'])
        preview = motion.compile_blender_preview(spec)['clips'][0]
        rotation = next(track for track in preview['tracks']
                        if track['type'] == 'root_rotation')
        self.assertEqual(rotation['space'], 'blender_local_euler_xyz')
        self.assertEqual(rotation['object'], 'rig_root')
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'motion-runtime.luau'
            mechanism.generate_mechanism_runtime(output)
            source = output.read_text()
            self.assertIn('channel == "rotation"', source)
            self.assertIn('CFrame.Angles(0, yaw + rotation.Z, 0) *', source)
            self.assertIn('CFrame.Angles(0, 0, -rotation.Y) * CFrame.Angles(rotation.X, 0, 0)',
                          source)

    def test_loop_root_rotation_accepts_full_euler_turn(self):
        spec = {'version': 1, 'asset': 'tilting-platform',
            'bindings': {'root': 'root-part'},
            'clips': [{'id': 'roll', 'duration_s': 1.0, 'loop': True,
                'root_motion': 'runtime', 'tracks': [{
                    'target': 'root', 'type': 'root_rotation',
                    'keys': [[0, [0, 0, 0]], [0.5, [math.pi, 0, 0]],
                             [1, [2 * math.pi, 0, 0]]],
                }]}]}
        runtime = motion.compile_mechanism(spec, {})
        self.assertEqual(runtime['clips']['roll']['roots']['root']['rotation']['keys'][-1][1],
                         (2 * math.pi, 0.0, 0.0))

    def test_root_rotation_basis_conversion_preserves_blender_xyz_order(self):
        def multiply(left, right):
            return [[sum(left[row][k] * right[k][column] for k in range(3))
                     for column in range(3)] for row in range(3)]

        def rotation_x(angle):
            c, s = math.cos(angle), math.sin(angle)
            return [[1, 0, 0], [0, c, -s], [0, s, c]]

        def rotation_y(angle):
            c, s = math.cos(angle), math.sin(angle)
            return [[c, 0, s], [0, 1, 0], [-s, 0, c]]

        def rotation_z(angle):
            c, s = math.cos(angle), math.sin(angle)
            return [[c, -s, 0], [s, c, 0], [0, 0, 1]]

        x, y, z, yaw = 0.7, -0.4, 0.3, -0.6
        blender = multiply(multiply(rotation_z(yaw + z), rotation_y(y)), rotation_x(x))
        basis = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
        expected = multiply(multiply(basis, blender), [list(row) for row in zip(*basis)])
        roblox = multiply(multiply(rotation_y(yaw + z), rotation_z(-y)), rotation_x(x))
        for expected_row, actual_row in zip(expected, roblox):
            for expected_value, actual_value in zip(expected_row, actual_row):
                self.assertAlmostEqual(expected_value, actual_value, places=7)

    def test_looping_joint_angle_accepts_full_turn_for_continuous_rotor(self):
        spec = {
            'version': 1, 'asset': 'rotor',
            'bindings': {'wheel': 'wheel-motor'},
            'axes': {'wheel': 'z'},
            'preview_bindings': {'wheel': 'wheel-pivot'},
            'clips': [{'id': 'spin', 'duration_s': 1.0, 'loop': True,
                'tracks': [{'target': 'wheel', 'type': 'joint_angle',
                    'interpolation': 'linear',
                    'keys': [[0, 0.0], [0.5, 3.141592653589793],
                             [1.0, 6.283185307179586]]}]}],
        }
        runtime = motion.compile_mechanism(spec, spec['axes'])
        self.assertAlmostEqual(runtime['clips']['spin']['targets']['wheel']['keys'][-1][1],
                               2.0 * 3.141592653589793)
        preview = motion.compile_blender_preview(spec)['clips'][0]
        self.assertEqual(preview['tracks'][0]['keys'][-1][1], 2.0 * 3.141592653589793)
        with tempfile.TemporaryDirectory() as temp:
            runtime_path = Path(temp) / 'motion-runtime.luau'
            mechanism.generate_mechanism_runtime(runtime_path)
            source = runtime_path.read_text()
        self.assertIn('config.joints[target].type == "joint_angle"', source)
        self.assertIn('2 * math.pi', source)

    def test_constant_velocity_bakes_compact_rotor_and_root_yaw_tracks(self):
        spec = {
            'version': 1, 'asset': 'rotor', 'bindings': {'wheel': 'wheel-motor'},
            'axes': {'wheel': 'z'}, 'preview_bindings': {'wheel': 'wheel-pivot'},
            'clips': [{'id': 'spin', 'duration_s': 2.0, 'loop': True,
                'tracks': [{'target': 'wheel', 'type': 'joint_angle',
                    'generator': {'type': 'constant_velocity', 'speed_rad_s': 3.141592653589793}}]}],
        }
        compiled = motion.compile_motion(spec)
        track = compiled['clips']['spin']['tracks'][0]
        self.assertEqual(track['interpolation'], 'linear')
        self.assertEqual(len(track['keys']), 5)
        self.assertAlmostEqual(track['keys'][-1][1], 2.0 * 3.141592653589793)
        runtime = motion.compile_mechanism(spec, spec['axes'])
        self.assertAlmostEqual(
            runtime['clips']['spin']['targets']['wheel']['keys'][-1][1],
            2.0 * 3.141592653589793)
        preview = motion.compile_blender_preview(spec)['clips'][0]
        self.assertEqual(preview['tracks'][0]['interpolation'], 'linear')
        root_spec = {
            'version': 1, 'asset': 'turntable',
            'bindings': {'root': 'turntable-root'},
            'preview_bindings': {'root': 'turntable'},
            'clips': [{'id': 'orbit', 'duration_s': 1.0, 'loop': True,
                'root_motion': 'runtime', 'tracks': [{
                    'target': 'root', 'type': 'root_yaw',
                    'generator': {'type': 'constant_velocity', 'speed_rad_s': -2.0 * 3.141592653589793}}]}],
        }
        root_runtime = motion.compile_mechanism(root_spec, {})
        self.assertEqual(len(root_runtime['clips']['orbit']['roots']['root']['yaw']['keys']), 5)
        reverse = dict(spec['clips'][0], tracks=[{
            'target': 'wheel', 'type': 'joint_angle',
            'generator': {'type': 'constant_velocity', 'speed_rad_s': -3.141592653589793}}])
        reverse_compiled = motion.compile_motion(dict(spec, clips=[reverse]))
        self.assertAlmostEqual(reverse_compiled['clips']['spin']['tracks'][0]['keys'][-1][1],
                               -2.0 * 3.141592653589793)
        partial_turn = dict(spec['clips'][0], duration_s=1.0)
        with self.assertRaisesRegex(ValueError, 'integer number of full turns'):
            motion.compile_motion(dict(spec, clips=[partial_turn]))

    def test_evaluation_clamps_interpolates_and_wraps_loops(self):
        compiled = motion.compile_motion({
            'version': 1, 'asset': 'door', 'bindings': {'leaf': 'hinge'},
            'clips': [{'id': 'turn', 'duration_s': 2, 'loop': True, 'tracks': [{
                'target': 'leaf', 'type': 'joint_angle', 'interpolation': 'smooth',
                'keys': [[0, 0.0], [2, 2.0]],
            }]}],
        })
        self.assertEqual(motion.evaluate_clip(compiled, 'turn', 3)[('leaf', 'joint_angle')], 1.0)
        self.assertEqual(motion.evaluate_clip(compiled, 'turn', 4)[('leaf', 'joint_angle')], 0.0)

    def test_event_only_effect_and_state_clips_compile_for_runtime(self):
        spec = {
            'version': 1, 'asset': 'door', 'bindings': {'warning': 'effect-id'},
            'effect_kinds': {'warning': 'light'},
            'clips': [{'id': 'signal', 'duration_s': 0.5, 'events': [
                {'id': 'on', 'time_s': 0.1, 'type': 'effect_state', 'target': 'warning', 'value': True},
                {'id': 'ready', 'time_s': 0.5, 'type': 'state', 'value': 'ready'},
            ]}],
        }
        result = motion.compile_mechanism(spec, {})
        self.assertEqual(result['effects']['warning'], {'id': 'effect-id', 'kind': 'light'})
        self.assertEqual(result['clips']['signal']['events'][1]['value'], 'ready')
        self.assertEqual(result['clips']['signal']['targets'], {})
        self.assertEqual(result['clips']['signal']['state'], 'ready')

    def test_blender_preview_has_explicit_action_binding_and_time_ranges(self):
        preview = motion.compile_blender_preview({
            'version': 1, 'asset': 'door', 'bindings': {'leaf': 'hinge'},
            'axes': {'leaf': 'y'}, 'preview_bindings': {'leaf': 'door_pivot'}, 'fps': 30,
            'clips': [{'id': 'open', 'duration_s': 1.0, 'tracks': [{
                'target': 'leaf', 'type': 'joint_angle', 'keys': [[0, 0.0], [1, 1.0]],
            }]}],
        })
        self.assertEqual(preview['clips'][0]['actions'], {'door_pivot': 'AGMotion_open_0'})
        self.assertTrue(preview['clips'][0]['export_fbx'])
        self.assertEqual((preview['clips'][0]['start'], preview['clips'][0]['end']), (1, 31))
        self.assertEqual(preview['fps'], 30)

    def test_state_only_clip_does_not_require_artificial_binding(self):
        result = motion.compile_mechanism({
            'version': 1, 'asset': 'sequence', 'bindings': {},
            'clips': [{'id': 'finished', 'duration_s': 1, 'events': [
                {'id': 'done', 'time_s': 1, 'type': 'state', 'value': 'complete'},
            ]}],
        }, {})
        self.assertEqual(result['clips']['finished']['events'][0]['type'], 'state')

    def test_marker_events_compile_and_repeat_for_loop_cycles(self):
        spec = {
            'version': 1, 'asset': 'door', 'bindings': {},
            'clips': [{'id': 'open', 'duration_s': 1, 'loop': True, 'events': [
                {'id': 'impact', 'time_s': 0.5, 'type': 'marker', 'name': 'latch-click'},
            ]}],
        }
        result = motion.compile_mechanism(spec, {})
        marker = result['clips']['open']['events'][0]
        self.assertEqual(marker['name'], 'latch-click')
        self.assertEqual([event['occurrence_s'] for event in
                          motion.events_between(motion.compile_motion(spec), 'open', 0, 2)],
                         [0.5, 1.5])

    def test_runtime_exposes_nonblocking_marker_callback(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'mechanism.luau'
            mechanism.generate_mechanism_runtime(path)
            source = path.read_text()
        self.assertIn('options.onMarker == nil or type(options.onMarker) == "function"', source)
        self.assertEqual(source.count('task.spawn(onMarker, event.name, clipName, event)'), 2)
        self.assertIn('if event.time_s == 0 and dispatch(name, event.id or index) then', source)
        self.assertIn('elseif event.type == "state" then state = event.value', source)
        self.assertIn('rootMotionOnly must be a boolean', source)
        self.assertIn('if not rootMotionOnly and next(config.joints) ~= nil then', source)
        self.assertIn('rootMotionOnly controller cannot play joint clips', source)

    def test_rigid_gait_retarget_scales_relevant_distances_and_preserves_timing(self):
        source = {'version': 1, 'root': 'root-6', 'start_frame': 1,
                  'period_frames': 24, 'duty_factor': 0.62,
                  'stride': [0.8, 0, 0.1], 'lift_height': 0.2,
                  'tolerance': 0.0001,
                  'limbs': [{'role': 'left', 'joints': ['left-knee'],
                             'segments': ['left-foot'], 'phase': 0.0,
                             'pole': [0, -1, 0]},
                            {'role': 'right', 'joints': ['right-knee'],
                             'segments': ['right-foot'], 'phase': 0.5}]}
        target = {'left': {'joints': ['L-hip', 'L-knee'], 'segments': ['L-upper', 'L-foot'],
                           'pole': [0, -1, 0]},
                  'right': {'joints': ['R-hip', 'R-knee'], 'segments': ['R-upper', 'R-foot']}}
        result = motion.retarget_rigid_gait(source, 'root-8', target, 3.0, 4.0)
        self.assertEqual(result['root'], 'root-8')
        self.assertEqual(result['stride'], [0.8 * 4 / 3, 0.0, 0.1 * 4 / 3])
        self.assertAlmostEqual(result['lift_height'], 0.2 * 4 / 3)
        self.assertAlmostEqual(result['tolerance'], 0.0001 * 4 / 3)
        self.assertEqual(result['period_frames'], source['period_frames'])
        self.assertEqual(result['duty_factor'], source['duty_factor'])
        self.assertEqual([limb['phase'] for limb in result['limbs']], [0.0, 0.5])
        self.assertEqual(result['limbs'][0]['pole'], [0, -1, 0])
        with self.assertRaisesRegex(ValueError, 'target chains'):
            motion.retarget_rigid_gait(source, 'L-knee', target, 3.0, 4.0)
        oversized = dict(source, stride=[1e308, 0, 0])
        with self.assertRaisesRegex(ValueError, 'scaled gait distances'):
            motion.retarget_rigid_gait(oversized, 'root-8', target, 1.0, 2.0)

    def test_rejects_unsupported_event_without_partial_runtime(self):
        with self.assertRaisesRegex(ValueError, 'unsupported event type'):
            motion.compile_mechanism({
                'version': 1, 'asset': 'door', 'bindings': {},
                'clips': [{'id': 'open', 'duration_s': 1, 'events': [
                    {'id': 'sound', 'time_s': 0.2, 'type': 'sound_cue'},
                ]}],
            }, {})

    def test_runtime_preserves_master_state_and_physical_properties(self):
        with tempfile.TemporaryDirectory() as temp:
            mechanism_path = Path(temp) / 'mechanism.luau'
            release_path = Path(temp) / 'release.luau'
            hybrid_path = Path(temp) / 'hybrid.luau'
            mechanism.generate_mechanism_runtime(mechanism_path)
            destruction.generate_physical_release_runtime(release_path)
            destruction.generate_hybrid_destruction_runtime(hybrid_path)
            mechanism_source = mechanism_path.read_text()
            release_source = release_path.read_text()
            hybrid_source = hybrid_path.read_text()
        self.assertLess(
            mechanism_source.index('effectRequested = {},'),
            mechanism_source.index('effectRequested[target] = initialEnabled'))
        self.assertIn('masterEnabled and requested', mechanism_source)
        self.assertIn('masterEnabled and enabled and', mechanism_source)
        self.assertLess(mechanism_source.index('effectRequested[target] = initialEnabled'),
                        mechanism_source.index('function controller:Play'))
        self.assertLess(mechanism_source.index('for _, joint in pairs(joints) do owners[joint] = true end'),
                        mechanism_source.index('function controller:Play'))
        self.assertNotIn('effectRequested = {}\n        state = nil', mechanism_source)
        self.assertIn('state = "interrupted"', mechanism_source)
        self.assertIn('GetAttributeChangedSignal("AssetGeneratorMasterEnabled")', mechanism_source)
        self.assertIn('CFrame.Angles(0, yaw + rotation.Z, 0) *',
                      mechanism_source)
        self.assertIn('sampleRootTrack(track.yaw, localElapsed)', mechanism_source)
        self.assertIn('GetAttribute("AssetGeneratorEffect")', mechanism_source)
        self.assertIn('GetAttribute("AssetGeneratorNeonColor")', mechanism_source)
        self.assertIn('part.CanTouch', release_source)
        self.assertIn('part.CanQuery', release_source)
        self.assertIn('part.CollisionGroup', release_source)
        self.assertIn('physical release failed:', release_source)
        self.assertIn('AssemblyLinearVelocity = Vector3.zero', release_source)
        self.assertIn('stableElapsed >= 0.75', release_source)
        self.assertIn('physicalState == "settled"', hybrid_source)


if __name__ == '__main__':
    unittest.main()
