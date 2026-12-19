# Changelog

## 2026-12-19
- Declaré `active_joints` explícitos para el clip `walk` (24 joints Motor6D), regeneré el handoff con Blender 5.2.2 y verifiqué 49/49 bindings FBX round-trip. El smoke de ocho patas se serializó en Rojo 7.7.1; no hubo Studio conectado para playback.

## 2026-12-19
- El clip `walk` ahora se exporta con prioridad Roblox `Movement`; manifest y `animation-player.luau` conservan el mismo logical ID y prioridad. Añadí un smoke de Studio que comprueba playback y movimiento en las ocho cadenas Motor6D; requiere el ID publicado y queda pendiente de ejecutar en Luna.
- Regeneré build/validate/render/export con Blender 5.2.2 y revisé la hoja/contact sheet actuales; `visual_review` está `current`.

## 2026-12-18
- Ajustado `motion_check` para medir rotación de articulaciones en espacio local, sin exigirles traslación local. Se mantiene el gate de rotación para todas las articulaciones y los contactos mundiales.
- Build/validate/render/export pasó en Blender 5.2.2; se guardó hoja de movimiento y GIF de cinco muestras.
- Playback real de Roblox Studio pendiente.

## 2026-12-19
- Revisé el motion sheet vigente, renové `visual_review` y serialicé el paquete con el smoke `spider-walk-smoke` (Rojo 7.7.1). Blender 5.2.2 build/validate/render/export continúan `current`; playback Roblox sigue pendiente.
