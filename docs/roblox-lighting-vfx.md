# Luces, neón y partículas para Roblox

## Estado de arte

- Blender `Light` ilumina renders de Blender, pero FBX/GLB no instala por sí solo `PointLight`, `SpotLight`, scripts ni `ParticleEmitter` dentro de Roblox. Se necesitan objetos del motor creados en Studio o un sidecar de integración.
- Un material emisivo de glTF puede conservar un aspecto brillante en consumidores compatibles, pero la emisión del material no equivale a iluminación dinámica del entorno. Roblox ofrece `SurfaceAppearance.EmissiveMaskContent`, `EmissiveTint` y `EmissiveStrength` para máscaras PBR; en modelos de color sólido, `Enum.Material.Neon` es el camino sencillo. Emisión/Neon tampoco reemplaza una fuente `PointLight` o `SpotLight`.
- Las fuentes Roblox `PointLight`, `SpotLight` y `SurfaceLight` iluminan objetos dentro de su alcance; el alcance está limitado a 120 studs. Conviene reservar sombras para pocas luces importantes.
- `ParticleEmitter` requiere textura, un `BasePart` o `Attachment`, y animación de propiedades como `Rate`, `Lifetime`, `Speed`, `Size` y `Transparency`. `LightEmission` modifica la mezcla visual de partículas, pero **no ilumina el mundo**. El helper usa texturas integradas de humo/partículas para evitar una carga de imágenes o publicación adicional.
- Para efectos de producción con arte propio: empaquetar la malla emisiva en textura PBR, hornear una máscara emisiva y cargarla como recurso de imagen; valorar rendimiento y calidad gráfica por dispositivo. Eso necesita el flujo de recursos/imágenes de Roblox y permisos/publicación aparte.

## Uso

En `source.py`, anota una malla anfitriona y llama los helpers de `roblox_effects`:

```python
from roblox_effects import add_roblox_light, add_roblox_particles, mark_roblox_neon

# Separa la geometría emisiva en una malla nombrada propia.
mark_roblox_neon(neon_mesh, '#35E7FF')
add_roblox_light(lamp_body, 'lamp_glow', location=(0, 0, 0.25),
                 color='#FFF1C1', brightness=2.5, range_studs=18)
add_roblox_light(lamp_body, 'spot_down', kind='spot', location=(0, 0, 0.25),
                 color='#FFF1C1', brightness=3, range_studs=20, angle=55)
add_roblox_particles(lamp_body, 'floating_dust', preset='dust',
                     location=(0, 0, 0.5), rate=7)
```

El anfitrión debe ser una malla con nombre único en el modelo. La ubicación es local al anfitrión en ejes Blender; el exportador convierte `(x,y,z)` a `(x,z,-y)` y aplica `export_scale`. Los focos apuntan hacia abajo por defecto. Rango, brillo, tamaño, velocidad y vida se especifican en studs/segundos para Roblox.

Ejecuta `python3 tools/studio.py quality <asset> --project <proyecto> --target roblox`. Además de GLB y FBX, genera:

- `exports/roblox-effects.json`: datos revisables de luces y VFX.
- `exports/roblox-effects.luau`: módulo que, al ejecutarse, añade las luces/emisores a la copia del modelo y pone las piezas etiquetadas en `Neon`.

Importa geometría en Studio, coloca el ModuleScript generado junto al modelo y ejecútalo desde un Script del juego, por ejemplo:

```lua
local Effects = require(script.Parent.RobloxEffects)
Effects.apply(workspace.LampModel)
```

El módulo exige coincidencia única de nombres de anfitrión para evitar efectos colocados silenciosamente en la pieza incorrecta. No lo ejecutes varias veces sobre la misma instancia porque cada llamada crea nuevos efectos. El pipeline no publica imágenes, no importa el modelo automáticamente y no modifica `Lighting`; agrega `BloomEffect` manualmente si la dirección artística quiere halos en cámara. La implementación se verifica como salida de Blender y contrato Luau estático, no como ejecución completa dentro de Roblox Studio.
