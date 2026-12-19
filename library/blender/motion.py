"""Deterministic, Blender-independent timeline evaluation for semantic motion.

Times are seconds; numeric joint angles use radians and displacements use the
asset's declared units. Bindings map semantic targets to backend identities.
"""
import copy
import bisect
import math
import re


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _coherent_noise_gradient(seed, lattice_index, period=None):
    """Stable signed Perlin gradient, optionally repeated at an integer period."""
    index = lattice_index % period if period else lattice_index
    mask = (1 << 64) - 1
    value = (int(seed) + (int(index) + 1) * 0x9E3779B97F4A7C15) & mask
    value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & mask
    value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & mask
    value ^= value >> 31
    return 1.0 if value & 1 else -1.0


def compile_motion(spec):
    """Validate and normalize a motion document without mutating its input.

    Supported authoring tracks include scalar joints, root translation/yaw,
    discrete effects, adaptive paths, and sampled procedural motion.
    Overlapping writes require distinct priorities and explicit override mode.
    Unsupported track kinds fail explicitly rather than pretending to export.
    """
    if not isinstance(spec, dict) or spec.get('version') != 1 or isinstance(spec.get('version'), bool):
        raise ValueError('motion version must be 1')
    asset = spec.get('asset')
    bindings = spec.get('bindings')
    clips = spec.get('clips')
    if not isinstance(asset, str) or not asset.strip():
        raise ValueError('asset must be a nonempty string')
    if not isinstance(bindings, dict) or any(
            not isinstance(k, str) or not k or not isinstance(v, str) or not v
            for k, v in bindings.items()):
        raise ValueError('bindings must map semantic targets to identities')
    if not isinstance(clips, list) or not 1 <= len(clips) <= 128:
        raise ValueError('clips must contain 1..128 entries')
    clips = _expand_path_tracks(_expand_procedural_tracks(_expand_target_groups(clips)))
    result = {'version': 1, 'asset': asset, 'bindings': dict(bindings), 'clips': {}}
    for clip in clips:
        if not isinstance(clip, dict):
            raise ValueError('clip must be an object')
        name, duration = clip.get('id'), clip.get('duration_s')
        if not isinstance(name, str) or not name or name in result['clips']:
            raise ValueError('clip IDs must be unique nonempty strings')
        if not _number(duration) or not 0 < duration <= 3600:
            raise ValueError('duration_s must be finite and positive')
        loop = clip.get('loop', False)
        if not isinstance(loop, bool):
            raise ValueError('loop must be boolean')
        backend = clip.get('backend', 'auto')
        if backend not in ('auto', 'roblox_mechanism', 'blender_fbx'):
            raise ValueError('backend must be auto, roblox_mechanism or blender_fbx')
        tracks, events = clip.get('tracks', []), clip.get('events', [])
        if not isinstance(tracks, list) or len(tracks) > 512 or not isinstance(events, list) or len(events) > 512:
            raise ValueError('tracks and events must be bounded lists')
        normalized, channels = [], {}
        for track in tracks:
            if not isinstance(track, dict):
                raise ValueError('track must be an object')
            target, kind = track.get('target'), track.get('type')
            if target not in bindings:
                raise ValueError('unbound target: ' + str(target))
            if kind not in ('joint_angle', 'joint_displacement', 'root_translation',
                            'root_rotation', 'root_yaw', 'effect_state'):
                raise ValueError('unsupported track type: ' + str(kind))
            interpolation = track.get('interpolation', 'step' if kind == 'effect_state' else 'smooth')
            if interpolation not in ('linear', 'smooth', 'step') or (kind == 'effect_state' and interpolation != 'step'):
                raise ValueError('invalid interpolation')
            priority, mode = track.get('priority', 0), track.get('blend', 'override')
            if isinstance(priority, bool) or not isinstance(priority, int) or not -1000 <= priority <= 1000 or mode != 'override':
                raise ValueError('tracks require an integer priority and override blend')
            keys = track.get('keys')
            if not isinstance(keys, list) or not 1 <= len(keys) <= 1024:
                raise ValueError('track requires 1..1024 keys')
            clean_keys = []
            for key in keys:
                if not isinstance(key, (list, tuple)) or len(key) != 2:
                    raise ValueError('key must be [time, value]')
                t, value = key
                if not _number(t) or not 0 <= t <= duration or (clean_keys and t <= clean_keys[-1][0]):
                    raise ValueError('key times must increase within the clip')
                if kind in ('root_translation', 'root_rotation'):
                    if (not isinstance(value, (list, tuple)) or len(value) != 3 or
                            any(not _number(component) for component in value)):
                        raise ValueError(kind + ' keys require three finite numbers')
                    value = tuple(float(component) for component in value)
                elif ((kind == 'effect_state' and not isinstance(value, bool)) or
                      (kind != 'effect_state' and not _number(value))):
                    raise ValueError('invalid key value')
                clean_keys.append((float(t), value))
            channel = (target, kind)
            if kind in ('root_rotation', 'root_yaw'):
                channel = (target, 'root_orientation')
            if priority in channels.setdefault(channel, set()):
                raise ValueError('conflicting track priority for ' + target)
            channels[channel].add(priority)
            normalized.append({'target': target, 'type': kind, 'interpolation': interpolation,
                               'priority': priority, 'keys': clean_keys})
        normalized_events, event_ids = [], set()
        for event in events:
            if not isinstance(event, dict):
                raise ValueError('event must be an object')
            eid, t, kind = event.get('id'), event.get('time_s'), event.get('type')
            if not isinstance(eid, str) or not eid or eid in event_ids or not _number(t) or not 0 <= t <= duration or not isinstance(kind, str) or not kind:
                raise ValueError('event requires unique id, valid time and type')
            if kind == 'effect_state':
                if (set(event) != {'id', 'time_s', 'type', 'target', 'value'} or
                        event['target'] not in bindings or type(event['value']) is not bool):
                    raise ValueError('effect_state event requires a bound target and boolean value')
            elif kind == 'state':
                if (set(event) != {'id', 'time_s', 'type', 'value'} or
                        not isinstance(event['value'], str) or not event['value']):
                    raise ValueError('state event requires a nonempty string value')
            elif kind == 'marker':
                if (set(event) != {'id', 'time_s', 'type', 'name'} or
                        not isinstance(event['name'], str) or not event['name'].strip()):
                    raise ValueError('marker event requires a nonempty name')
            else:
                raise ValueError('unsupported event type: ' + kind)
            event_ids.add(eid)
            normalized_events.append(dict(event))
        normalized.sort(key=lambda x: (x['priority'], x['target'], x['type']))
        normalized_events.sort(key=lambda x: (x['time_s'], x['id']))
        root_motion = clip.get('root_motion', 'none')
        if root_motion not in ('none', 'in_place', 'baked', 'runtime'):
            raise ValueError('unsupported root_motion')
        result['clips'][name] = {'duration_s': float(duration), 'loop': loop, 'backend': backend,
                                 'root_motion': root_motion,
                                 'tracks': normalized, 'events': normalized_events}
    return result


def _expand_procedural_tracks(clips):
    """Bake compact procedural intent into ordinary bounded timeline keys."""
    expanded = []
    for clip in clips:
        if not isinstance(clip, dict) or not isinstance(clip.get('tracks', []), list):
            expanded.append(clip)
            continue
        duration = clip.get('duration_s')
        loop = clip.get('loop', False)
        output = []
        for track in clip.get('tracks', []):
            if not isinstance(track, dict) or 'generator' not in track:
                output.append(track)
                continue
            if set(track) - {'target', 'type', 'generator', 'interpolation', 'priority', 'blend'}:
                raise ValueError('procedural track has unsupported fields')
            kind = track.get('type')
            if kind not in ('joint_angle', 'joint_displacement', 'root_yaw',
                            'root_rotation', 'root_translation'):
                raise ValueError('procedural generator requires a numeric motion channel')
            if not _number(duration) or duration <= 0:
                raise ValueError('procedural generator requires a positive clip duration')
            if not isinstance(loop, bool):
                raise ValueError('procedural generator requires a boolean clip loop')
            generator = track['generator']
            generator_type = generator.get('type') if isinstance(generator, dict) else None
            if generator_type == 'sine':
                allowed_generator_fields = {'type', 'amplitude', 'cycles', 'phase_rad', 'offset', 'samples'}
            elif generator_type == 'damped_oscillator':
                allowed_generator_fields = {'type', 'amplitude', 'frequency_hz',
                                            'damping_ratio', 'phase_rad', 'offset', 'samples'}
            elif generator_type == 'coherent_noise':
                allowed_generator_fields = {'type', 'amplitude', 'frequency_hz',
                                            'seed', 'offset', 'samples'}
            elif generator_type == 'constant_velocity':
                allowed_generator_fields = {'type', 'speed_rad_s', 'offset', 'samples'}
            elif generator_type == 'transition':
                allowed_generator_fields = {'type', 'start_value', 'end_value', 'easing',
                                            'accel_fraction', 'samples'}
            else:
                raise ValueError('generator type must be sine, damped_oscillator, coherent_noise, constant_velocity or transition')
            if set(generator) - allowed_generator_fields:
                raise ValueError('generator has unsupported parameters')
            if generator_type == 'transition':
                if kind not in ('joint_angle', 'joint_displacement', 'root_yaw'):
                    raise ValueError('transition requires a scalar motion channel')
                if loop:
                    raise ValueError('transition is one-shot; clip loop must be false')
                start = generator.get('start_value')
                end = generator.get('end_value')
                if not _number(start) or not _number(end):
                    raise ValueError('transition start_value and end_value must be finite numbers')
                easing = generator.get('easing', 'smoothstep')
                if easing not in ('linear', 'smoothstep', 'trapezoid'):
                    raise ValueError('transition easing must be linear, smoothstep or trapezoid')
                if easing == 'trapezoid':
                    accel_fraction = generator.get('accel_fraction', 0.2)
                    if not _number(accel_fraction) or not 0 < accel_fraction <= 0.5:
                        raise ValueError('trapezoid accel_fraction must be in (0, 0.5]')
                elif 'accel_fraction' in generator:
                    raise ValueError('accel_fraction is only valid with trapezoid easing')
                else:
                    accel_fraction = None
                minimum_samples = 2 if easing == 'linear' else 3
                samples = generator.get('samples', 17 if easing != 'linear' else minimum_samples)
                if (isinstance(samples, bool) or not isinstance(samples, int) or
                        not minimum_samples <= samples <= 1024):
                    raise ValueError('transition samples must be 2..1024 for linear or 3..1024 for smoothstep')
                keys = []
                for index in range(samples):
                    u = index / (samples - 1)
                    if easing == 'linear':
                        eased = u
                    elif easing == 'smoothstep':
                        eased = u * u * (3.0 - 2.0 * u)
                    else:
                        r = float(accel_fraction)
                        if u < r:
                            eased = u * u / (2.0 * r * (1.0 - r))
                        elif u <= 1.0 - r:
                            eased = (u - r / 2.0) / (1.0 - r)
                        else:
                            eased = 1.0 - (1.0 - u) ** 2 / (2.0 * r * (1.0 - r))
                    value = float(start) + (float(end) - float(start)) * eased
                    if not _number(value):
                        raise ValueError('transition output exceeds finite numeric range')
                    keys.append([float(duration) * u, value])
                keys[0][1], keys[-1][1] = float(start), float(end)
                output.append({'target': track.get('target'), 'type': kind,
                               'interpolation': 'linear',
                               'priority': track.get('priority', 0),
                               'blend': track.get('blend', 'override'), 'keys': keys})
                continue
            if generator_type == 'constant_velocity':
                if kind not in ('joint_angle', 'root_yaw'):
                    raise ValueError('constant_velocity requires joint_angle or root_yaw')
                if track.get('interpolation', 'linear') != 'linear':
                    raise ValueError('constant_velocity requires linear interpolation')
                speed = generator.get('speed_rad_s')
                if not _number(speed) or speed == 0 or abs(speed) > 120 * 2.0 * math.pi:
                    raise ValueError('constant_velocity speed_rad_s must be finite, nonzero and at most 120 turns/s')
                start_angle = generator.get('offset', 0.0)
                if not _number(start_angle):
                    raise ValueError('constant_velocity offset must be a finite start angle')
                turns = float(speed) * float(duration) / (2.0 * math.pi)
                if loop:
                    whole_turns = round(turns)
                    if whole_turns == 0 or abs(turns - whole_turns) > 1e-6:
                        raise ValueError('looped constant_velocity must complete an integer number of full turns')
                    # Canonicalize the endpoint to exact closure while preserving
                    # the authored cycle rate within the accepted tolerance.
                    speed = whole_turns * 2.0 * math.pi / float(duration)
                required_samples = max(3, int(math.ceil(abs(float(speed)) * duration / (math.pi / 2.0))) + 1)
                if required_samples > 1024:
                    raise ValueError('constant_velocity exceeds the 1024-key sampling budget')
                samples = generator.get('samples', required_samples)
                if (isinstance(samples, bool) or not isinstance(samples, int) or
                        not required_samples <= samples <= 1024):
                    raise ValueError('constant_velocity samples are below angular sampling bound or exceed 1024')
                keys = [[float(duration) * index / (samples - 1),
                         float(start_angle) + float(speed) * float(duration) * index / (samples - 1)]
                        for index in range(samples)]
                if loop:
                    keys[-1][1] = float(start_angle) + whole_turns * 2.0 * math.pi
                output.append({'target': track.get('target'), 'type': kind,
                               'interpolation': 'linear',
                               'priority': track.get('priority', 0),
                               'blend': track.get('blend', 'override'), 'keys': keys})
                continue
            amplitude = generator.get('amplitude')
            vector = kind in ('root_translation', 'root_rotation')
            if vector:
                if (not isinstance(amplitude, (list, tuple)) or len(amplitude) != 3 or
                        any(not _number(component) for component in amplitude)):
                    raise ValueError(kind + ' procedural amplitude requires three finite numbers')
                amplitude = tuple(float(component) for component in amplitude)
            elif not _number(amplitude):
                raise ValueError('scalar procedural amplitude must be finite')
            phase = generator.get('phase_rad', 0.0)
            if not _number(phase):
                raise ValueError('phase_rad must be finite')
            if generator_type == 'sine':
                cycles = generator.get('cycles')
                if not _number(cycles) or not 0 < cycles <= 255:
                    raise ValueError('sine cycles must be finite and in range')
                if loop and not float(cycles).is_integer():
                    raise ValueError('looped sine requires an integer number of cycles')
                required_samples = int(math.ceil(cycles * 4)) + 1
                default_samples = max(5, required_samples)
            elif generator_type == 'coherent_noise':
                frequency = generator.get('frequency_hz')
                seed = generator.get('seed')
                if not _number(frequency) or not 0 < frequency <= 120:
                    raise ValueError('coherent_noise frequency_hz must be in (0, 120]')
                if isinstance(seed, bool) or not isinstance(seed, int) or not -(2 ** 31) <= seed < 2 ** 31:
                    raise ValueError('coherent_noise seed must be a signed 32-bit integer')
                lattice_count = float(frequency) * float(duration)
                if not _number(lattice_count) or lattice_count > 255:
                    raise ValueError('coherent_noise frequency-duration product must not exceed 255')
                if loop:
                    loop_period = round(lattice_count)
                    if loop_period < 1 or abs(lattice_count - loop_period) > 1e-8:
                        raise ValueError('looped coherent_noise requires an integer number of lattice cycles')
                else:
                    loop_period = None
                required_samples = max(5, int(math.ceil(lattice_count * 4)) + 1)
                default_samples = max(17, int(math.ceil(lattice_count * 8)) + 1)
            else:
                if loop:
                    raise ValueError('damped_oscillator is one-shot; clip loop must be false')
                frequency = generator.get('frequency_hz')
                damping = generator.get('damping_ratio')
                if not _number(frequency) or not 0 < frequency <= 120:
                    raise ValueError('damped_oscillator frequency_hz must be in (0, 120]')
                if not _number(damping) or not 0 <= damping < 1:
                    raise ValueError('damped_oscillator damping_ratio must be in [0, 1)')
                required_samples = max(5, int(math.ceil(frequency * duration * 4)) + 1)
                default_samples = max(17, int(math.ceil(frequency * duration * 8)) + 1)
            zero = (0.0, 0.0, 0.0) if vector else 0.0
            offset = generator.get('offset', zero)
            if vector:
                if (not isinstance(offset, (list, tuple)) or len(offset) != 3 or
                        any(not _number(component) for component in offset)):
                    raise ValueError(kind + ' procedural offset requires three finite numbers')
                offset = tuple(float(component) for component in offset)
            elif not _number(offset):
                raise ValueError('scalar procedural offset must be finite')
            samples = generator.get('samples', default_samples)
            if (isinstance(samples, bool) or not isinstance(samples, int) or
                    not required_samples <= samples <= 1024):
                raise ValueError('procedural samples are below Nyquist bound or exceed 1024')
            keys = []
            phase = math.remainder(float(phase), 2.0 * math.pi)
            omega = (2.0 * math.pi * float(frequency)
                     if generator_type == 'damped_oscillator' else None)
            for index in range(samples):
                t = float(duration) * index / (samples - 1)
                if generator_type == 'sine':
                    signal = math.sin(2.0 * math.pi * float(cycles) * index / (samples - 1) + phase)
                elif generator_type == 'damped_oscillator':
                    damped_frequency = omega * math.sqrt(1.0 - float(damping) ** 2)
                    signal = math.exp(-float(damping) * omega * t) * math.sin(
                        damped_frequency * t + phase)
                else:
                    lattice_position = t * float(frequency)
                    lattice_index = int(math.floor(lattice_position))
                    fraction = lattice_position - lattice_index
                    fade = fraction ** 3 * (fraction * (fraction * 6.0 - 15.0) + 10.0)
                    left_gradient = _coherent_noise_gradient(seed, lattice_index, loop_period)
                    right_gradient = _coherent_noise_gradient(seed, lattice_index + 1, loop_period)
                    left = left_gradient * fraction
                    right = right_gradient * (fraction - 1.0)
                    signal = 2.0 * (left + (right - left) * fade)
                if vector:
                    value = tuple(base + amp * signal for base, amp in zip(offset, amplitude))
                else:
                    value = float(offset) + float(amplitude) * signal
                invalid_value = (any(not _number(component) for component in value)
                                 if vector else not _number(value))
                if invalid_value:
                    raise ValueError('procedural output exceeds finite numeric range')
                keys.append([t, value])
            if loop:
                keys[-1][1] = keys[0][1]
            output.append({'target': track.get('target'), 'type': kind,
                           'interpolation': track.get('interpolation', 'smooth'),
                           'priority': track.get('priority', 0),
                           'blend': track.get('blend', 'override'), 'keys': keys})
        result = dict(clip)
        result['tracks'] = output
        expanded.append(result)
    return expanded


def _expand_target_groups(clips):
    """Expand one procedural scalar track across explicitly ordered targets."""
    expanded = []
    for clip in clips:
        if not isinstance(clip, dict) or not isinstance(clip.get('tracks', []), list):
            expanded.append(clip)
            continue
        output = []
        for track in clip.get('tracks', []):
            if not isinstance(track, dict) or 'targets' not in track:
                output.append(track)
                continue
            allowed = {'targets', 'type', 'generator', 'phase_offsets_rad',
                       'amplitude_scales', 'speed_scales', 'seed_offsets',
                       'value_scales', 'value_offsets',
                       'interpolation', 'priority', 'blend'}
            if set(track) - allowed or 'target' in track or 'keys' in track:
                raise ValueError('procedural target group has unsupported fields')
            targets = track['targets']
            if (not isinstance(targets, list) or not 1 <= len(targets) <= 512 or
                    any(not isinstance(target, str) or not target for target in targets) or
                    len(set(targets)) != len(targets)):
                raise ValueError('targets must be a unique list of 1..512 semantic bindings')
            kind = track.get('type')
            if kind not in ('joint_angle', 'joint_displacement', 'root_yaw'):
                raise ValueError('procedural target groups require scalar motion channels')
            generator = track.get('generator')
            if 'seed_offsets' in track and not (
                    isinstance(generator, dict) and generator.get('type') == 'coherent_noise'):
                raise ValueError('seed_offsets requires a coherent_noise target group')
            if isinstance(generator, dict) and generator.get('type') == 'transition':
                if any(field in track for field in ('phase_offsets_rad', 'amplitude_scales', 'speed_scales')):
                    raise ValueError('transition groups use value_scales and value_offsets')
                if kind not in ('joint_angle', 'joint_displacement', 'root_yaw'):
                    raise ValueError('transition groups require scalar motion channels')
                starts = (generator.get('start_value'), generator.get('end_value'))
                if any(not _number(value) for value in starts):
                    raise ValueError('transition group requires finite start_value and end_value')
                scales = track.get('value_scales', [1.0] * len(targets))
                offsets = track.get('value_offsets', [0.0] * len(targets))
                for name, values in (('value_scales', scales), ('value_offsets', offsets)):
                    if (not isinstance(values, list) or len(values) != len(targets) or
                            any(not _number(value) for value in values)):
                        raise ValueError(name + ' must contain one finite number per target')
                if len(output) + len(targets) > 512:
                    raise ValueError('expanded target groups exceed the 512-track clip limit')
                for target, scale, offset in zip(targets, scales, offsets):
                    member_generator = dict(generator)
                    member_generator['start_value'] = float(starts[0]) * float(scale) + float(offset)
                    member_generator['end_value'] = float(starts[1]) * float(scale) + float(offset)
                    output.append({'target': target, 'type': kind, 'generator': member_generator,
                                   **{field: track[field] for field in ('interpolation', 'priority', 'blend')
                                      if field in track}})
                continue
            if any(field in track for field in ('value_scales', 'value_offsets')):
                raise ValueError('value_scales and value_offsets require a transition generator')
            if isinstance(generator, dict) and generator.get('type') == 'constant_velocity':
                if kind not in ('joint_angle', 'root_yaw'):
                    raise ValueError('constant_velocity groups require joint_angle or root_yaw')
                if 'amplitude_scales' in track:
                    raise ValueError('constant_velocity groups use speed_scales, not amplitude_scales')
                base_speed = generator.get('speed_rad_s')
                if not _number(base_speed) or base_speed == 0:
                    raise ValueError('constant_velocity group requires finite nonzero speed_rad_s')
                phases = track.get('phase_offsets_rad', [0.0] * len(targets))
                speed_scales = track.get('speed_scales', [1.0] * len(targets))
                for name, values in (('phase_offsets_rad', phases), ('speed_scales', speed_scales)):
                    if (not isinstance(values, list) or len(values) != len(targets) or
                            any(not _number(value) for value in values)):
                        raise ValueError(name + ' must contain one finite number per target')
                if any(value == 0 for value in speed_scales):
                    raise ValueError('speed_scales values must be nonzero')
                if len(output) + len(targets) > 512:
                    raise ValueError('expanded target groups exceed the 512-track clip limit')
                base_offset = generator.get('offset', 0.0)
                if not _number(base_offset):
                    raise ValueError('constant_velocity group offset must be a finite angle')
                for target, phase_offset, speed_scale in zip(targets, phases, speed_scales):
                    member_generator = dict(generator)
                    member_generator['speed_rad_s'] = float(base_speed) * float(speed_scale)
                    member_generator['offset'] = float(base_offset) + float(phase_offset)
                    output.append({
                        'target': target, 'type': kind, 'generator': member_generator,
                        **{field: track[field] for field in ('interpolation', 'priority', 'blend')
                           if field in track},
                    })
                continue
            if 'speed_scales' in track:
                raise ValueError('speed_scales requires a constant_velocity generator')
            if isinstance(generator, dict) and generator.get('type') == 'coherent_noise':
                if 'phase_offsets_rad' in track:
                    raise ValueError('coherent_noise groups use their shared seed, not phase offsets')
                if not _number(generator.get('amplitude')):
                    raise ValueError('coherent_noise target groups require a finite scalar amplitude')
                seed = generator.get('seed')
                if isinstance(seed, bool) or not isinstance(seed, int) or not -(2 ** 31) <= seed < 2 ** 31:
                    raise ValueError('coherent_noise seed must be a signed 32-bit integer')
                scales = track.get('amplitude_scales', [1.0] * len(targets))
                if (not isinstance(scales, list) or len(scales) != len(targets) or
                        any(not _number(value) for value in scales)):
                    raise ValueError('amplitude_scales must contain one finite number per target')
                seed_offsets = track.get('seed_offsets', [0] * len(targets))
                if (not isinstance(seed_offsets, list) or len(seed_offsets) != len(targets) or
                        any(isinstance(value, bool) or not isinstance(value, int)
                            for value in seed_offsets)):
                    raise ValueError('seed_offsets must contain one integer per target')
                if len(output) + len(targets) > 512:
                    raise ValueError('expanded target groups exceed the 512-track clip limit')
                for target, amplitude_scale, seed_offset in zip(targets, scales, seed_offsets):
                    member_seed = seed + seed_offset
                    if not -(2 ** 31) <= member_seed < 2 ** 31:
                        raise ValueError('coherent_noise member seed exceeds signed 32-bit range')
                    member_generator = dict(generator)
                    member_generator['amplitude'] = generator['amplitude'] * amplitude_scale
                    member_generator['seed'] = member_seed
                    output.append({
                        'target': target, 'type': kind, 'generator': member_generator,
                        **{field: track[field] for field in ('interpolation', 'priority', 'blend')
                           if field in track},
                    })
                continue
            if not isinstance(generator, dict) or not _number(generator.get('amplitude')):
                raise ValueError('procedural target groups require a finite scalar amplitude')
            phases = track.get('phase_offsets_rad', [0.0] * len(targets))
            scales = track.get('amplitude_scales', [1.0] * len(targets))
            for name, values in (('phase_offsets_rad', phases), ('amplitude_scales', scales)):
                if (not isinstance(values, list) or len(values) != len(targets) or
                        any(not _number(value) for value in values)):
                    raise ValueError(name + ' must contain one finite number per target')
            if len(output) + len(targets) > 512:
                raise ValueError('expanded target groups exceed the 512-track clip limit')
            base_phase = generator.get('phase_rad', 0.0)
            if not _number(base_phase):
                raise ValueError('group generator phase_rad must be finite')
            for target, phase_offset, amplitude_scale in zip(targets, phases, scales):
                member_generator = dict(generator)
                member_generator['amplitude'] = generator['amplitude'] * amplitude_scale
                member_generator['phase_rad'] = base_phase + phase_offset
                output.append({
                    'target': target, 'type': kind, 'generator': member_generator,
                    **{field: track[field] for field in ('interpolation', 'priority', 'blend')
                       if field in track},
                })
        if len(output) > 512:
            raise ValueError('expanded target groups exceed the 512-track clip limit')
        result = dict(clip)
        result['tracks'] = output
        expanded.append(result)
    return expanded


def _expand_path_tracks(clips):
    """Expand path-follow authoring tracks into portable root channels."""
    expanded = []
    for clip in clips:
        if not isinstance(clip, dict):
            expanded.append(clip)
            continue
        tracks = clip.get('tracks', [])
        if not isinstance(tracks, list):
            expanded.append(clip)
            continue
        result = dict(clip)
        output = []
        for track in tracks:
            if not isinstance(track, dict) or track.get('type') != 'path_follow':
                output.append(track)
                continue
            if set(track) - {'target', 'type', 'points', 'forward_axis', 'spatial_tolerance',
                             'angular_tolerance', 'speed_profile', 'accel_fraction',
                             'max_keys', 'priority', 'blend'}:
                raise ValueError('path_follow has unsupported fields')
            if track.get('priority', 0) != 0 or track.get('blend', 'override') != 'override':
                raise ValueError('path_follow currently requires priority 0 and override blend')
            if ('accel_fraction' in track and
                    track.get('speed_profile', 'constant') != 'trapezoid'):
                raise ValueError('path accel_fraction requires speed_profile trapezoid')
            path = compile_path_follow(
                track.get('points'), clip.get('duration_s'),
                spatial_tolerance=track.get('spatial_tolerance', 0.02),
                angular_tolerance=track.get('angular_tolerance', 0.08),
                speed_profile=track.get('speed_profile', 'constant'),
                accel_fraction=track.get('accel_fraction', 0.2),
                loop=clip.get('loop', False), max_keys=track.get('max_keys', 256),
                forward_axis=track.get('forward_axis', '+X'))
            if path['sample_count'] < 2:
                raise ValueError('path_follow produced fewer than two samples')
            target = track.get('target')
            output.extend((
                {'target': target, 'type': 'root_translation',
                 'interpolation': path['interpolation'], 'priority': 0,
                 'keys': path['translation_keys']},
                {'target': target, 'type': 'root_yaw',
                 'interpolation': path['interpolation'], 'priority': 0,
                 'keys': path['yaw_keys']},
            ))
        result['tracks'] = output
        if len(output) > 512:
            raise ValueError('expanded path_follow tracks exceed the 512-track clip limit')
        expanded.append(result)
    return expanded


def evaluate_clip(compiled, clip_id, time_s):
    """Return semantic channel values at time_s, clamped or wrapped by loop policy."""
    if not _number(time_s):
        raise ValueError('time_s must be finite')
    clip = compiled['clips'][clip_id]
    duration = clip['duration_s']
    t = max(0.0, float(time_s))
    t = t % duration if clip['loop'] else min(t, duration)
    values = {}
    for track in clip['tracks']:
        keys = track['keys']
        value = keys[0][1]
        for index in range(1, len(keys)):
            right_t, right_v = keys[index]
            left_t, left_v = keys[index - 1]
            if t < right_t:
                if track['interpolation'] == 'step':
                    value = left_v
                elif track['type'] in ('root_translation', 'root_rotation'):
                    alpha = max(0.0, (t - left_t) / (right_t - left_t))
                    if track['interpolation'] == 'smooth':
                        alpha = alpha * alpha * (3 - 2 * alpha)
                    value = tuple(a + (b - a) * alpha for a, b in zip(left_v, right_v))
                else:
                    alpha = max(0.0, (t - left_t) / (right_t - left_t))
                    if track['interpolation'] == 'smooth':
                        alpha = alpha * alpha * (3 - 2 * alpha)
                    value = left_v + (right_v - left_v) * alpha
                break
            value = right_v
        values[(track['target'], track['type'])] = value
    return values


def events_between(compiled, clip_id, start_s, end_s):
    """Return events crossed in (start, end]; loop cycles may repeat events."""
    if not _number(start_s) or not _number(end_s) or start_s < 0 or end_s < start_s:
        raise ValueError('event interval must be finite and ordered')
    clip = compiled['clips'][clip_id]
    duration = clip['duration_s']
    if not clip['loop']:
        return [dict(e) for e in clip['events'] if start_s < e['time_s'] <= min(end_s, duration)]
    first, last = int(start_s // duration), int(end_s // duration)
    if last - first > 10000:
        raise ValueError('event interval exceeds cycle budget')
    return [dict(e, occurrence_s=cycle * duration + e['time_s'])
            for cycle in range(first, last + 1) for e in clip['events']
            if start_s < cycle * duration + e['time_s'] <= end_s]


def compile_path_follow(points, duration_s, spatial_tolerance=0.02,
                        loop=False, max_keys=256, forward_axis='+X',
                        angular_tolerance=0.08, speed_profile='constant',
                        accel_fraction=0.2):
    """Sample a Catmull-Rom path into root translation and tangent yaw tracks.

    Points use Blender world coordinates and asset units. The generated MotionSpec
    keys can be added to a clip with root_motion='runtime'. Adaptive subdivision
    bounds midpoint chord error by ``spatial_tolerance``; orientation is yaw about
    Blender Z relative to the declared root forward axis, the orientation channel
    currently supported by the Roblox root backend. Loop paths require coincident
    endpoints and matching endpoint tangent. ``angular_tolerance`` bounds the
    tangent-yaw interpolation error in radians, independently of chord error.
    ``speed_profile`` maps normalized path distance to time as constant speed,
    smoothstep start/stop, or a trapezoidal acceleration profile.
    """
    if (not isinstance(points, (list, tuple)) or not 2 <= len(points) <= 128 or
            any(not isinstance(point, (list, tuple)) or len(point) != 3 or
                any(not _number(value) for value in point) for point in points)):
        raise ValueError('path points must contain at least two finite 3D points')
    if not _number(duration_s) or duration_s <= 0:
        raise ValueError('path duration must be finite and positive')
    if not _number(spatial_tolerance) or spatial_tolerance <= 0:
        raise ValueError('path spatial_tolerance must be finite and positive')
    if not _number(angular_tolerance) or not 0 < angular_tolerance <= math.pi:
        raise ValueError('path angular_tolerance must be finite and in (0, pi]')
    if speed_profile not in ('constant', 'smoothstep', 'trapezoid'):
        raise ValueError('path speed_profile must be constant, smoothstep or trapezoid')
    if (not _number(accel_fraction) or not 0 < accel_fraction <= 0.5):
        raise ValueError('path accel_fraction must be finite and in (0, 0.5]')
    if isinstance(loop, bool) is False:
        raise ValueError('path loop must be boolean')
    if isinstance(max_keys, bool) or not isinstance(max_keys, int) or not 2 <= max_keys <= 256:
        raise ValueError('path max_keys must be an integer in 2..256')
    if forward_axis not in ('+X', '-X', '+Y', '-Y'):
        raise ValueError('path forward_axis must be +X, -X, +Y or -Y')
    forward_yaw = {'+X': 0.0, '-X': math.pi, '+Y': math.pi / 2, '-Y': -math.pi / 2}[forward_axis]

    pts = [tuple(float(value) for value in point) for point in points]
    if loop:
        if sum((a - b) ** 2 for a, b in zip(pts[0], pts[-1])) > spatial_tolerance ** 2:
            raise ValueError('loop path endpoints must coincide within spatial_tolerance')
        if len(pts) < 4:
            raise ValueError('loop Catmull-Rom paths require at least four points including closure')

    segments = len(pts) - 1

    def sample(segment, u):
        p1, p2 = pts[segment], pts[segment + 1]
        p0 = pts[segment - 1] if segment else (pts[-2] if loop else p1)
        p3 = pts[segment + 2] if segment + 2 < len(pts) else (pts[1] if loop else p2)
        u2, u3 = u * u, u * u * u
        position = tuple(0.5 * ((2 * p1[i]) + (-p0[i] + p2[i]) * u +
                                (2*p0[i] - 5*p1[i] + 4*p2[i] - p3[i]) * u2 +
                                (-p0[i] + 3*p1[i] - 3*p2[i] + p3[i]) * u3)
                          for i in range(3))
        tangent = tuple(0.5 * ((-p0[i] + p2[i]) +
                               2 * (2*p0[i] - 5*p1[i] + 4*p2[i] - p3[i]) * u +
                               3 * (-p0[i] + 3*p1[i] - 3*p2[i] + p3[i]) * u2)
                         for i in range(3))
        horizontal = math.hypot(tangent[0], tangent[1])
        if horizontal <= 1e-10:
            horizontal = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            tangent = (p2[0] - p1[0], p2[1] - p1[1], tangent[2])
        yaw = (math.atan2(tangent[1], tangent[0]) - forward_yaw
               if horizontal > 1e-10 else 0.0)
        return position, yaw

    samples = []
    for segment in range(segments):
        left = (segment, 0.0, sample(segment, 0.0))
        right = (segment, 1.0, sample(segment, 1.0))
        stack = [(left, right)]
        accepted = []
        while stack:
            a, b = stack.pop()
            spatial_errors, angular_errors = [], []
            for fraction in (0.25, 0.5, 0.75):
                u = a[1] + (b[1] - a[1]) * fraction
                probe = sample(a[0], u)
                chord = tuple(a[2][0][i] + (b[2][0][i] - a[2][0][i]) * fraction
                              for i in range(3))
                spatial_errors.append(math.sqrt(sum((probe[0][i] - chord[i]) ** 2
                                                    for i in range(3))))
                yaw_start = a[2][1]
                yaw_end = yaw_start + (b[2][1] - yaw_start + math.pi) % (2 * math.pi) - math.pi
                yaw_probe = yaw_start + (probe[1] - yaw_start + math.pi) % (2 * math.pi) - math.pi
                yaw_chord = yaw_start + (yaw_end - yaw_start) * fraction
                angular_errors.append(abs(yaw_probe - yaw_chord))
            spatial_error = max(spatial_errors)
            angular_error = max(angular_errors)
            if spatial_error > spatial_tolerance or angular_error > angular_tolerance:
                middle_u = (a[1] + b[1]) * 0.5
                middle = (a[0], middle_u, sample(a[0], middle_u))
                if len(samples) + len(accepted) + len(stack) + 2 >= max_keys:
                    raise ValueError('adaptive path sampling exceeds max_keys; increase tolerance')
                stack.append((middle, b))
                stack.append((a, middle))
            else:
                accepted.append(b)
        samples.extend(item[2] for item in sorted(accepted, key=lambda item: item[1]))
    sampled = [sample(0, 0.0)] + samples
    if len(sampled) > max_keys:
        raise ValueError('adaptive path sampling exceeds max_keys; increase tolerance')

    # Unwrap tangent yaw so the root follows turns continuously through +/-pi.
    yaw_values = [sampled[0][1]]
    for _, yaw in sampled[1:]:
        previous = yaw_values[-1]
        delta = (yaw - previous + math.pi) % (2 * math.pi) - math.pi
        yaw_values.append(previous + delta)
    if loop:
        if len(sampled) < 3:
            raise ValueError('loop path requires at least three sampled keys')
        yaw_delta = (yaw_values[-1] - yaw_values[0] + math.pi) % (2 * math.pi) - math.pi
        if abs(yaw_delta) > 1e-6:
            raise ValueError('loop path tangent orientation must close without net yaw')
        sampled[-1] = (pts[0], sampled[-1][1])
    cumulative = [0.0]
    for (first, _), (second, _) in zip(sampled, sampled[1:]):
        cumulative.append(cumulative[-1] + math.sqrt(sum((b-a)**2 for a,b in zip(first, second))))
    total_length = cumulative[-1]
    if total_length <= 1e-10:
        raise ValueError('path length must be positive')

    def distance_to_time(distance_fraction):
        if speed_profile == 'constant':
            return distance_fraction
        if speed_profile == 'smoothstep':
            low, high = 0.0, 1.0
            for _ in range(48):
                middle = (low + high) * 0.5
                travelled = middle * middle * (3.0 - 2.0 * middle)
                if travelled < distance_fraction:
                    low = middle
                else:
                    high = middle
            return (low + high) * 0.5
        accel_distance = 0.5 * accel_fraction / (1.0 - accel_fraction)
        if distance_fraction < accel_distance:
            return math.sqrt(2.0 * distance_fraction * accel_fraction *
                             (1.0 - accel_fraction))
        if distance_fraction <= 1.0 - accel_distance:
            return distance_fraction * (1.0 - accel_fraction) + 0.5 * accel_fraction
        return 1.0 - math.sqrt(2.0 * (1.0 - distance_fraction) * accel_fraction *
                               (1.0 - accel_fraction))

    def time_to_distance(time_fraction):
        if speed_profile == 'constant':
            return time_fraction
        if speed_profile == 'smoothstep':
            return time_fraction * time_fraction * (3.0 - 2.0 * time_fraction)
        if time_fraction < accel_fraction:
            return 0.5 * time_fraction * time_fraction / (accel_fraction * (1.0 - accel_fraction))
        if time_fraction <= 1.0 - accel_fraction:
            return (time_fraction - 0.5 * accel_fraction) / (1.0 - accel_fraction)
        remaining = 1.0 - time_fraction
        return 1.0 - 0.5 * remaining * remaining / (accel_fraction * (1.0 - accel_fraction))

    def state_at_time(time_s):
        distance = total_length * time_to_distance(time_s / duration_s)
        index = bisect.bisect_left(cumulative, distance)
        if index <= 0:
            return sampled[0][0], yaw_values[0]
        if index >= len(cumulative):
            return sampled[-1][0], yaw_values[-1]
        left_distance, right_distance = cumulative[index - 1], cumulative[index]
        while right_distance <= left_distance and index + 1 < len(cumulative):
            index += 1
            right_distance = cumulative[index]
        if right_distance <= left_distance:
            return sampled[index][0], yaw_values[index]
        alpha = min(1.0, max(0.0, (distance - left_distance) /
                             (right_distance - left_distance)))
        position = tuple(a + (b - a) * alpha
                         for a, b in zip(sampled[index - 1][0], sampled[index][0]))
        yaw = yaw_values[index - 1] + (yaw_values[index] - yaw_values[index - 1]) * alpha
        return position, yaw

    # Keep geometric/angular keys as breakpoints, then refine in time. The second
    # pass is essential for eased profiles: otherwise linear runtime interpolation
    # gives a nonzero launch/arrival speed even when the authored profile starts at 0.
    breakpoints = sorted(set(float(duration_s) * distance_to_time(distance / total_length)
                             for distance in cumulative))
    if not breakpoints or breakpoints[0] != 0.0:
        breakpoints.insert(0, 0.0)
    if breakpoints[-1] != float(duration_s):
        breakpoints.append(float(duration_s))
    keys = [(breakpoints[0], state_at_time(breakpoints[0]))]
    for start_time, end_time in zip(breakpoints, breakpoints[1:]):
        left = (start_time, state_at_time(start_time))
        right = (end_time, state_at_time(end_time))
        stack = [(left, right)]
        accepted = []
        while stack:
            a, b = stack.pop()
            spatial_errors, angular_errors = [], []
            for fraction in (0.25, 0.5, 0.75):
                time_s = a[0] + (b[0] - a[0]) * fraction
                position, yaw = state_at_time(time_s)
                chord = tuple(first + (second - first) * fraction
                              for first, second in zip(a[1][0], b[1][0]))
                spatial_errors.append(math.sqrt(sum((actual - linear) ** 2
                                                    for actual, linear in zip(position, chord))))
                angular_errors.append(abs(yaw - (a[1][1] +
                                                  (b[1][1] - a[1][1]) * fraction)))
            if (max(spatial_errors) > spatial_tolerance or
                    max(angular_errors) > angular_tolerance):
                middle_time = (a[0] + b[0]) * 0.5
                middle = (middle_time, state_at_time(middle_time))
                if len(keys) + len(accepted) + len(stack) + 2 >= max_keys:
                    raise ValueError('adaptive path sampling exceeds max_keys; increase tolerance')
                stack.append((middle, b))
                stack.append((a, middle))
            else:
                accepted.append(b)
        keys.extend(sorted(accepted, key=lambda item: item[0]))
    if len(keys) > max_keys:
        raise ValueError('adaptive path sampling exceeds max_keys; increase tolerance')
    keys[0] = (0.0, state_at_time(0.0))
    keys[-1] = (float(duration_s), state_at_time(float(duration_s)))
    return {
        'duration_s': float(duration_s), 'loop': loop,
        'interpolation': 'linear', 'sample_count': len(keys),
        'spatial_tolerance': float(spatial_tolerance),
        'translation_keys': [[t, list(state[0])] for t, state in keys],
        'yaw_keys': [[t, state[1]] for t, state in keys],
        'root_motion': 'runtime',
    }


def make_path_follow_clip(clip_id, target, points, duration_s,
                          spatial_tolerance=0.02, loop=False, max_keys=256,
                          forward_axis='+X', angular_tolerance=0.08,
                          speed_profile='constant', accel_fraction=0.2):
    """Return one root-motion clip ready to append to a MotionSpec document."""
    if not isinstance(clip_id, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', clip_id):
        raise ValueError('path clip_id must be lowercase kebab-case')
    if not isinstance(target, str) or not target:
        raise ValueError('path target must be a nonempty semantic binding')
    path = compile_path_follow(points, duration_s, spatial_tolerance, loop, max_keys,
                               forward_axis, angular_tolerance, speed_profile,
                               accel_fraction)
    return {
        'id': clip_id, 'duration_s': path['duration_s'], 'loop': path['loop'],
        'root_motion': path['root_motion'],
        'tracks': [
            {'target': target, 'type': 'root_translation',
             'interpolation': path['interpolation'], 'keys': path['translation_keys']},
            {'target': target, 'type': 'root_yaw',
             'interpolation': path['interpolation'], 'keys': path['yaw_keys']},
        ],
    }


def compile_mechanism(spec, axes=None):
    """Compile Blender-space channels to Roblox joint axes and root transforms.

    One-shot joint transitions start from the current value. Root paths and loop
    tracks retain their full declared key curves. ``axes`` are Blender local
    axes; Roblox uses the equivalent Y-up axis and sign. Angles are radians,
    distances and root offsets are studs. Multiple semantic bindings may share
    one Motor6D identity when they use distinct axes and the same channel type.
    """
    compiled = compile_motion(spec)
    if axes is None:
        axes = {}
    if not isinstance(axes, dict) or set(axes) - set(compiled['bindings']):
        raise ValueError('axes must only name declared semantic bindings')
    effect_kinds = spec.get('effect_kinds', {})
    if (not isinstance(effect_kinds, dict) or set(effect_kinds) - set(compiled['bindings']) or
            any(kind not in ('light', 'neon', 'particles', 'beam', 'trail') for kind in effect_kinds.values())):
        raise ValueError('effect_kinds must map declared bindings to a supported Roblox effect kind')
    joint_limits = spec.get('joint_limits', {})
    if not isinstance(joint_limits, dict) or set(joint_limits) - set(compiled['bindings']):
        raise ValueError('joint_limits must name declared semantic bindings')
    result = {'joints': {}, 'roots': {}, 'effects': {}, 'clips': {}}
    runtime_clips = {name: clip for name, clip in compiled['clips'].items()
                     if clip['backend'] != 'blender_fbx'}
    for target, identifier in compiled['bindings'].items():
        kinds = {track['type'] for clip in runtime_clips.values() for track in clip['tracks']
                 if track['target'] == target}
        # Event-only effect bindings are valid: many one-shot cues change state
        # at a marker without needing an artificial full-duration state track.
        if any(event.get('target') == target and event.get('type') == 'effect_state'
               for clip in runtime_clips.values() for event in clip['events']):
            kinds.add('effect_state')
        if not kinds:
            continue
        if kinds and kinds.issubset({'root_translation', 'root_rotation', 'root_yaw'}):
            if target in axes:
                raise ValueError('root transform bindings do not use a scalar joint axis: ' + target)
            result['roots'][target] = {'id': identifier}
        elif kinds.issubset({'joint_angle', 'joint_displacement'}):
            source_axis = axes.get(target)
            if source_axis not in ('x', 'y', 'z') or len(kinds) != 1:
                raise ValueError('joint binding requires one consistent Blender axis and type: ' + target)
            runtime_axis, sign = {'x': ('x', 1), 'y': ('z', -1), 'z': ('y', 1)}[source_axis]
            binding = {'id': identifier, 'axis': runtime_axis, 'type': next(iter(kinds))}
            if target in joint_limits:
                limits = joint_limits[target]
                if (not isinstance(limits, dict) or set(limits) != {'min', 'max'} or
                        not _number(limits['min']) or not _number(limits['max']) or
                        limits['min'] > 0 or limits['max'] < 0 or limits['min'] >= limits['max']):
                    raise ValueError('joint limits must be finite, ordered and include the rest pose: ' + target)
                binding['limits'] = ({'min': float(limits['min']), 'max': float(limits['max'])}
                                     if sign > 0 else
                                     {'min': -float(limits['max']), 'max': -float(limits['min'])})
            result['joints'][target] = binding
        elif kinds == {'effect_state'}:
            kind = effect_kinds.get(target)
            if kind not in ('light', 'neon', 'particles', 'beam', 'trail'):
                raise ValueError('effect_state binding requires a supported effect kind: ' + target)
            result['effects'][target] = {'id': identifier, 'kind': kind}
        else:
            raise ValueError('mixed or unsupported target channel: ' + target)
    joint_channels_by_id = {}
    for target, binding in result['joints'].items():
        channels = joint_channels_by_id.setdefault(binding['id'], {'type': binding['type'], 'axes': {}})
        if channels['type'] != binding['type']:
            raise ValueError('joint aliases must use one channel type: ' + binding['id'])
        if binding['axis'] in channels['axes']:
            raise ValueError('joint aliases cannot bind the same axis twice: ' + binding['id'])
        channels['axes'][binding['axis']] = target
    if set(joint_limits) - set(result['joints']):
        raise ValueError('joint_limits may only name joint bindings')
    for name, clip in runtime_clips.items():
        targets, roots, effects = {}, {}, {}
        for track in clip['tracks']:
            target, kind, keys = track['target'], track['type'], track['keys']
            if kind in ('root_translation', 'root_rotation', 'root_yaw'):
                if target in targets or target in effects:
                    raise ValueError('runtime root tracks cannot overlap joint/effect channels: ' + target)
                if (target not in result['roots'] or track['priority'] != 0 or
                        track['interpolation'] not in ('linear', 'smooth') or
                        len(keys) < 2 or keys[0][0] != 0 or
                        keys[-1][0] != clip['duration_s']):
                    raise ValueError('root channels require a full-duration track: ' + target)
                if kind in ('root_translation', 'root_rotation') and any(
                        len(value) != 3 for _, value in keys):
                    raise ValueError('root vector channel requires 3D keys: ' + target)
                channel = {'root_translation': 'translation',
                           'root_rotation': 'rotation', 'root_yaw': 'yaw'}[kind]
                root_track = roots.setdefault(target, {})
                if channel in root_track:
                    raise ValueError('duplicate root ' + channel + ' track: ' + target)
                if ((channel == 'yaw' and 'rotation' in root_track) or
                        (channel == 'rotation' and 'yaw' in root_track)):
                    raise ValueError('root_yaw and root_rotation cannot target the same clip binding: ' + target)
                if clip['loop']:
                    if len(keys) < 3:
                        raise ValueError('loop root channel requires three keys: ' + target)
                    if channel == 'translation':
                        closes = all(abs(first - last) <= 1e-6
                                     for first, last in zip(keys[0][1], keys[-1][1]))
                    elif channel == 'rotation':
                        closes = all(abs(math.remainder(first - last, 2.0 * math.pi)) <= 1e-6
                                     for first, last in zip(keys[0][1], keys[-1][1]))
                    else:
                        difference = (keys[0][1] - keys[-1][1] + math.pi) % (2 * math.pi) - math.pi
                        closes = abs(difference) <= 1e-6
                    if not closes:
                        raise ValueError('loop root channel must close continuously: ' + target)
                root_track[channel] = {'keys': keys, 'interpolation': track['interpolation']}
                continue
            if target in targets or target in roots or target in effects:
                raise ValueError('runtime permits one joint/effect track per target in a clip')
            if kind == 'effect_state':
                if clip['loop']:
                    if (track['interpolation'] != 'step' or track['priority'] != 0 or
                            len(keys) < 2 or keys[0][0] != 0 or
                            keys[-1][0] != clip['duration_s']):
                        raise ValueError('loop effect tracks require step keys spanning the full duration')
                    effects[target] = {'keys': keys}
                    continue
                if track['interpolation'] != 'step' or track['priority'] != 0 or len(keys) != 2 or keys[0][0] != 0 or keys[-1][0] != clip['duration_s']:
                    raise ValueError('effect state requires two full-duration step keys')
                effects[target] = {'initial': keys[0][1], 'final': keys[-1][1]}
                continue
            if (kind not in ('joint_angle', 'joint_displacement') or track['priority'] != 0 or
                    keys[0][0] != 0 or keys[-1][0] != clip['duration_s']):
                raise ValueError('joint backend requires a full-duration track')
            if target not in result['joints']:
                raise ValueError('joint target has no Motor6D binding: ' + target)
            binding = result['joints'][target]
            limits = joint_limits.get(target)
            if limits and any(value < limits['min'] or value > limits['max'] for _, value in keys):
                raise ValueError('joint track exceeds declared limits: ' + target)
            source_axis = axes[target]
            sign = {'x': 1, 'y': -1, 'z': 1}[source_axis]
            runtime_keys = [(time_s, value * sign) for time_s, value in keys]
            if clip['loop']:
                closes = math.isclose(keys[0][1], keys[-1][1], rel_tol=0.0, abs_tol=1e-6)
                if track['type'] == 'joint_angle':
                    # A Motor6D angle is periodic: one or more full turns return
                    # to the same physical pose and can drive continuous rotors.
                    closes = abs(math.remainder(keys[-1][1] - keys[0][1], 2.0 * math.pi)) <= 1e-6
                if track['interpolation'] not in ('linear', 'smooth') or len(keys) < 3 or not closes:
                    raise ValueError('loop joint tracks must close to the same physical pose: ' + target)
                targets[target] = {'keys': runtime_keys, 'interpolation': track['interpolation']}
            else:
                if keys[-1][0] != clip['duration_s'] or keys[0][0] != 0:
                    raise ValueError('one-shot joint backend requires a full-duration track')
                if track['interpolation'] == 'smooth' and len(keys) == 2:
                    targets[target] = keys[-1][1] * sign
                elif track['interpolation'] == 'linear' and len(keys) >= 2:
                    targets[target] = {'keys': runtime_keys, 'interpolation': 'linear'}
                else:
                    raise ValueError('one-shot joint backend supports smooth two-key or linear multi-key tracks')
        event_ids = set()
        for event in clip['events']:
            if event['id'] in event_ids:
                raise ValueError('duplicate runtime event id')
            if not _number(event['time_s']) or event['time_s'] > clip['duration_s']:
                raise ValueError('events require a time within the clip')
            if event['type'] == 'effect_state':
                if event.get('target') not in result['effects'] or type(event.get('value')) is not bool:
                    raise ValueError('effect_state events require an effect binding and boolean value')
            elif event['type'] == 'state':
                if 'target' in event or not isinstance(event.get('value'), str) or not event['value']:
                    raise ValueError('state events require a nonempty value and no target')
            elif event['type'] == 'marker':
                if (set(event) != {'id', 'time_s', 'type', 'name'} or
                        not isinstance(event.get('name'), str) or not event['name'].strip()):
                    raise ValueError('marker events require a nonempty name')
            else:
                raise ValueError('runtime event backend supports effect_state, state and marker events')
            event_ids.add(event['id'])
        if clip['root_motion'] == 'runtime' and not roots:
            raise ValueError('root_motion runtime requires a root transform track: ' + name)
        if roots and clip['root_motion'] != 'runtime':
            raise ValueError('root transform tracks require root_motion runtime: ' + name)
        if clip['root_motion'] not in ('none', 'runtime'):
            raise ValueError('mechanism backend supports only none or runtime root motion: ' + name)
        if not targets and not roots and not effects and not clip['events']:
            raise ValueError('mechanism clip has no runtime tracks: ' + name)
        initial_state = next((event['value'] for event in clip['events']
                              if event['type'] == 'state' and event['time_s'] == 0), None)
        final_state = next((event['value'] for event in reversed(clip['events'])
                            if event['type'] == 'state' and
                            event['time_s'] == clip['duration_s']), name)
        result['clips'][name] = {'duration_s': clip['duration_s'], 'loop': clip['loop'],
                                 'root_motion': clip['root_motion'],
                                 'targets': targets, 'roots': roots,
                                 'effects': effects, 'events': clip['events'],
                                 'initial_state': initial_state, 'state': final_state}
    return result


def compile_blender_preview(spec, frame_start=1):
    """Compile joint and root tracks into named Blender action/range bindings.

    ``preview_bindings`` maps semantic joint targets to explicit Blender object
    names. Effects/events stay in their runtime backend. This is a sampled
    preview/export bridge, not a substitute for Motor6D playback in Studio.
    """
    if isinstance(frame_start, bool) or not isinstance(frame_start, int) or frame_start < 1:
        raise ValueError('frame_start must be a positive frame integer')
    compiled = compile_motion(spec)
    axes = spec.get('axes', {})
    preview_bindings = spec.get('preview_bindings', {})
    fps = spec.get('fps', 24)
    if isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= 120:
        raise ValueError('fps must be an integer in 1..120')
    if (not isinstance(preview_bindings, dict) or
            any(not isinstance(target, str) or target not in compiled['bindings'] or
                not isinstance(name, str) or not name for target, name in preview_bindings.items())):
        raise ValueError('preview_bindings must map declared targets to Blender object names')
    clips, cursor = [], frame_start
    for clip_id, clip in compiled['clips'].items():
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', clip_id):
            raise ValueError('Blender preview clip IDs must be lowercase kebab-case: ' + clip_id)
        preview_tracks = [track for track in clip['tracks']
                          if track['type'] in ('joint_angle', 'joint_displacement',
                                               'root_translation', 'root_rotation', 'root_yaw')]
        if not preview_tracks:
            continue
        by_object = {}
        for track in preview_tracks:
            target = track['target']
            object_name = preview_bindings.get(target)
            if not object_name:
                raise ValueError('preview_bindings missing Blender object for ' + target)
            preview_track = {'target': target, 'type': track['type'],
                             'interpolation': track['interpolation'],
                             'keys': [[time_s, value] for time_s, value in track['keys']]}
            if track['type'] == 'root_translation':
                preview_track['space'] = 'blender_local'
            elif track['type'] == 'root_rotation':
                preview_track['space'] = 'blender_local_euler_xyz'
            elif track['type'] == 'root_yaw':
                preview_track['axis'] = 'z'
            else:
                axis = axes.get(target) if isinstance(axes, dict) else None
                if axis not in ('x', 'y', 'z'):
                    raise ValueError('preview axis missing for ' + target)
                preview_track['axis'] = axis
            by_object.setdefault(object_name, []).append(preview_track)
        end = cursor + round(clip['duration_s'] * fps)
        if end - cursor > 10000:
            raise ValueError('preview clip exceeds Blender/FBX frame budget: ' + clip_id)
        action_map = {object_name: 'AGMotion_{}_{}'.format(clip_id, index)
                      for index, object_name in enumerate(sorted(by_object))}
        clips.append({'id': clip_id, 'duration_s': clip['duration_s'],
                      'backend': clip['backend'],
                      'export_fbx': (clip['backend'] == 'blender_fbx' or
                                     (clip['backend'] == 'auto' and any(
                                         track['type'] in ('joint_angle', 'joint_displacement')
                                         for track in preview_tracks))),
                      'start': cursor, 'end': end, 'loop': clip['loop'],
                      'actions': action_map,
                      'tracks': [{'object': object_name, **track}
                                 for object_name in sorted(by_object)
                                 for track in by_object[object_name]]})
        cursor = end + 2
    return {'fps': fps, 'clips': clips}


def retime_rigid_gait(spec, speed_scale):
    """Retiming a rigid gait by rebuilding its cycle period at a new cadence.

    Stride, stance ratio, limb phases, lift and IK tolerances stay authored;
    the gait solver is run again over the quantized period, so contact poses
    remain phase-locked instead of stretching already-baked keyframes.
    """
    if (not isinstance(spec, dict) or spec.get('version') != 1 or
            isinstance(spec.get('version'), bool)):
        raise ValueError('version 1 rigid gait spec required')
    period = spec.get('period_frames')
    if isinstance(period, bool) or not isinstance(period, int) or not 4 <= period <= 512:
        raise ValueError('period_frames must be an integer in 4..512')
    if not _number(speed_scale) or speed_scale <= 0:
        raise ValueError('speed_scale must be positive and finite')
    new_period = int(round(period / float(speed_scale)))
    if not 4 <= new_period <= 512:
        raise ValueError('retimed period_frames must remain in 4..512')
    result = copy.deepcopy(spec)
    result['period_frames'] = new_period
    samples = result.get('samples_per_cycle')
    if samples is not None:
        if isinstance(samples, bool) or not isinstance(samples, int) or not 4 <= samples <= 512:
            raise ValueError('samples_per_cycle must be an integer in 4..512')
        if new_period % samples:
            desired = max(4, int(round(samples / float(speed_scale))))
            divisors = [value for value in range(4, min(new_period, 512) + 1)
                        if new_period % value == 0]
            if not divisors:
                raise ValueError('retimed period has no valid contact sample divisor')
            result['samples_per_cycle'] = min(divisors, key=lambda value: (abs(value - desired), value))
    return result


def retarget_rigid_gait(spec, target_root, target_limbs, source_leg_length, target_leg_length):
    """Transfer a planted-foot gait's intent to explicitly mapped target chains.

    ``target_limbs`` maps each source role to target joint/segment names and an
    optional target-space pole. Only stride, foot clearance and tolerance scale
    with leg length; cadence, stance phases and orientation remain unchanged.
    The result is accepted by articulated.apply_rigid_gait_spec. IK and contact
    validation must run on the target rig before treating the result as usable.
    """
    import copy
    if not isinstance(spec, dict) or spec.get('version') != 1 or not isinstance(spec.get('limbs'), list):
        raise ValueError('version 1 gait spec required')
    if not isinstance(target_root, str) or not target_root or not isinstance(target_limbs, dict):
        raise ValueError('target root and role map required')
    if not _number(source_leg_length) or not _number(target_leg_length) or source_leg_length <= 0 or target_leg_length <= 0:
        raise ValueError('leg lengths must be positive finite values')
    ratio = target_leg_length / source_leg_length
    if not 0.1 <= ratio <= 10:
        raise ValueError('leg length ratio exceeds retargeting budget')
    roles = [limb.get('role') for limb in spec['limbs'] if isinstance(limb, dict)]
    if (len(roles) != len(spec['limbs']) or
            any(not isinstance(role, str) or not role.strip() for role in roles) or
            len(roles) != len(set(roles)) or set(roles) != set(target_limbs)):
        raise ValueError('target roles must match unique source roles')
    result = copy.deepcopy(spec)
    result['root'] = target_root
    stride = result.get('stride')
    if not isinstance(stride, (list, tuple)) or len(stride) != 3 or any(not _number(v) for v in stride):
        raise ValueError('stride must be a finite vector')
    if not _number(result.get('lift_height')) or result['lift_height'] < 0:
        raise ValueError('lift_height must be finite and nonnegative')
    result['stride'] = [v * ratio for v in stride]
    result['lift_height'] *= ratio
    if (any(not _number(value) for value in result['stride']) or
            not _number(result['lift_height'])):
        raise ValueError('scaled gait distances must remain finite')
    if 'tolerance' in result:
        if not _number(result['tolerance']) or result['tolerance'] <= 0:
            raise ValueError('tolerance must be positive and finite')
        result['tolerance'] *= ratio
        if not _number(result['tolerance']) or result['tolerance'] <= 0:
            raise ValueError('scaled gait tolerance must remain positive and finite')
    used = {target_root}
    for limb in result['limbs']:
        target = target_limbs[limb['role']]
        if not isinstance(target, dict) or set(target) - {'joints', 'segments', 'pole'}:
            raise ValueError('target limb requires joints and segments')
        joints, segments = target.get('joints'), target.get('segments')
        if (not isinstance(joints, list) or not isinstance(segments, list) or
                len(joints) != len(segments) or len(joints) < 2 or
                any(not isinstance(v, str) or not v for v in joints + segments) or
                len(set(joints + segments)) != len(joints + segments) or used.intersection(joints + segments)):
            raise ValueError('target chains must contain unique named joints and segments')
        used.update(joints + segments)
        limb['joints'], limb['segments'] = list(joints), list(segments)
        limb.pop('pole', None)
        if 'pole' in target:
            pole = target['pole']
            if not isinstance(pole, (list, tuple)) or len(pole) != 3 or any(not _number(v) for v in pole):
                raise ValueError('target pole must be a finite point')
            limb['pole'] = list(pole)
    return result
