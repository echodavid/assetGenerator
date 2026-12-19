# Motion reference

Siete rutas V4 reproducibles con Blender 5.2.2 y el perfil Roblox vigente. Las revisiones visuales corresponden a imágenes Blender, no a playback en Roblox.

## Estado del generador V4

El núcleo ya convierte `MotionSpec` declarativo en preview Blender, clips FBX/GLB y runtimes Luau para los backends compatibles. Los operadores compartidos cubren pivotes y sliders, perfiles de tiempo, eventos, root motion, IK/FABRIK con contactos, cadenas y grupos de fases, deformación articulada y release híbrido. Los casos de abajo ejercitan esas capacidades con geometría real y artefactos de salida; no son stubs.

En el árbol actual, las siete referencias de `motion-reference` (`industrial-door`, `paired-sliding-door`, `gait-biped`, `collapse-pavilion`, `rotor-fan`, `gear-pair` y `root-tilt-platform`) tienen build/validate/render/export y revisión visual actuales en Blender 5.2.2. Las composiciones `giant-spider`, `dragon`, `serpent` y `mechanical-jellyfish` también tienen artefactos Blender actuales. El bípedo verificó retarget de 6 a 8 studs y contactos en ambas proporciones. Los RBXMX y harnesses están preparados; importación y playback en Roblox Studio, además de física real del pabellón, siguen pendientes.

La CLI compila assets cuyo `source.py`, `asset.json` y `motion.json` describen el modelo y el movimiento. Codex interpreta la petición y escribe/reutiliza esos archivos; la CLI local es determinista y no convierte texto libre en un asset por sí sola. Usa `animate --quality --package-roblox` para producir preview, export y paquete en una ejecución. La lista compacta de integración y pruebas Studio está en [`STUDIO_VALIDATION.md`](STUDIO_VALIDATION.md).

Vista comparativa: [`evidence/motion-cases-contact-sheet.png`](evidence/motion-cases-contact-sheet.png). Procedimiento Studio: [`STUDIO_VALIDATION.md`](STUDIO_VALIDATION.md). No hay una instancia de Roblox Studio conectada en esta sesión, así que importación y playback siguen pendientes.

MotionSpec permite varios targets semánticos para el mismo `Motor6D` en ejes distintos; el runtime los compone en una transformación por junta y rechaza ejes repetidos o mezcla de rotación/desplazamiento. Esta ruta ya genera paquetes en Blender, pero necesita el smoke de Studio del checklist.

El root también admite `root_rotation` con ángulos Euler locales Blender XYZ en radianes, además de `root_translation` y `root_yaw`. El preview hornea los tres componentes y el runtime convierte X/Y/Z a los ejes locales Roblox; útil para inclinar o voltear el modelo completo. No combines `root_rotation` y `root_yaw` en un mismo clip para evitar dos fuentes de orientación sobre el mismo root.

Un track `constant_velocity` describe un giro por `speed_rad_s`; el compilador genera el muestreo lineal y exige vueltas enteras en loops para `joint_angle`/`root_yaw`. Los grupos aceptan `speed_scales` para relaciones angulares como engranes y `phase_offsets_rad` para las poses iniciales. [`gear-pair`](assets/gear-pair/) demuestra una relación −1:2 completa desde MotionSpec a preview, runtime Luau y FBX. Studio aún debe confirmar la rotación real tras importar.

## Puerta

```bash
python3 tools/studio.py animate industrial-door --project motion-reference --quality
```

Este es el flujo recomendado: compila MotionSpec y ejecuta build/validate/render/export en una llamada. Produce `open`/`close` y `warning-cycle`, preview Blender, FBX con round-trip y controlador Motor6D con estado de luz. La hoja y el MP4 de `warning-cycle` muestran el emisor y el estado por muestra; es una visualización Blender del estado runtime, no un test de Luau. Las 25 muestras BVH por clip no detectaron cruces con el marco; tamaño validado: 1.76 × 0.24 × 2.2 m. Playback Studio pendiente.

## Portón corredizo de dos hojas

```bash
python3 tools/studio.py animate paired-sliding-door --project motion-reference --spec projects/motion-reference/assets/paired-sliding-door/motion.json --quality
```

El caso comprueba un track grupal con `value_scales: [-1, 1]`: dos sliders se desplazan en direcciones opuestas mediante perfil trapezoidal. Blender 5.2.2 pasa build/validate/render/export, y el check BVH de clearance verifica los dos clips en 49 muestras. Incluye [hoja de movimiento](assets/paired-sliding-door/evidence/paired-sliding-door-motion-sheet.png), [video de apertura](assets/paired-sliding-door/evidence/paired-sliding-door-open.mp4) y [video de cierre](assets/paired-sliding-door/evidence/paired-sliding-door-close.mp4). Runtime Luau está generado; Studio pendiente. Véase el [README del asset](assets/paired-sliding-door/README.md) y su [procedimiento Studio](STUDIO_VALIDATION.md#porton-corredizo-de-dos-hojas).

## Bípedo

```bash
python3 tools/studio.py animate gait-biped --project motion-reference --spec projects/motion-reference/assets/gait-biped/motion.json
python3 tools/studio.py quality gait-biped --project motion-reference --target roblox --force-target
```

Gait IK con brazos, cuello `Motor6D`, retarget de 6 a 8 studs y seis clips (`walk`, `run`, `idle`, `look`, `look-at`, `turn`). Blender 5.2.2 pasó validación y round-trip de los clips; el `turn` usa `root_yaw` runtime. Es un blockout rígido, no un rig R15 de producción. El harness `studio/biped-layer-smoke.server.luau` prueba en Studio la composición concurrente `walk` + `look` cuando se completan los IDs publicados; Studio playback y retarget importado siguen pendientes. Consulta el [README del asset](assets/gait-biped/README.md) y el [procedimiento Studio](STUDIO_VALIDATION.md#bípedo).

La variante de 8 studs tiene [reporte de calidad y contactos](assets/gait-biped/evidence/gait-8-stud-validation.json) y [hoja de movimiento](assets/gait-biped/evidence/gait-8-stud-motion-sheet.png): dimensions dentro del 5%, drift de apoyo menor que 0.00008 y error de superficie menor que 0.00067 (tolerancias 0.01). Es evidencia Blender; no valida el FBX en Roblox.

## Rotación 3D del root

[`root-tilt-platform`](assets/root-tilt-platform/) muestra un solo objeto que cabecea y se recupera desde un pivote inferior con `root_rotation` Euler XYZ local, marker y estado final. Blender 5.2.2 pasó build/validate/render/export; su [hoja de contacto](assets/root-tilt-platform/evidence/root-tilt-contact-sheet.png), [hoja de movimiento](assets/root-tilt-platform/evidence/root-tilt-motion-sheet.png) y [MP4](assets/root-tilt-platform/evidence/root-tilt-tip-recover.mp4) son previews Blender. El [harness Studio](STUDIO_VALIDATION.md#root-motion-euler-3d) está listo; falta playback real.

## Derrumbe híbrido

```bash
python3 tools/studio.py quality collapse-pavilion --project motion-reference --target roblox --force-target
```

Doce paneles se mueven por trayectorias y tres piezas de techo se entregan a release físico con impulso inicial por fragmento, luego gravedad y colisiones las asientan. El vector se serializa en `physical-release-config.luau`; el smoke Studio comprueba su velocidad inicial, instancias independientes y reset. Blender 5.2.2 valida la ruta cinemática/export, pero no simula el release físico real.

## Evidencia Blender regenerada

Los MP4 `motion-preview-*` renderizan cuadros consecutivos de Blender a 24 fps. Los GIF y `*-sampled-poses` son secuencias discretas. Ninguno es captura ni playback de Studio.

| Caso | MP4 Blender actual | Hoja de movimiento actual |
| --- | --- | --- |
| Puerta | [open](assets/industrial-door/evidence/motion-preview-open.mp4), [close](assets/industrial-door/evidence/motion-preview-close.mp4), [warning](assets/industrial-door/evidence/motion-preview-warning-cycle.mp4) | [PNG](assets/industrial-door/evidence/door-v4-motion-sheet.png) |
| Portón corredizo | [open](assets/paired-sliding-door/evidence/motion-preview-open.mp4), [close](assets/paired-sliding-door/evidence/motion-preview-close.mp4) | [PNG](assets/paired-sliding-door/evidence/paired-sliding-door-motion-sheet.png) |
| Bípedo | [walk](assets/gait-biped/evidence/motion-preview-walk.mp4), [run](assets/gait-biped/evidence/motion-preview-run.mp4), [look](assets/gait-biped/evidence/motion-preview-look.mp4) | [PNG](assets/gait-biped/evidence/biped-v4-motion-sheet.png) |
| Pabellón | [colapso bakeado](assets/collapse-pavilion/evidence/motion-preview-motion.mp4) | [PNG](assets/collapse-pavilion/evidence/pavilion-v4-motion-sheet.png) |
| Rotor | [spin](assets/rotor-fan/evidence/motion-preview-spin.mp4) | [PNG](assets/rotor-fan/evidence/rotor-fan-motion-sheet.png) |
| Engranes | [engage](assets/gear-pair/evidence/motion-preview-engage.mp4) | [PNG](assets/gear-pair/evidence/gear-pair-motion-sheet.png) |

Previews continuos por clip: [puerta (abrir, cerrar, ciclo de advertencia)](assets/industrial-door/evidence/), [bípedo (idle, look, look-at, run, turn, walk)](assets/gait-biped/evidence/), [colapso del pabellón](assets/collapse-pavilion/evidence/motion-preview-motion.mp4), [rotor continuo](evidence/rotor-fan-spin.mp4) y [medusa (float-runtime, wave, settle)](../../geometry-v2-demo/assets/mechanical-jellyfish/evidence/).

El caso multipodal `giant-spider` se mantiene en `projects/geometry-v2-demo/assets/giant-spider/`.

## Composición reutilizada

- `projects/geometry-v2-demo/assets/giant-spider/evidence/`: marcha por fases para 8 patas; contactos en Blender.
- `projects/geometry-v2-demo/assets/dragon/evidence/`: idle compuesto de cola y alas.
- `projects/geometry-v2-demo/assets/serpent/evidence/`: onda de rig skinned en el clip idle.

Selección de referencias compuestas vigente en Blender 5.2.2 (build/validate/render/export y revisión visual `current`):

- [`giant-spider`](../../geometry-v2-demo/assets/giant-spider/evidence/spider-walk-samples-sheet.png), [GIF](../../geometry-v2-demo/assets/giant-spider/evidence/spider-walk-samples.gif) y [MP4 continuo](../../geometry-v2-demo/assets/giant-spider/evidence/motion-preview-walk.mp4): marcha por fases de ocho patas y contactos verificados en Blender.
- [`dragon`](../../geometry-v2-demo/assets/dragon/evidence/dragon-idle-motion-sheet.png), [GIF](../../geometry-v2-demo/assets/dragon/evidence/dragon-idle-samples.gif) y [MP4 continuo](../../geometry-v2-demo/assets/dragon/evidence/motion-preview-idle.mp4): idle con cola y alas articuladas.
- [`mechanical-jellyfish`](../../geometry-v2-demo/assets/mechanical-jellyfish/evidence/jellyfish-v4-motion-sheet.png), [GIF](../../geometry-v2-demo/assets/mechanical-jellyfish/evidence/jellyfish-v4-sampled-poses.gif), [wave MP4](../../geometry-v2-demo/assets/mechanical-jellyfish/evidence/motion-preview-wave.mp4), [float MP4](../../geometry-v2-demo/assets/mechanical-jellyfish/evidence/motion-preview-float-runtime.mp4) y [settle MP4](../../geometry-v2-demo/assets/mechanical-jellyfish/evidence/motion-preview-settle.mp4): cuatro cadenas articuladas; `settle` es un clip Blender/FBX one-shot, separado del runtime Luau.
- [`serpent`](../../geometry-v2-demo/assets/serpent/evidence/serpent-idle-motion-sheet.png), [GIF](../../geometry-v2-demo/assets/serpent/evidence/serpent-idle-samples.gif) y [MP4 continuo](../../geometry-v2-demo/assets/serpent/evidence/motion-preview-idle.mp4): onda skinned de ocho huesos; `idle.fbx` pasa round-trip Blender y `idle` GLB queda documentado solo como intercambio. Studio pendiente.

Los PNG/MP4/GIF son renders/previews de Blender, no capturas ni playback de Roblox Studio. La importación runtime y Studio siguen pendientes.
