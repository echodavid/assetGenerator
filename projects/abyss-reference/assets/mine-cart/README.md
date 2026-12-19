# Mine cart

Prop reusable de carro de mina: caja abierta de madera, herrajes, drawbar, cuatro ruedas y mineral. Medidas físicas observadas: 1.358 × 2.185 × 1.28 m, un mesh combinado y 2,740 triángulos. Incluye un clip `rail-run` de tres segundos, generado desde un `path_follow` declarativo y compilado a traslación/yaw root runtime. El clip es un ejemplo del contrato de movimiento del AssetGenerator; no convierte las ruedas en cuerpos físicos.

Para regenerar:

```bash
python3 tools/studio.py quality mine-cart --project abyss-reference --target roblox --force-target
```

El archivo fuente del movimiento es [`motion.json`](motion.json). Se compila y previsualiza con:

```bash
python3 tools/studio.py animate mine-cart --project abyss-reference --spec projects/abyss-reference/assets/mine-cart/motion.json
python3 tools/studio.py quality mine-cart --project abyss-reference --target roblox --force-target
```

El track `path_follow` usa puntos Catmull-Rom en coordenadas Blender Z-up. El muestreo adaptativo respeta `spatial_tolerance`, `angular_tolerance` y `max_keys`, y obtiene yaw desde la tangente horizontal relativa a `forward_axis`. `rail-run` declara perfil trapezoidal para acelerar/frenar; sus 23 claves runtime mantienen el evento `arrived` en 3 s. El backend actual anima yaw y traslación del root; roll/pitch y conducción física de ruedas quedan fuera del canal. La previsualización generada en Blender es evidencia local y requiere reproducción de runtime en Studio.

La escena `mine-blockout` consume su `model.blend` mediante `dependencies` y `assembly.append_blend_asset`; su build se invalida si cambia este prop. Esta escena de blockout usa el carro como geometría estática.

Evidencia de preview: [`motion-sheet.png`](renders/motion-sheet.png) y [`motion-preview-rail-run.mp4`](renders/motion-preview-rail-run.mp4).
