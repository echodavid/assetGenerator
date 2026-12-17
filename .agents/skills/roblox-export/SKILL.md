---
name: roblox-export
description: Prepare Blender assets for Roblox and verify the actual Studio import where connected.
---

Check current Creator Hub requirements before deciding units, orientation, hierarchy, and material conversion. Use `--target roblox` for project presets, inspect FBX/GLB output and Blender round trip, and preserve the editable source. For source geometry modeled in studs, configure Studio Importer with World Up `Top` and Scale Unit `Stud`; the current preset uses FBX Z Forward/Y Up, `COPY` paths, and embedded textures. If Roblox Studio MCP is connected, import into a test place and inspect preview, scale, hierarchy, and warnings; Blender round trip alone is not proof of Studio behavior. Never upload or publish without explicit authorization. See `asset-workflow` for import guidance.

For local lights, particles, and neon, use `library/blender/roblox_effects.py`: author semantic markers on uniquely named mesh hosts. `export` produces `roblox-effects.json` and `roblox-effects.luau` beside FBX/GLB; Blender preview lights remain out of those mesh exports. The generated ModuleScript must be placed and required in Studio. `ParticleEmitter.LightEmission` is not world illumination; use `PointLight`/`SpotLight` or `SpotLight` for actual local lighting. Do not claim the sidecar was installed or run in Studio unless it was explicitly imported and verified. See `docs/roblox-lighting-vfx.md` for supported fields and caveats.
