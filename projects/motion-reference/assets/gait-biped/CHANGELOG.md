# Changelog

## V4 motion fixture

- Added `idle` alongside `walk` and `run`; idle animates shoulders and neck while preserving stationary legs.
- Declared active Motor6D joints per clip and carried the declaration through asset, import, and animation manifests. Legacy clips without the field still expect all Motor6D bindings.
- Added exact active-joint round-trip gates; all three clips passed Blender 5.2.2 export and FBX reimport.
- Refreshed 6-stud and 8-stud pose sheets, sampled GIF/MP4, and comparison image. Both scales passed full quality; asset restored to 6 studs.
- Roblox Studio playback remains pending.

- Added a one-shot `look` FBX clip: a local vertical-axis side glance with a smooth neutral return; neck is the only active Motor6D. All four clips pass Blender round-trip at 6 and 8 studs.
- Added reusable `create_look_at_action` for rigid joints and a `look-at` clip that aims the biped neck toward a world-space target, blends in, and holds. Blender build/export, rendered direction, and FBX round-trip have not yet been checked; reserve those for Luna.
- Replaced the inherited-motion FBX `turn` with a MotionSpec `root_yaw` runtime clip. `animate` compiles a Blender-only preview while keeping the turn out of `fbx_clips`; the five skeletal clips remain separate. Syntax and package metadata are checked, while Blender preview and Studio playback remain pending Luna.
