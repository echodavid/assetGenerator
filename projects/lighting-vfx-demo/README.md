# Lighting and VFX demo

Small night exhibit for comparing real local lights, glowing tube meshes and floating particle effects for Roblox.

## Build and view

```sh
python3 tools/studio.py quality light-showcase --project lighting-vfx-demo --target roblox
/Volumes/david/Blender.app/Contents/MacOS/Blender --background --factory-startup \
  --python-exit-code 1 --python projects/lighting-vfx-demo/showcase.py -- \
  projects/lighting-vfx-demo/assets/light-showcase
```

Open [`assets/light-showcase/renders/effects-comparison.png`](assets/light-showcase/renders/effects-comparison.png) for the four close views: warm point light, downward spotlight, tube-letter Neon plus a local light, and dust/sparkle particles. The particle dots in this image are a static, render-only snapshot; the generated Roblox `ParticleEmitter`s are dynamic.

The quality export writes `assets/light-showcase/exports/roblox-effects.luau` and `.json` beside the FBX and GLB. Import the model into Studio, place the Luau file in a ModuleScript named `RobloxEffects`, then run:

```lua
require(script.Parent.RobloxEffects).apply(workspace.LightShowcase)
```

This has not been executed in Studio yet. It uses no uploaded images or external model assets.
