# Changelog

## 2026-12-19
- `quality --target roblox --force-target` pasó build/validate/render/export en Blender 5.2.2; inspeccioné y renové la revisión del motion sheet. El clearance BVH mantiene las dos hojas fuera del bastidor en 49 muestras por clip.
- Añadí harness server-side de Studio para open/close, desplazamiento de ambas hojas y Reset durante una nueva apertura. El paquete se serializó; Studio real sigue pendiente.
