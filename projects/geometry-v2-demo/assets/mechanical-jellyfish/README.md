# Medusa mecánica

El fixture combina una traslación cíclica del root con ocho tentáculos: cuatro tubos curvos estáticos y cuatro cadenas de tres segmentos con retraso de fase desde la base hasta la punta. Las cadenas declaran doce canales Motor6D y un clip FBX `wave`; las luces, neón y partículas conservan su ruta de efectos. El nuevo rig y clip son fuente preparada, aún sin rebuild/validate/export en Blender 5.2.2.

Los archivos `jellyfish-float.mp4` y `jellyfish-float.gif` son evidencia histórica del root flotando antes del cambio. No muestran los nuevos tentáculos articulados. Round-trip del clip, contactos/jerarquía, presupuesto final, importación y playback de `wave` en Studio quedan pendientes de la sesión con Luna.

## Regenerar

```bash
python3 tools/studio.py quality mechanical-jellyfish --project geometry-v2-demo --target roblox --force-target
```

El comando construye, valida, renderiza y exporta el rig actualizado. Ejecuta luego `roblox-assembly.luau` y `roblox-effects.luau` sobre el modelo importado antes de reproducir `wave` con un `AnimationController`/`Animator`. El Animator debe confirmar los canales Motor6D; el movimiento del Empty raíz puede requerir un controlador adicional de root motion y no se da por reproducido por inferencia.
