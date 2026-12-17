---
name: emissive-assets
description: Diseña lámparas, neón, cristales y efectos que necesitan emisión visible y luz real en Roblox.
---

# Assets emisivos

## Cuándo usarla

Úsala para neón, luminarias, ojos o núcleos luminosos, cristales, portales y efectos con luz real. Carga `docs/roblox-lighting-vfx.md` para límites y el contrato del sidecar.

## Herramientas

- `lighting.neon_curve`: tubo emisivo editable, Material Neon de Roblox y hasta ocho PointLights distribuidas a lo largo de la curva.
- `roblox_effects.add_roblox_light`: PointLight, SpotLight o SurfaceLight con dirección, cara, estado y perfil opcional.
- `vfx.add_roblox_particles`, `vfx.add_roblox_beam`, `vfx.add_roblox_trail`: efectos del motor declarados desde Blender.
- `mark_roblox_neon`: etiqueta una malla emisiva separada.

## Flujo

1. Separa carcasa, superficie emisiva y fuentes dinámicas en componentes distintos.
2. Usa curvas o mallas para la forma emisiva; no añadas una luz por vértice.
3. Declara fuentes con nombre estable, anfitrión, rango, brillo, orientación y sombras explícitos.
4. Para perfiles animados (`pulse`, `on_off`, `warning`, entre otros), ejecuta `Effects.update(model, elapsedSeconds)` desde un único ciclo de actualización del juego.
5. Ejecuta `studio.py quality` y revisa `exports/roblox-effects.json` y `.luau`. El sidecar requiere instalación manual en Roblox Studio.

## Errores habituales

- Material Neon y emisión no iluminan el entorno por sí solos.
- ParticleEmitter, Beam y Trail son visuales; no sustituyen PointLight, SpotLight o SurfaceLight.
- El brillo de Blender y el de Roblox usan escalas distintas.
- Una curva no recibe bloom automáticamente; bloom es un efecto de cámara independiente.
- Beams y Trails necesitan attachments válidos que sobrevivan al movimiento de sus piezas.

## Validación

Revisa orientación y anfitriones en el JSON, unicidad de nombres, límites de rango/luz y la ubicación local exportada. En Studio, comprueba cobertura, orientación, sombras, rendimiento y perfiles en ejecución; el round-trip Blender no demuestra esos comportamientos.
