# Changelog

## 2026-12-18
- Construido, validado, renderizado y exportado en Blender 5.2.2.
- Revisada la hoja de cuatro poses del colapso y generada evidencia GIF de los mismos samples.
- Documentado el alcance híbrido cinemático/físico y las comprobaciones pendientes en Roblox Studio.
- Añadí tres emisores ParticleEmitter de polvo, desactivados y con Rate 0, y bursts acotados al release de los tres paneles de techo. El runtime valida bindings/tamaño, emite una vez y `Reset()` limpia las partículas existentes. Sin pruebas Blender ni Studio en esta ronda; reservado para Luna.
