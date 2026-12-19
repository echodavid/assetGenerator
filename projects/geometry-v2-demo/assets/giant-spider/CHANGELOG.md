# Changelog

## 2026-12-19
- El clip `walk` ahora se exporta con prioridad Roblox `Movement`; manifest y `animation-player.luau` conservan el mismo logical ID y prioridad. Añadí un smoke de Studio que comprueba playback y movimiento en las ocho cadenas Motor6D; requiere el ID publicado y queda pendiente de ejecutar en Luna.
- Regeneré build/validate/render/export con Blender 5.2.2 y revisé la hoja/contact sheet actuales; `visual_review` está `current`.

## 2026-12-18
- Ajustado `motion_check` para medir rotación de articulaciones en espacio local, sin exigirles traslación local. Se mantiene el gate de rotación para todas las articulaciones y los contactos mundiales.
- Build/validate/render/export pasó en Blender 5.2.2; se guardó hoja de movimiento y GIF de cinco muestras.
- Playback real de Roblox Studio pendiente.
