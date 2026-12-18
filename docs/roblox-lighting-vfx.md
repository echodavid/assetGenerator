# Luces, neón y partículas para Roblox

Los perfiles de destino aplican cuotas propias del proyecto para luces reales, efectos sidecar y partes Neon (`max_roblox_lights`, `max_roblox_effects`, `max_neon_parts`). El export cuenta las declaraciones de `roblox-effects.json` y bloquea excesos con valores observados y límites. Las cuotas por defecto y por subperfil son presets de proyecto, no límites oficiales de Roblox; un override requiere motivo y queda versionado con el perfil aplicado.

## Estado de arte

- Blender `Light` ilumina renders de Blender, pero FBX/GLB no instala por sí solo `PointLight`, `SpotLight`, scripts ni `ParticleEmitter` dentro de Roblox. Se necesitan objetos del motor creados en Studio o un sidecar de integración.
- Un material emisivo de glTF puede conservar un aspecto brillante en consumidores compatibles, pero la emisión del material no equivale a iluminación dinámica del entorno. Roblox ofrece `SurfaceAppearance.EmissiveMaskContent`, `EmissiveTint` y `EmissiveStrength` para máscaras PBR; en modelos de color sólido, `Enum.Material.Neon` es el camino sencillo. Emisión/Neon tampoco reemplaza una fuente `PointLight` o `SpotLight`.
- Las fuentes Roblox `PointLight`, `SpotLight` y `SurfaceLight` iluminan objetos dentro de su alcance; el alcance está limitado a 120 studs. `SurfaceLight` emite desde una cara de un `BasePart`; si se parenta a un `Attachment`, se comporta como un foco. Conviene reservar sombras para pocas luces importantes. Véase [SurfaceLight](https://create.roblox.com/docs/reference/engine/classes/SurfaceLight) y [light sources](https://create.roblox.com/docs/effects/light-sources).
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

`add_roblox_particles(..., enabled=True)` y `add_roblox_beam(..., enabled=True)` / `add_roblox_trail(..., enabled=True)` conservan el estado de intención al instalarse. `mark_roblox_neon(mesh, color, enabled=True, off_color="#171C24")` conserva color encendido y apagado. Los helpers y el exportador exigen booleanos reales para estados persistidos; una cadena truthy como `"false"` produce un error y no enciende el neón por coerción. En Studio usa `Effects.setEnabled(model, false)` o `Effects.setEnabled(model, true)` para alternar las luces, partículas, beams, trails y piezas Neon registradas; el master switch no cambia la intención individual de cada efecto.

El anfitrión debe conservar `AssetGeneratorHostId` en la instancia importada; si no sobrevive a la importación, el módulo usa el nombre solo cuando es único. Los identificadores por defecto se derivan de la ruta jerárquica y las copias de un mismo ID reciben una derivación propia cuando su ruta es inequívoca. Si se duplica sin jerarquía distinguible, la exportación falla. Las posiciones de marcadores y extremos se expresan localmente respecto al anfitrión; el exportador aplica la escala efectiva del transform del anfitrión, convierte la base `(x,y,z)` a `(x,z,-y)` y aplica `export_scale` una vez. Los metadatos registran el método de conversión; la correspondencia del importador real queda por verificar en Studio. Los focos apuntan hacia abajo por defecto. Rango, brillo, tamaño, velocidad y vida se especifican en studs/segundos para Roblox.

Ejecuta `python3 tools/studio.py quality <asset> --project <proyecto> --target roblox`. Además de GLB y FBX, genera:

- `exports/roblox-effects.json`: datos revisables de luces y VFX.
- `exports/roblox-effects.luau`: módulo que, al ejecutarse, añade las luces/emisores a la copia del modelo y pone las piezas etiquetadas en `Neon`.

Importa geometría en Studio, coloca el ModuleScript generado junto al modelo y ejecútalo desde un Script del juego, por ejemplo:

```lua
local Effects = require(script.Parent.RobloxEffects)
Effects.apply(workspace.LampModel)
Effects.setEnabled(workspace.LampModel, false) -- apagar luces, VFX y superficies Neon
Effects.setEnabled(workspace.LampModel, true)  -- volver a encender
```

El módulo exige mappings únicos por atributo de host, con fallback a nombre único, para evitar efectos colocados silenciosamente en la pieza incorrecta. `Effects.apply` se puede repetir: tras validar mappings únicos, reconstruye el conjunto de efectos y elimina instancias anteriores que tengan el atributo `AssetGeneratorEffect`, incluidos efectos que ya no estén declarados; conserva attachments y objetos ajenos. Todos los anfitriones se comprueban antes de modificar la escena. Los efectos de exportaciones anteriores sin ese atributo no se eliminan automáticamente. La identificación usa [atributos de instancia de Roblox](https://create.roblox.com/docs/scripting/attributes). El pipeline no publica imágenes, no importa el modelo automáticamente y no modifica `Lighting`; agrega `BloomEffect` manualmente si la dirección artística quiere halos en cámara. La implementación se verifica como salida de Blender y contrato Luau estático, no como ejecución completa dentro de Roblox Studio.

Las cadenas Luau se codifican como UTF-8 con escapes decimales de tres dígitos para caracteres de control; JSON `\\uXXXX` no es sintaxis válida en cadenas Luau. La carga y la reaplicación del módulo se comprobaron en un modelo temporal de Roblox Studio; esto no verifica la importación de la lámpara ni la apariencia de sus efectos.

`add_roblox_light(..., kind="spot", direction=(x,y,z))` recibe una dirección local al anfitrión en ejes Blender; por defecto apunta hacia −Z. La vista previa de Blender y el attachment generado siguen esa dirección. En Roblox el foco utiliza `Face = Front`, correspondiente al eje −Z del attachment ([SpotLight](https://create.roblox.com/docs/reference/engine/classes/SpotLight)). `kind="surface"` crea `SurfaceLight`; como el sidecar lo parenta a un `Attachment`, Roblox lo trata como un foco. Por eso requiere `face="Top|Bottom|Left|Right|Front|Back"`, que elige una dirección cardinal local y se convierte en `Face = Front` sobre el attachment orientado.

`add_roblox_light` admite perfiles `constant`, `on_off`, `pulse`, `flicker`, `color_cycle`, `warning`, `breathing`, `random_flicker`, `broken_lamp`, `energy_surge` y `sequential_lights`. Cada luz conserva valores base, periodo, ciclo de trabajo y semilla en el sidecar. Para perfiles animados se puede llamar `Effects.start(model, {frequency = 10, maxDistance = 200})`: el módulo comparte una conexión Heartbeat entre modelos, limita actualizaciones y permite omitir la distancia. `Effects.stop(model)` detiene su actualización y `Effects.release(model)` también desconecta la caché; alternativamente, llama `Effects.update(model, elapsedSeconds)` desde tu propio scheduler. `update` rechaza tiempos no finitos para impedir que NaN o infinito contaminen color y brillo. El master switch conserva además la fase activa/inactiva calculada por `on_off` y `broken_lamp`, así que reactivar el modelo no enciende la luz antes de su siguiente estado activo. La caché se invalida ante cambios de descendientes; tras cambiar manualmente atributos de clasificación, llama `Effects.invalidate(model)`. El campo `enabled` controla el estado inicial y se exporta también en luces constantes. Esta nueva ruta de caché y scheduler requiere validación en Studio.

`Effects.apply` toma un snapshot de descendientes una vez para resolver todos los hosts, detectar IDs repetidos y retirar efectos generados previos; reutiliza ese inventario al construir la caché, en lugar de volver a recorrer el modelo por cada host/efecto. Un cambio estructural posterior invalida la caché y permite un nuevo recorrido al siguiente acceso.

`lighting.neon_curve(name, points, ...)` crea un tubo emisivo separado, lo marca para `Enum.Material.Neon` y, de forma opcional, distribuye hasta ocho PointLights equidistantes. `light_samples=0` conserva solo el tubo/emisión. `lighting.neon_text(name, text, ...)` crea un letrero extruido, lo convierte a Mesh para intercambio y conecta su material emisivo con el estado Neon ON/OFF del sidecar. Usa la fuente integrada de Blender (sin dependencia de fuentes externas); revisa caracteres disponibles y grosor en la revisión visual. `mark_roblox_neon` trata la malla marcada como una superficie de color sólido: duplica sus materiales para no afectar otros objetos y sustituye los inputs de color/emisión por los valores ON/OFF. Para texto o tubos con patrones PBR, hornea una máscara/material aparte. Ninguno de los helpers añade Bloom.

```python
from lighting import neon_text

sign = neon_text('shop_sign', 'OPEN 24/7', location=(0, 0, 2.5), size=0.65,
                 color='#35E7FF', emission_strength=4.0, extrude=0.025,
                 bevel_depth=0.004, enabled=True, off_color='#101820')
```

`vfx.add_roblox_beam(parent0, parent1, name, start, end, ...)` conecta posiciones locales de dos anfitriones con attachments y un `Beam`. `vfx.add_roblox_trail(parent, name, start, end, ...)` declara dos attachments en un anfitrión móvil y un `Trail`. Ambos se serializan como datos; `Effects.apply` resuelve los anfitriones por nombre único y actualiza los elementos que ya tengan el atributo `AssetGeneratorEffect`. Roblox requiere attachments que pertenezcan al Workspace; véanse [Beam](https://create.roblox.com/docs/reference/engine/classes/Beam) y [Trail](https://create.roblox.com/docs/reference/engine/classes/Trail).

En Studio se comprobó un foco con dirección local +X sobre una pieza girada 45°: `Attachment.CFrame.LookVector` y su dirección mundial coincidieron con las direcciones esperadas. Esta prueba usa una pieza temporal, no un modelo importado.
