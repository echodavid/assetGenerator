---
name: asset-assembly
description: Assemble multi-part assets with stable hierarchy, attachment points, and functional pivots.
---

Model independently moving pieces as separate objects. Use `assembly.anchor`, `connect`, and `parent_keep_world` instead of guessed world-coordinate offsets where possible. `connect(..., align_orientation=True)` aligns both position and anchor frames; omit it to preserve the child's orientation. Alignment rejects singular or sheared anchor frames. This aligns geometry but does not create a physical joint. Define one root and declare semantic parts and parents in `asset.json`; keep attachment and joint intent explicit in source/metadata. Check world transforms, pivots, contact, and axis conventions for the actual use case; current automated validation confirms declared existence/parentage only, not physical function.

For architectural stairs, `generators.staircase` lays out separate treads and risers from run/rise/count and keeps them under one root. It adds `name_bottom` and `name_top` Empty attachment points at the route ends; align landings with `assembly.connect` and declare an Empty as `pivot` in `asset.json` when validation should check its parentage. This visual component does not assess building codes or accessibility.

`generators.architectural_module` composes named floor, front wall with door, back/side walls, side window, and gable roof under one root. Its side window is on +X and door on -Y; verify those axes and opening clearances against the placement plan before extending the module.
