# Pabellón de derrumbe

Pabellón modular de 16 piezas: 12 paneles de muro con liberación cinemática y tres piezas de techo con release físico; la base queda fija. El coordinador híbrido inicia ambos módulos, ofrece estado, reset y cleanup. La secuencia dura aproximadamente 2.3 s. El bake de Blender es un preview de trayectorias, no una simulación física. En Roblox, el release emite un burst de polvo por panel de techo (36 partículas cada uno) usando `ParticleEmitter:Emit`; los emisores tienen tasa cero y parten desactivados.

## Regenerar

```bash
python3 tools/studio.py quality collapse-pavilion --project motion-reference --target roblox --force-target
```

Blender 5.2.2 build/validate/render/export pasó. `evidence/pavilion-v4-motion-sheet.png` muestra cuatro estados bakeados y `evidence/motion-preview-motion.mp4` el preview continuo de Blender. Ninguno representa el asentamiento físico de los tres fragmentos en Roblox.

El runtime Luau aún no se ha ejecutado en Roblox Studio. El release físico detecta reposo con una sola conexión compartida; el coordinador actualiza `kinematic_settled` y `physical_settled` mientras el otro grupo sigue activo, termina en `settled`, y propaga `interrupted`, `reset_failed` o `controller_error`. Reset ancla, restaura pose/propiedades, limpia velocidades y borra las partículas activas. Quedan por verificar en Studio el estado importado, rutas, emisión/limpieza de polvo, colisiones/contactos, asentamiento, interrupción, reset y cleanup. El módulo físico entrega piezas al motor Roblox; no garantiza que aterricen como el preview.

El export incluye `destruction-runtime-config.luau` y `physical-release-config.luau`, listos para requerirse como ModuleScripts en Studio. Para ejecutar `projects/motion-reference/studio/pavilion-smoke.server.luau`, copia el modelo, los módulos `roblox-effects`, ambos runtimes, sus dos módulos `*-config` y `hybrid-destruction` dentro de `Workspace.AssetGeneratorPavilionSmoke`; coloca ahí el Script de smoke y ejecuta un servidor local. El script crea un piso temporal, inicia dos copias con desfase, reinicia una a mitad mientras la otra sigue activa, espera el asentamiento físico, verifica poses/velocidades/Anchored y prueba `Destroy()` idempotente. Output debe mostrar `collapse-pavilion dual-instance, physics, reset smoke PASS`; conserva el error completo si falla.
Las piezas físicas del techo aceptan `impulse` opcional en `physical_release`, expresado como velocidad inicial local en studs/s (máximo 100 por componente). El runtime aplica esa velocidad al liberar cada pieza, ponderada por su masa; gravedad y colisiones de Studio resuelven el asentamiento. El smoke `studio/pavilion-smoke.server.luau` comprueba el impulso configurado en dos instancias además del reset.
