# Abyss reference

Proyecto de integración para la primera zona de mina. Usa el perfil Roblox y estilo `generic-stylized`; la fuente editable del blockout está en `assets/mine-blockout/source.py`.

El tramo mide aproximadamente 10 × 20 × 4.6 m e integra túnel, cámara, soportes, compuerta articulada y un carro minero reutilizado desde `assets/mine-cart/model.blend` como dependencia declarada. El carro y la mina pasan build/validate/render/export en Blender 5.2.2 con cero warnings; la escena exporta 28 objetos y 3,088 triángulos. Las vistas están en `assets/mine-blockout/evidence/`; el movimiento de la compuerta se ve en `assets/mine-blockout/renders/motion-sheet.png`.

La compuerta usa `Motor6D` con clips `open` y `close`, pivote vertical y estados. Para regenerar:

```bash
python3 tools/studio.py animate mine-blockout --project abyss-reference --spec projects/abyss-reference/assets/mine-blockout/motion.json
python3 tools/studio.py quality mine-blockout --project abyss-reference --target roblox --force-target
```

El playback y las colisiones siguen pendientes de Roblox Studio. No se ha certificado el recorrido completo ni la llegada a la cámara: las vistas de Blender solo presentan composición, no simulan colisiones de personaje. El preview de la puerta sí se renderiza desde el MotionSpec actual; el controlador Roblox aún necesita la prueba manual consolidada descrita en el README del asset.
