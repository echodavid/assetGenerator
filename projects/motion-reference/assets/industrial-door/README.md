# Puerta industrial

Puerta editable de 1.76 × 0.24 × 2.2 m; marco fijo, hoja y pivote lateral. `motion.json` es la fuente de verdad para `open`/`close`: el eje local Z de Blender se convierte al eje Y vertical de Roblox antes de generar Motor6D. `animate` compila el mismo timeline a acciones Blender muestreadas, clips FBX y config runtime. El límite angular declarado restringe la hoja a −0.02…π/2 rad y se comprueba durante compilación y playback. Validate muestrea 25 poses por clip con BVH mundial entre hoja y marco; es una comprobación discreta de Blender, no sweep continuo ni física de Studio. La luz de aviso se enciende al abrir, permanece encendida y se apaga al final del cierre. El clip `warning-cycle` combina una vibración cíclica leve de la hoja cerrada con pulsos de luz repetidos.

## Regenerar

```bash
python3 tools/studio.py animate industrial-door --project motion-reference --spec projects/motion-reference/assets/industrial-door/motion.json
python3 tools/studio.py quality industrial-door --project motion-reference --target roblox --force-target
python3 tools/studio.py status industrial-door --project motion-reference
```

Evidencia histórica: Blender 5.2.2 build/validate/render/export y el round-trip FBX pasaron para `open`/`close` antes de agregar `warning-cycle` y hacer explícita la conversión de ejes. El GIF anterior también sirve como referencia visual del giro (el conversor previo mapeaba el eje Roblox Y a Blender Z), pero esos outputs no incluyen el tercer clip ni prueban el código actual; vuelve a ejecutar los comandos anteriores para los tres clips. Todavía no se ha reproducido en Roblox Studio: quedan por validar la conversión explícita, la articulación Motor6D, la replicación de articulación vía `C0` desde servidor, el orden `roblox-effects.apply` antes de `motion-runtime.bind`, y el comportamiento repetido/reset dentro del motor.

`evidence/industrial-door-open-close.gif` es una referencia de las diez poses muestreadas de apertura/cierre con la versión anterior del spec. No muestra `warning-cycle` ni acredita la ruta explícita actual; es evidencia Blender, no playback Roblox.
