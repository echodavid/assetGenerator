# Changelog

Cambios registrados manualmente para este asset.

## Unreleased

- Scaffold creado; todavía no se registra generación ni revisión.

## Wearer context for V6 dress review (2026-12-21)

- Added five schematic head/neck/torso/arm review meshes in the editable scene to make the garment read as worn. Every proxy explicitly disables generic, GLB and FBX export and records `fit_certified=false`.
- The exported dress stays one closed UV mesh with 16 pleats and 2,560 triangles. Build/validate/render/export are current; the new proxy/export regression passes 3/3.
- Review is current at silhouette 3/5, proportions 3/5 and materials 2/5. The proxy is blockout-only, arms remain schematic, and no R15 fit/cage/Studio claim is made.
