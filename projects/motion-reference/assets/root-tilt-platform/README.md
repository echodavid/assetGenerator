# Root Tilt Platform

Small Roblox prop demonstrating local 3D Euler rotation of the model root. Its pivot is at the bottom center; the `tip-recover` clip exercises pitch, roll and yaw, then returns to the rest pose.

Regenerate it with:

```sh
python3 tools/studio.py animate root-tilt-platform --project motion-reference --quality
python3 tools/package_roblox_scripts.py root-tilt-platform --project motion-reference --studio-script studio/root-tilt-smoke.server.luau
```

The [motion sheet](evidence/root-tilt-motion-sheet.png) and [video](evidence/root-tilt-tip-recover.mp4) are Blender previews. The [Studio smoke](../../studio/root-tilt-smoke.server.luau) is prepared but has not been run in Roblox Studio.

Blender 5.2.2 build, validation, render, export, and visual review are current. The [RBXMX package](exports/roblox-scripts.rbxmx) includes five modules and the smoke script; Luau syntax, Studio import, and playback remain unverified.
