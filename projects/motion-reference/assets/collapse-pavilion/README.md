# Pabellón de derrumbe

Pabellón modular de 16 piezas: 12 paneles de muro con liberación cinemática y tres piezas de techo con release físico; la base queda fija. El coordinador híbrido inicia ambos módulos, ofrece estado, reset y cleanup. La secuencia dura aproximadamente 2.3 s. El bake de Blender es un preview de trayectorias, no una simulación física. En Roblox, el release emite un burst de polvo por panel de techo (36 partículas cada uno) usando `ParticleEmitter:Emit`; los emisores tienen tasa cero y parten desactivados.

## Regenerar

```bash
python3 tools/studio.py quality collapse-pavilion --project motion-reference --target roblox --force-target
```

Blender 5.2.2 build/validate/render/export pasó. `evidence/collapse-motion-sheet.png` y `evidence/collapse-sampled-poses.gif` muestran cuatro muestras del colapso. El GIF no simula el movimiento continuo ni el release físico.

El runtime Luau aún no se ha ejecutado en Roblox Studio. El release físico ahora detecta reposo con una sola conexión compartida y el coordinador distingue `kinematic_settled`, `physical_settled` y `settled`; reset ancla, restaura pose/propiedades, limpia velocidades y borra las partículas activas. Quedan por verificar en Studio el estado importado, rutas, emisión/limpieza de polvo, colisiones/contactos, asentamiento, reset y cleanup. El módulo físico entrega piezas al motor Roblox; no garantiza que aterricen como el preview.
