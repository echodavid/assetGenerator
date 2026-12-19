# Gear pair

Referencia de mecanismo con engranes de 12 y 24 dientes, pivotes explícitos y una sola pista `constant_velocity`. La rueda pequeña avanza a π rad/s y la grande a −π/2 rad/s: relación angular −1:2 y cierre exacto del ciclo en cuatro segundos.

```bash
python3 tools/studio.py animate gear-pair --project motion-reference --spec projects/motion-reference/assets/gear-pair/motion.json --quality
```

`speed_scales` expresa la relación de velocidad por target; `phase_offsets_rad` puede ajustar la pose inicial. El compilador expande el grupo a tracks normales, hornea las claves, comprueba cierre y límites de muestreo, y alimenta preview, mecanismo Roblox y FBX.

El ejemplo valida y exporta con Blender 5.2.2. Revisa `renders/motion-sheet.png`, `renders/motion-preview-engage.mp4` y `exports/animations/engage.fbx`. Studio playback continúa pendiente, por lo que este asset demuestra el flujo del generador y round-trip de Blender, no física de contacto del motor.

Evidencia copiable: [hoja PNG](../../evidence/gear-pair-motion-sheet.png), [preview MP4](../../evidence/gear-pair-engage.mp4) y [vistas de modelo](../../evidence/gear-pair-contact-sheet.png).
