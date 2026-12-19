# Puerta industrial

Puerta editable de 1.76 × 0.24 × 2.2 m; marco fijo, hoja y pivote lateral. `motion.json` es la fuente de verdad para `open`/`close`: el eje local Z de Blender se convierte al eje Y vertical de Roblox antes de generar Motor6D. `animate` compila el mismo timeline a acciones Blender muestreadas, clips FBX y config runtime. El límite angular declarado restringe la hoja a −0.02…π/2 rad y se comprueba durante compilación y playback. La luz de aviso se enciende al abrir, permanece encendida y se apaga al final del cierre. El clip `warning-cycle` combina una vibración cíclica leve de la hoja cerrada con pulsos de luz repetidos.

## Regenerar

```bash
python3 tools/studio.py animate industrial-door --project motion-reference --spec projects/motion-reference/assets/industrial-door/motion.json
python3 tools/studio.py quality industrial-door --project motion-reference --target roblox --force-target
python3 tools/studio.py status industrial-door --project motion-reference
```

Blender 5.2.2 build/validate/render/export y el round-trip FBX para los dos clips pasan. `renders/motion-sheet.png` muestra nueve poses de apertura/cierre. La puerta no se ha importado ni reproducido en Roblox Studio: quedan pendientes validar el eje/dirección, la articulación Motor6D, el orden `roblox-effects.apply` antes de `motion-runtime.bind`, y el comportamiento repetido/reset dentro del motor.

`evidence/industrial-door-open-close.gif` anima las diez poses muestreadas de apertura y cierre; la hoja completa acompaña al GIF. Es evidencia de Blender, no playback Roblox.
