# Portón industrial corredizo de dos hojas

Portón de 3.64 m de vano con dos hojas, guía superior y bastidor fijo. Las hojas usan dos `Motor6D` de tipo `joint_displacement`, ambos sobre X local, y un solo track de grupo deriva los desplazamientos opuestos con `value_scales: [-1, 1]`. El perfil trapezoidal acelera, mantiene velocidad central y frena; `open` retrae 1.8 m (6.43 studs) por hoja y `close` vuelve a cero. Los límites locales restringen la hoja izquierda a `[-6.43, 0]` studs y la derecha a `[0, 6.43]`. El runtime conserva las curvas y estados, y el mismo MotionSpec hornea preview Blender y clips FBX.

## Regenerar

```bash
python3 tools/studio.py animate paired-sliding-door --project motion-reference --spec projects/motion-reference/assets/paired-sliding-door/motion.json --quality
python3 tools/studio.py status paired-sliding-door --project motion-reference
```

Blender 5.2.2: build, validate, render y export pasan; 3 mallas, 864 triángulos, cero warnings y clearance de las dos hojas contra el bastidor aprobado en 49 muestras por clip. La hoja y los previews de [`evidence/`](evidence/) son evidencia de Blender. El runtime Luau y los FBX están generados, pero su playback en Roblox Studio sigue pendiente.

Studio: importa `exports/model.glb`, añade `roblox-assembly.luau`, `motion-runtime-config.luau` y `motion-runtime.luau` como ModuleScripts; ejecuta `roblox-assembly.apply(model)`, enlaza `motion-runtime.bind(model, config, {jointWriteMode = "replicated_c0"})`, luego reproduce `open`, `close`, interrupción de `open` con `close`, `Pause`, `Resume`, `Reset` y `Destroy`. Confirma ambos `Motor6D`, el sentido opuesto, el vano libre y el estado final desde un cliente. No registres Studio como aprobado hasta guardar evidencia de esa reproducción.
