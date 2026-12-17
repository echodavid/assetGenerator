---
name: material-design
description: Create reusable, readable Blender materials consistent with a project art direction and export target.
---

Consult the injected `STYLE` palette first. Use `materials.palette_material(name, key, STYLE['palette'], roughness=..., metallic=...)` to convert project hex colors from sRGB to Blender linear color and retain palette metadata. Reuse named materials and keep roughness/metalness explicit. Use a small material set for game assets and distinguish material readability from mesh structure. Before export, check target support and avoid claiming procedural nodes or textures survive interchange unless verified by round trip. Record external texture source and license.

For a reusable image texture that exports through common pipelines, use `materials.procedural_noise_material(name, seed, color_low, color_high, resolution, scale, octaves, roughness, metallic)`. It returns a Principled material and a packed tileable PNG image, generated deterministically from the seed. The target mesh needs a usable active UV layer; this helper does not unwrap, and seams depend on the UV layout. Validate missing image files, render the result, and round-trip the chosen target format before claiming texture fidelity.

For a mesh without UVs, call `geometry.smart_uv_unwrap(obj, uv_name='UVMap', angle_limit_degrees=66, island_margin=0.02)` before assigning the texture. It invokes Blender's Smart UV Project, preserves selection and active-object state, and rejects collapsed UV faces. Inspect the render for stretching/seams; automatic islands are not a semantic texture atlas.
