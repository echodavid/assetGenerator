# Medusa mecánica

El fixture combina ocho tentáculos: cuatro tubos curvos estáticos y cuatro cadenas de tres segmentos con retraso de fase desde la base hasta la punta. Las cadenas declaran doce canales Motor6D y un clip FBX `wave`; `motion.json` compila además un loop `float-runtime` con root y las doce articulaciones (13 canales runtime). Las 13 pistas periódicas ahora se autoran con el generador `sine` (amplitud, ciclos, fase y muestras), y el compilador las hornea al mismo formato de canales/keys; ya no hay que editar listas repetidas de claves para ajustar amplitud o frecuencia.

**Blender 5.2.2:** build, validate, render y export pasan; las 12 juntas superan la comprobación de movimiento local y los loops cierran. Se exportan tres clips/variantes, incluidos `wave` FBX y `float-runtime` Luau. La inspección visual confirma que las cuatro cadenas se mueven y los otros cuatro tubos permanecen estáticos. Aro, núcleo y tubos estáticos tienen política `solid` basada en sus mallas cerradas; la calidad pasa sin advertencias topológicas. Studio no está conectado en esta sesión, así que importación y playback no están verificados.

Evidencia Blender actual: [MP4 de poses muestreadas](evidence/jellyfish-v4-sampled-poses.mp4), [GIF](evidence/jellyfish-v4-sampled-poses.gif), [hoja PNG](evidence/jellyfish-v4-motion-sheet.png). Son poses discretas a 4 fps, no captura continua de Studio. Los archivos `jellyfish-float.mp4` y `jellyfish-float.gif` siguen siendo evidencia histórica.

## Regenerar

```bash
python3 tools/studio.py animate mechanical-jellyfish --project geometry-v2-demo --spec projects/geometry-v2-demo/assets/mechanical-jellyfish/motion.json --quality
```

`animate --quality` compila el origen común; construye, valida, renderiza, exporta el rig y actualiza la evidencia Blender. La hoja visual fue revisada tras esta migración y está `current`. En Studio ejecuta `roblox-assembly.luau` y `roblox-effects.luau`, requiere `motion-runtime-config.luau` y enlázalo con `motion-runtime.luau`. Prueba el controlador `float-runtime` y luego el clip FBX `wave`; el Animator debe confirmar los doce Motor6D. Ninguno de esos pasos se ha verificado todavía.
