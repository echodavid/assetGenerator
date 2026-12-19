# Medusa mecánica

El fixture combina ocho tentáculos: cuatro tubos curvos estáticos y cuatro cadenas de tres segmentos con retraso de fase desde la base hasta la punta. Las cadenas declaran doce canales Motor6D y un clip FBX `wave`; `motion.json` añade un loop de flotación del root que compila a preview Blender y runtime Luau (`float-runtime`). La fuente está preparada, aún sin compilar ni regenerar en Blender 5.2.2.

Los archivos `jellyfish-float.mp4` y `jellyfish-float.gif` son evidencia histórica; no muestran las nuevas cadenas articuladas ni el clip runtime. Round-trip de `wave`/`float-runtime`, contactos/jerarquía, presupuesto final, importación y playback de ambos quedan pendientes de la sesión con Luna.

## Regenerar

```bash
python3 tools/studio.py animate mechanical-jellyfish --project geometry-v2-demo --spec projects/geometry-v2-demo/assets/mechanical-jellyfish/motion.json
python3 tools/studio.py quality mechanical-jellyfish --project geometry-v2-demo --target roblox --force-target
```

`animate` compila el origen común; `quality` construye, valida, renderiza y exporta el rig. En Studio ejecuta `roblox-assembly.luau` y `roblox-effects.luau`, requiere `motion-runtime-config.luau` y enlázalo con `motion-runtime.luau`. Reproduce `float-runtime` con ese controlador y prueba `wave` por separado con `AnimationController`/`Animator`; no ejecutes ambos sobre el root hasta verificar cómo importa Studio el canal de raíz. El Animator debe confirmar los doce Motor6D. Ninguno de esos pasos se ha verificado todavía.
