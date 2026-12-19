# Portón industrial corredizo de dos hojas

Portón de 3.64 m de vano con dos hojas, guía superior y bastidor fijo. Las hojas usan dos `Motor6D` de tipo `joint_displacement`, ambos sobre X local, y un solo track de grupo deriva los desplazamientos opuestos con `value_scales: [-1, 1]`. El perfil trapezoidal acelera, mantiene velocidad central y frena; `open` retrae 1.8 m (6.43 studs) por hoja y `close` vuelve a cero. Los límites locales restringen la hoja izquierda a `[-6.43, 0]` studs y la derecha a `[0, 6.43]`. El runtime conserva las curvas y estados, y el mismo MotionSpec hornea preview Blender y clips FBX.

## Regenerar

```bash
python3 tools/studio.py animate paired-sliding-door --project motion-reference --spec projects/motion-reference/assets/paired-sliding-door/motion.json --quality
python3 tools/studio.py status paired-sliding-door --project motion-reference
```

Blender 5.2.2: build, validate, render y export pasan; 3 mallas, 864 triángulos, cero warnings y clearance de las dos hojas contra el bastidor aprobado en 49 muestras por clip. La hoja y los previews de [`evidence/`](evidence/) son evidencia de Blender. El runtime Luau y los FBX están generados, pero su playback en Roblox Studio sigue pendiente.

La [hoja de movimiento](evidence/paired-sliding-door-motion-sheet.png) y los MP4 `motion-preview-open/close.mp4` son evidencia Blender actual, no playback Roblox.

## Studio

Empaqueta el harness con `python3 tools/package_roblox_scripts.py paired-sliding-door --project motion-reference --studio-script studio/paired-sliding-door-smoke.server.luau`; importa `exports/model.glb` y `exports/roblox-scripts.rbxmx`, y mueve el Script de smoke junto al modelo y los ModuleScripts. El harness prueba open/close, ambos desplazamientos y Reset a mitad de apertura; consulta [el procedimiento y sus límites](../../STUDIO_VALIDATION.md#portón-corredizo-de-dos-hojas). Para validar también replicación y colisiones, usa dos clientes locales y verifica el vano libre. No registres Studio como aprobado hasta guardar evidencia de esa reproducción.
