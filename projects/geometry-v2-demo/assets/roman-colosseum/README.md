# Coliseo romano procedural

Escena completa de validación para `expansion.md`, con fuentes editables en `source.py` y brief en `projects/geometry-v2-demo/designs/roman-colosseum.json`.

## Componentes generados

- Arena elíptica abierta con marcas de competición.
- **3,320 bloques asiento individuales** en 25 filas útiles, divididas por dos galerías.
- Ocho escalinatas radiales continuas entre las plazas.
- Fachada de tres niveles, 72 vanos por nivel, arcos segmentados, pilares, galerías y ático.
- 16 braseros con llama geométrica naranja/dorada emisiva, 16 PointLights con perfil `flicker` y 8 emisores de chispas en el sidecar Roblox.
- 14 mallas semánticas bajo un root para mantener la escena ordenada y editable.

## Evidencia local

`python3 tools/studio.py quality roman-colosseum --project geometry-v2-demo` pasa build, validación, render y export. La última validación midió 93,496 triángulos, 62,097 vértices y dimensiones físicas 57.39 × 46.15 × 17.25 m; está dentro del presupuesto de inicio de escena Roblox configurado en este repositorio y sin avisos de dimensión.

El test `test_roman_colosseum_scene_has_seating_circulation_fire_and_budgeted_exports` reconstruye la escena, exige >=3,000 plazas, ocho pasillos, límites de geometría, los 16 focos y ocho emisores, y reimporta GLB/FBX en Blender para comprobar las 14 mallas y los componentes clave.

Renders principales:

- `renders/contact-sheet.png`: seis vistas automáticas.
- `renders/interior-arena-north.png` y `renders/interior-arena-south.png`: vistas a nivel de arena, 1280 × 960.
- `renders/exterior-courtyard.png`: vista exterior completa, 1280 × 960.

Para regenerar las tres vistas interiores/exteriores después de `quality`:

```sh
/Volumes/david/Blender.app/Contents/MacOS/Blender --background \
  projects/geometry-v2-demo/assets/roman-colosseum/model.blend \
  --python projects/geometry-v2-demo/render_roman_colosseum_views.py -- \
  projects/geometry-v2-demo/assets/roman-colosseum/model.blend
```

Las plazas son bloques de piedra sin respaldos; la escena no contiene avatares. El sidecar declara efectos Roblox, pero todavía hace falta probar en Studio su aspecto, la escala final, el movimiento por los pasillos y la postura real de avatares sentados.
