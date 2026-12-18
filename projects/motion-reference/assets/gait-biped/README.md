# Biped motion

Parametric rigid biped demonstrating planted-foot IK gait and reusable FBX clips. `height_studs` scales body, pivots, stride, foot clearance, and root-motion delta from one `source.py`; retargeting keeps phase and proportions. Legs, shoulders, and neck expose Roblox `Motor6D` animation channels.

## Clips

- `walk`: 1.0 s loop, 24 fps, 6 Motor6D joints active.
- `run`: 0.75 s loop, 24 fps, same planted-foot constraints with 128 FABRIK iterations.
- `idle`: 1.0 s loop, 24 fps; only shoulders and neck are active, while leg joints remain still.
- `look`: 1.0 s one-shot side glance with soft return; only the neck joint is active.
- `look-at`: 1.17 s one-shot that aims the neck joint toward a declared world-space target and holds the pose.
- `turn`: 1.17 s one-shot that rotates the complete rigid assembly around its root; all seven joints move through inherited root motion.

The export contract now supports optional per-clip `active_joints`; omitted values retain the legacy requirement that every declared Motor6D has verified transform bindings. The original four clips passed FBX inspection, round-trip, joint bindings, frame ranges and FPS in Blender 5.2.2; `look-at` and `turn` have not yet gone through that pipeline.

## Regenerate

```bash
python3 tools/studio.py quality gait-biped --project motion-reference --target roblox --force-target
```

Both 6-stud and 8-stud variants passed full Blender quality/export before `look-at` and `turn` were added; the asset is restored to 6 studs. Existing evidence in [`evidence/`](evidence/) covers the original four clips, including [`gait-retarget-comparison.png`](evidence/gait-retarget-comparison.png), pose sheets, and sampled GIF/MP4. These videos cycle sampled renders; they are not continuous Roblox playback.

## Pending

The new `look-at` and root `turn` clips, their FBX round-trips, and Studio upload/playback are pending the Luna validation pass. Interaction and naturalistic human motion remain outside this fixture.
