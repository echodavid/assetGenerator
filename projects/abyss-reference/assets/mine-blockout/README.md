# Mine blockout

Tramo de 10 × 20 × 4.6 m: entrada, túnel de 4 m de ancho, cuatro marcos de soporte y cámara al fondo. La compuerta tiene marco fijo, hoja separada y pivote vertical. Los clips `open` (1.4 s) y `close` (1.2 s) se compilan desde `motion.json` y exportan runtime Luau con bindings `Motor6D`.

Blender 5.2.2: build/validate/render/export `current`; 25 objetos, 324 triángulos, cero warnings. Revisión visual actual. Capturas interiores en `evidence/entrance.png` y `evidence/chamber.png`; hoja del movimiento en `renders/motion-sheet.png`. `render-interior.py` renderiza la entrada con la hoja apartada y la cámara con el estado cerrado.

Para regenerar ejecuta primero `animate` y después:

```bash
python3 tools/studio.py quality mine-blockout --project abyss-reference --target roblox --force-target
```

El manifest permanece `prepared_pending_studio_review`; no hay playback Roblox verificado. En Studio importa `exports/model.fbx`, aplica `roblox-assembly` y `roblox-effects`, carga `motion-runtime-config` y vincula `motion-runtime`; reproduce `open` y `close`, comprueba `GetState()`, reversión desde pose parcial, pivote, colisiones y paso libre. No declares la mina caminable hasta probar el personaje y las colisiones dentro del motor.
