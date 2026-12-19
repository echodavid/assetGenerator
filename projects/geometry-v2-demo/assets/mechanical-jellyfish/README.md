# Medusa mecánica

El fixture combina ocho tentáculos: cuatro tubos curvos estáticos y cuatro cadenas de tres segmentos con retraso de fase desde la base hasta la punta. Las cadenas declaran doce canales Motor6D y un clip FBX `wave`; `motion.json` compila además `float-runtime` con root y las doce articulaciones. Un clip `ambient-wobble` aplica ruido coherente determinista con seed y `seed_offsets` distintos por junta, conservando el cierre del loop y amplitud creciente hacia las puntas. `settle` usa `damped_oscillator` one-shot para que las doce juntas se asienten tras una sacudida; `backend: blender_fbx` lo mantiene en export/preview esquelético y fuera del runtime de mecanismos Luau.

**Blender 5.2.2:** build, validate, render y export pasan; las 12 juntas superan la comprobación de movimiento local y los loops cierran. Se exportan `wave`, `float-runtime`, `ambient-wobble` y `settle` a FBX; `float-runtime` y `ambient-wobble` generan controlador Luau, mientras `settle` está asignado explícitamente a `blender_fbx`. La inspección visual confirma que las cuatro cadenas se mueven y los otros cuatro tubos permanecen estáticos. Aro, núcleo y tubos estáticos tienen política `solid` basada en sus mallas cerradas; la calidad pasa sin advertencias topológicas. Studio no está conectado en esta sesión, así que importación y playback no están verificados.

Evidencia Blender actual: [hoja PNG](evidence/jellyfish-v4-motion-sheet.png), [wave MP4](evidence/motion-preview-wave.mp4), [float-runtime MP4](evidence/motion-preview-float-runtime.mp4), [ambient-wobble MP4](evidence/motion-preview-ambient-wobble.mp4) y [settle MP4](evidence/motion-preview-settle.mp4). El GIF/MP4 `jellyfish-v4-sampled-poses` contiene poses discretas a 4 fps, no captura continua de Studio. Los archivos `jellyfish-float.mp4` y `jellyfish-float.gif` siguen siendo evidencia histórica.

## Regenerar

```bash
python3 tools/studio.py animate mechanical-jellyfish --project geometry-v2-demo --spec projects/geometry-v2-demo/assets/mechanical-jellyfish/motion.json --quality
```

`animate --quality` compila el origen común; construye, valida, renderiza, exporta el rig y actualiza la evidencia Blender. Los MP4 son previews de Blender. En Studio ejecuta `roblox-assembly.luau` y `roblox-effects.luau`, requiere `motion-runtime-config.luau` y enlázalo con `motion-runtime.luau`. `studio/jellyfish-noise-smoke.server.luau` reproduce `ambient-wobble`, comprueba que las 12 Motor6D cambian y que `Reset` recupera la pose; ejecútalo en un servidor local y guarda Output. Luego prueba `float-runtime` y los clips FBX `wave` y `settle`. El smoke está preparado, no ejecutado; ningún playback está verificado todavía.
