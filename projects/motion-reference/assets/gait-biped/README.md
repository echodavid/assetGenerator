# Biped motion

Parametric rigid biped demonstrating planted-foot IK gait and reusable FBX clips. `height_studs` scales body, pivots, stride, foot clearance, and root-motion delta from one `source.py`; retargeting keeps phase and proportions. Legs, shoulders, and neck expose Roblox `Motor6D` animation channels.

## Clips

- `walk`: 1.0 s loop, 24 fps, 6 Motor6D joints active.
- `run`: 0.75 s loop, 24 fps, same planted-foot constraints with 128 FABRIK iterations.
- `idle`: 1.0 s loop, 24 fps; only shoulders and neck are active, while leg joints remain still.
- `look`: 1.0 s one-shot side glance with soft return; only the neck joint is active.

The export contract now supports optional per-clip `active_joints`; omitted values retain the legacy requirement that every declared Motor6D has verified transform bindings. FBX inspection, round-trip, joint bindings, frame ranges and FPS pass in Blender 5.2.2.

## Regenerate

```bash
python3 tools/studio.py quality gait-biped --project motion-reference --target roblox --force-target
```

Both 6-stud and 8-stud variants passed full Blender quality/export; the asset is restored to 6 studs. See [`evidence/`](evidence/) for [`gait-retarget-comparison.png`](evidence/gait-retarget-comparison.png), the pose sheets, and sampled GIF/MP4. These videos cycle sampled renders; they are not continuous Roblox playback.

## Pending

Studio upload and playback are not verified. Full-body turn, target-directed gaze, interaction, and naturalistic human motion remain outside this fixture.
