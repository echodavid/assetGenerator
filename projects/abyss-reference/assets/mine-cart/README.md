# Mine cart

Prop reusable de carro de mina: caja abierta de madera, herrajes, drawbar, cuatro ruedas y mineral. Medidas físicas observadas: 1.358 × 2.185 × 1.28 m, un mesh combinado y 2,740 triángulos. Calidad Blender 5.2.2 `current`, cero warnings y revisión visual actual.

Para regenerar:

```bash
python3 tools/studio.py quality mine-cart --project abyss-reference --target roblox --force-target
```

La escena `mine-blockout` consume su `model.blend` mediante `dependencies` y `assembly.append_blend_asset`; su build se invalida si cambia este prop. El carro es estático y no tiene ruedas con física.
