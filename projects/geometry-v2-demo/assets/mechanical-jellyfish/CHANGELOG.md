# Changelog

## 2026-12-19
- Sumé el loop `ambient-wobble` como segunda ruta procedural para las doce juntas; usa gradientes 1D coherent-noise con seeds por miembro, amplitud creciente distal y cierre periódico. Blender 5.2.2 `animate --quality` pasa, round-trip FBX 12/12, hoja inspeccionada y evidencia MP4/PNG actualizada. El smoke Luau comprueba las juntas y `Reset` en Studio; sigue pendiente de ejecución.

Cambios registrados manualmente para este asset.

## Unreleased

- Scaffold creado; todavía no se registra generación ni revisión.
# 2026-12-18 — Articulated tentacles for V4

Four of the eight tendrils now use three-segment rigid chains with Motor6D bindings and a cyclic wave action; the other four retain curved static silhouettes. The asset manifest declares the rig, attachments, clip channels and local motion checks. Rebuild, Blender validation, FBX round-trip and Roblox playback have not yet been run after this change.
