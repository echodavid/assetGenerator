# Benchmark de generación asistida

Este directorio define el protocolo y ofrece una CLI para iniciar/cerrar ejecuciones y resumir mediciones. Hay una muestra exploratoria por condición para `prop-01`; aún no hay una comparación válida ni suficientes repeticiones. No convertir estos datos ni una puntuación estética subjetiva en evidencia de superioridad.

## Muestras exploratorias actuales

| Condición | Ejecución | Tiempo de pared | Pipeline Blender | Aceptación técnica |
|---|---|---:|---:|---|
| A | [`prop-01-a-425e429c`](runs/prop-01-a-425e429c/record.json) | 100.414 s | 7.584 s | pass |
| B | [`prop-01-b-e4172419`](runs/prop-01-b-e4172419/record.json) | 174.956 s | 7.830 s | pass |
| C | [`prop-01-c-ec7b83d3`](runs/prop-01-c-ec7b83d3/record.json) | 327.828 s | 6.734 s | pass |

Solo hay `n=1` en cada condición. El orden fue C → B → A, el mismo contexto Codex conservó los resultados anteriores, la revisión visual fue hecha por un único evaluador no ciego y no se midieron tokens. Por ello los tiempos no son una comparación aislada ni causal. La ejecución A describe el procedimiento sin invocar skills especializadas ni la biblioteca, pero el contexto persistente es una desviación del aislamiento ideal. Se requieren ejecuciones independientes, orden alternado y al menos tres repeticiones por condición y tarea antes de interpretar diferencias.

`architecture-01` también tiene una sola muestra C: [`architecture-01-c-23a47efb`](runs/architecture-01-c-23a47efb/record.json), 135.439 s pared, 7.383 s pipeline, aceptación técnica pass. El armario y el resguardo son pruebas exploratorias de salida, no comparaciones entre condiciones.

`assembly-01` carrito industrial de servicio tiene una sola muestra exploratoria C: [`assembly-01-c-472bf673`](runs/assembly-01-c-472bf673/record.json), 179.370 s pared, 6.921 s pipeline, aceptación técnica pass. La fuente reutiliza `rolling-platform` y agrega bandejas, soportes y asa editables. Dimensiones declaradas 0.64 × 1.09 × 0.967 m frente a 0.65 × 1.2 × 1.0 m de objetivo; validación Blender con 58 mallas, 3,336 vértices, 6,472 triángulos, cero errores/warnings. Renders y miniatura revisados por un evaluador no ciego (5/5 reconocimiento y 4/5 resto); tokens no medidos. No prueba giro, carga, colisión ni Roblox. Es una muestra de tarea independiente, sin comparación A/B ni repeticiones.

## Comparación

- **A — bpy directo:** Codex recibe la tarea y genera `source.py`, sin skills específicas ni biblioteca.
- **B — instrucciones reutilizables:** misma tarea/modelo, con skills del repositorio y documentación pertinente.
- **C — flujo completo:** B más búsqueda y reutilización de biblioteca, `check`/`build`/`validate`, renders, revisión visual disponible y corrección localizada.

Las tareas fijas están en `benchmarks/tasks/`. Mantener modelo, prompt, criterios de aceptación, máquina, Blender y límite de tiempo iguales en las tres condiciones. Alternar el orden y hacer al menos tres ejecuciones por condición/tarea cuando se pretenda inferir diferencias. Ejecutar cada repetición desde una copia limpia del mismo snapshot; no dejar el asset previo disponible para que una condición lo reutilice. La CLI registra la condición declarada, pero no impone qué skills/instrucciones puede leer Codex: mantener ese aislamiento manual y describir desviaciones en notes. Guardar assets, fuente y logs de cada intento, incluidos fallos. Registrar fecha y versiones; cambios de modelo, prompt o skill inician otra serie.

## Registro por ejecución

La serie incluye `repository_worktree_sha256`: SHA-256 del diff tracked contra `HEAD` y contenido de archivos nuevos no ignorados. Si no se puede calcular, `series_eligible` es false; así, dos ejecuciones con el mismo commit pero cambios locales distintos no se agrupan.

Usa la CLI para registrar cada intento. Ejemplo:

```sh
python3 tools/studio.py benchmark start \
  --task-id prop-01 --condition C \
  --prompt-file benchmarks/tasks/prop-01-tool-cabinet.md --model nombre-del-modelo \
  --replicate-id prop-01-r1
# Copia el run_id de la respuesta, crea/modifica el asset y lo revisa.
python3 tools/studio.py benchmark finish prop-01-c-XXXXXXXX \
  --project stone-tycoon --asset tool-cabinet \
  --iterations 2 --human-interventions 0 \
  --tokens-in 1200 --tokens-out 900 --visual-reviewed --reviewers-blinded
python3 tools/studio.py benchmark summary --task-id prop-01
```

`start` calcula hash del prompt y registra modelo, host, Blender, revisión Git (si existe) y hora. `finish` mide tiempo de pared desde `start`, inspecciona estado y validación del asset, recolecta duraciones de logs y hashes de artefactos. Conserva fuente, BLEND, manifest, procedencia, changelog, validación, renders, exports, revisión visual, logs y dependencias del proyecto declaradas en `asset.json` cuando existen. Cada rerun archiva el log y resumen previos en `logs/history/`; el benchmark incluye también ese historial. `pipeline_seconds` es la suma del tiempo de Blender registrado; puede ser menor que el tiempo de pared y no equivale a tiempo de generación de Codex. La condición A puede no producir `pipeline-state.json`; esos estados quedan como no ejecutados. `--iterations`, tokens e intervenciones son entradas manuales: omítelas si no se conocen, quedan `null`. El benchmark nunca infiere uso de tokens. `technical.accepted` solo significa validación técnica `pass` y dimensiones declaradas dentro de tolerancia; al usar un brief, compara contra `design_dimensions_m` si `dimensions_m` no está declarado. No significa aprobación visual o funcional. Las puntuaciones visuales se introducen manualmente en el JSON individual tras una evaluación ciega; deja `reviewers_blinded` como `null` cuando no se registró si la revisión fue ciega.

`summary` agrupa por tarea, condición y serie de compatibilidad. La serie usa hash de prompt, modelo, máquina, Blender y revisión Git; devuelve `series_id`, metadatos, conteo por condición y `series_eligible` (false si faltan prompt/modelo/máquina/Blender). Así no mezcla métricas si cambia el entorno declarado. Una serie coincidente no demuestra por sí sola aislamiento metodológico: también hay que auditar notes, orden, skills usadas y revisión ciega. El resumen muestra n, mediana, mínimo y máximo de cada métrica disponible, tasa de aceptación técnica y puntuaciones visuales. `comparisons` expone diferencias descriptivas entre medianas de condiciones presentes en la misma tarea/serie, incluyendo el n disponible por lado. Si se proporciona `--replicate-id` igual para una repetición de distintas condiciones, también muestra sus diferencias pareadas; el ID no implica que las condiciones se hayan ejecutado en sesiones/árboles aislados. La evidencia permanece exploratoria y no demuestra significancia ni causalidad, cualquiera que sea n. Los `null` se excluyen, nunca se convierten a cero. Las carpetas `benchmarks/runs/<run_id>` contienen el registro; conserva los assets y prompts en sus rutas registradas o archívalos junto al run para reproducirlo. `time_seconds` mide pared entre los comandos `start` y `finish`, por lo que incluye tiempo de usuario/espera; compara condiciones usando el mismo procedimiento. No inicies la siguiente condición si cambian prompt, criterios, modelo, máquina o versión de Blender.

## Rúbrica visual (1–5)

Puntuar por separado: reconocimiento/silueta, proporciones, ajuste al estilo/referencia, construcción/componentes, y legibilidad de render. 1 = impide el uso; 3 = usable con defectos visibles; 5 = cumple claramente el criterio. Guardar puntuaciones individuales, no solo el promedio; ocultar condición A/B/C/D al revisor. Una evaluación de un solo revisor es evidencia exploratoria y se identifica como tal. No mezclar esta puntuación con `validation.status`.

## Resumen

Reportar por tarea y condición: mediana/rango de tiempo, mediana de iteraciones, tasa de aceptación técnica, conteos/advertencias, cumplimiento dimensional, revisión visual con dispersión entre revisores, intervención humana y costo de tokens si está disponible. Adjuntar referencias a todos los resultados. No atribuir una mejora causal si el muestreo, tarea, modelo o configuración no son comparables.

## Condición D: capacidades V2

D permite usar las capacidades nuevas del repositorio: geometría por perfiles y barridos, cadenas articuladas, diagnósticos declarados de animación y deformación, y exportación GLB combinada. Las condiciones A, B y C se conservan. Mantén idénticos el modelo, prompt, referencias, máquina y presupuesto entre condiciones; registra las capacidades utilizadas y realiza repeticiones independientes. No hay resultados de D todavía y esta condición no demuestra ninguna mejora por sí sola.

Las tareas `organic-01-ghost`, `articulated-01-spider`, `abstract-01-spectral-orb`, `animation-01-serpent`, `lighting-01-street-lamp`, `neon-01-custom-sign`, `vfx-01-energy-link` y `scene-01-emissive-shrine` cubren superficies orgánicas, articulación, abstracción, animación, luminarias, neón, VFX y composición. Compara reconocimiento, geometría, cierre de ciclo, coste y compatibilidad de exportación por separado. La validación técnica no sustituye revisión visual ni prueba de motor. Estos briefs amplían cobertura; no hay resultados de ejecución para ellos todavía.
