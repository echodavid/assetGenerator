# Mine blockout

Tramo de 10 × 20 × 4.6 m: entrada, túnel de 4 m de ancho, cuatro marcos de soporte y cámara al fondo. La compuerta tiene marco fijo, hoja separada y pivote vertical. Los clips `open` (1.4 s) y `close` (1.2 s) se compilan desde `motion.json` y exportan runtime Luau con bindings `Motor6D`.

El asset declara el BLEND de `assets/mine-cart/model.blend` como dependencia y lo coloca junto al lateral de la cámara, sobre dos rieles; queda fuera del eje central. Blender 5.2.2: build/validate/render/export `current`; 28 objetos, 3,088 triángulos, cero warnings. Revisión visual actual. Capturas interiores en `evidence/entrance.png`, `evidence/chamber.png` y `evidence/ore-cart.png`; hoja del movimiento en `renders/motion-sheet.png`. `render-interior.py` crea las vistas de inspección, incluida la puerta apartada y el carro.

Las capturas de cámara son presentacionales. No certifican tránsito: la ruta completa, paso por la compuerta, colisiones del carro/rieles y llegada a la cámara aún requieren caminarla con el personaje de Studio. La inspección geométrica exploratoria no produjo un informe fiable y se retiró; no se debe presentar como evidencia de navegabilidad.

Para regenerar ejecuta primero `animate` y después:

```bash
python3 tools/studio.py quality mine-blockout --project abyss-reference --target roblox --force-target
```

El manifest permanece `prepared_pending_studio_review`; no hay playback Roblox verificado. En Studio importa `exports/model.fbx`, aplica `roblox-assembly` y `roblox-effects`, carga `motion-runtime-config` y vincula `motion-runtime`; reproduce `open` y `close`, comprueba `GetState()`, reversión desde pose parcial, pivote, colisiones y camina desde el exterior por la entrada hasta la cámara. Comprueba específicamente el umbral túnel-cámara, el techo, los marcos, el carro y sus rieles. No declares la mina caminable hasta pasar este recorrido dentro del motor.
