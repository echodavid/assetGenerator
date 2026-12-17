---
name: blender-modeling
description: Build and edit source-controlled Blender assets with bpy and the local geometry library.
---

Inspect `library/blender/geometry.py` and `assembly.py` before writing primitives or transform code. Keep modeling in asset `source.py`, give parts stable semantic names, separate components that move independently, and use Blender modifiers or mesh operations where they improve editability. Validate numeric inputs before mutating the scene; avoid relying on selection state after complex operations. Run `build` then `validate`, and preserve logs and source. See `docs/architecture.md` for pipeline guarantees and gaps.
