---
name: procedural-modeling
description: Design deterministic, parameterized asset generators and useful variations.
---

Expose meaningful dimensions, counts, and style choices through `PARAMETERS`; reject booleans, non-finite values, invalid ranges, and impossible combinations before creating geometry. Use `SEED` for every random choice and keep a fixed seed/configuration reproducible. Name generated objects semantically and report their component structure in `asset.json`. Test defaults, limits, invalid inputs, bounds, and at least two seeds before promoting reusable code to `library/blender`; document ranges and an example.

For terrain, prefer `generators.terrain_grid` as a reusable connected surface. It exposes XY dimensions/resolution, amplitude, frequency, octave falloff, lacunarity, seed, material and location. Treat it as open terrain geometry; add a separate skirt/base or biome layer only when the requested asset needs one.
