---
name: roblox-export
description: Prepare Blender assets for Roblox and verify the actual Studio import where connected.
---

Check current Creator Hub requirements before deciding units, orientation, hierarchy, and material conversion. Use `--target roblox` for project presets, inspect FBX/GLB output and Blender round trip, and preserve the editable source. For source geometry modeled in studs, configure Studio Importer with World Up `Top` and Scale Unit `Stud`; the current preset uses FBX Z Forward/Y Up, `COPY` paths, and embedded textures. If Roblox Studio MCP is connected, import into a test place and inspect preview, scale, hierarchy, and warnings; Blender round trip alone is not proof of Studio behavior. Never upload or publish without explicit authorization. See `asset-workflow` for import guidance.
