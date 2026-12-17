---
name: geometry-validation
description: Validate Blender geometry and metadata against explicit dimensions, topology, hierarchy, and budgets.
---

Run `check` before Blender, then `build` and `validate`; inspect `validation.json` and `status`. Treat errors as blocking, dimension mismatch as a warning unless the task makes it a hard acceptance criterion, and thresholds as category/target-specific. Validation checks evaluated mesh counts, finite coordinates, degenerate triangles, dimensions, topology and shell orientation diagnostics, UV layer/zero-area face diagnostics, referenced external image files, declared object names/parents, optional expected pivot position/+Z axis, and budgets. UV absence/zero area is diagnostic because palette-only materials need no UVs. Missing referenced image files fail. This does not prove UV layout quality, material appearance, collisions, simulation or engine import.
