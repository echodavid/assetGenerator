# Taquería Mexicana

Escena estilizada de taquería de barrio, creada en un proyecto independiente con unidades locales en metros. La fuente editable está en `assets/taqueria-completa/source.py`; los materiales, paleta, siluetas e intención de iluminación están en `style.json`.

La escena abre la fachada hacia -Y para mostrar cocina y salón. Incluye entrada frontal, mostrador, línea de plancha, campana, menú, aguas, tacos, patio, mesas, sillas, plantas, tejas, paños triangulares de hastial en ambos laterales, fascia de aleros y remates inclinados de rake. Los Empty bajo `taqueria_root` permiten recolocar el local o conectar futuras piezas.

```sh
python3 tools/studio.py quality taqueria-completa --project taqueria-mexicana
python3 tools/studio.py status taqueria-completa --project taqueria-mexicana
```

Es un blockout de escena: cocina, circulación, accesibilidad y colisión no están simuladas ni probadas dentro de un motor. Sus 39,720 triángulos sirven para una escena de inspección/PC; para móvil se necesita un pase de presupuesto, LOD y materiales.

Las vistas adicionales están en `assets/taqueria-completa/renders/showcase/`; `contact-sheet.jpg` reúne diez ángulos, incluidos patio, comida, techo, puerta y cocina. Los cinco personajes de esas imágenes son maniquíes blocky temporales de Blender. En Roblox Studio el place conectado ya contiene la escena importada y dos avatares R15, pero esta corrida no pudo capturar el viewport de Studio para confirmar visualmente su encuadre.
