# Biped motion

Parametric rigid biped demonstrating planted-foot IK gait and reusable FBX clips. `height_studs` scales body, pivots, stride, foot clearance, and root-motion delta from one `source.py`; retargeting keeps phase and proportions. The pelvis is a distinct body part welded to the torso; the leg chains start at pelvis `Motor6D`s. Shoulders and neck expose additional animation channels. Arms are not double-connected by welds and motors.

## Clips

- `walk`: 1.0 s loop, 24 fps, 7 Motor6D joints active, Roblox priority `Movement`.
- `run`: 0.75 s loop, 24 fps, same planted-foot constraints with 128 FABRIK iterations, priority `Movement`.
- `idle`: 1.0 s loop, 24 fps; only shoulders and neck are active, while leg joints remain still, priority `Idle`.
- `look`: 1.0 s one-shot side glance with soft return; only the neck joint is active, priority `Action` so it can layer over locomotion.
- `look-at`: 1.17 s one-shot that aims the neck joint toward a declared world-space target and holds the pose, priority `Action`.
- `turn`: 1.17 s root-yaw runtime clip that rotates the complete model 180° around its vertical pivot. Blender preview comes from `motion.json`; in Studio bind `motion-runtime` with `{rootMotionOnly = true}` so it can coexist with the Animator that plays the five skeletal FBX clips. This mode never binds or writes the Motor6D channels.

The export contract supports optional per-clip `active_joints`; omitted values retain the legacy requirement that every declared Motor6D has verified transform bindings. Each FBX clip declares its Roblox `AnimationTrack.Priority`; the generated player defaults to that priority and still allows a per-play override. This enables `look` (Action, neck-only) to run over `walk` (Movement), where Roblox resolves the higher priority per animated joint. `walk`, `run`, `idle`, `look`, and `look-at` pass FBX inspection and round-trip in the current Blender 5.2.2 package; the complete six-clip package was regenerated at 6 studs. Root yaw uses a dedicated runtime route. The updated sheet and sampled GIF/MP4 cover all six clips, including `turn`. Concurrent playback remains pending Studio verification.

In `exports/animations/manifest.json`, `animations` lists only the five named FBX clips that accept published Roblox Animation IDs. The full-scene GLB action is retained under `interchange_animations` for inspection/exchange and is intentionally excluded from `animation-player.luau`.

## Regenerate

```bash
python3 tools/studio.py animate gait-biped --project motion-reference --spec projects/motion-reference/assets/gait-biped/motion.json
python3 tools/studio.py quality gait-biped --project motion-reference --target roblox --force-target
```

The current 6-stud quality/export run covers all six clips. `motion_check` samples both foot anchors through stance and half-frame intervals; in the 6-stud run max tangential drift is under 0.00006 Blender units and surface error under 0.0005. `dimensions_scale`, gait `root_motion_delta_scale`, and contact `surface_point_scale` derive expected geometry and motion from `height_studs`, so the same gait contract applies to the 8-stud variant. The 8-stud variant passed Blender 5.2.2 build/validate/render/export with all three contact spans passing; see its [motion sheet](evidence/gait-8-stud-motion-sheet.png) and [validation record](evidence/gait-8-stud-validation.json). Existing evidence in [`evidence/`](evidence/) also includes [`gait-retarget-comparison.png`](evidence/gait-retarget-comparison.png), pose sheets, and sampled GIF/MP4. These videos cycle sampled Blender renders; they are not continuous Roblox playback.

## Pending

Import the updated assembly and test all five skeletal clips plus `motion-runtime:Play("turn")` with `{rootMotionOnly = true}` and `motion:Reset()` in Studio using [`biped-turn-smoke.server.luau`](../../studio/biped-turn-smoke.server.luau). Interaction and naturalistic human motion remain outside this fixture.
