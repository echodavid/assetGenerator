# Biped motion

Parametric rigid biped demonstrating planted-foot IK gait and reusable FBX clips. `height_studs` scales body, pivots, stride, foot clearance, and root-motion delta from one `source.py`; retargeting keeps phase and proportions. Legs, shoulders, and neck expose Roblox `Motor6D` animation channels.

## Clips

- `walk`: 1.0 s loop, 24 fps, 6 Motor6D joints active.
- `run`: 0.75 s loop, 24 fps, same planted-foot constraints with 128 FABRIK iterations.
- `idle`: 1.0 s loop, 24 fps; only shoulders and neck are active, while leg joints remain still.
- `look`: 1.0 s one-shot side glance with soft return; only the neck joint is active.
- `look-at`: 1.17 s one-shot that aims the neck joint toward a declared world-space target and holds the pose.
- `turn`: 1.17 s one-shot that rotates the complete rigid assembly around its root; all seven joints move through inherited root motion.

The export contract now supports optional per-clip `active_joints`; omitted values retain the legacy requirement that every declared Motor6D has verified transform bindings. `walk`, `run`, `idle` and `look` passed FBX inspection and round-trip in Blender 5.2.2, including the 6- and 8-stud variants. `look-at` and `turn` were added afterward and have not yet been rebuilt or inspected; treat their declarations as pending until Luna regenerates this asset.

## Regenerate

```bash
python3 tools/studio.py quality gait-biped --project motion-reference --target roblox --force-target
```

The verified 6- and 8-stud quality/export run covered the first four clips; the asset is restored to 6 studs. Existing evidence in [`evidence/`](evidence/) includes [`gait-retarget-comparison.png`](evidence/gait-retarget-comparison.png), pose sheets, and sampled GIF/MP4. These videos cycle sampled renders; they are not continuous Roblox playback and do not show the pending `look-at` or `turn` clips.

## Pending

Regenerate and inspect `look-at` and `turn`, then upload/play all six clips in Studio during the Luna validation pass. Interaction and naturalistic human motion remain outside this fixture.
