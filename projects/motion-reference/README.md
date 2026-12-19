# Motion reference

Tres rutas reproducibles de animación V4. Usa Blender 5.2.2 y el perfil Roblox vigente.

Vista comparativa de las seis muestras visuales disponibles: [`evidence/motion-cases-contact-sheet.png`](evidence/motion-cases-contact-sheet.png).

Procedimiento único para la siguiente sesión de Studio/Luna: [`STUDIO_VALIDATION.md`](STUDIO_VALIDATION.md). Ninguna ejecución Roblox se declara aprobada todavía.

MotionSpec puede declarar varios targets semánticos para el mismo `Motor6D` en ejes distintos; el runtime compone esos canales como una sola transformación y rechaza ejes repetidos o mezcla de rotación/desplazamiento. La reproducción de esas combinaciones aún requiere Studio.

**Estado de artefactos (18 dic 2026):** la CLI reporta build, validate, render y export como `stale` para `industrial-door`, `gait-biped` y `collapse-pavilion`. Los cambios recientes al pipeline/runtime no están en sus paquetes exportados; vuelve a ejecutar los comandos de regeneración indicados abajo antes de abrir/importar cualquier export.

## Puerta

```bash
python3 tools/studio.py animate industrial-door --project motion-reference --spec projects/motion-reference/assets/industrial-door/motion.json
python3 tools/studio.py quality industrial-door --project motion-reference --target roblox --force-target
```

Produce `open`/`close`, preview Blender, FBX con round-trip y controlador Motor6D con estado de luz. Studio playback pendiente.

## Bípedo

```bash
python3 tools/studio.py animate gait-biped --project motion-reference --spec projects/motion-reference/assets/gait-biped/motion.json
python3 tools/studio.py quality gait-biped --project motion-reference --target roblox --force-target
```

Gait IK con brazos, cuello `Motor6D` y retarget de 6 a 8 studs usando el mismo source. `walk`, `run`, `idle` y `look` tienen evidencia histórica de export/round-trip; `look-at` sigue pendiente de regeneración. `turn` usa el nuevo canal Luau `root_yaw`, y queda pendiente regenerar y probarlo en Studio. Es un blockout: reproducción en Studio sigue pendiente. Consulta el [README del asset](assets/gait-biped/README.md) para el estado y los artefactos por clip.

## Derrumbe híbrido

```bash
python3 tools/studio.py quality collapse-pavilion --project motion-reference --target roblox --force-target
```

Doce paneles se mueven por trayectorias y tres piezas de techo se entregan a release físico. Hay coordinador Play/Reset/Destroy; colisiones y comportamiento físico requieren Studio. Preview no es una simulación física.

Las hojas y GIF/MP4 de poses están en `evidence/` por asset. Los GIF son muestras discretas del render Blender, no capturas de Roblox. El caso multipodal `giant-spider` se mantiene en `projects/geometry-v2-demo/assets/giant-spider/`.

## Composición reutilizada

- `projects/geometry-v2-demo/assets/giant-spider/evidence/`: marcha por fases para 8 patas; contactos en Blender.
- `projects/geometry-v2-demo/assets/dragon/evidence/`: idle compuesto de cola y alas.
- `projects/geometry-v2-demo/assets/serpent/evidence/`: onda de rig skinned en el clip idle.

Estos ejemplos existentes pasan build/validate/render/export en Blender 5.2.2. Las vistas son previews Blender. Roblox Studio y el runtime importado siguen pendientes.
- `projects/geometry-v2-demo/assets/mechanical-jellyfish/evidence/`: previews históricos del root flotante. La nueva cadena articulada está pendiente de rebuild y no aparece aún en esos videos.
