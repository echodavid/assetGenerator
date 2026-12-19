# Avance

## Fase 1 V3 — tres rigs locales con export y evidencia — 18 de diciembre de 2026

- Serpent, giant-spider y dragon pasan `python3 tools/studio.py quality <asset> --project geometry-v2-demo --target roblox --force-target` en Blender 5.2.2; `status` confirma build, validate, render y export `current` para los tres. Los manifests marcan rig, inspección y round-trip de clips aprobados localmente. Esto no comprueba playback dentro de Roblox Studio.
- Serpent: rig skinned, idle deformable, GLB con skin y clip FBX `idle` con 9/9 bindings reimportados. Spider: gait rígido, 24 Motor6D, clip FBX `walk` con 49/49 bindings y 12 contactos plantares validados. Dragon: 6 Motor6D y 41 WeldConstraint (47 juntas rígidas), cola/alas animadas, clip FBX `idle` 6/6 bindings; malla agrupada a 48 objetos para respetar el presupuesto.
- Pruebas focales recientes: integración GLB de morph+transform y reemplazo transaccional con archivos huérfanos `1/1`; gate de skinning y round-trip FBX con acciones múltiples `1/1`; prueba paramétrica del dragon `1/1`. No se ejecutó la suite completa en esta ronda.
- Intento de repetir `python3 -m unittest discover -s tests -v` detenido antes de terminar por priorizar el cierre; los tests listados hasta ese punto pasaban, pero no hay resultado global. La suite rápida CLI posterior pasó `36/36` en 2.145 s; `compileall` y `git diff --check` también pasaron.
- Evidencia de movimiento de los tres assets: cinco PNG por asset (frames 1, 7, 13, 19 y 25), GIF y MP4 de 1.25 s en `evidence/v3-phase1-serpent-20261218/`, `evidence/v3-phase1-spider-20261218/` y `evidence/v3-phase1-dragon-20261218/`. La evidencia es render Blender; el estado de revisión estética sigue stale/no revisado según asset.
- La fase 1 sigue abierta: falta harness y reproducción real de animación rígida y skinned en Studio, además de MotionSpec/FK/IK general. Fases 2–4 siguen pendientes; fase 0 tiene smoke y pruebas focales aprobadas, pero falta repetir la suite amplia contra el árbol actual.

## Fase 1 V3 — serpiente skinned y exportación end-to-end — 18 de diciembre de 2026

- La serpiente ahora pasa `python3 tools/studio.py quality serpent --project geometry-v2-demo --target roblox --force-target` en Blender 5.2.2: build, validate, render y export vigentes; el manifest exportado declara rig y skinning `pass`, clip FBX `idle` `pass` con 9/9 bindings reimportados, y GLB con skin/animación. Esto valida el intercambio Blender, no playback en Roblox Studio.
- Corregido el muestreo de round-trip FBX: cada binding compara la pose de su propio hueso y el verificador compara pasos semánticos en transformaciones evaluadas, evitando mezclar amplitudes Euler y cuaternión. El inspector también muestrea frame medio para detectar movimiento cuando inicio y fin del loop coinciden.
- Corregido el commit de export cuando hay artefactos generados viejos pero falta el manifest anterior: las rutas de salida declaradas se regeneran; archivos no declarados se preservan. Añadida regresión al test de animación GLB para cubrir outputs huérfanos y archivo de usuario independiente.
- Pruebas de esta entrega: quality serpiente completo `pass`; test de integración focal `test_gltf_scene_animation_roundtrip_includes_morph_and_transform` `1/1` en 14.044 s. No se reejecutó la suite completa.
- Evidencia visual: `evidence/v3-phase1-serpent-20261218/` contiene cinco PNG de frames 1, 7, 13, 19 y 25, `serpent-idle.gif`, MP4 y nota de alcance. Render inspeccionado: la ondulación se aprecia en el cuerpo y el frame final cierra el loop. Queda pendiente verificar playback deformable en Studio.
- Continúa pendiente el playback deformable en Studio; el avance conjunto de spider/dragon y evidencia nueva está resumido en la sección más reciente. La serpiente cubre el primer flujo skinned, no cierra la fase 1.

## Fase 0 V3 — cierre de regresiones locales — 18 de diciembre de 2026

- Corregido el round-trip FBX `FBX_SCALE_UNITS`: exportación neutraliza las unidades de escena para evitar que Blender 5.2.2 aplique dos veces la escala al reimportar. Los conversores de unidad del asset siguen declarados en el sidecar y se contrastan con escala neutral (`unit_settings.system=NONE`).
- Field Lake ya no exporta empties ni prototipos de flores como geometría utilizable; fuentes generadas limpian prototipos, y la ronda funcional confirma el conteo exportado de 96 mallas. Su escena y materiales pasan importación GLB/FBX focal.
- Fuji regional particiona el terreno y las copas forestales por debajo del límite de triángulos de Roblox; el test verifica continuidad de superficie con raycasts sobre los strips, rutas, lagos y cimientos. Manhattan corrige winding de sus shells agregados y declara fachadas como superficies abiertas intencionales. Los tests de Machu Picchu y Fuji cotejan inventarios actuales de componentes.
- Pruebas focales finales Blender 5.2.2 LTS: Giza, Field Lake, Machu Picchu, Mount Fuji, Lower Manhattan, Quarry Yard y Roman Colosseum: 7/7 aprobadas. Suite completa: `python3 -m unittest discover -s tests -v`, 129/129 aprobadas en 1027.941 s. Suite rápida CLI: 36/36 aprobadas en 2.137 s. También pasa `python3 -m compileall -q tools library tests`, parseo de todos los JSON en `schemas/` y `git diff --check`.
- Smoke reproducible: `python3 tools/studio.py smoke --report blender-smoke-reports/20261218T-v3-final.json --timeout 1800`; build, validate, render, inspección binaria GLB y round-trip FBX estático en pass. Entorno del smoke: Blender 5.2.2 LTS, Python 3.9.6, macOS 26.3.1 arm64. Esto verifica el árbol actual y el export local, no todos los perfiles soportados ni el runtime de Roblox.
- Render actualizado de Field Lake: `projects/field-lake-demo/assets/field-lake/renders/preview.png`, EEVEE success con ocho vistas/salidas. Evidencia copiada a `evidence/v3-validation-20261218/` junto con el contact sheet y GIF de vistas estructural del smoke.
- Comportamiento del Luau de luminarias/master switch se probó previamente en Studio; la instancia conectada no está disponible en esta ronda y no se repitió. Las fases 1–4 y evaluación de plataforma siguen en curso.

## Validación de integración focal y round-trip FBX — 18 de diciembre de 2026

- Corregido el round-trip estático de FBX para medir las mallas con modifiers en pose de reposo, restaurando los modos de pose de los armatures después de exportar e inspeccionar. La prueba de humanoide ahora comprueba poseabilidad previa, deformación visible y export FBX válido.
- Corregida la preservación transaccional del paquete `exports/`: el export anterior se captura antes de marcar la operación `running`, y el inventario generado previo se obtiene de su manifest. Archivos no inventariados se conservan; el manifest staged verifica archivos generados y preservados por separado.
- Pruebas focales Blender 5.2.2: 10/10 aprobadas en tres lotes: humanoide poseable/FBX + preservación/round-trip + gate skinning (3/3); design plan + LOD + límite por malla + cuadrúpedo + shrub + familia de herramientas + workbench (7/7). `py_compile` y `git diff --check` pasan.
- Evidencia de lote: `/tmp/v3-fbx-final.log` y `/tmp/v3-integration-batch.log`. La suite completa aún no se reejecuta; el resultado amplio vigente sigue siendo el anterior (101/129), por lo que fase 0 y V3 permanecen en progreso.

## Validación funcional V3 — 18 de diciembre de 2026

- Smoke completo revisado en Blender 5.2.2 LTS: doctor, build, validate, render y export aprobaron; GLB inspeccionado en binario y FBX reimportado con round-trip aprobado. La matriz marca 5.2.2 como `verified_current_tree` para estas operaciones locales. No acredita importación o animación en Studio.
- Suite total: `python3 -m unittest discover -s tests -v` ejecutó 129 pruebas; 101 pasaron y 28 fallaron, sin errores de harness. CLI, geometría V2, GLB, harness de animación Roblox, assets SCAR-L/rocket-launcher y regresión V3 pasaron. Los fallos se concentran en integración de generadores, rigs, LOD y gates de superficie; requieren revisión antes de considerar completa la fase 0.
- El pipeline smoke expuso un cotejo de versión sensible al sufijo `LTS`; ahora compara la versión numérica normalizada. El reporte de smoke representa GLB binary como `pass` en su resumen.
- Evidencia visual del structural-frame: `evidence/v3-smoke-20261218/` contiene contact sheet, seis vistas PNG y `views.gif` (pase de vistas, no reproducción de una animación). Reporte final: `blender-smoke-reports/20261218T140951-64395ad1.json`; estado `pass`, con GLB binario y FBX `pass` en el resumen.
- Pendiente: leer diagnósticos completos de las 28 fallas, corregir regresiones y reejecutar focales; el smoke estructural no sustituye las verificaciones de rig/animación ni el round-trip en Studio.

## V3 — muestreo de superficie para LOD articulado

- El cotejo bidireccional de LOD deformable ahora distribuye `max_samples` entre vértices y centroides de triángulos de cada superficie, para medir también desviación en el interior de caras que Decimate puede agrandar. El contador reportado sigue acotado por el presupuesto global y registra ambas clases de muestra por frame.
- Docs aclaran que es una estimación muestreada y no certifica la máxima distancia. Solo revisión estática; sin Blender/tests.

## V3 — identidad jerárquica de MeshParts en el handoff

- El inspector GLB genera `identity_path` con nombre escapado e índice por cada nodo/ancestro. El manifest Roblox añade `source_path` al mapping `MeshPart`; staging coteja cada fila con nodos y recursos GLB y exige cobertura exacta, rechazando omisiones, duplicados o correspondencias contradictorias.
- Schema y README actualizados. Solo cierre estático; la asociación final con instancias importadas continúa pendiente de Studio.

## V3 — cap de memoria de muestreo SDF

- `mesh_from_sdf` aplica `max_grid_nodes` (300 000 por defecto, tope configurable de 500 000) además de max_cells, antes de asignar arrays Python. Reporta intervalos, nodos observados/presupuesto; `validate` coteja fórmulas y conteos para detectar evidencia corrupta o stale.
- Actualicé documentación de límites; compilación/parseo y diff check estáticos pendientes. No ejecuté Blender ni tests.

## V3 — evidencia del error adaptativo de sweep

- Cada sweep adaptativo ahora conserva un reporte muestreado por span, tope, error solicitado y hash/tamaño de la malla. El validador detecta reportes inválidos o stale; si un span llega al máximo de subdivisión antes de cumplir el error en las muestras, emite warning estructurado que también se conserva en el handoff staged.
- Schema/docs describen que la evaluación por cuartos es estimativa y no certifica el máximo geométrico. No se ejecutó Blender ni la suite.

## V3 — schedules de fase por grupos semánticos

- Añadí `gait_phases_from_groups`: asigna fases equiespaciadas a grupos explícitos, valida grupos/roles duplicados y no depende de nombres ni cantidades de extremidades.
- El demo de araña declara sus dos grupos tripod y resuelve sus phases con la utilidad; quedó indexada y documentada para reutilización en otras marchas.
- Solo cierre estático; no se ejecutaron tests ni Blender, según la ronda de pruebas posterior.

## V3 — integridad de IDs pareados

- El resumen del benchmark excluye del emparejamiento cualquier ID duplicado en una condición y expone los conflictos por lado; registros legacy/manualmente editados ya no se emparejan por selección silenciosa.
- Revisión estática pendiente; pruebas funcionales se mantienen para la siguiente ronda.

## V3 — canales de clips para el rig completo

- `build_rig_motion` ahora rechaza clips con articulaciones sin pista. Los huesos sin movimiento deben declarar claves explícitas de reposo, evitando acciones parciales que puedan omitir canales al exportar clips del skeleton común.
- Actualicé el clip `idle` de la serpiente para incluir su root en reposo, el schema y la documentación.
- Compilación/parsing y diff check pendientes de cierre estático; sin ejecutar pruebas funcionales.

## V3 — réplicas comparables en benchmark

- `benchmark start --replicate-id <id>` permite marcar ejecuciones que pertenecen a la misma repetición a través de condiciones. El resumen conserva la diferencia descriptiva de medianas y agrega diferencias por réplica compartida, con n real por métrica; IDs duplicados dentro de tarea/condición se rechazan al iniciar.
- El protocolo documenta que el identificador no prueba aislamiento entre sesiones ni causalidad; corrige la limitación de no poder emparejar ejecuciones de forma explícita.
- Solo pendiente de validación estática; no ejecuté pruebas funcionales por la ronda posterior acordada.

## V3 — validación de AssetPlan y comparación exploratoria

- El resumen A/B/C/D ahora incluye diferencias entre medianas por condición dentro de cada tarea/serie, junto con el n medido por métrica y lado; se marca siempre como exploratorio porque el protocolo todavía no identifica réplicas compartidas ni autoriza inferencia causal.
- La validación del brief comprueba también contratos al llamarse directamente: transformaciones 3D de longitud exacta, dependencias como IDs únicos, relaciones con endpoints válidos, anchors requeridos para conexiones obligatorias y parámetros finitos/consistentes de movimiento.
- `py_compile`, parseo de `design.schema.json` y `git diff --check` pasan. No ejecuté pruebas funcionales, según la ronda posterior acordada.

## V3 — trazabilidad de métricas geométricas

- `validate` ahora incluye calidad SDF y retopología de sweeps en `mesh_topology`, estructura que también se copia al import manifest. Cada reporte tiene hash de la malla; validación falla si cambió la geometría o si sus métricas no concuerdan con conteos/valores finitos.
- Ampliadas fixtures de sweep y SDF para las métricas/hash, sin ejecutar la ronda funcional todavía.

## V3 — limpieza y calidad de extracción SDF

- `mesh_from_sdf` compacta vértices creados por intersecciones pero no usados por caras conservadas y vuelve a retirar vértices sueltos tras `mesh.validate`. Añade métricas de área relativas al voxel mínimo, triángulos pequeños y aspecto de arista; no borra detalle geométrico por un umbral heurístico.
- Extendida la fixture Blender para comprobar ausencia de vértices sin cara y valores finitos. No ejecutada aún.

## V3 — métricas de retopología de sweeps

- `resample_sweep` registra calidad triangular normalizada, percentil 10/mediana y aspecto máximo/P95 de aristas antes del rigging. Las métricas ayudan a localizar triángulos degenerados o estirados sin fijar un umbral que penalice formas válidas por escala o perfil.
- Actualizada la guía. Fixture Blender pendiente; no se ejecutaron pruebas funcionales.

## V3 — verificación de separación UV

- La validación del bake ahora reconstruye islas por conectividad UV, mide su separación mínima en píxeles, detecta cruces/contención y rechaza atlas con separación inferior al margen solicitado. Un límite de comparaciones acota el costo; el manifest y staging registran/verifican las métricas.
- Sin pruebas Blender de este cambio todavía; ejecutar fixtures antes de usar el gate en assets grandes.

## V3 — control reproducible del corte de islas UV

- `texture_bake.uv_angle_limit_degrees` permite ajustar el corte de Smart UV por asset (1–89°, default compatible 66°); el exportador lo valida y cada atlas registra el valor usado.
- Actualizados schema y guía. Sin pruebas funcionales todavía, por la ronda posterior acordada.

## V3 — preservar nivel de detalle en AssetPlan

- `design_plan_snapshot` ahora entrega `detail_level` a `source.py`; antes el brief lo exigía y validaba, pero se perdía al preparar metadata para construir. La comprobación acepta snapshots históricos sin ese atributo.
- Actualizados arquitectura y registro de progreso. No ejecuté pruebas funcionales, según la ronda posterior acordada.

## V3 — alcance explícito de validación regional

- El estado regional del contrato de rig ahora distingue `verified_in_blender_source` y `failed_in_blender_source`; `regional_skinning_scope` declara `blender_source_validation_only`. El gate de staging verifica ambos campos y el schema los documenta sin afirmar preservación de atributos en GLB o Roblox.
- Actualizada la guía de rigging. Validación estática pendiente en este cambio; no se ejecutan pruebas funcionales hasta la ronda posterior acordada.

## V3 — coherencia de metadatos regionales

- Los binders regionales persisten SHA-256 determinista de nombres/candidatos junto con la identidad del armature y sus huesos. `validate_skinning` comprueba ese digest para detectar regiones editadas o ligadas a un skeleton distinto; también exige que nombres y mapas de candidatos tengan el mismo dominio.
- Añadida regresión que altera un nombre de región persistido y comprueba el fallo del gate. No ejecutada; `py_compile` y `git diff --check` pasan.
- `normalize_weights` ahora consulta la integridad regional antes de escribir y se niega a normalizar sobre metadatos stale; la regresión comprueba que los pesos no cambian ante ese rechazo.

## V3 — preflight de clasificación SDF

- `vertex_regions_from_fields` ahora rechaza coordenadas no finitas antes de evaluar campos SDF, evitando etiquetas semánticas fabricadas por campos tolerantes a NaN.
- Añadida regresión Blender para el caso NaN. No ejecutada; `py_compile` y `git diff --check` pasan.

## V3 — preflight espacial de skinning

- `bind_weights_by_distance` ahora rechaza armatures con transform singular y comprueba que la transformación de la malla y cada vértice en espacio de rig sean finitos antes de crear vertex groups. Se evita mutar el mesh cuando el input geométrico es inválido.
- Añadida regresión Blender con coordenada NaN y assertions de que no aparecen grupos ni modifiers; no ejecutada. `py_compile` y `git diff --check` pasan.

## V3 — prevalidación de binders

- Los binders por distancia y por sección ahora rechazan `modifier_name` no textual o vacío antes de crear vertex groups o escribir pesos. Añadidas regresiones que comprueban que grupos y modifiers quedan intactos ante el error.
- `py_compile` y `git diff --check` pasan; las fixtures Blender siguen sin ejecutarse.

## V3 — ciclo de vida del reproductor Luau

- El reproductor de animación limpia tracks y Animation con protección ante destrucción externa. `stop` retorna el error de Roblox en vez de interrumpir al caller; `load` puede reemplazar entradas obsoletas y `release` procesa el resto de la caché.
- Añadidas aserciones de generación del módulo. `py_compile` y `git diff --check` pasan; Studio no ejecutado.

## V3 — master switch y fase de perfil

- `Effects.update` persiste si `on_off`/`broken_lamp` está en fase activa. `setEnabled(true)` ahora combina master, intención por efecto y estado de fase, sin encender temporalmente una luz que está en fase apagada.
- Añadida comprobación del Luau generado. `py_compile` y `git diff --check` pasan; Studio sigue pendiente.

## V3 — tiempo finito para perfiles de luz

- `Effects.update` generado rechaza `NaN` e infinito en `elapsedSeconds` antes de evaluar perfiles y modificar propiedades Roblox.
- La fixture verifica que el guard esté presente en el Luau generado. `py_compile` y `git diff --check` pasan; comportamiento Luau sigue pendiente de Studio.

## V3 — estado Neon persistido

- `export_roblox_effects` ya no convierte con `bool()` propiedades `roblox_neon_enabled` corruptas. Rechaza, por ejemplo, la cadena `"false"` antes de escribir el sidecar.
- Añadida regresión Blender y documentada la validación del tipo. `py_compile` y `git diff --check` pasan; no se ejecutaron pruebas funcionales.

## V3 — validación de opciones de gait rígido

- `animate_rigid_gait_ik` rechaza `create_tip_anchors` no booleanos para evitar que valores truthy accidentales generen anclajes de contacto. El schema declara default `true` y la fixture de Blender incluye el caso negativo.
- No ejecutado; pendiente la ronda funcional de solver y marcha de araña.

## V3 — extracción implícita transaccional

- La malla SDF ahora registra los conteos reales tras `mesh.validate`, conserva métricas de extracción separadas y limpia el objeto además del datablock si falla su publicación.
- Añadida fixture de unión suave acotada y bounds que cortan el interior. Sin ejecutar por la preferencia de posponer pruebas funcionales.

## V3 — cobertura de regiones longitudinales

- Corregido `bind_weights_by_sections`: ahora rechaza huecos internos entre spans en lugar de asignar esos vértices silenciosamente al hueso de sección más cercano. Conserva la tolerancia numérica de `1e-9` para límites adyacentes.
- Acotado `transition` a la mitad del span más corto; evita que la zona de mezcla alcance una segunda articulación y luego pierda pesos por el tope de influencias. Añadida regresión negativa.
- Añadida regresión negativa a la fixture de geometría V2 y actualizado el contrato de rigging. Fixture no ejecutada por la preferencia actual de posponer pruebas funcionales.

## V3 — deduplicación y presupuesto de texturas

- El inspector GLB agrupa imágenes por SHA-256, identifica referencias duplicadas y conserva los índices de imagen usados por los materiales. Los presupuestos de memoria decodificada cuentan una vez el contenido idéntico; las imágenes sin hash se cuentan individualmente.
- El manifiesto registra identidad de contenido, referencia primaria y bytes por índice. El verificador de staging vuelve a calcular cantidad, bytes fuente únicos, dimensiones y mip chain desde el manifiesto. Los campos nuevos son opcionales en el schema v1 para aceptar handoffs históricos.
- Añadida cobertura de regresión para duplicados y materiales enlazados. No ejecutada, por solicitud del usuario; pendiente validación automática y pruebas de flujo.
- El gate de staging además valida que los índices sean únicos, que los SHA-256 y bytes tengan formato válido y que las imágenes irresolubles retengan IDs individuales. `py_compile`, parseo/check de todos los schemas y `git diff --check` pasan; no se ejecutaron pruebas funcionales.

- Blender 5.2.2 LTS, Python 3.9.6 y Git detectados. `doctor` informa ejecutable y versión.
- Núcleo genérico: creación de carpeta y metadatos, fuente Python editable, ejecución de Blender, BLEND, validación geométrica básica, vista PNG y exportación GLB. Perfil inicial de Stone Tycoon y skill de flujo disponibles.
- Prueba real `pipeline-check`: fuente de ejemplo, BLEND, 8 vértices, 12 triángulos, GLB y PNG. Blender 5.2 usa `BLENDER_EEVEE`, comprobado durante la ejecución. La prueba es infraestructura, no un asset final ni revisión visual.
- La roca anterior permanece como prueba histórica y no forma parte de esta iteración.
- Pendiente: validación completa de dimensiones y geometría evaluada, scene graph, presupuestos, componentes, catálogo, generadores paramétricos y variantes, múltiples vistas y revisión visual, FBX, perfiles adicionales y pruebas de importación Roblox. No hay benchmark ni integración Roblox verificados. El pipeline actual no constituye la arquitectura completa del prompt.

## Iteración de infraestructura

- Catálogo por proyecto y categoría; validación de geometría evaluada y dimensiones; exportación FBX además de GLB; biblioteca inicial con caja biselada y material configurable. Documentación de arquitectura y límites.
- Probados catálogo, validación y exportación GLB/FBX en Blender 5.2.2 con pipeline-check. FBX no ha sido importado ni validado en Roblox. La biblioteca aún requiere pruebas de uso reales y ampliación; no existen generadores universales terminados.

## Parámetros y variantes

- El constructor suministra metadatos, parámetros y semilla a la fuente e inicializa `random`. `variants` crea hasta 100 copias con semillas consecutivas y construye cada BLEND sin sobrescribir carpetas existentes.
- Comprobación real en Blender con fuente de prueba que utiliza `random`, caja biselada y material compartidos: semillas 0 y 1 produjeron anchos 1.84442186 y 1.13436425; reconstruir la primera reprodujo su ancho. Pruebas unitarias de nombres válidos y rechazo de rutas superadas. Los assets seed-check y pipeline-check son pruebas.
- Los scripts deben validar sus propios parámetros y usar la semilla; no se garantiza reproducibilidad para librerías aleatorias externas ni versiones distintas. No se han implementado generadores generales listos para todas las categorías.

## Pruebas automatizadas

- Añadida suite de integración aislada para Blender: creación, parámetros, modificadores evaluados, dimensiones, render PNG, exportación GLB y FBX, catálogo, variantes reproducibles y rechazo de sobrescritura, ausencia de geometría y triángulos degenerados. Se comprueban además nombres y dimensiones objetivo inválidos.
- Detectado y corregido que `dimensions_m` aceptaba booleanos y valores no finitos. Resultado: 6 pruebas aprobadas con Blender 5.2.2 (`python3 -m unittest discover -s tests -v`). Las pruebas no establecen calidad visual ni compatibilidad con Roblox.

## Trazabilidad del pipeline

- La CLI registra en `pipeline-state.json` el estado de construcción y operaciones, hashes de fuente, metadatos, módulos Python directos de biblioteca, modelo y archivos de salida. No ejecuta validación/render/exportación cuando las entradas o el modelo cambiaron o la última construcción falló. Los resultados antiguos permanecen en disco, pero se omiten del nuevo estado al reconstruir.
- Añadida prueba de integración que verifica cambios de fuente y modelo, construcción fallida y reinicio de los estados de operaciones. Las siete pruebas pasan en Blender 5.2.2; los assets antiguos deben reconstruirse para generar el estado. Dependencias arbitrarias de fuente, cambios de Blender y ejecución fuera de la CLI no se detectan automáticamente.

## Inspección mediante varias vistas

- `render` genera vistas isométrica, frontal, lateral y superior y una hoja de contacto 2 × 2. El encuadre usa los límites evaluados; el registro de operación incluye las cinco imágenes.
- Siete pruebas automatizadas superadas, incluida comprobación de PNG, dimensiones y registro. Revisada visualmente la hoja de `pipeline-check`: las cuatro vistas del cubo aparecen completas y en el orden previsto. La prueba no valida iluminación ni encuadre de todos los tipos de asset; faltan miniatura transparente, vistas adicionales y evaluación visual de assets reales.

## Ensamblajes y presupuestos

- El validador comprueba que existan los componentes declarados en `parts`, sus relaciones padre declaradas y raíces, además de un presupuesto opcional `max_triangles`. Reporta errores específicos y cantidad de materiales. Detecta triángulos degenerados tras la transformación al espacio global, incluso con escala cero.
- Ocho pruebas aprobadas con Blender 5.2.2: incluyen ensamblaje correcto, componentes ausentes, relación incorrecta, exceso de presupuesto y geometría colapsada por transformación. No se validan pivotes funcionales, contacto ni física.

## Ensamblaje reutilizable

- Añadido `library/blender/assembly.py`: puntos de conexión locales, alineación por traslación y cambio de padre conservando transformación global; rechaza referencias ajenas y ciclos de jerarquía.
- Nueve pruebas aprobadas con Blender 5.2.2. La prueba nueva utiliza componentes rotados, verifica coincidencia de anclajes, orientación conservada, jerarquía y errores. No implementa articulaciones físicas ni alineación de ejes; se han probado transformaciones convencionales, no restricciones o escalas singulares.

## Generador paramétrico

- Añadido `structural_frame` en `library/blender/generators.py`: ancho, profundidad, altura, vanos, niveles, grosor y material configurables; componentes nombrados bajo una raíz y parámetros validados antes de crear geometría.
- Diez pruebas aprobadas en Blender 5.2.2. La prueba del armazón comprueba límites de 4 × 2 × 3, 18 piezas y 216 triángulos, jerarquía, nombres repetidos y parámetros inválidos. El componente no constituye un edificio completo ni se ha evaluado visualmente como asset final.

## Miniatura transparente

- `render` añade `thumbnail.png` con fondo transparente y registra su huella junto con las demás imágenes. Se ajustó el recorte de cámara a la escala del modelo.
- Diez pruebas aprobadas en Blender 5.2.2; la prueba de integración abre la imagen con Blender y comprueba que la esquina sea transparente y el centro del objeto de prueba sea opaco. Esto no garantiza encuadre o legibilidad para todas las geometrías.

## Exportación: pruebas de ida y vuelta

- Añadida prueba real que exporta un ensamblaje de dos piezas con material a GLB y FBX, los reimporta en una escena Blender vacía y comprueba nombres, jerarquía, posiciones, dimensiones, triángulos y presencia de material para ambos formatos.
- Once pruebas aprobadas en Blender 5.2.2. La prueba no comprueba fidelidad de nodos de material, animaciones, pivotes funcionales ni importación en Roblox u otros motores.

## Consulta de estado

- Nuevo `status` consulta sin Blender las huellas de construcción y de cada operación, distinguiendo resultados vigentes, alterados, faltantes, no ejecutados o fallidos; los archivos viejos sin estado no se presentan como vigentes.
- Once pruebas aprobadas, ampliando el flujo real para verificar un PNG modificado, un FBX faltante y una fuente alterada. `running` es un estado registrado y no detecta si un proceso interrumpido sigue vivo; cambios fuera de las dependencias rastreadas siguen sin detectarse.

## Trazabilidad de herramientas

- La construcción registra también la huella del script de construcción y la ruta, tamaño y fecha de modificación del ejecutable Blender. Cada operación registra la huella de su propio script; `status` marca resultados anteriores como desactualizados si cambia. Los estados antiguos necesitan reconstrucción.
- Once pruebas aprobadas; se comprobó que modificar el script invalida operaciones y que alterar la identidad registrada del ejecutable invalida construcción y evita validar. La identidad por atributos no es un hash de toda la instalación y no detecta cambios en complementos o recursos auxiliares.

## Catálogo y descubrimiento

- Añadido índice JSON para los recursos reutilizables existentes y comando `library`; `catalog` y `library` filtran por categoría, etiquetas, texto y aprobación. Los nuevos assets incluyen etiquetas, estilo, aprobación y procedencia sin especificar; las variantes vuelven a `draft`.
- Doce pruebas aprobadas, con filtros combinados, consulta real del índice, metadatos opcionales y restablecimiento del estado de variantes. La aprobación es un dato manual y la licencia de los recursos propios aún no está especificada; no se ha implementado búsqueda por dimensiones ni compatibilidad.

## Comprobación temprana de metadatos

- Nuevo `check` sin Blender y validación previa en `build` y `variants`: identidad de carpeta, semilla, tipo de parámetros, dimensiones finitas, presupuesto, etiquetas y estructura básica de componentes. Se mantienen los campos opcionales y la procedencia antigua en texto.
- Suite de integración de 12 pruebas aprobada tras el cambio; una prueba unitaria adicional verifica ocho casos inválidos y metadatos antiguos (4 pruebas unitarias aprobadas en total). La comprobación no valida parámetros específicos de cada generador, licencias ni geometría.

## Registros de Blender

- Las operaciones guardan la salida completa y un resumen JSON por operación con hora, duración, resultado del proceso, código de salida y límite de 180 segundos; la CLI muestra un resumen breve. Cada ejecución reemplaza el log previo de esa operación.
- Trece pruebas de suite completa aprobadas tras implementar registros, incluyendo procesos exitosos y fallidos reales; añadida y aprobada una prueba unitaria simulada para tiempo agotado. El resumen del proceso no sustituye el estado de comprobación de archivos de `status`, ni se registran errores anteriores al inicio de Blender.

## Presupuestos de geometría

- `check` valida límites positivos `max_triangles`, `max_vertices` y `max_objects`; el validador aplica los tres sobre geometría evaluada. El presupuesto de objetos cuenta solo mallas del asset, mientras el reporte distingue objetos totales de escena.
- Suite completa: 14 pruebas aprobadas. Se ajustó el caso de prueba de objetos, que inicialmente fijaba el límite justo en el conteo real y por tanto no debía fallar. Límites específicos por plataforma y categoría siguen pendientes.

## Puerta de calidad

- Nuevo comando `quality`: construye, valida, renderiza y exporta secuencialmente; detiene el ciclo ante fallo y solo informa `pass` cuando `status` confirma vigencia para todas las etapas. Los mensajes breves de Blender se silencian durante el comando para emitir JSON limpio; logs detallados permanecen.
- Dieciséis pruebas aprobadas en Blender 5.2.2. Casos de integración para ciclo completo y parada en validación fallida, sin renders ni exportaciones posteriores. La puerta técnica no incluye revisión visual ni ejecución en el motor destino.

## Revisión de la puerta de calidad

- La puerta confirma el estado exitoso de cada operación y exige `validation.json.status == pass` antes de seguir. Las advertencias dimensionales siguen siendo advertencias y se informan sin bloquear por sí solas.
- Tres pruebas dirigidas aprobadas y suite completa de 17 pruebas aprobada con Blender 5.2.2. Se verifican validación geométrica fallida y que no comiencen render/export; también se documenta que una advertencia dimensional no equivale automáticamente a un fallo, aunque el caso combinado con budget sí bloquea.

## Unidades por destino

- Añadidos perfiles genérico y Roblox. Los assets pueden declarar `unit_scale_m` y `export_scale`; el validador compara dimensiones físicas con `dimensions_m` y exportación aplica la escala temporalmente, preservando el BLEND fuente.
- Prueba real de ida y vuelta en Blender confirma caja de 2 unidades, escala de 0.5 m/unidad y factor de exportación 1.5: validación de 1 m, GLB y FBX de 3 studs y posición transformada; BLEND conserva 2 unidades. Dieciocho pruebas aprobadas. El perfil Roblox usa una convención configurable de 0.28 m/stud, no se carga automáticamente ni se ha importado en Roblox Studio.

## Aplicación de perfiles de destino

- `new --target` y `quality --target` cargan los perfiles JSON, aplican escalas y budgets al metadata antes de construir y validan el perfil. Al cambiar de perfil se limpian valores heredados que el nuevo perfil deja nulos. Los valores efectivos quedan incluidos en el metadata y en las huellas.
- Suite completa: 20 pruebas aprobadas. Se verificó Roblox → genérico, aplicación de escalas, eliminación de límites heredados y rechazo de perfil desconocido antes de generar modelo. Los perfiles aún no se contrastaron mediante importación en Roblox Studio; budgets actuales se dejan sin límite.

## Presupuestos por categoría de destino

- El perfil Roblox ahora define presupuestos iniciales para naturaleza, props, vehículos, maquinaria, arquitectura, escenarios y categoría predeterminada. Al ejecutar `quality --target`, los recalcula según la categoría actual, incluso si cambió desde `new`.
- La validación registra destino, base del presupuesto y límites efectivos en `validation.json`. Se confirmó naturaleza con 8.000 triángulos y cambio de vuelta a genérico limpiando límites. Suite completa de 20 pruebas aprobada. Los valores son presets configurables del proyecto, no límites oficiales Roblox; falta importación real en Studio y ajuste con assets representativos.

## Huella de perfiles de destino

- `build_inputs` incorpora el JSON del perfil activo. Cambiar budgets o escalas del perfil invalida el estado del asset y bloquea operaciones hasta reconstruir/revalidar.
- Prueba de integración modifica temporalmente el perfil Roblox y confirma estado stale y rechazo de validate. Suite completa de 20 pruebas aprobada en Blender 5.2.2.

## Asset de muestra completo

- Creado `projects/stone-tycoon/assets/shelter-module`: módulo industrial estilizado con 18 elementos del armazón, seis placas, dos paneles de cubierta y cuatro puntos de conexión; piezas separadas y jerarquía declarada.
- `quality --target roblox` terminó correctamente: 22 mallas, 560 vértices, 1.032 triángulos, 27 componentes declarados, dimensiones físicas 1.1984 × 0.6384 × 0.868 m y budgets Roblox de categoría architecture dentro de límites. Estado de build, validate, render y export reportado como current.
- Inspeccionada visualmente la hoja de contacto: techo completo, estructura reconocible, cuatro vistas con encuadre; quedan visibles los anclajes como pequeños Empty en el BLEND y no se interpretan como geometría exportable. El perfil Roblox sigue siendo una convención local; no se ha importado en Studio.

## Exportación FBX guiada por Roblox

- Ajustes por perfil: Roblox usa `FBX_SCALE_UNITS` y `bake_anim=False`, conforme a las páginas actuales del Creator Hub; genérico mantiene escala FBX sin conversión de unidades. Se validan los valores del enum Blender antes de exportar.
- Añadida cobertura de ida y vuelta del perfil Roblox: con un cubo de 2 unidades y export_scale 1/0.28, Blender reimporta FBX con 2/0.28 studs por lado. La suite completa pasó: 20 pruebas con Blender 5.2.2.
- `list_roblox_studios` devolvió `studios: []` y `list_roblox_skills` informó que no hay instancias conectadas. Falta la revisión del preview dentro del importador de Studio; el round-trip en Blender no demuestra el comportamiento final en Roblox.

## Inspección de assets y conflictos de configuración

- Añadido `inspect <asset>`: devuelve manifest, estado de build/validate/render/export y existencia y tamaño de los artefactos esperados, sin abrir Blender.
- Los perfiles registran sus valores aplicados y huella. `quality --target` ahora detecta ediciones manuales en esos valores y falla con los campos en conflicto; `--force-target` permite aplicar explícitamente el perfil. Una huella nueva del JSON indica actualización del perfil y se aplica automáticamente.
- Las pruebas cubren conflicto manual, sobrescritura explícita, actualización del perfil e inspección del asset tras el pipeline completo. Suite completa aprobada: 20 pruebas en Blender 5.2.2.

## Habilidades y geometría general

- Añadidas diez skills especializadas para diseño, modelado Blender, procedural, ensamblaje, composición de escenas, materiales, rendering, validación geométrica, revisión visual y exportación Roblox. AGENTS.md deriva a skills específicas para mantener carga selectiva; el flujo base conserva CLI local, fuente bpy y Blender.
- Estructurada la dirección artística de Stone Tycoon en `style.json`, manteniendo STYLE.md como resumen legible. Añadidas primitivas generales `rounded_box`, `cylinder`, `cone`, `sphere`, `torus` y `wedge`; se valida finitud, límites de resolución/nombres y entradas geométricas antes de mutar la escena. Indexadas para `library` y documentadas.
- Prueba nueva de integración produce las seis mallas con Blender, comparte material, comprueba parámetros inválidos sin generar objetos y valida geometría real. Suite actual aprobada: 21 pruebas (5 de CLI y 16 de integración) en Blender 5.2.2. Aún no se implementan generadores completos de vehículo, personaje, vegetación, terreno o escenario; las skills son instrucciones, no sustitutos de esas capacidades.
- Añadidos protocolo A/B/C y plantilla JSON para comparar bpy directo, skills/biblioteca y flujo validado, con rúbrica ciega y campos para tiempos, aceptación, geometría, tokens e intervención. No hay mediciones todavía; el protocolo deja explícito que null significa no medido.

## CLI y tareas del benchmark

- Implementados `benchmark start`, `finish` y `summary`. Start guarda hash del prompt, modelo informado, host, Blender, hora y Git revision si existe. Finish recolecta estado del pipeline, métricas de validation.json, dimensiones, duraciones de logs frescos y hashes de artefactos; token/iteración/intervención permanecen nulos si no se informan.
- Summary agrupa por tarea y condición con medianas/rangos, tasa técnica y rúbrica visual manual; excluye nulls. `technical.accepted` se limita a validación pass y dimensiones declaradas dentro de tolerancia; no supone aprobación visual/funcional. No se fuerza una medición token inexistente.
- Añadidas tres tareas versionadas (prop, ensamblaje, arquitectura) con aceptación explícita. Suite completa aprobada: 28 pruebas con Blender 5.2.2 (7 CLI, 21 integración). No se han registrado ejecuciones A/B/C ni resultados comparativos; la CLI no impone el aislamiento de instrucciones.

## Scene graph semántico y pivotes declarados

- `check` valida campos opcionales de partes (`role`, `attachment`, `joint`, referencia de `pivot`), ciclos entre padres declarados y lista de `constraints`. Los constraints siguen siendo declarativos y extensibles, no una DSL de generación.
- `validate` comprueba que cada pivote declarado exista como Empty hijo directo de la parte que lo declara y contabiliza los pivotes en el reporte. Añadida prueba Blender con jerarquía correcta y caso de parentage incorrecto; extendida prueba unitaria de metadata.
- Esto verifica estructura y parentage, no eje físico/articulación funcional. Suite completa aprobada: 23 pruebas en Blender 5.2.2 (6 CLI, 17 integración).

## Generador de componente de rueda

- Añadido `wheel_assembly` para generar neumático, aro, buje y pernos como objetos separados bajo un Empty raíz centrado en el eje. Parámetros: radio, ancho, cantidad de pernos, dos materiales y ubicación; rechaza configuraciones inválidas antes de alterar la escena. Registrado en la biblioteca.
- La integración verifica parentage, cantidad de piezas, materiales y dimensiones en Blender. Encontró un defecto de nombre en las primitivas `sphere` y `torus`; ambas ahora conservan el nombre semántico solicitado y la prueba general lo comprueba.
- `quality` completo aplicado a una instancia temporal: validación, hoja de contacto, thumbnail, GLB y FBX actuales. La inspección visual muestra silueta de rueda legible en vistas oblicua/frontal y ancho apreciable en lateral; la biblioteca permanece `draft`, no se probó dentro de un vehículo o motor.
- Suite completa aprobada: 24 pruebas en Blender 5.2.2 (6 CLI, 18 integración). El ensamblaje es geométrico; no simula giro ni configura constraints de motor.

## Extrusión poligonal reutilizable

- Añadido `extruded_polygon` como primitive general para perfiles 2D cóncavos y sólidos de eje X/Y/Z. Comprueba finitud, vértices repetidos, aristas nulas, área y auto-intersecciones antes de crear datos Blender; normaliza winding para construir tapas y caras laterales.
- Test Blender genera un perfil cóncavo y dos triangulares en los tres ejes, comprueba sus dimensiones y el conteo triangulado, y rechaza perfiles degenerados sin crear objetos. La suite completa aprobó 25 pruebas con Blender 5.2.2.
- La búsqueda textual de `library` ahora incluye símbolos de API y etiquetas, de modo que `library --query extruded_polygon` encuentra la primitiva por nombre de función; cobertura unitaria y de CLI.

## Materiales desde perfil artístico

- El constructor ahora inyecta el `style.json` del proyecto a la fuente como `STYLE`, `new` guarda su id y build_inputs registra el perfil para invalidar resultados si cambia.
- Añadido `palette_material`: resuelve una clave de paleta, convierte hex sRGB a RGB lineal de Blender, crea material Principled reutilizable y guarda clave/color de procedencia en el datablock. Registrado en la biblioteca y enlazado desde la skill de materiales.
- Prueba de integración aprobada: inyección real de STYLE, valores lineales, rechazo sin mutación de colores inválidos, estado stale/rebuild al cambiar la paleta y round-trip GLB que compara Base Color, roughness y metallic. Suite completa: 26 pruebas aprobadas con Blender 5.2.2 (6 CLI, 20 integración).

## Conductos poligonales multiuso

- Añadido `pipe_run`: genera segmentos de cilindro alineados entre hasta 256 puntos 3D, con uniones esféricas internas opcionales, materiales y ubicación. Devuelve piezas editables bajo raíz y comprueba radio, resolución, longitud de tramos, finitud y conflictos de nombres antes de mutar la escena.
- Prueba Blender aprobada: ruta en L, alineación/dimensiones esperadas, jerarquía, material y rechazo de entradas inválidas sin mutación. Suite completa: 27 pruebas con Blender 5.2.2 (6 CLI, 21 integración).
- `quality` pasó en una instancia temporal y se inspeccionó la hoja de contacto: ruta reconocible en oblicua y tramos bien alineados en vistas ortogonales. La unión facetada/visible es intencional en esta representación segmentada; el asset temporal fue retirado. El generador queda como `draft`, no como curva suave ni pieza sellada.

## Escalera arquitectónica paramétrica

- Añadido `staircase` como componente arquitectónico reutilizable: distribuye huellas y contrahuellas independientes a partir de ancho, recorrido, elevación, cantidad y grosor; usa un origen inferior, raíz jerárquica, materiales opcionales y nombres semánticos. Se indexó en `library` y se documentaron orientación, rangos y límites.
- Prueba de integración con Blender comprueba 8 escalones/16 mallas, dimensiones y jerarquía, asignación de material y rechazo de parámetros inválidos antes de mutar la escena. La suite completa pasó: 29 pruebas (7 CLI, 22 integración) en Blender 5.2.2.
- `quality` completó build, validate, render y export con estado `current`; inspeccioné la hoja de contacto de cuatro vistas. Los escalones se leen en isométrica y perfil; se limpió el proyecto temporal. La función sigue `draft`: es un componente visual recto, sin barandales ni validación normativa.

## Muro con abertura arquitectónica

- Añadido `wall_opening`: genera dos jambas, dintel y antepecho opcional como objetos separados bajo una raíz; `sill=0` produce vano de puerta y un antepecho positivo configura una ventana. Parámetros y conflictos de nombre se validan antes de crear objetos. Indexado y documentado.
- La prueba Blender comprueba variante puerta/ventana, espacio pasante central, dimensiones, jerarquía, material y rechazo de entradas inválidas sin mutación. Suite completa aprobada: 30 pruebas (7 CLI, 23 integración) en Blender 5.2.2.
- `quality` completó build, validate, render y export como `current`; revisé la hoja de contacto y el vano aparece abierto en vistas frontal y oblicua. Proyecto de revisión temporal eliminado. El componente sigue `draft`, sin marcos, vidrio ni aberturas múltiples.

## Techo a dos aguas

- Añadido `gable_roof`: dos faldones inclinados separados, con ancho/profundidad del edificio, altura de alero, elevación de cumbrera, grosor y aleros laterales/finales configurables. Se registra como un componente bajo una raíz común y se incorporó al índice y la guía de biblioteca.
- La prueba Blender calcula las dimensiones exteriores incluyendo la proyección del grosor inclinado y comprueba inclinación opuesta, parentage, material y validación de entradas. Suite completa aprobada: 31 pruebas (7 CLI, 24 integración) en Blender 5.2.2.
- `quality` terminó con build, validate, render y export en estado `current`; inspeccioné la hoja de cuatro vistas. El perfil a dos aguas se lee y ambos faldones cubren la profundidad con una unión central; el módulo queda `draft`, sin hastiales, vigas, canaletas ni tejas. Se retiró el proyecto de revisión temporal.

## Ensamblaje de módulo arquitectónico

- Añadido `architectural_module`, que integra piso, paredes, abertura de puerta, ventana lateral, hastiales triangulares, marcos editables y cubierta a dos aguas en una jerarquía de diez componentes. Valida dimensiones y despejes antes de mutar la escena; conserva cada parte editable y su material.
- La prueba Blender comprueba la jerarquía, los espacios libres de puerta y ventana, hastiales dimensionados, dimensiones exteriores calculadas con el grosor inclinado del techo, marcos sin invadir los vanos, cuatro materiales, errores de parámetros y colisiones de nombres. Suite completa aprobada: 32 pruebas (7 CLI, 25 integración) con Blender 5.2.2.
- La inspección visual confirmó ambos hastiales cerrados y ahora los marcos se distinguen en puerta y ventana. `quality` terminó build, validate, render y export como `current`; se retiró el proyecto temporal. El módulo sigue `draft`, sin vidrio ni evaluación estructural.

## Anclajes de conexión para escaleras

- `staircase` ahora crea Empty `name_bottom` y `name_top` en los extremos de subida, los parenta a la raíz y registra sus nombres como propiedades del componente. Se pueden usar con `assembly.connect` para alinear descansos y validar parentage mediante `pivot`.
- La integración comprueba transformaciones globales con ubicación desplazada, declara el pivote inferior y reimporta ambos formatos: GLB y FBX conservan los dos anclajes como Empty bajo la raíz y la ubicación del anclaje superior. Suite completa aprobada: 32 pruebas (7 CLI, 25 integración) en Blender 5.2.2.

## Árbol procedural con semilla local

- Añadido `tree`: tronco, ramas radiales y copa de racimos independientes; expone altura, radios, densidad de ramificación, materiales, ubicación y semilla. Usa `random.Random(seed)` sin cambiar el RNG global y guarda los parámetros usados en la raíz. Indexado y documentado.
- La integración compara dos copias de la misma semilla a través de transforms y vértices, confirma diferencia con otra semilla, RNG global intacto, materiales, límites e inputs inválidos sin mutar. Suite completa aprobada: 33 pruebas (7 CLI, 26 integración) en Blender 5.2.2.
- `quality` completó build, validate, render y export como `current`; inspeccioné la hoja de contacto. Tronco, ramificación y copa se leen en las cuatro vistas. El generador queda `draft`: es un árbol ornamental estilizado, sin especie ni estructura botánica específica; se limpió el proyecto temporal.

## Distribución procedural de escenas

- Añadido `scatter_assets`, utilidad genérica para copiar jerarquías estáticas de prototipos dentro de bounds rectangulares con escala uniforme, giro Z, espaciado circular y semilla local. Las copias comparten mallas/materiales, pero mantienen Empty y jerarquías independientes. Registrado en índice y documentado en las skills de composición.
- Prueba Blender confirma repetibilidad entre dos distribuciones de la misma semilla, límites, spacing, mallas enlazadas, transforms de prototipo sin cambios y rechazo previo a mutación. La suite completa aprobó 34 pruebas (7 CLI, 27 integración) en Blender 5.2.2.
- `quality` pasó en un grove temporal de seis árboles, creado como linked duplicates a partir del generador `tree`; build, validate, render y export quedaron `current`. Inspeccioné las cuatro vistas y limpié el proyecto de prueba. La separación es una aproximación circular, no un chequeo de transitabilidad ni de líneas de visión.

## Dispersión sobre terreno

- `scatter_assets` acepta una malla `surface`, proyecta muestras sobre su geometría evaluada (incluidos modificadores y transformaciones), descarta impactos sobre el máximo de pendiente y puede alinear el eje Z de cada prototipo a la normal local del terreno. Registra normal y pendiente por instancia; selección, escala, giro y puntos válidos siguen usando semilla local.
- Las pruebas Blender confirman altura sobre rampa, orientación frente a la normal, rechazo de pendientes excesivas sin dejar objetos parciales y regresión del flujo anterior. Suite completa aprobada: 35 pruebas (7 CLI, 28 integración) con Blender 5.2.2; `compileall` también pasó. No pude ejecutar `git diff --check`: el proyecto no está dentro de un repositorio Git.

## Terreno procedural general

- Añadido `terrain_grid`, superficie conectada de ruido fractal 2D con dimensiones y resolución XY, amplitud vertical, frecuencia, octavas, persistencia, lacunaridad, semilla, material y ubicación. Usa RNG local, devuelve una malla editable y documenta que es una superficie abierta, sin volumen inferior.
- La prueba Blender comprueba resolución/topología, dimensiones y amplitud, material, repetibilidad entre semillas iguales, variación con otra semilla y rechazo de parámetros inválidos sin mutación. `library --query terrain_grid`, JSON del índice y compilación pasan. Suite completa: 36 pruebas aprobadas (7 CLI, 29 integración) con Blender 5.2.2.
- `quality` pasó con build, validate, render y export vigentes; inspeccioné la hoja de contacto y confirmé relieve continuo en isométrica, perfil y planta. El proyecto de revisión se retiró. El generador permanece `draft`; faltan casos de erosión, capas de bioma, paredes/base y comprobación en motor destino.

## Esquemas de asset y procedencia

- Añadidos contratos JSON Schema Draft 2020-12 para `asset.json` y `provenance.json`. `new` crea `provenance.json` y `CHANGELOG.md` con origen/licencia explícitamente desconocidos; `variants` preserva fuentes, atribución e historial del asset base y registra `derived_from` y semilla. `inspect` incluye ambos artefactos.
- Pruebas verifican schema/documento generado, creación e inspección, y herencia de procedencia de variante. Los JSON parsean y la suite completa pasó: 37 pruebas (8 CLI, 29 integración) con Blender 5.2.2.
- Integrada validación real con `Draft202012Validator` en `check`/`build` y para `provenance.json` cuando existe; los errores indican schema y ruta de campo. Los schemas se incluyen en las dependencias hash de build. Añadido `requirements.txt` con rango compatible con Python 3.9 y pruebas de rechazo y stale por schema modificado. Suite completa: 38 pruebas (8 CLI, 30 integración) aprobadas con Blender 5.2.2.
- La dependencia se limita al CLI Python; el proceso Blender no la importa. En otros entornos instala `python3 -m pip install -r requirements.txt` antes del uso.
- `shelter-module`, el asset real del proyecto, fue migrado a `provenance.json`, pasó `check` y `quality --target roblox`; build, validate, render y export quedaron actuales. Las pruebas de importación en Roblox Studio siguen sin poder hacerse porque no hay instancia conectada.

## Variantes LOD no destructivas

- Añadido `optimization.decimated_copy`: copia una malla en su transformación mundial y añade un modificador Decimate Collapse editable, sin cambiar el objeto fuente ni duplicar el datablock base. Valida ratio, tipo, nombre, pertenencia a escena y ausencia de shape keys antes de modificar la escena.
- `asset_lod` excluye copias manuales del presupuesto/render/export base. `lod_ratios` configura hasta tres niveles decrecientes; `quality`/`lod` emite GLB y FBX en carpetas separadas y `lods.json` con reducción medida. `status`, `inspect`, benchmark y hashes de salida incluyen el nuevo artefacto. El pipeline restaura el estado de selección/transformaciones y no guarda las variantes temporales en el BLEND fuente.
- La prueba Blender mide triángulos y confirma reducción, material, jerarquía/transformación, fuente intacta y errores antes de mutar. `quality` genera dos niveles; los cuatro GLB/FBX se reimportan con Blender, cada uno conserva una sola malla, y el modelo fuente mantiene su hash. Suite completa aprobada: 39 pruebas (8 CLI, 31 integración) con Blender 5.2.2.
- Las shape keys bloquean LOD automático. Aún no se selecciona el nivel según distancia en runtime; se entrega cada paquete para conexión desde el motor. `shelter-module` pasó `quality --target roblox` después del cambio al exportador y todas sus operaciones están actuales.

## Diagnósticos topológicos

- `validate` ahora reporta por malla y agregado: componentes conectados, objetos con varias islas, bordes abiertos, aristas nonmanifold y wire, winding inconsistente y normales cero/no finitas. El winding inconsistente genera advertencia; topología abierta, islas separadas y aristas nonmanifold no son fallos automáticos. Se mantienen errores fatales para triángulos degenerados y coordenadas no finitas.
- Los shells cerrados con winding coherente también reportan volumen firmado y orientación outward/inward usando coordenadas globales relativas a un punto de referencia para limitar error de precisión lejos del origen. Shells inward no se rechazan ni generan advertencia porque pueden ser paredes interiores de cavidades.
- Prueba Blender cubre superficie abierta, malla con dos islas, winding inconsistente, arista nonmanifold, cubo exterior y shell interior invertido anidado; también una malla cerrada desplazada a X=1.000.000. Verifica contadores/orientaciones y `status=pass`. Suite completa aprobada: 40 pruebas (8 CLI, 32 integración) con Blender 5.2.2.
- `shelter-module` se reconstruyó con el validador extendido; `quality --target roblox` pasó y todos sus artefactos vuelven a estar `current`.
- `shelter-module` fue reconstruido con el validador nuevo; `quality --target roblox` pasó y build, validate, render y export están `current`.
- En el reporte real de `shelter-module`: 22 componentes topológicos, cero objetos con islas múltiples, cero bordes abiertos/nonmanifold/wire, cero winding inconsistente y cero normales inválidas.
- Tras registrar el módulo, `shelter-module` fue reconstruido y volvió a pasar `quality --target roblox`; `check` pasa y todas las operaciones figuran `current`.

## Expectativas geométricas opcionales para pivotes

- `parts[].pivot_validation` puede declarar posición local y/o eje +Z esperado del Empty en el espacio local de la pieza, con tolerancias configurables y valores predeterminados de 0.001 unidades y 1°. Las métricas observadas de posición y eje quedan en `validation.json`; sin expectativas explícitas se mantiene el comportamiento permisivo.
- `check` rechaza vectores incompletos/no finitos, ejes cero, tolerancias fuera de rango y validación sin pivote. Prueba Blender confirma un eje +Z rotado hacia +X y rechaza una segunda construcción con posición/eje desviados.
- Suite CLI aprobada: 8 pruebas. Integración Blender aprobada: 33 pruebas; total 41 con Blender 5.2.2. `compileall` pasó. `shelter-module` pasó `quality --target roblox` y `status` muestra build, validate, render y export `current`.
- La comprobación es geométrica; no simula juntas, colisiones ni comportamiento del motor destino.

## Diagnósticos de UVs y referencias de textura

- `validate` incluye por malla cantidad de capas UV y caras con coordenadas UV de área cero; es diagnóstico, no fallo automático, para conservar soporte de materiales por color/procedurales sin UV.
- El reporte inspecciona recursivamente nodos de textura de materiales usados por mallas, incluidos node groups anidados; registra imágenes/fuentes/archivos y falla ante archivos FILE/TILED externos ausentes. Las imágenes packed/generated no requieren archivo externo. Esto detecta referencias rotas que interrumpirían exportación, pero no evalúa calidad del unwrap, resolución ni fidelidad visual.
- Prueba Blender crea una textura PNG temporal dentro de un node group, verifica su referencia y detecta UV colapsados; luego elimina el PNG y confirma validación fallida con `missing_textures`. Suite completa aprobada: 42 pruebas (8 CLI, 34 integración), Blender 5.2.2. `compileall` pasó.
- `shelter-module` pasó de nuevo `quality --target roblox`; estado actual: build, validate, render y export vigentes.

## Dependencias externas declaradas y builds reproducibles

- `asset.json` admite `dependencies`, rutas POSIX relativas a la raíz del proyecto. `check` rechaza rutas absolutas, traversal, enlaces que escapen del proyecto y archivos inexistentes. Los archivos existentes se incorporan a SHA-256 de entradas; modificar o borrar un archivo hace que `status` marque el build `stale` sin iniciar Blender.
- Pruebas de CLI cubren rutas válidas/inválidas, archivo faltante, hashes diferentes al cambiar contenido y transición real de estado simulado `current` → `stale`. Suite completa aprobada: 44 pruebas (10 CLI, 34 integración Blender 5.2.2); `compileall` y parseo de schema pasan.
- La fuente debe declarar archivos que lee para asegurar reproducibilidad; la dependencia es explícita, no se descubre mediante análisis de Python. Documentado en README y arquitectura.

## Recuperación de assets por compatibilidad dimensional

- `catalog` y `library` aceptan `--dimensions-m X Y Z` y `--dimension-tolerance` (fracción por eje). Comparan dimensiones ordenadas para admitir rotación de ejes, excluyen resultados sin dimensiones registradas y priorizan menor diferencia; cada resultado incluye `dimension_fit_percent`.
- El índice incluye envolventes nominales de parámetros predeterminados para terreno, árbol, armazón, escalera, muro, cubierta, módulo arquitectónico y rueda; las notas distinguen valores exactos de aproximaciones que varían con semilla o geometría. El CLI usa esas medidas para buscar recursos paramétricos antes de generar una instancia.
- Prueba de CLI verifica permutación de ejes, coincidencia cercana, exclusión fuera de tolerancia, orden y búsqueda sobre dimensiones nominales del índice. Consultar `1 0.32 1` devuelve `wheel-assembly` con ajuste 0%. En catálogo, `1.2 0.64 0.87` devuelve `shelter-module` con diferencia máxima 0.25%.

## Registro de revisión visual ligado a renders

- Añadido `studio.py review`: tras inspeccionar con visión la hoja de contacto y miniatura, Codex registra evaluador, resumen, puntuaciones 1–5 por criterio, observaciones y hashes SHA-256 de ambas imágenes en `visual-review.json`.
- `status`/`inspect` identifican `not_reviewed`, `current`, `stale` o `missing`; un cambio en build/render o en las imágenes invalida la valoración visual sin alterar el reporte técnico. `record_visual_review` exige pipeline actual y scores válidos. Se documentó el flujo en AGENTS, README y skill visual.
- Prueba de CLI verifica registro mediante función y comando, criterios inválidos, integridad del documento y transiciones `current` → `stale` tras editar score/render, y `missing` al quitar una imagen. Suite completa aprobada: 46 pruebas (12 CLI, 34 integración Blender 5.2.2).
- Revisé visualmente la hoja de contacto del `shelter-module` y registré lectura de silueta/materiales/vanos, más la limitación de que las vistas no prueban acople ni espacio interior. El estado actual del registro es `current`; review guardado en el propio asset.
# Iteración: preset de exportación Roblox y round-trip (2026-12-16)

- Corregida la conversión del preset Roblox: los assets fuente del proyecto se modelan en studs, por lo que `unit_scale_m: 0.28` sirve para reportar dimensiones físicas, mientras `export_scale: 1.0` conserva las medidas en studs. La implementación anterior multiplicaba por el inverso de 0.28; la prueba de integración ahora detecta esa escala incorrecta al reimportar.
- El preset aplica ejes FBX Z Forward/Y Up, `COPY` y texturas embebidas. Se valida la combinación de opciones en metadata y se conserva la configuración genérica predeterminada para otros destinos.
- La prueba de integración genera un material con textura, exporta FBX y GLB, reimporta ambos en Blender y comprueba dimensiones y disponibilidad de la textura.
- Actualizados README y skill de exportación con la convención de studs y el flujo de importación de Studio. Referencias: https://create.roblox.com/docs/art/blender, https://create.roblox.com/docs/art/modeling/export-requirements y https://create.roblox.com/docs/studio/importer (consultadas para esta iteración).
- `python3 -m unittest discover -s tests`: 46 pruebas, OK. `python3 -m compileall -q tools tests`: OK. `quality shelter-module --project stone-tycoon --target roblox`: validación, render y exportación actuales.
- Revisados visualmente el contact sheet y thumbnail del shelter; review actualizado a los renders actuales. No se pudo ejecutar una importación dentro de Studio: no había instancia conectada (lista vacía).

# Iteración: diagnóstico de solapamientos entre componentes (2026-12-16)

- `validate` transforma las cajas evaluadas de cada malla al espacio global y reporta pares cuyo AABB tridimensional tiene volumen de solapamiento positivo, junto con extensiones y volumen aproximados. Son candidatos para inspección: puede haber falsos positivos y el método no detecta superficies que se cruzan fuera de sus bounds ni contención completa.
- `asset.json` admite `collision_exclusions` para documentar pares intencionalmente solapados. Las exclusiones se validan como pares de nombres distintos, no duplicados incluso al invertir el orden; referencias a mallas que no existen fallan la validación. Los candidatos se mantienen como diagnóstico separado, no se convierten en warnings ni cambian por sí mismos el estado `pass`/`fail`.
- Prueba Blender con dos pares solapados y un objeto separado: reporta solo el par no excluido y mantiene `pass`. La primera suite completa expuso que convertir esos candidatos en warnings rompía expectativas válidas de ensamblajes; se retiró el warning global y se conserva el diagnóstico aparte. Suite completa final: 47 pruebas OK; `compileall` y pruebas CLI/schema también pasan.
- `shelter-module` pasó `quality --target roblox` con build, validate, render y export `current`; el informe muestra 45 candidatos AABB y `status=pass`. Revisé contact sheet y thumbnail y registré la revisión con sus hashes actuales. La gran cantidad en ensamblajes ajustados confirma que el AABB es solo una pista amplia, no un sustituto de detección de superficies.

# Iteración: cruces de superficies con BVH

- Para pares cuyo AABB se solapa, `validate` construye BVHs de mallas evaluadas, trianguladas y transformadas a coordenadas globales; reporta en `surface_intersection_candidates` pares con triángulos que se cruzan y la cantidad de pares triangulares. El resultado se mantiene diagnóstico y las exclusiones intencionales suprimen ambos informes.
- Prueba Blender verifica un cruce entre dos cubos y separa dos esferas cuyas AABB se solapan pero sus superficies no; también verifica exclusión intencional y geometría distante. Suite completa: 47 pruebas OK con Blender 5.2.2; `compileall` pasó.
- `shelter-module` tiene 45 uniones inspeccionadas entre postes, vigas, apoyos y paneles de cubierta registradas en `collision_exclusions`. Después de reconstruir, `quality --target roblox` dejó build/validate/render/export actuales y revisión visual actualizada. BVH no prueba contención volumétrica ni resuelve todos los casos coplanares degenerados.

# Iteración: invocación editable de generadores registrados

- Nuevo `studio.py generate <asset> --generator <id-o-símbolo>` resuelve solo entradas `kind: generator` dentro de `library/blender/`, valida parámetros JSON y semilla, crea metadata/procedencia y deja un `source.py` editable que inspecciona la firma, aplica nombre/semilla cuando corresponde y valida campos obligatorios/desconocidos.
- El comando ejecuta `quality` completo. Se extrajo ese flujo a `run_quality` para que tanto `quality` como `generate` compartan la misma puerta y verificación de estado. `new` con fuente bpy libre permanece disponible para materiales Blender, ensamblajes y diseños especiales.
- Prueba Blender crea un `structural-frame` de 3 × 2 × 2, revalida sus dimensiones, metadata, procedencia y fuente editable, y confirma build/validate/render/export actuales. También se verifica que un recurso `utility` no se acepte como generador ni cree la carpeta destino. Suite completa: 49 pruebas OK (13 CLI, 36 integración Blender 5.2.2); `compileall` pasó.
- La fuente generada registra resultados `(root, components)` como metadata del BLEND; `validate` comprueba todos sus nombres y relaciones si `asset.json.parts` está vacío y reporta `component_graph`. Si hay parts explícitos, prevalecen. Prueba la salida de 13 partes del armazón y la precedencia manual. Suite completa final: 49 pruebas OK (13 CLI, 36 integración Blender 5.2.2); `compileall` pasó.
- `shelter-module` volvió a pasar `quality --target roblox` tras actualizar la salida del validador; inspeccioné contact sheet y thumbnail y dejé su revisión visual con hashes actuales.
- `library --describe <id-o-símbolo>` muestra firma, argumentos, defaults, anotaciones y docstring desde el AST de la fuente registrada. `generate` ahora ejecuta build+validate en un proyecto temporal antes de crear la carpeta final, por lo que se aplican las restricciones reales del generador a los valores y se limpia el scratch al terminar. Si Blender rechaza un parámetro, la CLI incluye el fragmento del log y no deja asset ni scratch.
- La prueba de integración rechaza `width: -1` antes del scaffold, confirma el mensaje de Blender y la limpieza temporal, y genera luego el armazón válido. Suite completa: 49 pruebas OK (13 CLI, 36 integración Blender 5.2.2); `compileall` pasó.

# Iteración: dispersión dentro de polígonos cóncavos

- `scatter_assets` acepta `boundary`, máscara 2D local de polígono simple cóncavo dentro de los bounds rectangulares. Valida vértices, área, aristas, límites y auto-intersecciones antes de crear objetos; cada prototipo debe quedar dentro con despeje de su radio envolvente. La distribución seeded conserva selección reproducible y combina la máscara con proyección de superficie y filtro de pendiente.
- Cuando `align_to_surface` está activo, el despeje usa un radio 3D conservador para que la inclinación no amplíe la huella más allá del borde. Los muestreos siguen siendo de rechazo acotado: una máscara estrecha o un conteo/espaciado imposible falla explícitamente sin dejar una distribución parcial.
- Documentado el argumento en README, índice de biblioteca y skill de composición. Pruebas Blender cubren máscara cóncava, clearance, repetibilidad, rechazo sin mutación, y uso combinado con superficie/pendiente. `python3 -m unittest discover -s tests`: 50 pruebas OK (Blender 5.2.2); `compileall` y validación JSON del índice pasan.

# Iteración: orientación de anclajes al ensamblar

- `assembly.connect` agrega `align_orientation=True`, opción que rota el componente para hacer coincidir la posición y orientación mundial del Empty de origen con el Empty destino. Sin la opción se conserva el contrato anterior de alinear solo posición. Puede combinarse con `parent` conservando la transformación mundial.
- La orientación rígida es ambigua para marcos singulares o cizallados por transformaciones no uniformes combinadas con rotación; el modo nuevo los rechaza explícitamente en lugar de entregar una alineación aproximada. No crea juntas ni demuestra comportamiento físico.
- La integración Blender comprueba conexión de anclajes rotados, jerarquía, posición, escala uniforme y rechazo de marco cizallado. `python3 -m unittest discover -s tests`: 50 pruebas OK con Blender 5.2.2.

# Iteración: expectativas verificables para conexiones de componentes

- `parts[].connection_validation` declara los Empty `anchor` y `target` que deben coincidir en espacio mundial, con tolerancias de posición (predeterminada 0.001) y orientación (1°). `check` valida la configuración; Blender `validate` requiere que el anclaje pertenezca a la jerarquía de la pieza, exige que ambos extremos sean Empty y reporta `connection_metrics` con errores medidos. Una desviación excedida produce `status=fail`.
- La prueba de integración construye un acople alineado con `assembly.connect`, valida sus métricas y luego reconstruye con desplazamiento y giro deliberados; las dos desviaciones fallan explícitamente. Las tolerancias e identificadores inválidos también se rechazan en pruebas CLI. Esto prueba alineación geométrica, no articulación física ni funcionamiento en motor.
- Actualizados schema y documentos de uso/garantías. `python3 -m unittest discover -s tests`: 51 pruebas OK con Blender 5.2.2; parseo JSON del schema e `py_compile` pasan.

# Iteración: generador reutilizable de gabinete modular

- Añadido `tool_cabinet` a la biblioteca registrada para ampliar la categoría prop/mobiliario. Parametriza ancho, profundidad, altura, espesor, 0–12 repisas, puertas opcionales, tres materiales y ubicación; produce carcasa y piezas semánticas separadas. Cada puerta tiene un Empty propio en su bisagra y puede rotarse/editarse independientemente.
- Se rechazan proporciones imposibles, conteos inválidos, nombres duplicados, coordenadas no finitas y materiales ajenos a Blender. Documentados contrato, orientación (-Y al frente, base Z=0), límites y restricciones físicas en README e índice.
- La prueba de `studio generate` crea este asset junto al armazón, comprueba el scene graph generado, la existencia de los pivotes, presupuesto y `status=pass`. Creé `projects/stone-tycoon/assets/tool-cabinet` con una fuente editable que aplica carbón, amarillo industrial y acero azul desde la paleta del proyecto. Render y exportación Roblox pasan; revisé visualmente las vistas y registré la revisión. La hoja muestra las puertas cerradas y no acredita colisiones/espacio de apertura en motor.
- La integración rota el Empty de bisagra en Blender y verifica que la hoja cambie de posición sin perder el scene graph. La suite completa encontró además un bug reproducible del preflight: el ID de proyecto copiaba el sufijo aleatorio con `_` de TemporaryDirectory y fallaba el regex del schema; el scratch ahora usa un subdirectorio con slug válido. Prueba focal y suite completa: 51 OK.

# Iteración: carreteras sólidas a partir de rutas

- Nuevo `road_ribbon` convierte una lista 2D/3D de 2–256 puntos en un mesh sólido de ancho constante, con base, laterales, superficie y tapas. Registra longitud de eje, ancho, grosor, pendiente máxima y cantidad de estaciones; valida límite de pendiente, giros reversos, auto-intersección en planta, límite de miter y caras degeneradas antes de crear geometría.
- Las pruebas Blender cubren una curva en esquina, una rampa dentro del límite, shell cerrado sin bordes abiertos/nonmanifold, y rechazo de pendiente excesiva, cruce, reversa, miter excesivo y carretera que colapsa sobre un tramo corto. También se genera por ID del índice con `studio generate`.
- Creé `projects/stone-tycoon/assets/quarry-road` con ancho 5, espesor 0.25, curva de 45°, elevación 0.7 y material piedra gris de la paleta. Render/export Roblox pasan; validación reporta 20 triángulos, un shell outward y cero errores. Inspeccioné y revisé los renders; aún no se verifica navegación, colisión ni unión vial dentro de Roblox.
- Extensión: `road_ribbon` admite `centerline_material` y `centerline_width` para una línea central continua de acabado independiente, siguiendo los miters del pavimento. La marca es un shell bajo, cerrado y parentado a la carretera; se limita el ancho relativo y elevación para evitar marcas dominantes. La prueba de integración confirma ambos shells cerrados/manifold y material/herencia; rechaza anchos inválidos. La cantera usa ahora línea amarilla industrial. Validación real: 2 shells, 40 triángulos, cero bordes abiertos/nonmanifold y `status=pass`; revisé sus renders y registré la revisión con hashes actuales. Suite completa: 52 pruebas OK.

# Iteración: perfil de conífera low-poly

- `tree` conserva su perfil frondoso predeterminado y agrega `foliage_shape='conifer'`, con 2–8 capas cónicas solapadas para una silueta de pino. El tronco mantiene su material y las ramas toman el material del follaje cuando se declara, para que no queden oscuras entre capas. Valida el nuevo enum/conteo y registra el estilo/capas en el root; sigue usando RNG local determinista.
- La integración compara dos árboles frondosos con semillas iguales/distintas y dos coníferas iguales, revisa nombres/piezas/materiales, jerarquía y rechazos sin mutación. `python3 -m unittest discover -s tests`: 52 pruebas OK.
- Generé `projects/stone-tycoon/assets/pine-tree` por `studio generate` con perfil Roblox/nature, dos niveles de ramas, cuatro ramas por nivel y cinco capas. La fuente editable aplica tronco charcoal y follaje jade. Validate: 14 meshes, 440 triángulos, 15 piezas inferidas, cero errores; calidad y exportación pasan. Inspeccioné los renders y guardé la review actual. No pretende imitar especie específica ni evalúa densidad de un bosque.

# Iteración: plataformas de junction vial

- Nuevo generador registrado `road_junction`: construye una extrusión convexa cerrada a partir de 3–8 bocas radiales, cada una con dirección, ancho y reach. El contorno pasa por las dos esquinas de cada boca; valida que no haya direcciones redundantes ni bocas que queden dentro del casco. Los caminos se conectan terminando `road_ribbon` en `center + direction * reach` con el mismo ancho y elevación.
- Integración Blender monta un cruce de cuatro accesos y comprueba que las esquinas terminales de cada carretera coincidan con los segmentos de boca y queden sobre el contorno; el conjunto de cinco mallas valida con shells cerrados, cero bordes abiertos/nonmanifold. Casos de brazos insuficientes, dirección cero y repetida fallan antes de crear objetos.
- Generé `projects/stone-tycoon/assets/quarry-crossing` desde el índice con cuatro brazos de ancho 5, reach 4 y material de piedra gris. Build, validate, render y export Roblox pasan; el junction solo tiene 28 triángulos, un shell outward y cero errores. Revisé los renders y documenté que muestran la plataforma aislada, mientras el acople de bocas se comprueba geométricamente. La red vial no está simulada dentro del motor.
- Iteración de continuidad: reconstruí `quarry-road`, `tool-cabinet` y `shelter-module` después de cambiar el generador común; build, validación, render y export Roblox quedaron `current`. Inspeccioné las hojas de contacto actuales y actualicé las revisiones visuales de esos tres assets y `pine-tree`. Los cinco ejemplos (pino, carretera, cruce, gabinete y módulo) ahora reportan pipeline y review `current`.
- Verificación integral: `python3 -m unittest discover -s tests` ejecutó 53 pruebas en 192.451 s, todas OK; `compileall` y parseo JSON del índice también pasaron.

# Iteración: plataforma rodante modular

- `rolling_platform` agrega una composición general de componente vehicular que reutiliza `wheel_assembly`: plataforma, bastidor, travesaños, ejes y ruedas independientes bajo una jerarquía editable. Admite 2–4 ejes con wheelbase, track, radios, anchos, materiales y dimensiones de carga configurables; comprueba holguras y entradas antes de mutar la escena. Convención: largo Y, ancho/ejes X, neumáticos apoyados en Z=0. No implementa dirección, suspensión ni física.
- Registrado en `library/index.json`, descrito en README de biblioteca y estudio. La integración ejecuta `studio generate`, prueba rechazo preflight y un chasis de 3 ejes con 6 ruedas, IDs únicos, 63 mallas, jerarquía íntegra y dimensiones esperadas.
- Generé `projects/stone-tycoon/assets/rolling-platform` para Roblox con ruedas charcoal, acero azul y bandeja amarilla; inspeccioné contact sheet y miniatura. Build, validate, render, export y review quedaron current. Reporte: 43 objetos mesh, 6,180 triángulos, 48 componentes validados, dimensiones físicas 0.5264 × 0.924 × 0.3304 m, cero errores/warnings. No acredita física, colisiones ni funcionamiento dentro de Studio.
- Suite completa: 53 pruebas OK en 201.818 s; `compileall` e índice JSON pasan.

# Iteración: composición híbrida desde assets BLEND

- `assembly.append_blend_asset` importa de forma editable el conjunto de objetos de un BLEND bajo una raíz nueva. Prefija nombres para impedir colisiones, conserva jerarquías y matrices locales, y permite colocar el módulo mediante traslación, Euler y escala uniforme. Drivers/constraints con referencias externas no se remapean.
- La integración genera un asset fuente con jerarquía anidada, lo appende con giro/escala/traslación y comprueba coordenadas mundiales, nombres, parentesco y validate. `asset.json.dependencies` incluye el BLEND de origen; después de reconstruirlo, `status` demuestra stale en el consumidor.
- Compuse `projects/stone-tycoon/assets/quarry-yard` a partir de carretera, cruce, módulo arquitectónico, plataforma rodante y conífera existentes; el cruce se coloca para alinear la boca +X con el extremo de la carretera. La fuente conserva código editable y los cinco BLEND están declarados como dependencias. La escena tiene 82 meshes, 6,944 triángulos, siete partes declaradas y validación sin errores/warnings; calidad, exportación Roblox y revisión visual están actuales. La revisión anota la escala pequeña de los módulos en las vistas generales y la falta de verificación de transitabilidad/runtime.
- Actualizados el índice, la skill de composición y README/arquitectura para el flujo híbrido. Suite completa: 54 pruebas OK en 207.285 s; `compileall`, JSON del índice y estado scene `current` pasan.

# Iteración: blockout humanoide poseable

- Añadido `humanoid_rig`, un generador registrado para personajes/NPC: 14 huesos semánticos, meshes separados para cabeza/cuello/torso/pelvis/brazos/piernas/pies y grupos de vértices con peso rígido a su hueso. Las proporciones predeterminadas escalan con `height`; usa X lateral, mira a -Y y apoya pies en Z≈0. El blockout permite poseado en Blender, pero no es topología de producción, rig R6/R15 ni retargeting completo.
- Integración `studio generate` prueba preflight de proporción imposible, presupuesto Roblox `character`, 14 meshes, 15 partes validadas, jerarquía y deformación evaluada del brazo al girar su bone. Se añadió presupuesto por categoría de personaje y documentación del contrato.
- Generé `projects/stone-tycoon/assets/worker-dummy` con altura 6.4 unidades y paleta crema/amarillo/carbón; calidad y exportación Roblox pasan. Inspeccioné y corregí un hueco visible entre cabeza y torso agregando cuello; review actual anota articulaciones rígidas, ausencia de manos/rasgos y falta de prueba R6/R15/Studio. Reporte actual: 14 meshes, 1,052 triángulos, 15 partes, cero errores/warnings.
- El cambio común hizo stale las muestras previas; reconstruí y revisé carretera, cruce, refugio, plataforma, árbol, oficina y patio. Los ocho ejemplos revisados (incluido worker-dummy) tienen build/validate/render/export y visual review `current`.
- Suite completa: 55 pruebas OK en 223.280 s; `compileall` e índices JSON de biblioteca y destino Roblox pasan.

# Iteración: módulo general de cinta transportadora

- Añadido `conveyor_module` para maquinaria modular: banda estática inclinable sobre Y, rieles, rodillos independientes, soportes dimensionados al perfil de altura, motor visual y anclajes `input`/`output` en los extremos. Valida rangos, ancho útil, separación, altura para soportes y pendiente máxima de 35° antes de crear objetos. No simula movimiento/carga ni física.
- Registrado bajo categoría `machinery`, documentado en README de estudio y biblioteca. Prueba CLI genera con perfil Roblox, rechaza pendiente excesiva en preflight, compara los anclajes con endpoints esperados, cuenta 25 mallas y 28 componentes, y verifica topología cerrada y exportaciones GLB/FBX.
- Generé `projects/stone-tycoon/assets/quarry-conveyor` con 8 unidades de largo, 1.2 de elevación, nueve rodillos y cuatro apoyos en la paleta industrial. Inspeccioné el render y aumenté la sección de los apoyos para mejorar su lectura. Calidad/exportación y review están `current`; 876 triángulos, cero errores/warnings. MCP informa que no hay instancias de Roblox Studio conectadas, así que la importación runtime sigue pendiente.
- El cambio en generadores comunes requirió reconstruir y volver a revisar carretera, cruce, refugio, plataforma rodante, árbol, oficina, figura NPC, gabinete y patio. Los diez assets destacados ahora tienen build/validate/render/export y visual review `current`.
- Suite completa: 56 pruebas OK en 239.660 s; `compileall` y parseo JSON del índice y perfil Roblox pasan.

## Inicialización de proyectos independientes

- Añadido `project init <id>` para crear un proyecto local sin copiar Stone Tycoon: perfil neutral editable, `STYLE.md` y carpetas de assets, referencias y escenas. Admite `--style-file` para iniciar desde un JSON artístico propio y rechaza sobrescritura de proyectos existentes.
- Añadida prueba de integración con Blender real: inicializa `sandbox-world`, genera un armazón desde el catálogo y verifica metadata de estilo/semilla, BLEND, hoja de contacto, GLB, FBX y estados vigentes. La prueba también confirma que una segunda inicialización no sobrescribe.
- Verificación: prueba dirigida aprobada; suite completa aprobada tras la validación de perfiles: 57 pruebas con Blender 5.2.2 en 249.532 s. `compileall`, JSON del perfil/schema y ayuda CLI pasan. Roblox Studio MCP permanece sin instancias; no se prueba importación en motor.

## Generador de planeta estilizado

- Añadido `planet` al catálogo universal: esfera UV deformada mediante ruido fractal 3D determinista configurable en frecuencia y octavas, separación de océano/tierra por altura de superficie, materiales adaptados a claves de `STYLE.palette` y anillo toroidal opcional. Las piezas quedan bajo una raíz editable; validación de parámetros y nombres ocurre antes de crear geometría.
- `generate` inyecta ahora la paleta activa a generadores que declaran `palette`, manteniendo los argumentos JSON explícitos como prioridad. Documentados alias de colores y límites del generador; registrado como categoría `world`.
- Añadida integración Blender que genera con `studio generate` en un proyecto neutral, comprueba pipeline/build/validate/render/GLB/FBX, scene graph y materiales; después compara vértices para semilla igual/distinta y prueba rechazo de radio cero sin mutación.
- Prueba dirigida y suite completa aprobadas con Blender 5.2.2: 58 pruebas en 264.364 s. Asset real `projects/celestial-demo/assets/verdant-orbit` generado con calidad completa y revisión visual registrada vigente; se ajustó a masas continentales amplias y paleta azul/verde. El material visual es una máscara por cara, no un shader/texturas de producción; no se generan nubes, atmósfera ni runtime orbital.

## Textura procedural empaquetada para exportación

- Añadido `procedural_noise_material`: genera PNG tileable desde semilla, dos colores, escala y octavas; lo carga y empaqueta dentro del BLEND como imagen FILE, y crea nodos UV → Image Texture → Principled. Requiere UV activo en el mesh; no genera unwrap ni canales PBR separados.
- La prueba Blender verifica rangos/entradas inválidas sin mutación, píxeles repetibles por semilla, variación entre semillas, nodos conectados, imagen packed y UV. El pipeline exporta GLB/FBX y ambos se reimportan con imagen de 64×64 conectada al material.
- En la verificación inicial detecté que las imágenes `GENERATED` dejaban en FBX un sidecar roto; se corrigió convirtiendo píxeles a PNG temporal y empaquetando una imagen `FILE`, sin archivos residuales de proyecto. Prueba dirigida y suite completa aprobadas: 59 tests con Blender 5.2.2 en 272.647 s. `projects/material-lab/assets/noise-material` es el ejemplo completo, con pipeline y review visual vigentes.
- Como `build_inputs` rastrea módulos de biblioteca, el cambio dejó stale las muestras principales. Reconstruí y revisé las diez muestras actuales de Stone Tycoon y `verdant-orbit`; los doce assets destacados ahora tienen build/validate/render/export y revisión visual `current`. `noise-material` también conserva todos los estados `current`.

## UV automático para meshes de biblioteca

- Añadido `geometry.smart_uv_unwrap`: usa Smart UV Project de Blender para crear/reemplazar un UV map activo, conserva selección y objeto activo, y verifica que cada cara tenga UV finito con área. Requiere Object Mode; crea islas generales, no un atlas semántico.
- Ampliada la integración de textura para empezar con una caja sin UVs, desenvolverla, aplicar el noise material y probar GLB/FBX importados. Se rechazan margen/ángulo fuera de rango sin alterar la capa existente. El ejemplo `material-lab/noise-material` también cambió de esfera pre-UV a caja con UV autogenerado.
- Suite completa aprobada tras este cambio: 59 pruebas con Blender 5.2.2 en 272.686 s. Reconstruí y revisé las diez muestras de Stone Tycoon, `verdant-orbit` y `noise-material`; los doce reportan build/validate/render/export y review `current`. `compileall`, índice JSON y búsqueda de biblioteca pasan.

## Módulo general de interiores

- Añadido `interior_room` al índice como generador de arquitectura: cuarto abierto hacia -Y, ventana trasera pasante con molduras, anclaje de acceso, techo/tabique opcionales, vidrio como mesh si se aporta material, piezas separadas y materiales de suelo/muros/moldura tomados de la paleta activa.
- La muestra `interior-demo/open-front-room` se generó, validó, exportó a GLB/FBX y revisó visualmente; su estado build/validate/render/export/review está `current`.
- Prueba Blender vía `studio generate` comprueba preflight de hueco inválido, 13 mallas/15 partes, envolvente 6×5×3, topología cerrada, jerarquía y calidad/export GLB/FBX. En la fuente ampliada verifica cuarto sin ventana/techo, pane de vidrio independiente, paleta explícita e inputs inválidos sin mutación.
- Suite completa aprobada: 60 tests con Blender 5.2.2 en 292.304 s; prueba dirigida del módulo también aprobada. `compileall` e índice JSON válidos.
- Reconstruidos los showcases afectados (10 de Stone Tycoon, planeta, material y cuarto); se revisaron las hojas de contacto que cambiaron y quedaron reviews vigentes. El módulo rechaza ventanas que dejen un dintel casi nulo.

## Brief previo al modelado

- Añadida la etapa `design`: valida un brief JSON interpretable por Codex, incorpora el perfil y paleta activos, límites configurados por categoría del target y sugerencias trazables de generadores registrados. No llama modelos ni selecciona automáticamente el método de modelado.
- La skill `asset-design` documenta el flujo y el formato; `project init` crea `designs/`. Las pruebas CLI cubren campos inválidos, ranking por coincidencias/categoría, contexto de Roblox y prevención de sobrescritura.
- `generate --design <id>` deriva categoría/destino, declara el brief como dependencia del proyecto y guarda `design_reference` y dimensiones intencionales. La prueba de Blender confirma build current y stale al modificar el brief.
- El ejemplo `interior-demo/designs/open-front-room.json` recomienda `interior-room`, `architectural-module` y `wall-opening`; generé desde ese brief `open-front-room-guided`, con quality y revisión visual current.
- Suite completa aprobada: 63 tests con Blender 5.2.2 en 302.110 s. Una corrida previa presentó un fallo intermitente en Smart UV Project del test de material; el test dirigido y la segunda suite completa pasaron sin reproducirlo.

## Validación conservadora de despejes

- Añadido `clearance_regions` al manifest: volumen axis-aligned en coordenadas mundiales de Blender, con objetos candidatos explícitos. `check` valida esquema y rangos; `validate` informa `clearance_checks` y falla si una caja envolvente intersecta el volumen.
- La prueba Blender introduce un blocker en el barrido de una puerta, verifica el fallo y lo mueve fuera para confirmar el paso.
- Suite completa aprobada: 64 tests con Blender 5.2.2 en 307.489 s. Recompilados los 15 assets del workspace; todos tienen build/validate/render/export actuales. Revisé las ocho hojas de contacto modificadas y las seis miniaturas modificadas; sus reviews están actuales.
- `open-front-room-guided` declara `front-entrance` (1.2 × 2 × 1.6 unidades en la entrada frontal); Blender confirma cero bloqueos y cero meshes declarados ausentes. Los despejes AABB son deliberadamente conservadores y pueden marcar falsos positivos en piezas giradas o cóncavas.

## Vehículo paramétrico de referencia

- Añadido y registrado `pickup_truck`: camioneta editable con chasis/cabina/caja, cuatro ruedas reutilizando `wheel_assembly`, puertas bajo pivotes, cristales, parrilla/faros, parachoques y anclajes de remolque. El seed selecciona color de carrocería de forma determinista entre claves presentes de la paleta.
- La muestra Roblox `vehicle-demo/pickup-roblox` pasó preflight, calidad y exportaciones GLB/FBX. El reporte mide 62 meshes y 6,920 triángulos frente al budget de 30,000/96; la envolvente local aproximada es 2.08 × 5.03 × 2.65 unidades (el target aplica escala 0.28 m/unidad). La jerarquía de ruedas, puertas y anclajes se comprueba en Blender.
- La primera revisión visual reveló que parrilla y faros quedaban ocultos por el capó; se desplazaron a la cara frontal y la prueba ahora exige esos objetos. Prueba dirigida y suite completa aprobadas: 65 tests con Blender 5.2.2 en 319.369 s. Los 17 assets del workspace tienen build/validate/render/export actuales y las reviews de assets no históricos están al día.
- La lista MCP de Roblox Studio devolvió cero instancias, por lo que no se ha comprobado importación ni conducción dentro de Roblox. La camioneta es un blockout modular editable; la dirección, suspensión y constraints físicos siguen pendientes.

## Familia general de herramientas de mano

- Añadido y registrado `hand_tool` con variantes `pickaxe`, `hammer` y `drill`; mango, agarre, cabezal y controles quedan como componentes editables bajo una raíz común. Expone paleta/materiales, dimensiones, semilla y `grip_anchor` local +Z para ensamblaje posterior. El taladro es una carcasa visual estática, sin motor ni animación.
- Documentados el contrato y ejemplo CLI. La prueba de Blender genera las tres variantes con perfil Roblox, comprueba rechazo de tipo inválido antes de crear carpeta, jerarquía/anclaje, partes validadas y exportaciones GLB/FBX. Prueba focal y suite completa aprobadas: 66 pruebas en 364.293 s; `compileall`, JSON del índice y `library --describe hand-tool` pasan.
- Generé `projects/hand-tool-demo/assets/pickaxe`: 5 mallas, 74 vértices, 128 triángulos, 7 partes, shells cerrados y cero errores/warnings; calidad y review visual current. El perfil Roblox aplica 0.28 m por unidad y reporta envolvente convertida de ~0.103 × 0.021 × 0.130 m; ajustar escala/dimensiones del proyecto al tamaño de juego esperado antes de integrarlo.
- Límite: la revisión es visual de render Blender. No se prueba agarre, animación, colisión, importación ni comportamiento en Roblox Studio/runtime.
- Reconstruidos los 22 assets existentes afectados por la huella compartida de `generators.py`; revisé hojas de contacto y refresqué hashes para las 16 reviews previas. Los 23 assets en 6 proyectos muestran build, validate, render y export `current`; los seis `pipeline-check`/`seed-check` históricos permanecen `not_reviewed`.

## Escena completa: taquería mexicana

- Inicialicé el proyecto independiente `taqueria-mexicana` con estilo propio (estuco cálido, terracota, azulejo azul, madera y papel picado), separado de la estética industrial de Stone Tycoon.
- `projects/taqueria-mexicana/assets/taqueria-completa/source.py` construye un local abierto al frente con techo de teja, fachada y letrero, toldo rayado, papel picado e iluminación decorativa, cocina con plancha/campana/ollas/estantes, menú en español, mostrador con tacos y aguas frescas, puerta lateral, patio con mesas/sillas y agaves/cactus. Conserva jerarquía bajo `taqueria_root` y anclajes de entrada, servicio, cocina y patio.
- `check` y `quality` pasan; reporte final: 443 mallas, 10 materiales, 20,746 vértices, 39,720 triángulos, cero degenerados y despeje AABB de la entrada frontal sin bloqueos ni warnings. La envolvente es 15 × 15 × 5.73 m. Corregí la ubicación normal de las hileras de teja, añadí hastiales triangulares laterales y fascia/rakes, y ajusté la hoja de puerta dentro del marco con aserciones geométricas. Revisé isométrica, frontal, lateral, superior y miniatura; review actual señala legibilidad pequeña del texto/props en hoja compacta.
- Es un blockout visual procedural exportado a BLEND/GLB/FBX; no simula cocina ni verifica acceso, colisión o importación en un motor. Para un juego móvil, la escena supera presupuestos comunes de escena y requiere perfilado/LOD/atlases; mantener materiales y componentes por separado para iterar.
- En paralelo ajusté la variante `drill` de `hand_tool` a un taladro tipo pistola: carcasa centrada, empuñadura trasera bajo el motor, batería y eje +X. El `grip_anchor` se ubica ahora en el centro real del agarre y la raíz declara el eje de trabajo. Prueba focal y suite completa: 66 pruebas OK con Blender 5.2.2 (398.802 s). La prueba verifica anclaje, ejes y posiciones funcionales básicas.
- Las 25 muestras anteriores quedaron temporalmente stale por la huella compartida del módulo de generadores; se reconstruyeron, se compararon sus hashes visuales y no queda ninguna pipeline en estado stale.

## Pruebas de integración en Roblox Studio

- Suite automatizada completa: `python3 -m unittest discover -s tests -v` aprobó 66 pruebas con Blender 5.2.2 en 388.279 s. `python3 tools/studio.py quality taqueria-completa --project taqueria-mexicana` pasó build, validate, render y export; la revisión visual quedó actualizada tras inspeccionar hoja de contacto y miniatura.
- Place `70553028396416`: Play comprobó entrada a pie hasta el mostrador (12.39 studs; estado Running), escena con 443 MeshParts/563 BaseParts y cero piezas estáticas sin anclar. Output no registró errores.
- Añadidos dos NPC R15 con apariencias de cuentas Roblox (IDs 1 y 156), asientos invisibles anclados y script `ServerScriptService.TaqueriaDiners` que reproduce el idle sentado. En Play ambos asientos tuvieron Occupant, SeatWeld y pista `rbxassetid://2506281703` activa; el jugador volvió a alcanzar el mostrador. Captura runtime inspeccionada.
- Ajustada en Studio la escala/altura de banderines y el cordón para despejar `EL COMAL`. El lugar quedó guardado en la versión 12. Las pruebas de Roblox son manuales vía Studio MCP; la suite Python no verifica automáticamente NPCs ni la física del place.
- Añadido `ServerStorage.DinerController` como lógica inyectable, cuatro casos ejecutables bajo `ServerStorage.UnitTest.Cases` y `RunUnitTest`; `ServerScriptService.UnitTestRunner` queda desactivado por defecto. Sin framework previo, harness mínimo en ServerStorage.
- Suite ejecutada en Play desde servidor: 4/4 pasan (asiento, idempotencia, entradas ausentes y fallo de animación). Tras refactor, ambos NPC siguen sentados, cada asiento tiene su Occupant y cada Animator tiene una pista activa; consola sin errores. Guardado confirmado en TeamCreate, versión 13.
- Verificación repetida en la sesión abierta: ejecuté `ServerStorage.UnitTest.RunUnitTest` en Edit (4/4). Para una prueba runtime limpia, liberé primero los dos asientos y luego inicié Play: `TaqueriaDiners` los volvió a sentar por `SeatName`; ambos tuvieron `Sit=true`, `SeatPart`/`Occupant` correctos, `SeatWeld` y una pista `rbxassetid://2506281703`. Al volver a Edit, los rigs conservan `Sit=true`; la llamada a `save_place` informa `NotNeeded` (TeamCreate sin cambios pendientes). El viewport y la captura de pantalla de escritorio siguen negros/time-out en esta sesión, así que no se adjunta evidencia visual nueva de Studio.
- Reencuadré la cámara de edición desde el frente abierto hacia el mostrador/cocina (`38.8, 12, -16` → `38.8, 7, 13` studs) para dejar una vista interior lista al volver a mostrar Studio; MCP confirma `ViewportSize=797×661`, pero sigue sin poder capturar píxeles.
- Iteración actual: `showcase.py` renombra la toma 06 a `06_awning_counter_detail` (el cocinero queda oculto desde el lado del cliente) y añade `10_kitchen_cook`, que sí deja visible al cocinero desde el lado de cocina. Regeneré las diez imágenes y `contact-sheet.jpg` (1440×1320), retiré el PNG antiguo con nombre engañoso y verifiqué visualmente la hoja; Python compile y mosaico correctos. En Roblox Studio confirmé `Workspace.Scene` (1,577 descendientes) y los dos modelos R15 `Roblox_Diner`/`Builderman_Diner`; la captura MCP volvió a expirar a 15 s. `get_permissions` confirma scopes `asset:read`/`asset:write`, pero no hay carpetas de subida aprobadas; como el place ya contiene la escena y los NPCs, no creé otro asset permanente ni subí una copia.

## Regresión general del workspace

- Suite completa actual: `python3 -m unittest discover -s tests -v` aprobó 69/69 con Blender 5.2.2 en 376.337 s. `compileall` de tools/library/tests pasa.
- `taqueria-completa` y `bench-service-cart-c1/service-cart` siguen con build, validate, render, export y review `current`.
- Studio permanece en Edit con la place de taquería abierta, 1,577 descendientes, título `EL COMAL` y cámara enfocada al interior; captura MCP y escritorio siguen sin producir imagen visible.

## Endurecimiento de mediciones de benchmark

- `benchmark summary` ignora métricas booleanas y no finitas (`NaN`, infinito) en lugar de contaminar mediana/rango con JSON inválido o engañoso.
- Nueva regresión CLI cubre valor finito, `NaN`, infinito y booleano. Suite CLI: 16/16; suite completa con Blender: 67/67 en 396.905 s.
- El benchmark omitía las dimensiones que vienen del design brief cuando `dimensions_m` era nulo. `finish` ahora usa `design_dimensions_m` y las pruebas cubren ese contrato.
- La recolección de benchmark incorpora miniatura, revisión, logs y dependencias declaradas; la prueba CLI verifica hashes del brief y logs.
- Primera corrida real C para `prop-01`: proyecto limpio `bench-cabinet`, generador registrado `tool_cabinet` ampliado con patas/plinto, dos iteraciones de corrección, revisión visual no ciega. 327.828 s pared, 6.734 s pipeline, validación pass y dimensiones dentro de tolerancia; 1,048 vértices, 2,004 triángulos, 23 objetos, 3 materiales. Puntuaciones exploratorias 4/5 en la rúbrica. Tokens no medidos; una única C no permite comparación ni conclusión causal.
- Los 21 artefactos registrados existen y coinciden con sus SHA-256; `status cabinet-c1` confirma build/validate/render/export/review actuales. Tras el cambio del recolector y su regresión: suite completa 67/67 en 387.132 s, y `compileall` pasa.
- Corrida B de `prop-01` desde proyecto limpio y fuente bpy directa, sin catálogo ni generadores: 174.956 s pared, 7.830 s pipeline, una corrección técnica, 21 mallas, 1,176 vértices, 2,268 triángulos, 3 materiales; aceptación técnica pass y review no ciega 4/5 exploratoria. B se ejecutó después de C (orden no aleatorizado); tokens no medidos, no hay inferencia causal. El log bruto del primer validate fue sobrescrito; `attempts.md` documenta el error/resolución.
- `run_blender` archiva ahora log+resumen previos por operación en `logs/history/`; `benchmark finish` incluye esos archivos. Prueba nueva simula build exitoso seguido de fallo y verifica que ambos logs siguen accesibles. Suite CLI ampliada: 17/17; suite completa en curso.
- Suite completa tras archivar logs: 68/68 pruebas OK en 386.167 s; `compileall` pasa. Los estados de ambos cabinets siguen current y los hashes de 20 artefactos B/21 C coinciden.
- Corrida A de `prop-01` desde proyecto limpio con fuente directa bpy y sin consulta de skills/catálogo/generadores: 100.414 s pared, 7.584 s Blender; 21 mallas, 1,728 vértices, 3,372 triángulos, 3 materiales, 24 componentes declarados; dimensiones 1.200 × 0.603 × 1.000 m; aceptación técnica pass y review no ciega 4/5.
- Ahora existe una muestra A/B/C (`n=1` cada una). Orden real C→B→A, contexto persistente contaminó el aislamiento de A, revisión visual única no ciega, tokens no medidos. Agregué resultados y estas limitaciones en `benchmarks/README.md`; no son datos comparativos válidos ni soportan una conclusión causal. Los hashes de 19 artefactos A, 20 B y 21 C se verificaron sin faltantes ni discrepancias.
- `benchmark summary` separa series por hash de prompt, modelo, máquina, Blender y revisión Git, expone cobertura por condición y marca series con metadatos obligatorios faltantes. La prueba usa cambios de máquina/prompt para asegurar que no se mezclen métricas incompatibles; el histórico A/B/C comparte una huella declarada pero conserva notas de contaminación metodológica. Suite completa: 69/69 en 384.662 s; `compileall` pasa.

## Módulo de resguardo industrial: corrida C

- Brief creado y validado; seleccioné `structural_frame` para el esqueleto y añadí en fuente editable las dos placas de cubierta, viga de junta y cuatro anclajes de esquina. Seis columnas forman dos vanos abiertos; no hay muros laterales.
- `quality shelter-c1` y review actual: pass, dimensiones 4.02 × 2.02 × 2.92 m frente a 4 × 2 × 3 m, cero errores/warnings, 26 componentes declarados/validados, 504 vértices, 924 triángulos y 3 materiales. Contact sheet y thumbnail revisados; exports GLB/FBX generados.
- Corrida exploratoria C registrada: 135.439 s pared, 7.383 s Blender, un evaluador no ciego (4/5) y tokens no medidos. Sin prueba estructural, de montaje o dentro de motor; A/B y repeticiones pendientes.

## Ensamblaje de carrito de servicio: corrida C

- Corrida C `assembly-01-c-472bf673`: usé `rolling-platform` para el chasis, dos ejes y conjuntos de ruedas, y amplié `source.py` con materiales del estilo activo, dos bandejas con borde, postes y asa. El orden de ejes Blender se mantiene X ancho, Y largo, Z alto.
- Las dimensiones medidas/declaradas son 0.64 × 1.09 × 0.967 m frente al objetivo de 0.65 × 1.2 × 1.0 m. Quality pass, 58 mallas, 3,336 vértices, 6,472 triángulos, cero errores o warnings, 11 piezas clave del manifest comprobadas y 27 piezas generadas. Se crearon BLEND, hoja de contacto, thumbnail transparente, GLB y FBX.
- Contact sheet y thumbnail revisados en cuatro vistas; review no ciega del autor: reconocimiento 5/5 y proporciones, materiales, construcción y legibilidad 4/5. Una muestra exploratoria C: 179.370 s pared, 6.921 s pipeline, dos iteraciones, una intervención humana; tokens desconocidos. No se probó giro/física, colisión o Roblox, ni hay comparación A/B/repeticiones.

## Diagnóstico conservador de contención volumétrica

- `validate` añade `volume_containment_candidates` para parejas con AABB solapado sin cruce reportado: solo clasifica shells únicos, cerrados y orientados outward, toma hasta 16 vértices del objeto contenido y exige consenso entre tres rayos no axiales. Es diagnóstico informativo; no falla el asset. Shells múltiples, cavidades, inclusión parcial y casos coplanares quedan sin garantía.
- La primera regresión expuso rayos que volvían a tocar la cara recién cruzada por una epsilon demasiado pequeña; el avance ahora escala con la envolvente del objeto contenedor. La prueba de Blender detecta un cubo cerrado incluido completamente dentro de otro, mientras descarta una pareja con solo solapamiento AABB; la prueba de diagnósticos existente también sigue pasando.
- Suite completa: 70/70 pruebas con Blender 5.2.2 en 380.021 s; `compileall` pasa. Regeneré quality de los 31 assets locales después del cambio de `pipeline.py`: build, validate, render y export están `current` en todos. Inspeccioné los mosaicos de las 25 muestras con review previa y actualicé los hashes de esas reviews; seis assets históricos permanecen `not_reviewed`.

## Generador reutilizable de banco de taller

- Registré `workbench` para ampliar la biblioteca de props; genera tapa, cuatro patas, faldones, estante opcional, prensa visual opcional, herrajes y tres anclajes semánticos. Incluye materiales por paleta con semilla estable y valida dimensiones/opciones antes de crear objetos.
- La prueba de integración cubre preflight sin mutaciones, opciones activadas y desactivadas, jerarquía, anclajes, roles de material, reproducibilidad y quality Roblox. Su primer fallo se debió a que los objetos auxiliares del test quedaban en la escena; ahora se limpian antes de quality.
- Añadí una muestra editable `projects/stone-tycoon/assets/workbench` de 3.2 × 1.2 × 1.6 m. Tras la corrección de prueba, `quality --force-target` confirma build/validate/render/export actuales. La prensa es visual estática, sin simulación.
- Revisión de las cuatro vistas: silueta, estante, frente y huella se ven coherentes; los detalles metálicos de la prensa se reconocen poco a 384 px y su función sigue siendo decorativa. No asigné review aprobatoria automáticamente.
- Suite completa posterior a todos los cambios: 71/71 pruebas con Blender 5.2.2 en 396.164 s; `compileall` pasa. Quality final de la muestra: build, validate, render y export `current`; validación Roblox pass, 17 mallas, 1,136 triángulos y 3 materiales.
- Una segunda corrida reveló un fallo intermitente en `smart_uv_unwrap`: Blender puede invalidar el wrapper RNA de la capa al salir de Edit Mode. La función ahora vuelve a consultar `obj.data.uv_layers` por nombre antes de comprobar coordenadas; la regresión de textura/UV pasa aislada y en suite completa (71/71, 393.978 s). `compileall` pasa.
- Corrí quality de nuevo para la muestra tras cambiar la utilidad compartida; build/validate/render/export `current`, y revisé de nuevo el contact sheet para actualizar el hash de la review, que está `current`.

## Composición ampliada de patio de cantera

- `quarry-yard` ahora reutiliza, además de carretera/cruce/oficina/carrito/árbol, la cinta transportadora, gabinete de herramientas y shelter modular. Añadí una plataforma de carga delimitada, cinta orientada hacia el cruce, mostrador, refugio de ventas y letrero convertido a malla `VENTAS`. Las nuevas fuentes BLEND están declaradas en `dependencies` y las 18 partes principales, en `asset.json`.
- El asset pasa quality Roblox: 155 mallas, 11,252 triángulos, 27 materiales, 12.6 × 8.96 × 1.61 m, sin errores ni warnings; render, GLB y FBX actuales. Revisé el mosaico y una toma cercana del rótulo. Es un blockout; no se verifican caminos transitables ni ciclo industrial en Roblox.
- Añadí un test Blender que copia el asset y sus ocho dependencias a un proyecto temporal, recompone el escenario y verifica jerarquía declarada, budget y exports. Test focal aprobado.
- Suite completa tras este cambio: 72/72 pruebas con Blender 5.2.2 en 404.000 s. Actualicé en orden de dependencias los 32 assets locales que quedaron stale tras el cambio compartido de `geometry.py`; todos tienen build/validate/render/export `current`. Revisé los 25 mosaicos/miniaturas stale en cuatro montajes; las imágenes conservaron las puntuaciones existentes, así que actualicé sus hashes sin alterar notas. Las 26 reviews existentes están `current`; seis assets históricos siguen `not_reviewed`. `compileall` pasa.

## Pipeline opcional completo para tandas de variantes

- `studio.py variants` conserva el modo rápido de solo BLEND y ahora ofrece `--quality` para validar, renderizar y exportar GLB/FBX por variante. Ambos modos devuelven un único JSON estructurado; los eventos y fallos de Blender permanecen en logs por asset.
- La regresión de variantes verifica semillas deterministas, metadata/procedencia y dependencias heredadas; al cambiar una dependencia declarada, ambas variantes derivadas pasan a build stale y sus operaciones ejecutadas también quedan stale. Cubre salidas completas/current con `--quality`, no sobrescritura, rechazo de count inválido y salida JSON/build-only sin quality por omisión.
- Test focal aprobado; suite completa con Blender 5.2.2: 72/72 en 414.535 s. `compileall` pasa; los 32 assets locales mantienen build, validate, render y export `current`.

## Generador reutilizable de arbustos

- Registré `seeded-shrub`, una familia de vegetación baja con masa elíptica y racimos editables, tres tonos derivados del verde semántico de la paleta, dimensiones configurables y semilla local reproducible. El preflight valida dimensiones, paleta, nombres y conteos antes de modificar escena/materiales.
- Añadí integración Blender/CLI que comprueba quality Roblox, exportaciones GLB/FBX, repetibilidad y cambio de semilla, jerarquía, uso de tonos y rechazo sin mutaciones de entradas inválidas. La suite completa pasó sobre el código final: 73/73 con Blender 5.2.2 en 428.243 s; `compileall` pasa.
- Creé `projects/stone-tycoon/assets/low-hedge`, revisé hoja de contacto y miniatura, y registré sus límites como blockout estilizado. La inspección visual motivó añadir una masa central para conectar los racimos. Quality Roblox: 15 mallas, 3 materiales, build/validate/render/export `current`; review visual `current` (recognition 4/5, silhouette 3/5).
- Reconstruí los 33 assets locales en orden de dependencias tras cambiar `generators.py`; todos muestran build/validate/render/export `current`. Inspeccioné un mosaico de las 27 muestras revisadas y actualicé sus hashes conservando puntuaciones y hallazgos; 6 assets históricos siguen `not_reviewed`.

## Comprobación de la taquería en Roblox Studio

- La place `Prueba de taquería` está abierta en Studio Edit y el modelo `Workspace.Scene` contiene 1,577 descendientes. Verifiqué 475 MeshParts, 17 colores observados, 2 avatares Roblox R15 con Humanoid y 2 Seats asociados a `AvatarUserId` 1 y 156.
- Los dos asientos estaban vacíos. Ejecuté `Seat:Sit` para cada pareja indicada por el atributo `SeatName` y verifiqué `Humanoid.Sit`, `Seat.Occupant` y los `SeatWeld.Part1` correspondientes. Guardado previo de Team Create: versión 14; el guardado posterior informó `NotNeeded` (sin cambios pendientes reconocidos por Studio).
- La captura de viewport de MCP expiró tres veces a los 15 s, así que la confirmación del seating es estructural y de estado del DataModel; no pude hacer una comprobación visual final por screenshot.



## Generador cuadrúpedo estilizado

- Añadí `quadruped-creature` (perro, gato y zorro) con componentes semánticos editables, paleta por roles, semilla local determinista y validación previa de parámetros. La criatura queda como blockout sin armature/skinning.
- El ejemplo `creature-demo/assets/cat-companion` ahora mide 0.901 × 2.422 × 1.481 m frente al brief de 0.9 × 2.42 × 1.48 m; quality Roblox pasa sin errores ni warnings (20 objetos, 1,984 triángulos, 3 materiales). Inspeccioné hoja de contacto, miniatura, frontal y lateral; review documenta que es un blockout y la limitación de articulación.
- El test focal seeded/semántico/Roblox aprobó (1 test, 16.367 s). La suite completa aprobó antes del ajuste de escala: 74/74 con Blender 5.2.2 en 444.465 s. `compileall` pasa tras el cambio.
- Se reconstruyeron 34 assets locales después del cambio compartido de generador; los outputs estaban current antes del ajuste exclusivo del ejemplo cat.
- Seguimiento: endurecí la regresión de dimensiones para comparar explícitamente los tres ejes del reporte con el brief (tolerancia máxima 5%) y exigir `warnings=[]`; eliminé una aserción que podía pasar si faltaba el campo. Test focal final: 1/1 en 16.155 s; pruebas CLI: 18/18 en 0.229 s; `compileall` pasa. La suite completa previa sigue siendo 74/74 antes de este ajuste de aserciones.

## Introspección de utilidades de la biblioteca

- `library --describe` ahora admite callables locales marcados como `utility`, además de generadores, conservando el confinamiento de ruta a `library/blender`, validación de identificadores Python y lectura AST sin importar ni ejecutar el módulo.
- La regresión describe `scatter-assets` y comprueba parámetros requeridos, default de semilla y docstring; el test CLI focal pasa. Suite CLI: 18/18; `compileall` pasa. Verifiqué además descripción actual de `quadruped-creature` y salida JSON real de `scatter-assets`.
- Verificación completa posterior a los cambios de introspección y aserciones: `python3 -m unittest discover -s tests -v` aprobó 74/74 con Blender 5.2.2 en 442.959 s; `compileall` pasa. La captura de viewport de la place de taquería volvió a expirar tras 15 s; no se realizaron cambios en Roblox Studio en esta iteración.

## Schema versionado de briefs de diseño

- Añadí `schemas/design.schema.json` (Draft 2020-12) y lo conecté a `validate_design_brief`, conservando las comprobaciones semánticas de CLI para IDs de componentes únicos, texto no vacío y compatibilidad de proyecto/destino. El schema permite campos adicionales de contexto que agrega `design` (estilo, presupuesto, recomendaciones) y los que se añadan en iteraciones futuras.
- Las pruebas cubren contrato/schema, rechazo de dimensiones fuera de forma, enriquecimiento/overwrite del comando `design` y generación desde brief con invalidación de dependencia. Pasaron: 2 pruebas de brief, 1 de contrato, 18 CLI y la integración Blender focal (1/1 en 8.862 s); JSON Schema parsea y `compileall` pasa.
- Validación integral tras añadir el schema: suite completa `python3 -m unittest discover -s tests -v` aprobó 74/74 con Blender 5.2.2 en 441.598 s. El nuevo schema invalidó las huellas de los 34 assets; reconstruí los 34 en orden topológico con `quality` (todos pasaron validate/render/export). Inspeccioné mosaicos y miniaturas regenerados de las 28 reviews previas; el aspecto general se mantuvo, conservé scores/findings y actualicé hashes. Estado final comprobado: 34/34 build current, 102/102 operaciones current, 28 reviews current y 6 assets históricos not_reviewed; `compileall` y parseo del schema pasan.

## Verificación actual de la importación existente en Roblox Studio

- La place `Prueba de taquería` continúa en Studio Edit. Inspección del DataModel: `Workspace.Scene` conserva atributo `RBX_ReimportId`, 475 MeshParts, 563 BaseParts, 529 anclados y 34 no anclados; 32 MeshParts no ancladas se agrupan bajo `Diners`, junto a los dos HumanoidRootPart de avatares.
- Medición por las ocho esquinas orientadas de cada BasePart: 53.571 × 20.464 × 53.571 studs. Corresponde a las dimensiones Blender 15 × 15 × 5.73 m con m→studs por 0.28 y permutación de eje vertical; hay 20 valores `Color` distintos. Los dos asientos reportan ocupante y los Humanoids R15 de AvatarUserId 156 y 1 siguen `Sit=true`.
- Solo lectura; no subí ni publiqué assets y no cambié el DataModel. `screen_capture` volvió a expirar a 15 s, por lo que queda pendiente comparación visual directa color/material con Blender. Documenté evidencia y límite en README.

## Descripción de utilidades agrupadas de la biblioteca

- Las utilidades `assembly-anchors`, `geometry-primitives` y `palette-materials` ahora declaran sus símbolos como listas explícitas. `library --describe <id>` inspecciona por AST cada firma sin ejecutar código y devuelve `callables` para entradas agrupadas; conserva la forma JSON anterior para entradas de un solo callable.
- Añadí una regresión que recorre todas las 29 entradas `generator`/`utility` y exige que cada símbolo registrado exista con parámetros/docstring; además comprueba los grupos 4/8/2. Los comandos reales describen ensamblaje, geometría y paleta. Suite CLI completa: 19/19; `compileall` e índice JSON pasan.
- La prueba de integración `generate_from_registered_library_creates_editable_asset` también pasó (1/1 en 52.237 s), verificando que el refactor sigue creando un asset Blender editable desde el registro.

## Búsqueda en español sin pérdida de acentos

- Añadí `normalize_search_text` para que catálogo, etiquetas, texto de biblioteca y ranking de recomendaciones comparen texto insensible a mayúsculas y diacríticos; protege `ñ` durante la normalización para mantenerla distinta de `n`.
- Las regresiones verifican búsquedas `árbol/arbol`, `vegetación/vegetacion`, `césped/cesped`, distinción `niño/nino`, y una recomendación de generador cuyo nombre y brief difieren solo por acentos. CLI: 20/20; `compileall` pasa. Verificación directa `library --query módulo` y `--query modulo` devuelve ambos `interior-room`.

## Recomendaciones de generadores con relevancia explicable

- Mejoré el ranking de `design_recommendations`: compara intención, componentes, materiales y requisitos funcionales/criterios de aceptación; separa el bono de categoría del solapamiento semántico; usa dimensiones nominales solo junto con señales semánticas; excluye utilidades y coincidencias débiles.
- Cada candidato incluye `matched_terms`, `dimension_fit_percent` y `category_match`. El orden desempata por puntuación, categoría, ajuste dimensional y `id`; `limit` valida enteros no negativos y acepta cero.
- Las pruebas cubren relevancia, diacríticos, falso positivo por categoría/tamaño únicamente, dimensiones, términos coincidentes, empate determinista y límite. En briefs reales del workspace ya no aparecen `pickup-truck` como recomendación de gabinete/refugio ni `planet` para el refugio. Suite CLI: 20/20; integración brief→generate/dependencia: 1/1; `compileall` pasa.

## Semillas explícitas en resultados de variantes

- `studio.py variants` ahora devuelve en cada fila el campo `seed` además del asset y su estado, tanto en modo rápido como `--quality`, para reproducir lotes sin reabrir cada manifest.
- La integración verifica semillas `[0, 1]` en el lote completo y `seed: 0` en build-only, además de su reproducibilidad geométrica, quality, procedencia, invalidación por dependencia y no sobrescritura. Test de variantes: 1/1; suite CLI: 20/20; `compileall` pasa.

## Cámara frontal según orientación declarada

- `render` detecta `front_direction`, `vehicle_front` o `room_front` en objetos de escena, transforma el eje local declarado (`±X`, `±Y`, `±Z`) a coordenadas mundiales y lo usa en `front.png`; los assets sin propiedad conservan `-Y`.
- Añadí regresión Blender para eje personalizado bajo rotación de 90° y fallback legacy. La taquería pasó `quality` y la hoja regenerada mantiene fachada centrada, toldo y techo visibles; inspeccioné también la miniatura y actualicé el hash de su revisión visual existente. Estado final: build/validate/render/export/review `current`. Suite completa: 77/77 con Blender 5.2.2 en 444.721 s; prueba focal tras el último endurecimiento: 1/1; `py_compile` pasa.
- Roblox Studio sigue abierto en la place existente; no reimporté porque esta iteración cambió orientación de cámaras de revisión, no geometría ni exportación del modelo. La captura MCP del viewport agotó 15 s de nuevo; el chequeo en Studio queda estructural, sin confirmación visual en esta vuelta.

## Vistas de inspección y quality incremental

- Render ahora produce preview, frente, reverso, lateral, lateral opuesto y planta; las cuatro direcciones horizontales se derivan del eje frontal declarado y el mosaico queda en 1152 × 768. La luz de inspección sigue cada cámara para revelar las caras opuestas sin sobreexponer el frente.
- La regresión Blender comprueba los ejes bajo rotación y que los PNG de reverso/lateral contengan geometría iluminada. Las hojas de los 28 assets con revisión previa se inspeccionaron en atlas; preservé sus puntuaciones y hallazgos y actualicé hashes. Seis assets históricos siguen `not_reviewed`.
- `quality` ahora salta build y operaciones con hashes vigentes, y reconstruye/regenera solo etapas stale. Una prueba confirma que la segunda ejecución conserva el hash BLEND y no crea archivo de historial; los casos existentes verifican reconstrucción y fallo de validación.
- Regeneré el quality de los 34 assets con el pipeline final: 34 build, validate, render y export actuales; el reordenamiento ya no invalida `quarry-yard` por reconstruir assets de dependencia. Suite completa: 77/77 con Blender 5.2.2 en 499.068 s.

## Auditoría de la taquería abierta en Studio

- Reconsulté la instancia actual: `Prueba de taquería`, Edit, place `70553028396416`, persistida en la nube. El modelo `Workspace.Scene` contiene 1,579 descendientes y 475 MeshParts; dos Seats tienen ocupante y los personajes `Builderman_Diner` y `Roblox_Diner` son rigs R15 sentados.
- El DataModel expone dos textos reales en el letrero: `EL COMAL` y `TACOS • QUESADILLAS • AGUAS`; 20 colores distintos y bounds mundiales 53.57 × 20.46 × 53.57 studs. No cambié el modelo ni guardé la place.
- Captura desde cámara exterior volvió a expirar a 15 s. Hay evidencia estructural para nombre, título, color, escala y asientos; vista interior/render en viewport sigue sin confirmación visual de Studio.
- Playtest de cinco segundos: ambos Seats conservaron ocupante; `Builderman_Diner` y `Roblox_Diner` siguieron con `Humanoid.Sit=true`, salud 100 y `HumanoidRootPart` presente. Detuve Play y verifiqué que Studio regresó a Edit. La captura del cliente también agotó 15 s; la estabilidad dinámica sí quedó verificada, la vista visual del interior continúa pendiente.
- Generé e inspeccioné `renders/interior-cutaway.png` desde el BLEND: encuadre elevado de cocina, tres menús, barra, comedor, letrero y plantas. Para no confundirlo con el modelo normal, el JSON adjunto registra que se ocultaron únicamente en la copia renderizada `roof_*` y `gable_infill_*`; no cambia el BLEND, su export ni la place. Actualicé CHANGELOG y hallazgos de la revisión visual; `status` sigue build/validate/render/export/review `current`.
- Centré la cámara de Studio en la taquería desde el frente en una vista 3/4 y restauré `CameraType.Custom` tras el timeout de captura, para que la cámara siga siendo navegable. Verifiqué Edit y `Workspace.Scene`; no se alteraron instancias ni se guardó el DataModel.

## Auditoría de resiliencia frente a Errores.md

- Contrasté las propuestas con implementación y pruebas: existen validaciones deterministas de bounds/dimensiones, presupuestos, topología diagnóstica, candidatos de solapamiento, contención cerrada, clearance declarado, pivotes y conexiones con tolerancias/orientación; las dependencias de archivos/schema invalidan build y operaciones dependientes. Las exportaciones GLB/FBX se reabren en Blender y se comparan dimensiones, jerarquía y materiales. Los tests de variantes verifican determinismo y no sobrescritura.
- La suite cubre también rechazo ante geometría inválida, dimensiones y quality warnings, fallo de build/validación, estado stale, dependencias faltantes o modificadas, y quality incremental. Pruebas dirigidas de carretilla, clearance, conexión, pivote, unit scale y round-trip: 6/6. Suite completa final: `python3 -m unittest discover -s tests -v`, 78/78 aprobadas con Blender 5.2.2 en 555.689 s. `python3 -m compileall -q tools library tests` pasa.
- Límites todavía abiertos frente a Errores.md: no hay solver general de mates ni tolerancias de contacto sobre superficies; anchors/pivots son objetos de referencia, no constraints físicos. El grafo rastrea dependencias entre archivos, no relaciones paramétricas entre componentes. No hay rollback automático/selección del mejor candidato ni crítico visual independiente. AABB y topología parcial son diagnósticos; el round-trip de Blender no prueba importación ni juego real en Roblox. No debe presentarse el sistema como autónomo para ensamblajes funcionales.
- Revisé visualmente el mosaico de `wheelbarrow`: sus partes y caja abierta se leen en 3/4, lateral y planta; los extremos ortográficos comprimen la silueta. Registré review (recognition 4/5, silhouette 4/5) y sus límites. El asset usa escala fuente Roblox en studs: 0.72 × 1.55 × 0.68 m medidos, 3,736 triángulos, 32 objetos, sin warnings; build/validate/render/GLB/FBX/review `current`.

## Sidecar de iluminación y VFX Roblox

- Estado de arte consultado en Creator Hub y Khronos: luces Blender son de render, no se convierten en `PointLight`/`SpotLight`; Roblox separa `Neon`/máscaras emisivas de iluminación dinámica; `ParticleEmitter.LightEmission` cambia la mezcla visual, pero no alumbra el entorno. `SurfaceAppearance` admite máscara emisiva PBR; textura propia requiere recursos publicados/permisos. Fuentes locales Roblox se limitan a 120 studs.
- Añadí `library/blender/roblox_effects.py` con marcadores para `PointLight`/`SpotLight`, polvo/partículas, mallas Neon y luces de preview de Blender. `export` ahora rastrea `roblox-effects.json/.luau`; los efectos se mantienen fuera de FBX/GLB y el módulo Luau los instala en Studio mediante attachment al anfitrión de nombre único. Incluí documentación, ejemplos, transformación de ejes y límites.
- Verificación focal real con Blender 5.2.2: quality completo, serialización de 3 efectos y 1 pieza Neon, escala/localización, luces presentes en el `.blend`, ausencia de luces auxiliares en GLB/FBX, y contenido Luau para los tipos generados: 1/1 aprobada. `py_compile` pasa. No ejecuté el ModuleScript dentro de Roblox Studio ni cargué/publicé imágenes; esto sigue pendiente para verificación in-engine.

## Expansión V2: avance inicial

- Se añadieron tubos de radio variable, loft, revolución de perfiles y barrido con interpolación; la demo incluye fantasma, serpiente estática y lámpara. Las revisiones visuales se registraron en el pipeline; aún no tienen las animaciones, complejidad o validación en motor requeridas por expansion.md.
- La serialización Luau se corrigió y la reaplicación de efectos se comprobó en Studio; la dirección de un SpotLight se comprobó con una pieza temporal girada, sin probar el flujo de importación real.
- Suite inicial: 82/83; el único fallo fue render de `test_hand_tool_family_generates_pickaxe_hammer_and_drill`. Repetición aislada posterior: pasa (75.7 s). La causa del fallo inicial no quedó identificada; hubo otros procesos Blender simultáneos.
- Pruebas específicas de geometría, serialización y CLI pasaron; quedan fases y assets de expansion.md pendientes. No hay evidencia para declarar V2 completa.

## Rigging inicial y escena de Coliseo romano

- Añadí `library/blender/rigging.py`: armatures arbitrarios jerárquicos, pesos normalizados por distancia a segmentos, normalización correctiva y validator de pesos. `asset.json.skinning_check` puede hacer fallar `validate`; no sustituye IK/FK, revisión de deformación ni prueba en Roblox.
- Añadí cuatro utilidades al catálogo, documentación y pruebas de jerarquía/ciclo, pesos huérfanos, normalización, límites de influencias y gate declarativo. Suite completa tras esos cambios: 95/95 aprobadas en 996.940 s.
- Generé escena procedural `roman-colosseum`: 3,320 bloques-asiento en 25 filas útiles, ocho escalinatas, 72 vanos por cada uno de tres niveles, arena elíptica, dos galerías, ático y 16 braseros. Exporta 16 PointLights flicker, ocho emisores de chispas y dos piezas Neon para fuego.
- `quality` pasa sin warnings: 93,496 triángulos, 62,097 vértices, 14 meshes/partes y dimensiones 57.39 × 46.15 × 17.25 m frente a brief 56 × 44.8 × 17.64 m. Inspeccioné hojas y vistas interiores/exterior y registré visual review.
- Test de escena específico pasa: reconstruye desde source, comprueba >=3,000 asientos, ocho pasillos, límites, efectos y round-trip GLB/FBX con las 14 mallas clave. El full suite de 95 fue antes de agregar este test; test dirigido pasa (1/1 en 14.543 s).
- Pendiente para siguientes iteraciones: continuar fases de `expansion.md`, mantener ejemplos regenerados y validar apariencia/movimiento/avatares del Coliseo en Roblox Studio. Las plazas no tienen respaldos ni avatares; no se afirma que sea transitable in-engine.

## Coliseo: muros, losa e hipogeo

- Revisé los renders: las tres arquerías se leían separadas porque faltaban paños entre las claves de los arcos y el siguiente nivel. Añadí muros anulares continuos sobre cada corona y un zócalo perimetral; las aberturas de los arcos se conservan debajo.
- La arena tenía solo una superficie sin subestructura. Añadí una losa ovalada de cimentación y una losa de piso; ambas tienen dos huecos booleanos comprobados con ray-cast para comunicar con el subsuelo.
- Añadí hipogeo con piso, corredor longitudinal, cruce en T, doce cámaras laterales con accesos/cubiertas y dos escaleras de caracol de 44 peldaños entre arena y corredor. Las cubiertas pueden ocultarse únicamente durante el render diagnóstico.
- La integración focal reconstruye y valida el Coliseo, comprueba huecos libres y escaleras, presupuesto, efectos y round-trip GLB/FBX con 19 mallas: 1/1 OK. `quality` pasa sin warnings: 99,856 triángulos, 66,068 vértices, 57.39 × 46.15 × 18.62 m; build/validate/render/export/review `current`. Inspeccioné exterior, interior y `hypogeum-cutaway.png`.
- El full suite iniciado durante la iteración anterior se interrumpió cuando el usuario cambió de tarea; no lo cuento como verificación completa. No se ha probado navegación, colisiones ni iluminación dentro de Roblox Studio. El objetivo general de `expansion.md` sigue pendiente.

## Torre Eiffel, Machu Picchu y Pirámides de Giza

- Generé tres escenas completas y editables desde sus `source.py` y briefs JSON. Eiffel: 50,520 triángulos, 33,680 vértices, 125 × 125 × 330.8 m, ocho mallas. Machu Picchu: ciudadela sobre montaña de doble cumbre, terrazas y 30 escalones; 9,584 triángulos, 5,118 vértices, terreno cerrado y conectado, 240 × 190 × 142.92 m. Giza: tres pirámides escalonadas y Esfinge; 27,798 triángulos, 13,931 vértices, 340 × 290 × 98.9 m; shells piramidales cerrados.
- Los tres pasan `quality` sin warnings. Las pruebas focales de integración aprobaron 3/3: contactos de apoyo por ray-casting, topología y reimportación GLB/FBX. Revisé hojas de contacto y renders; reviews actuales. `git diff --check` pasa.
- No se ejecutó la suite completa después de estas escenas ni se verificaron colisiones/importación visual en Roblox Studio. No se afirma que esas validaciones estén completas.

## SCAR-L stylized game prop y Tool Roblox

- Añadí el asset procedural editable `geometry-v2-demo/assets/scar-l`, brief, fuente Blender, manifiesto, documentación y palette FDE/negra. 14 subensambles, 9,568 triángulos, 4,992 vértices; 1.00 × 0.13 × 0.34 m y sin texturas externas. `quality` pasa con cero warnings y round-trips GLB/FBX.
- Añadí scripts Luau para `StarterPack.Tool`: fuego sostenido mouse/touch, HUD/recarga desde botón, tracer, raycast y daño calculados por servidor, control de cadencia, alcance/equipamiento, munición finita y recarga automática. El instalador genera el código de Studio desde archivos versionados y no sube meshes/imagenes.
- Cuatro pruebas contractuales pasan. En Studio instalé la herramienta y probé equipamiento, HUD, dos impactos con la cadencia correcta (460 de salud tras dos aciertos y 28 balas; el click demasiado rápido se descartó), recarga manual, agotamiento/relleno del cargador y `Tool:Activate()` de fuego sostenido. Captura cercana confirmó proporción de 3.56 × 0.60 × 1.25 studs en mano Roblox. Corregí el offset local de vigas después de detectar el desajuste visual.
- `visual_review.json` actual, puntuaciones 4–5. El Tool de Studio tiene 108 hijos directos por su modelado en Parts/WeldConstraints; puede compactarse más para lobbies con muchos jugadores. No se guardó el lugar Taquería ni se publicó un asset Roblox; queda instalado sin guardar en su `StarterPack`. El instalador repetible está en el repo.

## V3 fase 0: compatibilidad y preview apagado

- HEAD 6c02917 coincide con la base auditada; se conserva el trabajo local previo. El render selecciona el enum EEVEE disponible y falla explícitamente si no existe, sin sustituirlo por Workbench.
- Luces Roblox marcadas enabled=False crean preview de 0 W; neón desactivado tiene emisión 0. Blender 5.2.2 LTS: prueba real de ambos estados OFF aprobada; suite test_geometry_v2 4/4 y serialización Luau 1/1. En esta versión el enum disponible es BLENDER_EEVEE y el test existente del tubo con tapas pasa.
- Pendientes: verificar Blender 4.3, render/export completo, runtime master switch e IDs, tubos en otras escalas y trayectorias, winding/jerarquía del dragón, validación y demás fases de ASSET_GENERATOR_V3_GOAL.md. No se ha completado la fase 0.

## V3 fase 0: avance de efectos y jerarquía del dragón

- Efectos: se separa estado original habilitado del interruptor general en el Luau generado; apply respeta el estado general, update no debe reactivar efectos deshabilitados, y el exportador rechaza IDs duplicados entre meshes declarados antes de escribir sidecars. El comportamiento Luau en Studio queda pendiente de prueba real.
- Dragón: se corrigió winding de las garras descendentes, y la punta y las espinas de la cola se ligaron a sus respectivos pivotes. Fixture Blender comprueba volumen positivo por shell de garras, y la suite verifica movimiento de la punta y conservación de anclaje entre frames 1 y 7. Las espinas se agrupan por segmento; falta validación de todos los frames, articulaciones y exportación animada.
- Blender 5.2.2: test_geometry_v2 4/4, test_v3_regressions 1/1 y test_roblox_effects_serialization 1/1; py_compile y git diff --check pasan. Fase 0 y V3 siguen incompletas; hay que ejecutar el runtime Luau, revisar duplicados en todas las rutas de importación, tubos en casos límite, build/render/export y presupuestos.

## V3 fase 0: tolerancia de soldadura de tubos

- `tube_mesh` limita la tolerancia de soldadura según la escala del recorrido y el radio mínimo, en lugar de aplicar 1e-7 unidades a cualquier tamaño. Acepta también iteradores de puntos y radios sin consumirlos antes de calcular la tolerancia.
- Blender 5.2.2: `python3 -m unittest discover -s tests -p 'test_geometry_v2.py' -v` pasa 4/4; el fixture comprueba tres escalas, curvas suaves y poligonales, tapas abiertas/cerradas, manifold, área y volumen orientado. `test_v3_regressions.py` y `test_roblox_effects_serialization.py` pasan 1/1 cada uno; `py_compile` y `git diff --check` pasan.
- Según la prueba de Studio comunicada en el chat anterior, el módulo generado pasó apagado general, actualización de perfil, reaplicación sin duplicados y restauración del estado original; los efectos declarados apagados permanecieron apagados. Quedan pendientes otros casos de host/importación y las demás pruebas de fase 0, incluidos recorridos curvos complejos, exportación completa y presupuestos. No se declara completada la fase.

## V3 fase 0: presupuesto por malla y sólidos declarados

- El destino Roblox comprueba el límite general de 20.000 triángulos por malla evaluada, además del presupuesto de asset; añade recuentos por objeto y diagnóstico estructurado con código, valor y límite. Este límite no se relaja al cambiar el presupuesto total. La fuente oficial es https://create.roblox.com/docs/art/modeling/specifications; avatares y accesorios requieren controles adicionales. Se añadió presupuesto inicial `creature` diferenciado, que es un preset propio.
- La política opcional `parts[].topology_validation.closed` ahora rechaza también shells cerrados invertidos o de volumen/orientación indeterminados; no convierte superficies abiertas sin declarar en errores. Estas comprobaciones son anteriores a exportación y no verifican mallas en el importador.
- Blender 5.2.2: regresión dirigida de 20.808 triángulos falla en Roblox y pasa en generic, 1/1; topología abierta/declarada y shell invertido, 1/1; `quality` genérico completo, 1/1; perfil Roblox con build/validate/render/export y round-trip, 1/1. Suite CLI 24/24 antes de agregar el test del preset; ese test adicional pasa 1/1. La fase 0 sigue abierta: faltan políticas completas, métricas pos-export, otros escenarios de tubos/hosts, versiones adicionales y evidencia Studio de importación.

## V3: inspección GLB después de exportar

- `glb_inspect.py` revisa cabecera y chunks, límites de JSON y referencias usadas; informa por nodo y primitiva triángulos, recuentos POSITION, atributos, materiales, skins/joints y canales de animación, además de extensiones. Cada exportación registra `exports/glb-inspection.json` y su hash de estado. Si `skinning_check` está declarado, se exige que el GLB conserve skin, joints y atributos de pesos en cada primitiva de la malla indicada.
- Tests sin Blender 2/2: metadatos, skin ausente/incompleto, índices y contenedor dañados. Blender 5.2.2: fixture real de rig con skin y canal de hueso 1/1; animación combinada morph/transform con reimportación GLB 1/1; quality genérico completo 1/1. Suite CLI 25/25; `py_compile` y `git diff --check` pasan.
- La suma de POSITION por primitiva puede duplicar accessors compartidos; los tiempos son metadatos, no lectura de valores binarios. No se inspecciona FBX ni se acredita playback de estos rigs en Studio. Falta implementar el resto del goal, en particular clips FBX separados y validación de animación y datos binarios exportados.

## V3: clips FBX por rango de escena

- `fbx_clips` declara nombre seguro, inicio, final y `root_motion: preserve`; exporta un FBX por rango de la animación evaluada y manifiesto con FPS y duración. Se hornea explícitamente cada rango sin exportar todas las acciones ni strips como clips separados, y se restaura el rango/frame de Blender. Los archivos se preparan temporalmente y se rastrean en el estado de exportación; el FBX principal conserva la configuración existente.
- Fixture Blender 5.2.2 con rig skinned y dos clips: reimporta ambos FBX en escenas limpias, verifica jerarquía, intervalo de seis frames, rotación del hueso, modifier, grupos y deformación real de vértices; 1/1. Suite CLI 25/25 incluye nombres inseguros, duplicados y rangos invertidos; `quality` estático 1/1. `py_compile` y `git diff --check` pasan.
- No se reimportan automáticamente los FBX en cada exportación; solo se verificó el fixture descrito. Falta modelo/rest pose garantizada, selección explícita de acciones, extracción opcional de root motion, comparación sistemática de transformaciones y reproducción Studio. La fase 0 y el goal siguen abiertos.

## V3: inspección automática de clips FBX

- Cada exportación con `fbx_clips` reimporta los archivos temporales en escenas limpias de un proceso Blender aislado antes de reemplazar los clips anteriores. Comprueba nombres y jerarquía de armatures, existencia y duración de acciones en rigs animados, y vinculación y grupos con pesos del `skinning_check` declarado. Registra `exports/animations/inspection.json` como salida rastreada; los clips sin armature se informan como inspección parcial.
- Los clips usan FBX `COPY` con texturas embebidas para no perder recursos copiados dentro del directorio temporal; el perfil del modelo principal no cambia. La conservación de texturas en clips aún requiere prueba específica.
- Blender 5.2.2: el fixture skinned de dos clips a 30 FPS comprueba el reporte y, por separado, reimporta y mide poses y deformación; un caso negativo exige un rig inexistente y verifica el fallo. Suite CLI 25/25 y quality estático 1/1. `py_compile` y `git diff --check` pasan.
- Esta inspección no compara automáticamente poses, transformaciones ni cantidades de pesos contra el original, ni comprueba animación rígida o reproducción en Studio. El modelo principal y las demás salidas de exportación no están protegidos por una transacción integral; el goal sigue abierto.

## V3: preparación transaccional de export y caché de efectos

- `export` prepara una copia temporal del directorio, exige salidas nuevas y comprueba las entradas y el contenido anterior antes del intercambio; rechaza enlaces simbólicos y conserva archivos adicionales. Ante error previo al intercambio mantiene la entrega anterior. Un corte durante el intercambio puede requerir recuperar `.exports-backup-*` manualmente; no es una transacción resistente a todos los fallos de sistema.
- El runtime Luau generado mantiene caché invalidable de luces y neón, además de `start`, `stop`, `invalidate` y `release`; un Heartbeat compartido admite frecuencia y distancia máximas por modelo. Cambios de descendientes invalidan la caché, y cambios manuales de atributos de clasificación requieren `invalidate`.
- Por indicación del usuario se posponen las pruebas nuevas. Tras la interrupción se recuperó una ejecución anterior del fixture de skinning/FBX con resultado 1/1; el resultado del proceso de regresión de fallo de exportación no pudo recuperarse y la última edición no se ha probado. La caché/scheduler Luau requiere ejecución real en Studio; no se afirma compatibilidad ni se cierra la fase 0.

## V3: asignación de pesos con regiones declaradas

- `bind_weights_by_distance` acepta opcionalmente región por vértice y huesos candidatos por región; mantiene el fallback por distancia y deja intactos los grupos que no son huesos deformables. `skinning_check.allowed_auxiliary_groups` permite excluir explícitamente grupos auxiliares legítimos de la validación de influencias, sin permitir huesos no deformables como excepción.
- Implementación y documentación preparadas; pruebas deliberadamente pospuestas a petición del usuario. No se ha validado todavía la deformación, el round-trip ni su comportamiento con fixtures nuevos; el skinning semántico completo y el goal permanecen en curso.

## V3: fixture skinned de serpiente y tapas para sweep

- `surfaces.sweep` admite tapas inicial/final planas en perfiles cerrados y rechaza flags no booleanos o perfiles abiertos antes de crear geometría. El asset `serpent` usa esa API y declara un fixture de cuerpo cerrado, ocho huesos longitudinales con regiones, pesos por secciones con transición, idle ondulante en loop, comprobación de deformación/skinning y clip FBX `idle` que selecciona explícitamente la acción `idle`.
- La cabeza sigue el último hueso de la columna y los ojos siguen a la cabeza. El metadata pide cuatro influencias máximas; el bind inicial produce como máximo dos.
- Código preparado sin build ni pruebas nuevas por petición del usuario. `validation.json` aún corresponde al asset estático anterior y no es evidencia para el nuevo fixture. Pendiente corregir/validar el asset, comprobar el winding/cierre de las tapas, evaluar poses y pesos en Blender, reimportar FBX/GLB y reproducir en Studio. La fase 1 y el goal siguen abiertos.

## V3: selección de acciones FBX por objeto exportable

- `fbx_clips[].action` conserva la cadena global para rigs y acepta un mapa `objeto exportable: action` para armatures, mallas y empties. La asignación elige un único Action Slot compatible cuando Blender los usa y falla si hay ambigüedad. La acción debe cubrir el rango completo del clip. El estado fuente de acciones/slots se restaura entre clips y al salir, incluso ante error.
- La inspección FBX recibe estado animado por clip, incluyendo objetos rígidos que solo reciben acción durante la exportación. El dragón asigna nombres estables a las acciones de tail joints y wing pivots y el clip `idle` los selecciona todos explícitamente.
- Sin pruebas por la instrucción vigente. Falta probar mappings parciales/completos, Action Slots, acciones ausentes o con rango corto, restauración en éxito/fallo y round-trip; no se considera verificado.

## V3: prevalidación de RigMotionSpec

- `build_rig_motion` valida todos los clips antes de crear armature o Actions: limita cantidad de bones/clips/tracks/keys, exige huesos/clips de tipo y forma válidos con nombres únicos, campos exactos, pistas y keys suficientes, frames ordenados dentro del clip, valores finitos, easing válido y límites locales respetados. El schema prohíbe arrays vacíos de bones/clips/tracks.
- Sin pruebas/build por instrucción vigente; el fixture de serpiente usa esta ruta y su contrato sigue pendiente de ejecutar.
- La metadata de serpiente fija el modo GLB `ACTIONS`, exige dos canales de rotación de la columna en una misma animación y requiere movimiento pos-export en ambos nodos, además de los gates de skinning, pose y clip FBX.
- El manifiesto Roblox ahora incluye `bindings` por animación: nodos y paths observados en GLB; objetos/huesos y Actions/paths horneados en FBX, con estado pendiente cuando el source channel no se pudo resolver. El checklist Studio pide mapear esos bindings y probar playback. Schema y README actualizados; falta generar el paquete y verificarlo en Studio.
- El inspector FBX contrasta cada binding resoluble contra los F-curves reimportados y registra `round_trip_status`; el export falla si un binding declarado no reaparece. El manifiesto copia el resultado del round-trip y separa esa evidencia del mapping/playback Studio aún pendiente.
- Para cada canal importado, el inspector mide curvas, keys únicos, rango de frames y paso máximo por componentes; el FBX falla si el rango no cubre el clip. El binding GLB lleva keys, rango temporal y paso máximo de `glb_inspect`.
- Docs de rigging describen estas métricas y mantienen explícito que el round-trip Blender no demuestra playback Roblox.
- Docs de rigging describen estas métricas y mantienen explícito que el round-trip Blender no demuestra playback Roblox.
- README explica que `round_trip_status` verifica el archivo, mientras `status` de binding sigue pendiente hasta Studio.

## V3: clip FBX para idle del dragón

- El asset `dragon` ahora pide exportar su movimiento articulado de cola como clip FBX `idle` de 1 a 25, con cierre de loop. Reutiliza las curvas rígidas generadas por `oscillate_joints`; no se declara acción con nombre porque el movimiento está distribuido entre objetos articulados.
- Las alas ahora tienen pivotes de hombro animados; membrana y nervaduras cuelgan de los pivotes. `animation_check` revisa también ambos pivotes y `glb_motion_requirements` exige canales de rotación en el GLB.
- Preparado sin build. Falta comprobar que los joints y adornos de cola conservan jerarquía y cierre en FBX/GLB y que los canales se reimportan como se espera; no se afirma export correcto.

## V3: acciones nombradas y articulación rígida en export FBX

- `fbx_clips[].action` permite asignar por nombre una acción Blender a cada rig antes de hornear el rango. El inspector de clips reconoce objetos MESH con acción animada y exige que la acción sobreviva con duración coherente; los clips con rigs o piezas animadas ya no se juzgan parciales.
- Reforcé el commit transaccional de exports: el estado exitoso se escribe después del rename y antes de borrar el backup; los restos `.exports-backup-*` bloquean otra exportación para recuperación explícita. La caché de efectos ya no registra eventos antes de que `apply` configure el modelo y release desconecta solo conexiones existentes. El pesador conserva grupos existentes ajenos al rig.
- Cambios implementados sin tests, conforme a la instrucción vigente de posponerlos. Riesgo pendiente: una excepción o apagado de máquina entre rename y escritura del estado puede dejar backup y artefactos nuevos; la recuperación se hace manual. No se ha probado la selección de action, movimiento rígido, nuevo runtime ni export transaccional.
- Se endureció el skinning regional para conservar grupos auxiliares y reemplazar asignaciones previas únicamente en los grupos de huesos deformables seleccionados. El inspector de clips también exige un cambio medible en al menos un hueso deformable cuando el rig declara animación. Sin tests ejecutados.

## V3: rig-motion declarativo, pesos por anillo e IK de dos segmentos

- Añadí `schemas/rig-motion.schema.json` y `build_rig_motion`: crea un skeleton con root no deformable y acciones Blender desde clips versionados con pistas por hueso, FPS, loop y root motion. La utilidad quedó indexada en la biblioteca.
- `bind_weights_by_sections` asigna pesos desde spans de huesos en dominio longitudinal `[0,1]`, mezcla en las juntas y conserva grupos ajenos; sirve a sweeps que transfieren el parámetro por vértice. `solve_two_bone_ik` resuelve longitud y pole explícitos y falla fuera del alcance.
- Código, catálogo y documentación añadidos sin ejecutar pruebas por la indicación del usuario. Aún faltan solver de cadena múltiple/foot locking, MotionSpec de gameplay, traslación/orientación robusta por cuaterniones en tracks, generar demos completos y validar deformación/export/reproducción. Goal sigue activo.
- Añadí también solver FABRIK de N segmentos y gate declarativo `motion_check` para movimiento mínimo, presupuesto de vértices y distancias de anclajes por frames; reporta iteraciones, convergencia y errores geométricos. Sin pruebas ejecutadas.
- Se ajustó `build_rig_motion` para dejar todas las acciones guardadas con slot propio en Blender 5.2, asignar una acción inicial reproducible y preservar rango/FPS/frame previo ante error; el FPS y rango del primer clip se reflejan en la escena al completar. Aún falta representar easing no lineal de forma exacta y soporte de quaternion; sin validar compatibilidad Blender 4.x.
- El gate `motion_check` mide la geometría evaluada por frame para aplicar su límite de vértices, y `inspect_motion` restaura el frame al terminar. SkeletonSpec ahora rechaza campos desconocidos, límites angulares invertidos y regiones vacías; FABRIK detecta también el radio interior inalcanzable de cadenas muy desiguales. Sin verificación ejecutada.
- La inspección GLB ahora decodifica accessors BIN (incluidos accessors sparse), valida floats finitos, índices de geometría y tiempos crecientes de animación, e informa límites espaciales y métricas agregadas de triángulos, vértices y bytes almacenados de accessors. La exportación a Roblox registra diagnósticos y falla si un nodo/malla GLB supera 20.000 triángulos. Implementado sin correr pruebas por indicación del usuario; queda revisar el inspector en fixtures binarios reales, budgets por perfil y la exportación completa.
- Añadí `animate_limb_gait` para articular fases de apoyo y swing con offsets por rol, elevación de swing y claves muestreadas, más documentación y entrada de catálogo. Es in-place y reporta etiquetas de contacto; no resuelve todavía bloqueo espacial ni desplazamiento del cuerpo. Pendiente convertirlo en un clip MotionSpec completo y enlazar contactos a medición automática; no probado.
- Extendí `motion_check.contacts` en schema y pipeline: al muestrear los frames de apoyo de un Empty, mide deriva tangencial y distancia a un plano de contacto declarado, y falla al exceder las tolerancias. Esto aporta gate de contacto para gait rígido, pero el generador aún no resuelve foot locking ni elige el terreno. Implementado sin pruebas; revisión focal queda pendiente según indicación del usuario.
- `schemas/gait.schema.json` y `apply_limb_gait_spec` permiten describir fases, stride, elevación, frecuencia y articulaciones por nombre con validación estricta de campos y referencias. Documentado e indexado. Aún falta componer un clip de gameplay con movimiento corporal y foot locking; sin verificación.
- Añadí el flujo `RigidGaitSpec` (`schemas/rigid-gait.schema.json`, `apply_rigid_gait_spec`, `animate_rigid_gait_ik`): precomputa todos los apoyos, traslada el root por stride, bloquea la punta en world durante stance, lleva el pie al siguiente apoyo durante swing, resuelve cada cadena con FABRIK y hornea root/joints frame a frame. Crea Empty de punta y devuelve rangos de contacto para `motion_check.contacts`. Requiere `rigid_chain` y strides alcanzables; no detecta terreno/obstáculos. Cambios sin probar por indicación del usuario.
- `giant-spider` ahora compone ese RigidGaitSpec para sus ocho patas y declara contactos plantares por rangos en `motion_check`; el validador permite múltiples rangos no solapados para cada Empty. No reconstruí ni exporté el demo, así que no está demostrado que el stride sea alcanzable en todas las fases ni que contactos/FBX/GLB pasen.
- El solver FABRIK ahora aplica pole-plane como restricción iterativa y exige conservar longitudes además de alcanzar el target; el horneador rechaza transforms escalados/sheared y no keyea si falla la precomputación de una pose. La rama de gait sigue pendiente de prueba Blender y visual.
- El gate de contacto toma también muestras a medio frame dentro de cada tramo de apoyo, y el horneador usa interpolación lineal en las claves generadas para reducir deriva entre frames enteros. El demo spider declara sus 12 ventanas de apoyo discontinuas. No he reconstruido el asset ni probado el nuevo solver/serialización.
- El asset `giant-spider` ahora declara `fbx_clips: walk` para hornear el ciclo rígido 1–25 en un FBX de clip independiente; no cambia el perfil Roblox administrado ni afirma round-trip hasta regenerarlo.
- `glb_inspect.py` informa movimiento máximo por canal GLB (posición/escala/pesos o rotación en radianes), normalización quaternion y número de morph weights; añadí `glb_motion_requirements` para imponer mínimos/máximos pos-export. `giant-spider` exige root translation y giro de pata en su GLB. Aún no exportado ni probado.
- Añadí `material_specs` declarativos para paleta, color hex o ruido tileable empacado, inyección `MATERIALS` en source.py y `uv_unwrap` explícito por objetos para el build. El unwrap valida áreas por cara y el build exige UV en usuarios de texturas; aún no hay atlas semántico ni baking PBR. Implementado sin pruebas.
- `fbx_clip_inspect.py` ahora muestrea objetos rígidos importados frame a frame, exige movimiento real, comprueba cierre de transforms locales en clips loop y verifica la magnitud de root motion declarada; reporta alineación del eje como diagnóstico pendiente de conversión exacta. El fixture spider pide loop y delta de root para FBX `walk`. Sin round-trip ni tests ejecutados.
- `validate` amplía el inventario de imágenes con tamaño, canales, espacio de color, conexiones directas a sockets Principled y UV activa por malla usuaria. Es diagnóstico limitado: no resuelve grafos de nodos arbitrarios, bake, atlas ni densidad texel. Sin pruebas, según indicación del usuario.
- El render genera `renders/render-report.json` con versión Blender/Python, plataforma, engine enum real, backend GPU informado por Blender, seed, ajustes de imagen, archivos creados y duración. Para engines que no son Cycles no afirma un dispositivo de cómputo específico; queda validar este reporte en el entorno del usuario. Sin pruebas ejecutadas.
- La CLI clasifica fallos del comando render como sospecha de dispositivo/headless, geometría de escena o render/shader usando marcadores del log, y etiqueta el resultado como heurístico. No cambia el código de salida ni reemplaza diagnóstico humano; sin pruebas.
- `render` prepara ahora el paquete en `.renders-stage-*`, verifica outputs declarados y snapshot de la entrega anterior, y reemplaza el directorio sólo en éxito; fallos conservan la entrega previa y dejan el estado fallido. Se limpian de la copia de preparación los artefactos condicionales de preview luminoso para no arrastrar diagnósticos obsoletos. Sin pruebas ejecutadas.
- El rollback compartido de paquetes export/render aparta el paquete recién movido si falla la escritura del estado y restaura el backup; si no existía paquete previo, retira la entrega cuyo commit no pudo registrarse. Sin validar con fallos inyectados.
- Añadí `config/blender-compatibility.json` y `doctor` devuelve estado por versión instalada. Blender 5.2.2 queda como entorno principal con smoke del árbol actual pendiente; 4.3.2 queda como auditoría histórica, no soporte verificado. No se ejecutó la CLI.
- `render-report.json` incluye estado/hash de la misma matriz; `pipeline-state` guarda ese hash y `inspect_status` marca render obsoleto si cambia, también detectando registros antiguos sin esta dependencia. Sin verificación ejecutada.
- `doctor` y `quality` comparten `blender_compatibility_report`; el quality técnico exitoso se etiqueta `pass_unverified_compatibility` hasta declarar todas las operaciones smoke requeridas como verificadas en la matriz. Se conserva exit exitoso para no bloquear trabajo local, sin proclamar soporte. Sin ejecutar CLI.
- Las expectativas de tests históricos que esperan exactamente `status=pass` en `quality` deberán migrarse al nuevo estado explícito cuando se retome la suite; no se modificaron ni ejecutaron pruebas a petición del usuario.
- `procedural_noise_material` ahora puede empacar mapas derivados de roughness y normal tangente OpenGL Y+ desde el mismo campo tileable; `material_specs` valida y conecta los nodos Non-Color. `validate` identifica la textura que alimenta un nodo Normal Map. No es bake high-to-low, atlas ni prueba de importación; sin tests.
- `texture_bake` permite hornear albedo, roughness, metallic y normal a atlas Smart UV por objeto durante export, reemplazando materiales sólo en la escena desechable. Guarda PNGs, SHA-256 y manifiesto, consolida cada malla a un material y embebe imágenes en FBX para sobrevivir al rename transaccional. Cap de 8.388.608 texels de mapa/export. No es bake high-to-low ni valida texel density; sin pruebas.
- `glb_inspect.py` informa materiales usados por primitive/mesh; el export falla si las mallas declaradas en `texture_bake` faltan en GLB o no quedan con un único material. Roughness y metallic se extraen desde sockets Principled mediante un override temporal de emisión y restauración de enlaces en `finally`; se rechaza un shader de salida mezclado. Sin tests ni validación en Blender.
- `glb_inspect.py` ahora lista asignaciones PBR por material y recursos de imagen (mime, bytes, embedding y dimensiones PNG); `texture_bake` valida canal base color/metallic-roughness/normal, presencia de archivos y resolución en GLB. La inspección JPEG informa bytes pero no decodifica sus dimensiones; sin tests.
- El manifiesto `exports/textures/manifest.json` añade crosswalk por mapa al material/slot/texture/image/texcoord del GLB y declara RGB, G o B para sus canales glTF; esto permite rastrear roughness y metallic cuando se empaquetan juntos en metallic-roughness. Sin pruebas de export.
- El validador ahora emite diagnósticos estructurados por exceso de presupuesto total y advierte de bordes abiertos, aristas no manifold, wire edges y winding inconsistente en cada malla. La política topológica sigue siendo advertencia salvo que un componente declare restricciones; presupuestos propios siguen siendo distintos del límite publicado por malla de Roblox. Cambio aún sin ejecutar pruebas, como se acordó.
- Los perfiles Roblox ahora admiten `subprofile` opcional con herencia de categoría (low_poly, stylized, hero, crowd, scenery, emissive, vfx, skinned_npc, rigid_rig), y registran `max_triangles_per_mesh` separado del total. El gate por malla aplica el valor del perfil o el default 20.000 para assets Roblox antiguos. Informe de validación incluye categoría/subperfil y budgets efectivos. Documentado; sin pruebas/validación por instrucción.
- `max_vertices` ahora compara una estimación del vértice de intercambio por splits de UV, normal de esquina, material y color, manteniendo también el número crudo de vértices Blender. El informe llama explícitamente a esta métrica `export_vertex_estimate` y deja GLB inspeccionado como autoridad. No ejecutar hasta la sesión de pruebas pedida.
- Render admite perfiles `fast`, `inspection` y `technical`, con fallback por asset `none`, `cycles_cpu` o `workbench`. EEVEE sigue como preferencia detectada por API; Cycles fija CPU y muestras acotadas; Workbench se rechaza fuera de technical o con lighting_preview y el reporte declara que no valida luz/emisión. No ejecutar pruebas todavía.
- `rigid_chain` etiqueta semánticamente root, joints y segmentos. La inspección de reimportación de cada FBX clip captura los nodos descendientes desde Blender y exige que FBX conserve nombres, tipos, parentage y conteos de joints/segmentos; el reporte lista el rig rígido. Esto cierra un hueco del round-trip de araña mecánica, pero falta ejecutarlo en el asset y revisar si FBX mantiene exactamente esta jerarquía. Sin pruebas por indicación del usuario.
- El manifiesto temporal omite como parent esperado el nodo raíz si éste queda fuera de la selección/export por una exclusión intencional; evita un falso fallo de round-trip cuando se exporta una cadena aislada. Documentación de rigging actualizada.
- GLB inspection expone todos los nodos y parentage. Export crea `roblox-import-manifest.json` versionado con hashes del paquete, perfil/escala/ejes, mallas, skins/joints, colliders, attachments, mapas, clips/IDs remotos pendientes, sidecar de efectos y estados independientes Blender/review/intercambio/Roblox. Declara explícitamente que FBX estático no está round-trip verificado; declara checklist Studio. Añadí `collision_meshes` y `attachments` al schema; los nombres se resuelven contra nodos GLB y fallan export si faltan. Cambio sin pruebas.
- Añadí `schemas/roblox-import-manifest.schema.json`; `execute_operation(export)` valida el manifiesto antes de commit y `status` lo invalida si cambia su schema. Una salida inválida registra el export como failed sin reemplazar la entrega anterior. No ejecuté pruebas.
- El manifiesto clasifica `visual_review` como `current`, `stale` o `not_reviewed` comparando los hashes de hoja de contacto/thumbnail con la revisión registrada, sin inferir actualidad por existencia del JSON.
- Añadí `fbx_static_inspect.py`: reimporta el FBX estático a una escena Blender limpia y compara todos los objetos exportables por nombre, tipo, parentage, matriz mundial, bounds, triángulos, UV y cantidad mínima de slots de material. `export` exige ese round-trip, guarda `fbx-inspection.json` y el manifiesto marca intercambio sólo con resultado verificado; el límite por mesh GLB refleja el perfil efectivo. Sin pruebas aún.
- `status`/`execute_operation(export)` ahora rastrean hashes de `glb_inspect.py`, `fbx_static_inspect.py` y `fbx_clip_inspect.py`; una edición de cualquiera invalida el paquete y los cambios concurrentes abortan antes del commit. Pruebas aplazadas.
- El manifiesto ahora asigna IDs lógicos de animación deterministas por asset/formato/nombre, y a textura por SHA-256 (contenido duplicado comparte identidad). `glb_inspect` calcula hashes de recursos embebidos y externos presentes; fuentes faltantes se marcan `source_content_unresolved`. IDs remotos permanecen nulos. Schema/documentación actualizados, sin pruebas.
- La CLI agrega `provenance` al manifiesto antes de validarlo/confirmar el paquete: hash de source.py, asset.json, BLEND, snapshot de todas las entradas del build, identidad y versión Blender, perfil/huella, revisión del pipeline/herramientas/schema, plataforma y Git revision si existe. El schema exige la evidencia y el guard concurrente ya aborta si alguna entrada cambia. Sin pruebas.
- La procedencia incluye además estado `dirty` y paths modificados del worktree, y versión Blender con condición de compatibilidad y huella de la matriz; no confunde el último commit con el contenido editado que realmente se exportó.
- El paquete incrusta también el contenido y SHA-256 de `provenance.json` del asset para conservar origen/licencia dentro del handoff; su ausencia queda explícita con hash nulo.
- `execute_operation(export)` toma y protege contra cambios concurrentes el hash de `provenance.json`, y `status` vuelve stale el paquete si se cambia el registro de origen/licencia tras exportarlo.
- El handoff de Roblox ahora propone mapping `MeshPart` pendiente por mesh GLB. `collision_meshes` se valida como nombres únicos no vacíos; los colliders exportados informan si son triangle mesh y cumplen el límite por malla de Roblox, y un collider que lo excede bloquea la exportación. El contrato de manifiesto y README distinguen esta recomendación/configuración pendiente de una creación real en Studio. Sin pruebas por indicación del usuario.
- La validación de colisiones ahora resuelve los nombres declarados contra meshes generados y bloquea colliders abiertos, non-manifold, vacíos, skinned o fuera del presupuesto Roblox; el manifiesto añade métricas de shells de origen. GLB inspection reporta jerarquía y transforms de reposo de cada joint con mapping `Bone` pendiente, y calcula máximo de influencias, vértices sin peso y pesos no normalizados desde los accessors binarios; export Roblox bloquea más de cuatro influencias o pesos inválidos. La ruta metadata-only expone contadores nulos, sin fingir inspección de pesos. Sin pruebas ejecutadas según instrucción del usuario.
- Manifiesto Roblox ampliado con bounds GLB agregados por primitive y conteo de bytes de texturas fuente más estimación RGBA decodificada para imágenes PNG con dimensiones conocidas. La estimación excluye memoria runtime del motor; no se presenta como budget de memoria completo. Sin verificar hasta la sesión de pruebas pendiente.
- El inspector valida también que cada influencia positiva apunte a un índice dentro del skin asociado; registra el conteo y el gate Roblox lo rechaza. La inspección metadata-only conserva `null` para este dato. Sin pruebas aún.
- Añadí `roblox_joints` al contrato. Export Roblox genera `roblox-assembly.luau` para `WeldConstraint` o `Motor6D` explícitos; el módulo resuelve piezas/attachments por nombre único, valida IDs duplicados y extremos existentes, conserva endpoints y crea cada joint idempotentemente; permite retirarlos por atributo propio. `Motor6D` usa los `CFrame` de Attachment existentes y no autoalinea piezas. Módulo, mapping y checklist Studio se agregan al paquete/estado y la huella de la implementación invalida exports previos. Sin pruebas; no afirmar comportamiento hasta ejecutar el módulo en Studio.
- Para no colapsar silenciosamente nodos GLB con nombres repetidos, colliders/attachments/joints ahora detectan referencias ambiguas; el mapping de malla registra también índice de nodo GLB. La CLI incluye la implementación de ensamblaje entre las huellas de export e invalida paquetes previos al cambiarla. Sigue sin ejecutarse la validación de este cambio.
- Si se retiran todos los `roblox_joints`, el export staged elimina un `roblox-assembly.luau` anterior para no dejar receta obsoleta en el paquete.
- Los colliders declarados también requieren al menos un shell cerrado con volumen positivo/outward; winding inward o volumen indeterminado deja diagnóstico de error en validación. El generador Luau escapa caracteres de control para IDs/nombres antes de emitir literales.
- Attachments ahora pueden declarar `position_studs` y quaternion local Roblox; metadata valida ambos juntos, finitud y quaternion no nulo. Los Motor6D requieren frames para ambos attachments y la receta los crea/actualiza localmente en sus BaseParts antes de crear/reaplicar el joint. El manifiesto conserva esos frames y distingue los no declarados. Esto evita inferir ejes/pivotes Blender no verificados, pero la geometría debe definir esos valores en el espacio Roblox final. Sin pruebas ejecutadas.
- `Assembly.remove` también limpia únicamente los Attachments que el módulo creó y marcó como propios; los Attachments preexistentes no se destruyen.
- El mapping de meshes del manifiesto ahora diferencia roles visuales, collider, endpoint articulado y root declarado; propone `CanCollide` desde la declaración de colliders, pero deja `Anchored` y grupo de colisión pendientes de la política real de ensamblaje/juego.
- `parts[].role: root` único ahora aparece en el mapping y el módulo generado lo asigna a `Model.PrimaryPart`; export diagnostica roots duplicados, ambiguos o no exportados como mesh. El módulo también se genera para un root declarado sin joints y se elimina del package si ya no se declara. Pendiente de probar Studio.
- El módulo guarda el PrimaryPart previo en un ObjectValue etiquetado la primera vez que aplica el root y lo restaura al retirar el ensamblaje, sin perder el estado anterior.
- SkeletonSpec ahora aplica `roll` local y materializa límites angulares en una restricción Limit Rotation local sobre eje X/Y/Z. `axis` se volvió opcional en el schema para compatibilidad (default X); `build_rig_motion` recibe estas propiedades en sus bones. La creación restaura selección/active object si falla al construir huesos o restricciones. Sin pruebas por instrucción.
- `build_rig_motion` rechaza claves Euler que exceden el límite declarado en el eje local, y la transacción elimina Action datablocks creados si falla un clip posterior.
- Las regiones de SkeletonSpec ahora se guardan como `Bone.asset_region`; `bind_weights_by_regions` genera candidatos por región sin repetir el mapa manual. `bind_weights_by_sections` limpia todos los grupos de huesos deformables antes de rebind para que pesos obsoletos de huesos fuera de los spans no sobrevivan. Sin pruebas.
- El bake de gait rígido ahora restaura acciones/slots, transforms y objetos auxiliares si falla durante el keying, además de preparar IK antes de tocar la escena. `motion_check` falla explícitamente si un contacto declarado no genera muestras, en vez de aceptar un conjunto vacío. Sin ejecutar pruebas por la instrucción de posponerlas.
- `normalize_weights` ahora rechaza valores no finitos/negativos antes de escribir, limita por defecto a cuatro influencias, poda empates de forma determinista, renormaliza y devuelve el conteo de poda; conserva los grupos no relacionados al armature. Documentado; falta probar.
- `glb_inspect` deja de ocultar pesos negativos y reporta `invalid_weights`; el gate Roblox bloquea valores negativos/no finitos y el manifest/schema conservan ese contador (nulo en inspección metadata-only). Documentado; sin pruebas ni export.
- El recolector de bindings FBX reconoce canales de shape keys como `weights` y decodifica escapes de nombres de huesos antes de compararlos con la escena reimportada. Documentado; sin probar clips.
- El bake PBR por atlas revierte UV, slots/índices de material, datablocks y archivos nuevos si un mapa falla; publica el manifest con replace atómico, rechaza colisiones de salida y meshes compartidos para evitar efectos laterales. Documentado; sin pruebas.
- El rollback del bake ahora intenta restaurar cada mesh y limpiar cada recurso aunque una reversión individual falle; reporta la causa original junto con los errores de recuperación. Sin probar.
- El export ahora bloquea un round-trip FBX estático fallido y cualquier clip con inspección parcial; `exchange_valid` agrega estado GLB binario + FBX estático + clips y el schema restringe valores de evidencia a estados definidos. Documentado, falta ejecutar los flujos.
- IDs lógicos de animación ahora incluyen formato, slug y hash del nombre original; nombres GLB duplicados fallan explícitamente. IDs de texturas no resueltas usan hash de URI/nombre para evitar colisiones por slug; documentado, sin export.
- El handoff verifica IDs de animación únicos, presencia de cada archivo de animación en el inventario y empaquetado/ruta segura de las texturas externas GLB. Documentado; falta ejercitar con exports binarios.
- El gate compara SHA-256 de URI externa con el archivo empaquetado. `glb_inspect` decodifica URI local y evita leer rutas absolutas, remotas o que escapen del directorio GLB. Documentado; sin fixture.
- El inspector GLB valida tipos/secuencia de accessors `JOINTS_n`/`WEIGHTS_n` según glTF y ajusta/reportea la tolerancia de suma por cuantización UNORM8/UNORM16 para evitar falsos fallos. Schema/docs actualizados; sin fixtures aún.
- Antes de commit, `studio.py` coteja el inventario de archivos, hashes y bytes del manifest contra el árbol staged real; detecta missing/extra/changed y rechaza rutas duplicadas. Documentado, pendiente prueba de export transaccional.
- El límite de commit vuelve a comparar el snapshot de archivos contra el inventario y el hash del manifest, cerrando la ventana de cambios tras la validación inicial. Pendiente de probar.
- `fbx_round_trip_tolerance` configurable aplica comparación mixta normalizada a matrices/bounds y reporta error absoluto/normalizado; el inspector valida entradas finitas y campos de malla antes de importar. Schema/docs actualizados, sin fixture aún.
- La inspección de clips FBX compara root motion como vector tras la conversión de ejes y reporta error XYZ, magnitud y desviación angular; actualicé rigging.md para reflejar el gate real. La publicación del conjunto de clips ahora respalda los archivos anteriores, revierte si falla un rename y se detiene ante un backup de ejecución interrumpida para no borrarlo. No ejecuté pruebas por la preferencia de posponerlas.
- El gate topológico ahora cuenta vértices sueltos que no pertenecen a caras; las declaraciones de sólido cerrado y collider los rechazan junto con edges boundary/non-manifold/wire. Sin pruebas por la preferencia de posponerlas.
- El límite general de Roblox por malla ahora es un cap fijo de 20.000 en validación Blender y GLB; `max_triangles_per_mesh` solo puede restringirlo, nunca aumentarlo. Los diagnósticos distinguen el cap de plataforma del preset más estricto. Sin pruebas por la preferencia de posponerlas.
- El manifiesto Roblox registra límite configurado, cap de plataforma y límite efectivo; los colliders usan el mismo valor efectivo para su estado y gate post-export. README/schema actualizados. Sigue pendiente verificar estos casos cuando empecemos la tanda de pruebas.
- Extendí `design.schema.json` y el brief existente con estrategia/parámetros por componente, dependencias, transformaciones, roles físico/visual, prioridad y relaciones tipadas. `validate_design_brief` resuelve endpoints contra IDs declarados, comprueba números finitos, dependencias existentes y ciclos sin crear otra CLI ni romper briefs previos. Sin pruebas aún.
- `generate --design` ahora copia también categoría correcta y dimensiones objetivo (antes prevalecía la categoría del generador y `dimensions_m` quedaba nulo) e incorpora un snapshot `design_plan` en METADATA para `source.py`; el brief original sigue bajo dependencia con hash. README explicita que el generador debe implementar las relaciones en vez de asumir que se aplican solas. Sin pruebas aún.
- Los briefs admiten `dimension_tolerance` (default 5%); `generate --design` activa el gate de dimensiones físicas como requisito, comparado por eje tras `unit_scale_m`. Falta medida, valor fuera de tolerancia y pase quedan diferenciados en `validation.json` y el manifest de export. Assets sin el gate conservan aviso para compatibilidad. Sin pruebas.
- `source.py` recibe `DESIGN_PLAN` además de METADATA. `check_metadata` exige para snapshots nuevos un `design_reference` seguro e incluido en dependencies, compara el snapshot con el brief original y verifica categoría/destino/dimensiones; los assets viejos con referencia y sin snapshot siguen compatibles. Sin pruebas funcionales.
- El preflight aislado reescribe solo la copia temporal del campo `project` en el brief para conservar la validación de pertenencia; el archivo original no se modifica. Falta probar el recorrido end-to-end.
- `asset.json` permite mapping opcional de cada componente del brief a un objeto Blender. `validation.json` y el import manifest reportan mapeo por ID/expreso, ausencias y extremos de relación resueltos; las relaciones quedan explícitamente `not_implemented` en verificación geométrica/funcional, evitando tratarlas como aprobadas. Pendiente desarrollar verificadores por tipo y probar el flujo.
- Separé `max_objects` fuente de `max_mesh_parts`: los perfiles Roblox declaran el segundo y export bloquea si los nodos de malla GLB superan el presupuesto; el manifest explica que es proxy y queda pendiente el número realmente importado en Studio. Sin probar.
- `build_rig_motion` exige ahora que cada track tenga keys en ambos extremos del clip; así el rango real de la acción coincide con el rango que el inspector FBX exige. Documentado, pendiente de pruebas funcionales.
- El master switch Luau ahora gestiona también `ParticleEmitter`, `Beam` y `Trail`, conservando `enabled` como intención por efecto; partículas aceptan estado inicial apagado. Documentado, falta una prueba de comportamiento del runtime.
- `RigMotionSpec` ahora admite rotación quaternion local `[w,x,y,z]` sin romper tracks Euler existentes; normaliza keys, mantiene continuidad de hemisferio y evalúa límites angulares locales. Schema/docs actualizados, falta round-trip focal.
- `RigMotionSpec` permite track del hueso root: `preserve` mantiene su traslación y `in_place` la hornea a cero, conservando rotación. Antes ambos modos eran equivalentes porque el root no se podía animar. Sin pruebas funcionales aún.
- El generador de ensamblaje Roblox ya no reescribe un Attachment ajeno solo porque coincida el nombre; únicamente adopta instancias marcadas por él y reporta colisiones. La validación de frames Motor6D convierte formas malformadas en errores claros. Pendiente probar el módulo dentro de Studio.
- `animate_limb_gait` fija interpolación lineal en sus claves muestreadas para que Blender no sobrepase los límites de stance/swing calculados con Bézier automático. Documentado, sin prueba funcional.
- El serializador de `roblox-assembly.luau` ahora emite números finitos y booleanos; antes las matrices CFrame numéricas hacían fallar cualquier export con joints `Motor6D`. Aún falta generar y ejecutar el sidecar en Studio.
- `Effects.apply` valida todos los mappings y luego reconstruye el conjunto entero de instancias marcadas `AssetGeneratorEffect`; ya retira también efectos eliminados de una spec nueva o adjuntos reparentados, preservando objetos no marcados. Pendiente comprobar reaplicación en Studio.
- El stage de `export` ahora parte vacío en vez de copiar `exports/` anterior, así clips, mapas PBR y sidecars opcionales retirados no contaminan el manifest nuevo; el paquete previo permanece hasta commit. Documentado, sin prueba transaccional focal.
- La inspección GLB ahora vuelve a aplicar `max_triangles` y `max_vertices` sobre los totales exportados (vértices sumados por primitive) y emite diagnósticos de budget antes de publicar. Esto cierra el hueco entre estimación Blender y datos reales; pendiente fixtures de exceso por asset.
- El bake de `animate_rigid_gait_ik` ahora alinea el hemisferio de las claves quaternion de cada pivote antes de interpolar linealmente, evitando cambios de signo que equivalen a la misma pose pero inducen giros largos. Documentado, pendiente revisión focal.
- `surfaces.sweep` reutiliza el validador compartido con `extruded_polygon` para rechazar perfiles cerrados degenerados, duplicados o autointersectados y canonicalizar winding horario antes de caras/tapas; la API documenta que no detecta auto-intersección 3D entre tramos. Sin pruebas focales aún.
- `motion_check` compara ahora excursión total desde la primera pose, separa traslación (unidades Blender) de rotación (radianes) con `expected_rotation`, y conserva pasos máximos como métricas; antes usaba solo el mayor paso y mezclaba unidades. Schema/docs actualizados, pendiente fixtures.
- El round-trip FBX ahora muestrea la geometría evaluada de `skinning_check` cuando el rig del clip está animado (hasta 4096 vértices en nueve frames) y falla si los canales/pesos sobreviven pero el mesh no se deforma. Endurecí la selección para reservar representantes determinísticos de cada grupo ponderado y usar el remanente en cobertura global; el umbral se normaliza con bounds base de reposo importado, no con escala de pose. El reporte conserva la limitación de no comparar magnitud con el source. Pendiente probar en el fixture FBX.
- Revisión estática rápida del checkout: AST válido en los 19 archivos Python modificados con seguimiento de Git, JSON válido en 14 manifests/configs modificados y `git diff --check` limpio. No ejecuté pruebas ni Blender/Studio en esta pasada; permanecen pendientes para la sesión de validación acordada.
- El contrato FBX acepta ahora `root_motion: in_place` además de `preserve`, alineado con RigMotionSpec. La inspección reimportada verifica en hasta 101 muestras uniformes que el objeto armature y cada hueso raíz animado no deriven más que `root_motion_tolerance`; los máximos y frames se reportan. AST/JSON y diff check pasaron; el round-trip funcional queda pendiente.
- Extendí la comprobación `in_place` al root local de cada rigid rig con miembros animados. No limita las articulaciones ni piezas hijas; mide la raíz en hasta 101 muestras y falla si deriva sobre la tolerancia. Documenté el alcance; AST/JSON y diff check limpios, pendiente round-trip Blender.
- El registro de cada clip FBX en `roblox-import-manifest.json` conserva `root_motion`, estado del inspector, medidas de raíces de armature/rig rígido y delta explícito esperado. Un clip `in_place` sin raíz medible ahora hace fallar la reimportación; sintaxis y formato estáticos limpios, falta validar el pipeline FBX funcionalmente.
- El schema del handoff rechazaba los nuevos campos `root_motion` y `root_motion_check` por `additionalProperties: false`. Actualicé el contrato y tipé métricas de armatures/rigs rígidos y delta explícito. AST, JSON Schema 2020-12 y `git diff --check` pasan; queda pendiente generar y validar un manifest real en export.
- El gate final coteja ahora el inventario exacto de clips solicitados e inspeccionados, unicidad, estado `pass` y modo `root_motion`; para `in_place` requiere métricas de una raíz armature o rígida. El inspector escribe el modo declarado en su resultado. Así `exchange_valid` no puede pasar con inspección omisa o incompleta. AST, JSON Schema y diff check limpios; falta export real.
- El inspector exige que los rangos de acciones reimportadas coincidan en inicio y fin con el clip solicitado (además de la duración), y registra las acciones medidas, FPS y procedencia del FPS en el handoff. El gate final rechaza clips sin rango de acciones comprobado. Se declara que el FPS procede de la escena de exportación; el header binario FBX aún no se inspecciona. Pendiente validación funcional.
- Sustituí el FPS meramente declarado por una comprobación de reimportación: el inspector ya no preconfigura la escena antes de importar; compara el FPS que el importador Blender lee de GlobalSettings contra el exportado, con tolerancia explícita, y registra ambos valores/evidencia en el handoff. El rango de acciones también exige inicio y fin exactos. AST/JSON Schema y diff check limpios; falta un round-trip funcional para confirmar el comportamiento del importador en Blender 5.2.2.
- Endurecí el consumo del reporte de tiempo: el gate final valida cada acción observada (tipo, unicidad, valores finitos, inicio/fin) y comprueba tanto FPS importado como esperado, tolerancia y procedencia explícita antes de aceptar el clip. AST/JSON Schema y diff check limpios; el siguiente paso de evidencia es el round-trip real con Blender.
- Alineé el demo skinned de serpiente: la acción `idle` ya se hornea con `root_motion: in_place`, así que su declaración FBX ahora usa el mismo modo en vez de `preserve`. JSON y diff check limpios; el gate de Blender queda para la sesión de pruebas.
- El schema del handoff ahora exige para cada animación FBX `root_motion`, `root_motion_check` aprobado, frame range verificado, FPS importado/esperado/tolerancia y evidencia del importador Blender. Los clips GLB mantienen su contrato anterior. AST/JSON Schema y diff check limpios; export real pendiente.
- Cada registro de animación ahora incluye `file_bytes` y `file_sha256` referidos al inventario calculado del paquete. `studio.py` contrasta hash/tamaño del registro, inventario y archivo staged antes del commit; el schema exige estos campos. AST, JSON Schema y diff check limpios; pendiente export transaccional real.
- El handoff compara el conjunto exacto de registros lógicos FBX con clips solicitados: nombre, ruta `animations/<name>.fbx`, modo/estado root motion y rango esperado. Rechaza nombres duplicados, ausentes, sobrantes o referencias desviadas; luego enlaza bytes/hash con inventario. AST/JSON Schema y diff check limpios, export transaccional real pendiente.
- Añadí `budget_override_reason` para assets Roblox que conservan un snapshot de perfil vigente: si max_triangles/vertices/objects/mesh_parts/per_mesh se aparta del preset por categoría/subperfil, la validación exige una razón de 12–512 caracteres. `--force-target` permite reaplicar el preset y limpia la justificación. No afecta assets legacy sin snapshot/hash vigente. AST/JSON Schema y diff check limpios; quedan las pruebas.
- Corregí la interacción de overrides con `quality --target`: ahora conserva budgets justificados sólo cuando destino, huella y categoría/subperfil siguen iguales; los conflictos de otros campos siguen deteniendo. Un cambio de categoría/subperfil obliga a reaplicar el perfil. `--force-target` restablece defaults y elimina razón. Se registra `target_profile_key` para distinguir selección de perfil; docs actualizados. Sin pruebas funcionales.
- Afiné la transición cuando cambia categoría/subperfil: los conflictos presupuestarios del preset anterior se descartan al reaplicar el nuevo perfil, mientras conflictos no presupuestarios siguen protegidos. El override justificado sólo se conserva si la clave de perfil coincide exactamente.
- `apply_target()` ahora serializa `asset.json` completo con rechazo de NaN, escribe/sincroniza un temporal único junto al original y publica con `os.replace`; ante fallo elimina el temporal y conserva el manifest previo. AST y diff check limpios; atomicidad funcional pendiente.
- `max_mesh_parts` ya no convierte el proxy `glb_mesh_nodes` en error fatal: exporta una advertencia estructurada y registra límite, conteo proxy, base y estado pendiente de Studio en el manifest. Añadí el chequeo real de MeshParts a la lista de importación. Sintaxis/schema estáticos pendientes de revisar; el resultado final requiere Studio.
- El handoff ahora explicita la base de `max_vertices`: suma POSITION por primitive en recursos de malla GLB contados una vez (no multiplica instancias por nodo), junto al conteo de accessors POSITION únicos. Marca que es verificación del GLB binario y no medida de memoria Roblox. Schema/docs actualizados; estáticos pendientes, sin export real.
- El export de clips FBX ahora aísla la acción seleccionada desactivando temporalmente `AnimationData.use_nla`; rechaza NLA activa en objetos no asignados explícitamente y restaura acción, slot y `use_nla` aun ante error. Esto evita que strips evaluados contaminen clips configurados sin exportar NLA. Sintaxis y diff check pendientes; sin prueba funcional.
- El brief permite marcar relaciones con `required: true` (por defecto informativas y compatible con briefs previos). El validador comprueba `attach` por descendencia y `follow_deformation` por un armature compartido más cobertura de vértices/grupos con pesos positivos a huesos `use_deform` en ambos meshes; reporta esta evidencia. Una relación requerida falla si no tiene mapping, no cumple su verificación o si su tipo aún no tiene verificador. Las relaciones informativas conservan diagnóstico sin bloquear. AST/JSON y diff check limpios; pruebas funcionales pospuestas.
- Reforcé la relación `follow_deformation`: compartir rig y pesos queda como precondición, y `parameters.frames` ahora solicita un muestreo acotado de vértices en el que ambos meshes deben desplazarse más que `min_displacement` por influencia de huesos deformantes comunes. Una relación requerida sin frames verificables o sin movimiento falla; se restaura frame/subframe al finalizar. Brief/schema/documentación ajustados; solo comprobación estática, falta escena Blender focal.
- Afiné el muestreo de `follow_deformation`: mide coordenadas locales del mesh evaluado para que trasladar/rotar el objeto no cuente como deformación, y acepta huesos comunes de cualquiera de varios armatures compartidos (antes intersectaba todos). AST/JSON/diff check limpios; falta fixture Blender.
- El preflight del brief exige que `relations.required` sea booleano y que un `follow_deformation` requerido declare `parameters.frames`; el schema expresa la misma condición. Así los contratos incompletos se rechazan antes de build en vez de fallar tarde en Blender. Pendiente prueba focal de validación.
- Las relaciones `attach` del brief pueden declarar pares de Empty con `parameters.anchor_from`/`anchor_to`; el gate confirma que cada uno pertenezca al componente mapeado y reporta errores de posición/orientación con tolerancias explícitas. Se documentó el alcance y las unidades. AST/JSON Schema y diff check pasan; prueba funcional pendiente.
- Corregí el contrato del import manifest para la salida actual de `design_plan_check`: admite estado `pass`/`fail`/pendiente, banderas `required`, métricas de anclajes y muestras de deformación. Los campos nuevos permanecen opcionales en manifests anteriores; las salidas nuevas llevan su estado de gate requerido. AST y JSON Schema 2020-12 válidos; falta validar un manifest real.
- La exportación de assets con `design_plan` ahora requiere `validation` vigente y aprobado; comprueba además que el bloque copiado al import manifest sea idéntico al `design_plan_check` de `validation.json` antes del commit staged. Esto evita handoffs con mappings/relaciones obsoletos o alterados. AST/diff check estáticos; falta export transaccional real.
- El export transaccional fija también el SHA-256 de `validation.json` antes de empezar y lo vuelve a comprobar antes de commit para detectar cambios concurrentes durante el proceso. AST/diff check limpios; falta prueba de carrera/rollback.
- `attach` puede muestrear distancia y orientación de los Empty declarados en cada `parameters.frames`; un `attach` requerido con anclajes exige frames en preflight. Se conserva y reporta error por frame y máximo; el muestreo restaura frame/subframe. Schema del handoff acepta esas métricas; AST/JSON Schema y diff check limpios, falta fixture animado Blender.
- El muestreo de `attach` convierte errores no finitos de posición/orientación en muestras fallidas explícitas con valores null, evitando que `allow_nan=False` aborte sin reporte. El schema del handoff acepta esos valores de diagnóstico. AST/JSON Schema y diff check limpios; falta fixture Blender.
- También protegí `follow_deformation` contra desplazamientos calculados no finitos aunque las coordenadas individuales sean finitas; queda como estado diagnóstico fallido y serializable. AST/schema y diff check limpios; sin prueba funcional.
- Confirmé que los diagnósticos export GLB con severidad error abortan antes del commit. El manifest ahora conserva además el objeto completo `export_validation` con diagnostics y warnings estructurados (incluido el proxy MeshParts); el schema exige código/severidad y tipa los campos comunes. AST/schema y diff check limpios; export real pendiente.
- Validé instancias mínimas en memoria contra los subcontratos del manifest: `attach` con frames/anclajes, `follow_deformation` pendiente, relación legacy `not_implemented` y warning del proxy MeshParts pasan el schema actual. Esto prueba forma/compatibilidad de contrato, no la generación del JSON desde Blender.
- Añadí `tools/studio.py` a `EXPORT_TOOL_PATHS`: cambios al orquestador invalidan exportaciones anteriores en `inspect_status` y fuerzan regeneración por `quality`; la misma huella se vuelve a comparar antes del commit. Sintaxis y diff check limpios, flujo real pendiente.
- El commit ahora exige `export_validation.status == pass`, el mismo estado en `evidence.export_validation` y ausencia de diagnostics con severity error, además del schema/inventario. Un handoff internamente contradictorio se rechaza antes de reemplazar exports. Sintaxis/diff check limpios; commit real pendiente.
- El preflight/schema ahora restringe parámetros reservados a la relación que los consume: anclajes y sus tolerancias/frames solo en `attach`; frames/desplazamiento/límite de muestra de deformación en `follow_deformation`. Exige ambos anchors juntos y frames en attach cuando se piden tolerancias o muestreo. Conserva parámetros personalizados desconocidos para extensiones. AST/schema check/diff limpios; casos de entrada funcionales pendientes.
- Añadí `gate_status` por relación para distinguir verificación aprobada, incumplimiento bloqueante (`required:true`) y resultado informativo (`required:false`), manteniendo `verification_status` como evidencia técnica. Actualicé schema y README; validación funcional pendiente.
- `tube`/`tube_mesh` ahora rechazan `smooth` y `caps` no booleanos, evitando que strings u otros valores truthy activen suavizado o tapas por coerción implícita. El fix de caps existente sigue intacto; sintaxis/diff check pendiente, sin Blender.
- `glb_inspect` suma `max_vertices` una vez por recurso mesh GLB aunque varios nodos lo instancien; `max_triangles` suma por nodo para reflejar coste renderizado. El handoff reporta mesh resources/nodes y declara ambas bases. AST/schema y diff check limpios; sin fixture instanciado ni export real.
- El handoff ahora conserva `mesh_resource_index` en cada fila de nodo mesh, independiente de nombre nulo/duplicado, para que la deduplicación por recurso y el total por instancias se puedan auditar. Schema actualizado; AST/schema y diff check limpios, sin GLB instanciado nuevo.
- Las filas del handoff distinguen `triangles` por instancia de nodo y `resource_triangles` por recurso GLB. El límite de triángulos por malla de Roblox se evalúa una vez por `mesh_resource_index`, reportando todos los nodos que lo usan y evitando diagnósticos duplicados. AST/schema y diff check limpios; export con malla instanciada y validación funcional pendientes.
- `render-report.json` ahora registra explícitamente dispositivo seleccionado, muestras Cycles, porcentaje de resolución, pixel aspect y ajustes de color (view transform/look/exposure/gamma), además de versión/engine existentes. README alineado. Cambio de instrumentación estática; render reproducible aún debe ejecutarse en Blender.
- Unifiqué el límite post-export por mesh resource con el preflight: `max_triangles_per_mesh` configurado ahora aplica en todos los destinos; Roblox además aplica el techo de 20.000 sin permitir relajarlo. El límite se evalúa por índice de recurso deduplicado y reporta nodos usuarios; el handoff añade `max_resource_triangles` separado del total de triángulos por instancias. Docs/schema actualizados; estáticos pendientes, sin GLB fixture ni export real.
- `logs/<operación>.json` conserva ahora ruta del ejecutable Blender, versión observada, Python y plataforma. El diagnóstico heurístico de render distingue timeout de dispositivo/headless, geometría y shader/render, con más marcadores de backend. README actualizado; comprobaciones estáticas pendientes, sin ejecución Blender.
- El schema exige las bases y valores por nodo/recurso del GLB. Antes del commit, `studio.py` contrasta filas, total de triángulos por instancias, recursos únicos y máximo por recurso; el gate permite que los scopes por nodo y recurso difieran. Los registros y límites de colliders usan también el conteo del recurso. AST/schema/config/diff checks limpios; export con instancias GLB pendiente.
- El handoff conserva además `total_triangle_budget_check` con límite de proyecto, observado, estado y conteo por instancias; schema y gate de commit comprueban su coherencia con las filas GLB. README actualizado. Validación estática pendiente de cierre; sin export real.
- El gate del handoff compara el límite total con `asset.json` y exige que `PROJECT_TRIANGLE_BUDGET_EXCEEDED` aparezca si y solo si el conteo GLB supera ese límite; los valores y scope del diagnóstico deben concordar. AST/schema/diff checks pendientes; no se ejecutó export.
- `build_rig_motion` ya valida el modo declarado antes de crear datablocks: skinned requiere huesos deformables, rigid los rechaza y hybrid requiere deformación además de su root no deformable. El JSON Schema expresa la misma restricción y `docs/rigging.md` la documenta; estáticos pendientes, sin fixture Blender.
- Añadí `.github/workflows/ci.yml` para ejecutar la suite de contratos Python en 3.9 y 3.12. Los tests que requieren Blender se reportan como skips si no hay binario; el job declara explícitamente que no verifica build/validate/render/export ni compatibilidad Blender. README alineado; workflow no ejecutado localmente.
- Añadí `studio.py smoke`: corre `doctor` y un `structural-frame` nuevo por build/validate/render/export, captura estados, entorno y hashes de logs, valida un schema de reporte y conserva los proyectos fallidos. Nunca modifica automáticamente la matriz de soporte. Comando no ejecutado por acuerdo de posponer pruebas Blender; parseos estáticos pendientes.
- El reporte smoke se publica sin sobrescritura mediante temporal fsync + hard link y tolera summaries parciales al preservar fallos; el schema valida el artefacto. Documentado en README y `blender-smoke-reports/` ignorado. Parseo AST/JSON Schema/diff pendientes, harness aún no ejecutado.
- CI valida ahora cada `*.schema.json` con Draft 2020-12 antes de correr la suite, incluido el contrato del reporte smoke. Corregí una descripción duplicada del comando en README; sin ejecución local de workflow.
- El smoke requiere igualdad de versión entre `doctor`, logs de build/validate/render/export y tuple del `render-report.json`; falta de dato o mismatch impide el estado pass y queda en el reporte/schema. README alineado; validación estática pendiente.
- Endurecí el smoke para exigir summaries de operación exitosos, `validation.status=pass`, render success, inspección GLB binaria, FBX round-trip pass y export handoff con exchange/export_validation aprobados. El reporte resume esos gates y el schema los requiere; parseos estáticos pendientes, sin smoke ejecutado.
- La sintaxis de `studio.py`, los 8 JSON Schemas, YAML del CI y `git diff --check` pasan; el README documenta `studio.py smoke` una vez. El smoke real y las pruebas Blender siguen pendientes deliberadamente para la ronda funcional.
- Revisión del gate staged: el commit export comprueba ahora que `rig_contract` coincida con el modo de `asset.json` y con los conteos `rigs`/`rigid_joints`; reforcé manifest mal formado, conteos de triángulos por nodo, IDs consecutivos de recursos GLB y cardinalidad exacta del diagnóstico de presupuesto. Los fallos al publicar `pipeline-state.json` intentan retirar el paquete nuevo y restaurar el backup, conservándolo si la propia restauración falla.
- Añadí contrato opcional `rig_mode` (`static`, `rigid`, `skinned`, `hybrid`). El export deriva el modo observado del GLB y juntas Roblox, y bloquea los modos declarados que carezcan de skin verificado o juntas requeridas. `rig_contract` quedó obligatorio en el schema del handoff; sin campo, assets legacy mantienen exportación, con estado observado informado. Smoke y pruebas Blender/Studio siguen pendientes.
- Endurecí el harness smoke para JSON parciales/inválidos de doctor, estados anidados y artefactos corruptos; el reporte conserva fallo sin provocar excepción secundaria. Parseo Python, compilación, JSON Schema Draft 2020-12 y `git diff --check` limpios; no se ejecutó suite, Blender ni Studio por instrucción de posponer pruebas.
- Seguimiento de `rig_mode`: `asset.json` valida temprano combinaciones incompletas (`skinned`/`hybrid` sin `skinning_check`; `rigid`/`hybrid` sin `roblox_joints`) y el serpent declara `skinned`. `rig_contract` del nuevo handoff distingue `not_declared` para legacy; el campo quedó opcional en schema para que manifests históricos sigan validando, mientras el gate de exports actuales lo requiere y contrasta con metadata/conteos.
- IDs de host en efectos: el valor por defecto se deriva determinísticamente de la ruta jerárquica; copias con ID persistido repetido reciben IDs derivados de su ruta única en orden estable y colisiones ambiguas fallan. Beam resuelve `target_host_id` globalmente y valida nombre como pista; Luau rechaza fallback si el candidato ya tiene otro ID. Docs actualizados. Pendiente runtime Studio/importador, sin pruebas funcionales.
- Revalidación estática tras estos cambios: `py_compile` de `studio.py`, `pipeline.py`, `roblox_effects.py`; todos los JSON Schemas Draft 2020-12 y manifests `asset.json` del demo validan; `git diff --check` limpio. No se ejecutó Blender ni suite/Studio.
- Clips FBX: cada binding conserva métricas fuente (curvas, keys, rango y máximo paso); el inspector de reimportación registra las observadas, compara rango/paso con tolerancia declarada, y clasifica discrepancia como `comparison_failed`. El handoff conserva `source_metrics`/métricas de round-trip y marca el clip `partial` si hay binding no comparado o fallido; el gate staged cruza el estado con sus bindings. Root motion mantiene gate independiente para no degradar evidencia raíz cuando otro binding queda parcial. Documentado que no es equivalencia pose por pose ni prueba Roblox. Compilación, schemas Draft 2020-12 y diff check estáticos pasan; no se ejecutó Blender, suite ni Studio.
- El handoff ya expone `vertex_budget_check` con `max_vertices`, conteo de POSITION exacto del GLB, scope `asset`, base por recursos únicos, estado y verificación binaria; el gate staged lo coteja con `asset.json`, `vertices_per_primitive` y `PROJECT_VERTEX_BUDGET_EXCEEDED` sin duplicados ni contradicciones. README aclara la diferencia con el estimate pre-export de `validation.json`. Compilación Python, schemas y diff check limpios; flujo de exportación pendiente de la ronda funcional.
- Amplié la evidencia de vértices a cada fila de nodo con `resource_vertices`; el commit gate exige igualdad con `vertices_per_primitive`, consistencia entre instancias que comparten `mesh_resource_index`, índices densos compartidos con la tabla de triángulos, y suma por recursos igual al total GLB usado en `vertex_budget_check`. Schema y README documentan la base. Pendiente export real con GLB instanciado; no se corrieron pruebas funcionales.
- El handoff incluye ahora `texture_budget_check`: límite opcional `max_texture_decoded_bytes`, estimación RGBA8 por dimensiones disponibles, cantidad de imágenes sin dimensiones y estado incompleto con aviso. El gate staged coteja dimensiones, métricas, metadata y diagnósticos; el esquema/documentación explican que no mide memoria del motor. Comprobaciones estáticas pendientes; no correr Blender, Studio ni pruebas funcionales hasta la ronda acordada.
- El perfil Roblox ahora aplica `max_texture_decoded_bytes` a los presets por categoría y subperfil; `apply_target` registra el límite heredado, sus overrides siguen la política existente y el gate temprano exige una justificación para apartarse del perfil vigente. Umbrales de proyecto: 8–64 MiB RGBA8 estimados, documentados como presets propios. Validación estática pendiente; no se ejecutan pruebas funcionales.
- La validación ahora emite diagnósticos por shell para orientación inward, volumen casi cero u orientación indeterminada: aviso en geometría sin política sólida y error para componentes `topology_validation.closed`; colliders ya conservan su gate outward/cerrado. Export copia diagnósticos topológicos de `validation.json` al handoff y el commit gate coteja igualdad exacta. Añadí aserciones focales; quedan sin ejecutar por la solicitud de posponer pruebas.
- `studio.py export` fija y vuelve a cotejar el hash de `validation.json` durante la operación siempre que exista, para que los diagnósticos exportados correspondan al mismo reporte; los assets legacy sin reporte siguen el flujo previo. Comprobaciones estáticas de esta tanda pendientes; pruebas funcionales aplazadas.
- El binder regional y el longitudinal guardan IDs semánticos POINT en la malla Blender; `validate_skinning` coteja cada influencia con `asset_region` de los huesos y reporta escapes. `skinning_check.require_region_validation` convierte la evidencia ausente/fallida en gate; la serpiente declara el requisito y se añadió regresión con fuga intencional. GLB mantiene su validación binaria independiente; no se afirma que transporte el atributo regional. Compilación, schemas, metadata, catálogo y diff check pasan; la prueba Blender no se ejecutó.
- Revisión de integración: el handoff incluye ahora el status y skinning report copiados de `validation.json`; el gate usa ese bloque y coteja igualdad con el reporte original, evitando rutas inexistentes y helper fuera de alcance. Los binders planifican pesos antes de sustituir grupos y validan tipos del atributo regional previo a mutarlos. Sintaxis/schema/diff check estáticos pasan; sin Blender/Studio.
- `rig_mode: rigid/hybrid` exige ahora `motion_check` con umbral positivo, `require_all_joints_move=true` y cobertura de cada endpoint `part1` Motor6D. `inspect_motion` reporta qué articulaciones quedan inmóviles y falla cuando una no alcanza ningún umbral positivo. Documentación y pruebas de contrato añadidas; pruebas no ejecutadas.
- Extensión del contrato Motor6D: cada joint declara `animation_node` para el pivote Blender cuyas curvas controlan su `part1`; el nodo debe figurar en `motion_check.joints`, `glb_required_channels` y en bindings FBX round-trip verificados. El pipeline exige todos los canales declarados juntos en un clip GLB. Regresión y documentación actualizadas; verificaciones funcionales pendientes por solicitud del usuario.
- `animation_node` se conserva en `roblox-import-manifest.json`; el schema lo reconoce y el gate staged coteja la lista completa de joints con `asset.json`, incluidos sus nodos de animación. Corregí el encuadre para que los canales correspondan al Empty pivote y no a la malla hija. Solo estática pendiente; no se ejecutaron pruebas funcionales.
- El pipeline valida el enum `gltf_animation_mode` (`ACTIONS`, `NLA_TRACKS`, `SCENE`); el demo de araña selecciona `SCENE` para exportar sus curvas de marcha como un clip conjunto y se documenta la consecuencia de agrupar acciones. Añadí contrato CLI sin ejecutarlo; export real pendiente.
- Reparé una discrepancia de export: `studio.py` pedía `animations/manifest.json` para clips FBX, pero `pipeline.py` no lo generaba. Ahora siempre produce un manifiesto GLB/FBX con IDs lógicos, hashes/tamaños, `resource_id: null` y estado pendiente; schema independiente y gate staged verifican igualdad con el import manifest e inventario. Añadí cobertura de contrato; suite/export funcionales aún pendientes.
- Añadí `animations/animation-player.luau` al paquete: IDs explícitos se asignan mediante `setId` tras upload, `load/play` usan Animator actual, aplican prioridad/loop y registran errores/inicio; no hay IDs de ejemplo inventados. Usa `AnimationController` para modelos sin Humanoid y solo crea controllers/Animator en servidor para no producir una ruta local sin replicación. El manifest lo referencia; pendiente validar play real en Studio.
- Los registros GLB del manifiesto incluyen ahora `time_range_seconds` medido desde sus canales y `fps_expected` de la escena fuente; schema y gate staged cotejan estos campos. Se distinguen del FPS medido tras reimportación FBX. Solo estática verificada; export funcional aplazado.
- El bake Smart UV valida antes de renderizar mapas que loops sean finitos, estén en [0,1] y cada cara tenga área UV. El manifest registra bounds, degenerados y padding mínimo; un schema y el gate staged cotejan metadata, objetos/mapas, crosswalk GLB y SHA-256 PNG con el inventario. Padding entre islas sigue requiriendo inspección del atlas; no se corrieron pruebas ni bake Blender.
- El `design_plan` verifica ahora relaciones `align` con anchors Empty y relación `attach` requerida con parentage, anchors y frames muestreados. Endpoints `componente.socket` solo se mapean dentro de la jerarquía declarada; el schema del brief permite tolerancias para align y exige evidencia suficiente en relaciones requeridas. La comprobación mide coincidencia de transforms, no crea placement ni valida contacto/física. Compilación Python, validación de todos los JSON Schemas y diff check estáticos pasan; pruebas funcionales quedan para la ronda acordada.
- Los IDs de componentes del brief y las rutas de endpoints usan segmentos estables en minúsculas (`snake_case`/`kebab-case`); `component.` queda inválido, igual que endpoints idénticos y relaciones duplicadas por tipo/endpoints. Las relaciones entre sockets de un mismo componente siguen permitidas si sus rutas difieren. Los 17 briefs existentes validan contra el schema.
- La validación del skin Roblox comprueba raíz única no deformable, origen local y cero pesos en su grupo; la inspección binaria GLB cuenta pesos por índice de joint y repite el gate sobre la raíz exportada. El commit staged coteja el resultado con `glb-inspection.json` para evitar perder o alterar esta evidencia en el handoff. Moví el root de la serpiente demo al origen. Pendiente comprobar con export Blender real; sólo controles estáticos en esta tanda.

- El rig de la araña demo declara 24 Motor6D y 48 frames de Attachment referenciados a los pivotes Blender. El pipeline deriva C0/C1 en la pose inicial y los pasa al generador Luau; manifest/schema/Studio gate conservan origen y frame pendientes de confirmación real. Sin pruebas funcionales en esta ronda.

- `roblox-effects.luau` resuelve hosts, IDs repetidos y efectos previos desde un solo snapshot por `Effects.apply`; ese inventario inicial alimenta la caché sin un segundo recorrido. Los cambios estructurales posteriores invalidan y reconstruyen la caché una vez al acceder; no se ejecutó Studio ni suite funcional.

- Corregí el orden de sidecars de efectos: se generan antes de escribir GLB/FBX para que IDs persistidos estén presentes en la fuente de export. Sus posiciones de attachment se derivan de la matriz efectiva host-local (incluye escala del host/jerarquía), convierten Z-up→Y-up y aplican `export_scale` una vez; beams/trails usan la transformación del host correspondiente. El cálculo de frames Motor6D retira la escala temporal antes de convertir a unidades target. Sólo estática; el import real sigue pendiente de Studio.

- El commit gate staged valida la evidencia del presupuesto `max_mesh_parts`: configuración frente a `asset.json`, cantidad de mesh nodes del GLB, count basis, estado según target, verificación pendiente de Studio y cardinalidad/campos de la advertencia de exceso. Mantiene el valor como proxy y no lo presenta como conteo real importado. Estática limpia; no se ejecutaron pruebas funcionales.
- `components[].transform` del design brief ahora se verifica en `validate`: posición mundial en metros físicos, Euler XYZ en grados y escala por eje con tolerancias propias. Objetos sin mapping y transforms no finitos o fuera de tolerancia bloquean la validación y quedan detallados en `design_plan_check`; README/schema describen el contrato. Pendiente validación estática final; pruebas funcionales siguen aplazadas.
- `validate` ahora coteja también el proxy `max_mesh_parts` antes del export. Para Roblox registra advertencia y estado pendiente de GLB/Studio; para otros targets el exceso de objetos mesh bloquea. README distingue los conteos Blender, GLB y Studio. Falta estática focal y no se corrieron pruebas funcionales.
- Extendí `parts[].topology_validation` con límites explícitos para bordes, winding, componentes sueltos, degenerados y triángulos no finitos. `closed: true` incluye degenerados/no finitos; el área degenerada usa una tolerancia relativa al tamaño de la malla. El gate staged conserva el nuevo diagnóstico. Pendiente chequeo estático; suites y Blender se mantienen para la ronda de pruebas.
- El reporte `smoke` captura ahora revisión HEAD, worktree dirty/rutas modificadas y el SHA-256 de la matriz de compatibilidad consultada. El schema exige este contexto para que una ejecución con fuentes editadas sea auditable y reproducible. Pendiente validación estática; el smoke Blender completo sigue pendiente.
- El manifiesto GLB reporta ahora además una estimación RGBA8 de mip chain (≈4/3 del nivel base) separada del límite histórico base-level; el commit gate recalcula desde dimensiones del manifest. README delimita que no es memoria runtime ni contempla compresión/streaming. Falta estática focal; export funcional pendiente.
- `exchange_valid` ya no acepta `fbx_clip_round_trip=partial`: el GLB binario, FBX estático y todos los clips declarados deben pasar completamente; un clip parcial produce diagnóstico error y cancela el commit staged. Pendiente estática; round-trip real queda para pruebas.
- Clasificación de fallos `render` separa shader sospechado de dispositivo/headless, geometría y ejecución no clasificada; cada categoría conserva marcadores encontrados y hash del log, con alcance etiquetado como indicio heurístico. Falta validación estática; no se ejecutó render.
- Los diagnósticos topológicos ya no reportan simultáneamente aviso y error para una misma métrica: `closed` o un máximo explícito excedido elevan la severidad y bloquean; superficies sin política siguen en warning. El gate staged reconoce también métricas de degeneración, nonfinite y vértices sueltos. Falta estática focal, no se ejecutó Blender.
- Incorporé `max_bones` como presupuesto de rendimiento del proyecto con presets Roblox por categoría/subperfil (no como límite oficial de joints). Blender cuenta los datablocks de armatures; el inspector binario cuenta índices de joints únicos entre skins; el export bloquea exceso y el gate staged recalcula/contrasta la medición. Falta estática focal; no se corrió Blender.
- Precisé la política `max_bones`: el conteo Blender puede incluir huesos de control que el exportador omite, por lo que un exceso fuente queda como warning; solo el conteo binario de joints únicos GLB bloquea. Esto evita rechazar rigs por una estimación previa no equivalente al runtime.
- `check_metadata` ya bloquea un hash de perfil Roblox obsoleto en vez de omitir silenciosamente los gates. `quality --target roblox` re-aplica el preset explícitamente, registra `target_profile_history`, mantiene overrides con justificación y requiere `--force-target` para descartar overrides no justificados. Pendiente chequeo estático; no se ejecutó suite funcional.
- La comparación de conflictos ahora usa siempre `target_profile_values` previamente guardados, incluso si el hash del preset cambió; esto detecta también ajustes manuales de escala u otros campos y exige resolución explícita. Assets Roblox legacy sin snapshot/hash ya no se validan como si fueran actuales: deben migrarse con `quality --target roblox`.
- Los mapas explícitos de acción FBX ahora limpian las acciones de objetos omitidos antes de exportar cada clip. El inspector rechaza acciones reimportadas fuera de la lista declarada y el handoff coteja/preserva ambos inventarios junto al hash del archivo. Docs y schema actualizados. Comprobaciones estáticas pendientes; el usuario aplazó la ronda funcional de Blender/Studio.

- Los componentes del design brief ahora son requeridos por defecto: un componente sin mapeo Blender bloquea `validate`; `required: false` permite omisiones deliberadas. El reporte design-plan incluye estado/fallas de componentes requeridos y el schema del handoff conserva estos campos. Comprobación estática pendiente; pruebas funcionales siguen aplazadas.
- Cierre estático de los cambios recientes de clips FBX e integridad de componentes del design brief: `py_compile` de `studio.py` y módulos Blender afectados, validación estructural Draft 2020-12 de todos los JSON Schemas y `git diff --check` pasaron. No se ejecutaron pruebas funcionales ni Blender.
- El preflight de `export` ahora vuelve a exigir `required_components_status == pass` y cero fallas de mapping, aunque el reporte de validación estuviera manipulado o incompleto; respeta reportes legacy sin ese campo. Sintaxis, todos los schemas y diff check vuelven a pasar; Blender y pruebas funcionales siguen para la ronda acordada.

- `material_specs` puede declarar `required_maps` y `require_uv`; `validate` verifica conexiones de imagen directas al Principled y UV activa en las mallas usuarias, falla con diagnósticos estructurados y reporta evidencia por material. Sin esos requisitos se conserva la compatibilidad con materiales por color. Implementación y docs listas; estática pendiente, pruebas funcionales aplazadas.

- `export` directo ahora exige validación vigente cuando los specs de materiales declaran mapas o UV requeridos y coteja requisito/evidencia por material antes del handoff. Sintaxis, schemas y diff check pendientes de cierre estático; Blender/suite aplazados.
- Cerré el gate de material: `required_maps`/`require_uv` detecta material ausente, mapa sin conexión directa y malla usuaria sin UV activa; `export` directo requiere validate vigente y coteja cada spec contra su evidencia. Sintaxis, schemas y `git diff --check` limpios; no se ejecutaron Blender ni pruebas.

- Topología: `parts[].topology_validation.surface_policy` distingue `solid` (exige manifold/cierre outward) de `open` (bordes intencionales; otros límites siguen activos); `closed:true` permanece como alias compatible y los conflictos se rechazan. `max_components` ahora emite diagnóstico estructurado y export/staged gate incluyen todos los diagnósticos topológicos. Estática pendiente; Blender y suite siguen aplazados.
- Cierre estático de política topológica: `py_compile` para `studio.py`/pipeline, todos los JSON Schemas Draft 2020-12 y `git diff --check` pasan. Confirmé que el proyecto aún usa `closed:true`; permanece compatible. No se ejecutaron pruebas Blender por la ronda funcional aplazada.

- Cualquier `export` directo exige ahora un `validation.json` vigente con `status=pass`, no solo assets con design plan o materiales declarativos; conserva el hash y rechaza cambios durante el proceso. Estática pendiente; pruebas funcionales aplazadas.
- La exigencia universal de validate fresco en export pasó `py_compile`, validación de todos los schemas Draft 2020-12 y `git diff --check`. No se ejecutaron pruebas Blender/Studio.

- El handoff ahora incluye `exports/validation.json` byte por byte. `validation` declara la ruta/hash y resume dimensiones, materiales/UV, diagnósticos, avisos y skinning; el schema exige esos campos y el gate staged coteja resumen y SHA-256 contra el reporte de origen. Estática pendiente; sin pruebas Blender/Studio.
- El paquete de validación pasó `py_compile` en CLI/pipeline, validación estructural Draft 2020-12 de todos los schemas y `git diff --check`. El export real queda pendiente para la ronda funcional solicitada.
- Revisión del gate de paquete encontró el cálculo tardío de `expected_validation_hash`, que causaba `UnboundLocalError` antes de cotejar el archivo staged. Moví el cálculo antes de usarlo; `py_compile`, todos los schemas y diff check pasan. Export funcional sigue pendiente.

- El resumen `validation` del manifest conserva también métricas topológicas por objeto (incluida la política `solid/open/unclassified`) y el gate staged las compara exactamente con validation.json. Así el paquete expone conteos aun cuando una malla limpia no genera diagnóstico. Estática pendiente; export funcional aplazado.
- Cierre estático del resumen topológico del handoff: `py_compile`, todos los JSON Schemas Draft 2020-12 y `git diff --check` pasan. El inventario/hash staged incluye ya validation.json; Blender y pruebas funcionales siguen pendientes.
- En clips FBX, el registro de bindings y métricas fuente ahora se calcula dentro del ciclo de cada objeto animado. Antes se reutilizaba la última Action para todos los bindings, dejando métricas ausentes o mal atribuidas en rigs múltiples. `py_compile` y `git diff --check` pasan; la prueba multi-objeto en Blender queda pendiente para la ronda funcional.

- FBX clips ahora leen F-curves de Actions por capas desde los `ActionChannelbag` del slot asignado al objeto (Blender 4.4+), con fallback al API legacy cuando no hay capas. La cobertura del clip se calcula desde las keys de ese slot y falla si el slot no aporta curvas/keys; evita usar `Action.frame_range` global o mezclar slots. README actualizado. Sólo validación estática (`py_compile` y `git diff --check`); no se ejecutó Blender ni la suite, según la ronda funcional pospuesta.

- Fase 2: añadí `library/blender/implicit_geometry.py` con SDF de esfera/elipsoide/cápsula/caja redondeada, CSG (unión/intersección/resta), unión suave y extracción marching-tetrahedra acotada por 150 000 celdas predeterminadas (límite configurable de 250 000), 250 000 vértices y 500 000 triángulos. El extractor requiere bounds que contengan el interior, valida distancias finitas y orienta triángulos desde la dirección de interior a exterior del tetraedro, sin evaluaciones extra del campo por cara. Registrado en catálogo y documentado que no transfiere UV/materiales; añadí clasificación estimada de regiones por distancia a SDF y un adaptador al binder semántico, que reporta regiones sin vértices/margen y valida etiquetas contra huesos deformables. Aún requiere pruebas Blender de cierre, orientación, resolución y límites de buffers; no ejecuté suite ni Blender por la ronda funcional pospuesta.

- Fase 2: añadí `mesh_repair.repair_closed_shell_winding`, que opera en copia y corrige solo normales/winding de shells cerrados manifold con volumen estable. Deja abiertos/no-manifold sin cambio topológico y no inventa tapas ni suelda vértices; rechaza coordenadas no finitas, transforms reflejados/singulares, shape keys, grupos y Armature Modifier para evitar orientar incorrectamente o desalinear datos por vértice. Catalogado/documentado. Requiere pruebas Blender con shells inward/outward, abiertos, múltiples componentes y preservación de atributos; aún sin ejecución funcional.

- Fase 2: `design_plan` ahora verifica `contact` con BVH de superficies evaluadas en mundo para cada frame: muestrea vértices/centroides, mide distancia bidireccional y compara `distance_tolerance`. Limita muestras (máx. 4096) y triángulos por componente (máx. 250 000); el reporte declara que no detecta penetración. El schema exige frames y tolerancia para relaciones contact requeridas; documentación actualizada. Pendiente prueba Blender de distancia, frames, jerarquía de meshes y budgets; no ejecutada por la ronda aplazada.

- Fase 2: extendí relaciones requeridas `separation` y `support`. Separation exige distancia mínima y evalúa todos los vértices con BVH; resta la arista máxima para una cota inferior conservadora que también cubre intersecciones, con budgets de vértices/triángulos. Support requiere un plano mundial, frames y tolerancia; comprueba contacto, ausencia de cruce del plano, vértices sobre el plano del target y alineación de una cara de apoyo. Schema y docs se actualizaron; los reportes dejan claro que no son pruebas de física/estabilidad. Compilación, estructura de schemas y diff check estáticos pasaron; sin Blender/suite funcional.

- Fase 2: conecté la relación `containment` del design_plan al gate requerido. Acepta dos meshes directos, ambos shells evaluados únicos, cerrados, winding-consistente/outward, sin Mesh children; BVH rechaza candidatos de intersección y rayos en tres direcciones deben clasificar como interiores todos los puntos muestreados. Requiere `max_samples` explícito para relación requerida y limita triángulos; solo evalúa el frame actual, desacuerdo/ambigüedad falla. Docs y limitation del reporte actualizados. Compilación, estructura de schemas y diff check estáticos pasaron; no se ejecutó Blender/suite.

- Fase 2: `design_plan` ya verifica `symmetry` reflejando muestras bidireccionales de superficies evaluadas contra un plano mundial explícito; exige tolerancia, frames y budgets, y falla si faltan correspondencias. Schema y documentación actualizados. Solo cierre estático; pruebas Blender/funcionales quedan aplazadas por la ronda acordada.

- Fase 2: amplié `containment` para comprobar cada frame declarado (topología evaluada, candidatos de cruce y clasificación interior por rayos), con restauración del frame original y evidencia por pose. Las relaciones requeridas ahora exigen `frames` además de `max_samples`; docs actualizadas. Solo revisión estática; Blender y pruebas funcionales siguen aplazadas.

- Fase 2: `socket` ya comparte el verificador de Empty/anchors con `align`: valida pertenencia a componentes y coincidencia de posición/orientación en frames; una relación requerida debe declarar ambos anchors y frames. Esto verifica el contrato geométrico, no crea Attachment runtime. Documentación actualizada; falta validar con Blender en la ronda funcional.

- Fase 2: relaciones `hinge`, `rotate` y `slide` conectadas al gate. Requieren anchors Empty dentro de sus componentes, eje local al anchor fijo, frames y movimiento mínimo positivo. Hinge/rotate miden giro alrededor del eje y error de pivote; slide mide recorrido axial y penaliza deriva lateral o giro. El reporte aclara que no simula constraints/física. Schema y docs actualizados; solo cierre estático, sin Blender/suite.

- Refinamiento de joints V3: `hinge`/`rotate` acumulan giro firmado por intervalos para distinguir trayectorias mayores de 180° y evitar que el arco corto del quaternion subestime el rango. `max_motion` limita cada pose muestreada respecto al inicio; documentación exige frames suficientemente densos (<180° por intervalo). Cierre estático solamente; no se ejecutó Blender/suite.

- Handoff V3: cada export nuevo incluye `capability_matrix` con clasificación por función (`direct_format`, `bake_required`, `luau_reimplementation`, `unsupported`, `not_present`), evidencia fuente/GLB/FBX y estado Studio explícito. Distingue morph/skin/node animation, joints, efectos y controles Blender; constraints/drivers no se presumen horneados. El preflight coteja filas, conteos y presencia con GLB y sidecars. Campo opcional para lectura de manifests legacy v1; export nuevo lo exige. Cierre estático pendiente, sin export funcional.

- P0.2: `tube_mesh(caps=True)` ya rellena loops de borde residuales tras conversión/soldadura, recalcula normales, orienta el volumen hacia fuera y falla explícitamente si persisten bordes no-manifold o volumen degenerado. `caps=False` mantiene abiertos los extremos. Docs actualizadas; `py_compile` y diff check pasaron. Suite geométrica/Blender queda aplazada para la ronda de pruebas.

- P0.6: añadido presupuesto de proyecto para luces Roblox, efectos sidecar totales y partes Neon. Los perfiles default/creature y subperfiles low_poly, stylized, hero, crowd, emissive, vfx, skinned_npc y rigid_rig establecen cuotas explícitas (no oficiales); category hereda defaults y subperfil superpone selectivamente. `quality` versiona/aplica overrides, `check` los valida y export cuenta roblox-effects.json, reporta cada budget y bloquea excesos; el preflight coteja límites, conteos, estados y diagnósticos staged. Schema asset/handoff y docs actualizados. Validación estática pendiente, sin export/Studio funcional.

- Cierre estático de cuotas de VFX: `py_compile` de `studio.py`/pipeline, validación estructural Draft 2020-12 de todos los schemas y `git diff --check` pasan. No se corrió Blender/export ni suite funcional (se reserva para la ronda posterior).

- P0.4: `rest_pose_frame` declara la pose base exportada para GLB/FBX cuando hay clips (default 1). La inspección estática FBX registra el frame declarado y coteja pose/geometría reimportadas; el preflight verifica esa evidencia y `base_pose` del manifest. Ajusté la etiqueta a `declared_pose_round_trip_pass` para no sugerir que FBX conserva un frame activo. Schema y docs actualizados. `py_compile`, validación estructural de todos los JSON Schemas y `git diff --check` pasan; Blender y pruebas funcionales quedan para la ronda posterior.
- P0.5: corregí la ambigüedad de `SurfaceLight` en Attachment: `add_roblox_light(kind='surface')` exige `face`, lo convierte a dirección cardinal local y el Luau alinea `Face = Front` con el Attachment orientado. El preview conserva la misma dirección. Ejemplos existentes ya declaraban cara; docs actualizadas. Cierre estático (`py_compile`, schemas, diff check) pendiente; pruebas funcionales se mantienen para la ronda posterior.
- P4: LOD ahora conserva parentage de objeto, hueso y vértice en la copia Decimate. Para rigs, `lod_ratios` exige `lod_deformation_check` (frames, error superficial relativo, presupuesto de muestras); el pipeline coteja por BVH la distancia bidireccional source↔LOD de cada malla en cada frame y registra métricas por nivel, bloqueando desviaciones sobre tolerancia. Resta prueba Blender con skinning, bone-parent, deformación extrema y rollback de frame. No se ejecutó funcionalidad; cierre estático pendiente.
- Cierre estático P4 LOD deformable y P0.5 SurfaceLight: `py_compile` de módulos Python afectados, validación estructural Draft 2020-12 de todos los schemas y `git diff --check` pasan. No corrí Blender, suite ni Studio; se mantienen para las pruebas posteriores acordadas.
- Refinamiento P4 LOD: limité el costo declarado del cotejo de deformación a un máximo agregado de 5 millones de consultas BVH (mallas × frames × muestras × dos direcciones); el límite se valida antes de generar niveles y queda registrado/documentado. `py_compile`, schemas y diff check pendientes de cierre estático; sin prueba Blender por la ronda posterior.
- Fase 3: `render` produce `motion-sheet.png` y `motion-sheet.json` para clips declarados: muestras start/25/50/75/end, hasta 24 celdas etiquetadas, bounding común de poses y selección explícita de Actions por clip. Se registran los outputs dinámicamente para que `status` y `quality` invaliden/reconstruyan correctamente; sin clips, el artefacto es no aplicable. `py_compile`/schemas/diff check pendientes de cierre; no corrí Blender ni suite.
- Cierre estático del motion sheet: compilación de `pipeline.py`/`studio.py`, validación estructural de schemas y `git diff --check` pasan. No ejecuté Blender ni pruebas visuales/funcionales; la revisión de celdas y Actions queda para la ronda acordada.
- Extensión del motion sheet: además de `fbx_clips`, se deriva de frames explícitos de `motion_check`, `skinning_check.pose_check` o `deformation_check`, para no omitir movimiento GLB-only. `motion_check.action` opcional acepta Action por nombre o mapa objeto→Action, y se incluye en la evidencia por celda. La detección de outputs coincide con esas fuentes declarativas. Revisión funcional Blender pendiente.
- Ajuste P3: para usar motion sheets también en GLB-only, selecciono el calendario por precedencia `fbx_clips` → `motion_check.frames` → `skinning_check.pose_check.frames` → `deformation_check` muestreado. Se registra la Action opcional de `motion_check` (string o mapa por objeto), se informa la estrategia real y `operation_outputs` espera los artefactos solo cuando hay frames declarados. Cierre estático pendiente; sin Blender.
- Cierre estático del calendario GLB-only del motion sheet: `py_compile` de `pipeline.py`/`studio.py`, todos los schemas Draft 2020-12 y `git diff --check` pasan. Sin ejecución funcional/render según lo acordado.
- Fase 3 (neón): añadí `lighting.neon_text` con contenido/color/tamaño/extrusión/bisel/alineación/transform configurables; convierte curva a Mesh exportable, crea material emisivo y conecta intención ON/OFF y color apagado al sidecar existente. Index y docs actualizados. El preview lighting clona temporalmente materiales por instancia para representar colores ON/OFF sin dejar mutaciones compartidas; `lighting-diagnostics.json` informa intención por malla Neon. Cierre estático (`py_compile`, JSON Schemas, library index parse y diff check) pasa; render/Studio funcional pendiente.
- Auditoría de budgets del neón: el objeto texto convertido a Mesh entra en conteos de triángulos/vértices, proxy `max_mesh_parts` y `neon_parts`; export vuelve a contar nodos GLB y `max_neon_parts`. Cerré una brecha visual de `mark_roblox_neon`: materiales Principled existentes recibían fuerza de emisión, pero conservaban color ON al declarar OFF. Ahora duplica los materiales del objeto, mantiene color sólido ON/OFF, aplica 0 de emisión apagado y evita mutar mallas ajenas por material compartido. Docs aclaran que las superficies marcadas se tratan como neón sólido, no como textura PBR con patrón. Cierre estático pendiente; sin Blender.

- Fase 0: cada export ahora incorpora `environment.json` con versión exacta de Blender/Python, SO, escala/ejes y matriz de compatibilidad del propio proceso Blender; cuando se hace render se agregan motor/dispositivo reales. El manifiesto de importación resume el entorno y el staging verifica su consistencia, hashes/tamaños y versión entre export, render y doctor. Cambios de la matriz durante render/export invalidan la operación. Cierre estático pendiente; no se ejecutaron pruebas funcionales/render.
- Revisión de aislamiento de outputs: eliminé escrituras accidentales de `environment.json` y `roblox-import-manifest.json` bajo `renders/`; el render solo produce su reporte y los artefactos declarados. El staging une evidencia de render con el `environment.json` que export ya inventarió y hasheó. Validación estática pendiente; no ejecuté Blender/tests.
- Fortalecí el contrato de entorno con `schemas/environment.schema.json`, registrado en las huellas del export y validado al staging. Como Studio agrega al JSON el motor/dispositivo del render, actualiza la fila hash/tamaño dentro del inventario antes del cotejo final; el gate verifica que la compatibilidad booleana coincida con la matriz. Falta cierre estático; no corrí Blender/tests.
- Auditoría del orden staged: `environment.json` se escribe al validar `export_scale`, antes de construir el inventario requerido. `studio.py` solo incorpora el reporte de render cuando `inspect_status` lo marca vigente para el build actual; sin render vigente deja engine/device en null. Cierre estático pendiente; no pruebas funcionales.
- Fase 4: añadí `collision.box_collider_from_mesh` para producir un proxy AABB cerrado, editable y ligado a transform rígido de la fuente; rechaza shape keys/Armature Modifier y deja el nombre listo para `collision_meshes`, donde ya operan validación outward/manifold y budgets. API catalogada y límites documentados; requiere fixture funcional Blender antes de considerarse verificada.
- Integré el proxy collider en el asset `rocket-launcher`: `source.py` genera una caja solo para el tubo principal, `asset.json` la declara y el README distingue collider de geometría de presentación. No he corrido build/render ni pruebas funcionales; falta verificar en Blender bounds, parentage, winding y gates de export.
- Fase 4/handoff: extendí `roblox-assembly.luau` para resolver colliders declarados de forma única, guardar el `CanCollide` original, activarlo idempotentemente y restaurarlo al hacer remove; valida mappings/atributos reservados antes de configurar. Export genera el módulo si hay colliders aunque no haya joints/root; `studio.py` verifica lista, estado sugerido y nueva fila de `capability_matrix`. Collision groups siguen siendo política del juego. Falta ejecución Luau real en Studio.
- Robustecí `Assembly.remove`: primero valida y recopila todos los estados de collider; si alguno está dañado o usa atributos reservados, no restaura parcialmente los anteriores. Luego limpia solo los marcadores generados. Aún pendiente ejecución Luau en Studio.
- Endurecimiento staged del ensamblaje: `apply` ahora preflight-resuelve root, endpoints, joints existentes, Attachments y colliders antes de cambiar `PrimaryPart` o crear objetos. `remove` solo acepta IDs/clases/endpoints/parents declarados en la receta, verifica que PrimaryPart original siga dentro del Model y prevalida el conjunto antes de mutar. Attachments referenciados por constraints externas bloquean apply/remove en vez de alterarse o borrarse. Sin ejecución Luau real todavía.
- Política de colisión completa para modelos con proxies: el módulo activa `CanCollide` en `collision_meshes` y desactiva las restantes mallas visuales GLB, guardando/restaurando todos los valores previos. Export bloquea nombres visuales ambiguos y el gate coteja la lista de visuales del módulo con roles del manifest y evidencia `capability_matrix`. Sin ejecución Luau real.
- Joints/Attachments: una Attachment lógica reutilizada debe tener host/frame idénticos; el generador rechaza reutilización incoherente. `apply/remove` comprueban también nombre y parent de joints junto con ID, clase/endpoints antes de adoptarlos o borrarlos. Docs actualizadas; sigue pendiente ejecutar Luau en Studio.
- Fase 2: `organic.voxel_union` ahora usa mallas evaluadas en mundo e incluye modificadores geométricos en el remesh y su presupuesto; valida superficies no vacías, pertenencia a escena y fuentes distintas. Rechaza shape keys, grupos de vértices y Armature Modifier, y limita `max_cells` a 12 millones para no perder datos de deformación ni permitir cuotas arbitrarias. Fuentes originales intactas; cierre estático pendiente, remesh Blender funcional pospuesto.
- Fase 3: el bake PBR comprueba la estructura completa de chunks PNG, CRCs, IHDR, secuencia IDAT/IEND, decodificación zlib y tamaño exacto de scanlines según dimensiones/canales antes de empaquetar cada mapa o añadir su SHA-256 al manifiesto. Un archivo corrupto dispara el rollback existente. Añadí casos de PNG válido, truncado, CRC alterado e IDAT inválido con CRC correcto al test Blender existente; no ejecutado por la ronda aplazada.
- Fase 2: añadí `surfaces.membrane`, una primitiva general de superficie abierta que interpola bordes 3D leading/trailing correspondientes, refina chord/span y aplica camber dirigido en unidades Blender. Valida entradas y topa la malla en 100 000 vértices; quedó indexada y documentada con sus límites (sin grosor/tapas ni transferencia de pesos). Añadí cobertura positiva/negativa a la prueba Blender existente, sin ejecutarla por la ronda aplazada.
- Fase 2: `surfaces.sweep` admite `subdivisions="adaptive"`: subdivide cada span Catmull-Rom por desviación muestreada respecto a la cuerda, con tolerancia espacial y máximo dyádico configurable hasta 32; al tocar el cap no afirma que se cumpla el error. El modo entero mantiene subdivisión uniforme. Añadí prueba de refinamiento/cap inválido y documenté los límites; sin ejecución Blender.
- Fase 1/2: `surfaces.sweep` ahora persiste `asset_sweep_parameter` por vértice, normalizado en el dominio de spans de puntos de control, incluso con densidad adaptativa. `bind_weights_by_sections` lo lee si se omiten coordenadas explícitas. La serpiente fixture deja de inferir rings por índice y usa el atributo común; añadí cobertura de orden/valores, binding automático y rechazo cuando falta el atributo. Aún sin Blender/tests funcionales.
- Fase 2: `voxel_union` audita la salida remallada y ahora falla con rollback si no resulta un shell cerrado manifold con volumen outward estable. Adjunta `voxel_union_report` con fuentes, transforms/modifiers evaluados, bounds, resolución, estimate de celdas y métricas de shells conectados, degenerados y coordenadas finitas; docs aclaran que esto no preserva UV/materiales/pesos ni acredita deformabilidad. Extendí el fixture existente para revisar reporte y métricas, sin ejecutarlo en Blender.
- Fase 2/3: `surfaces.resample_sweep` hace retopología longitudinal pre-rig, interpola anillos, conserva el parámetro de control, caps, material y parent/transform; ahora re-genera UV con `smart_uv_unwrap` existente y margen configurable en lugar de transferir el unwrap anterior. Rechaza UV fuente, weights, shape keys y modifiers; cobertura positiva/negativa añadida, sin ejecutar Blender.
- Handoff: `validate` incorpora los reportes `voxel_union` a `validation.json`, coteja conteos, SHA-256 de coordenadas/conectividad y matriz mundial para detectar ediciones que preservan cardinalidad, y emite diagnósticos estructurados si el reporte queda inválido/obsoleto. Export copia el resumen a `roblox-import-manifest.json`, schema y gate staged cotejan el resumen contra el `validation.json` hasheado. Sin pruebas funcionales.

- Fase 0: el reporte de compatibilidad Blender ahora adjunta path relativo, tamaño y SHA-256 para validation, render report, inspecciones binarias GLB/FBX y manifest. El gate de smoke sólo aprueba si esos cinco artefactos tienen evidencia íntegra no vacía; schema actualizado. No cambia el estado de la matriz. `py_compile`, parseo JSON y `git diff --check` pasan; no ejecuté smoke ni pruebas funcionales en esta ronda.

- Fase 1: `solve_fabrik` ahora rechaza segmentos iniciales de longitud nula incluso cuando se proporcionan longitudes objetivo, evitando normalizar direcciones indefinidas. Añadí al test Blender existente cobertura para cadena alcanzable y entrada degenerada; se deja sin ejecutar para la ronda funcional acordada.

- Fase 4: el preflight de LOD reconoce movimiento en la cadena de padres por acciones, drivers o constraints, además de armatures y parent tipo hueso. Los rigs rígidos animados ya requieren `lod_deformation_check` por frames antes de exportar LOD. Revisión estática solamente; smoke Blender pendiente.

- Fase 4: `lods.json` ahora declara asset y evidencia SHA-256/tamaño para cada GLB/FBX. El CLI valida schema, orden y ratios contra `asset.json`, confinamiento de rutas, integridad de archivos y conjunto exacto de outputs antes de aceptar la operación. Parseo/esquema y export funcional pendientes.

- Fase 4: tras validar el nuevo manifiesto y todos sus binarios, el CLI retira directorios numéricos `lod-N` que quedaron fuera de los ratios vigentes. La limpieza ocurre sólo después del gate íntegro. Revisión estática; export funcional pendiente.

- Fase 0/4: CI compila `library`, `tools` y `tests` con Python en ambos runtimes de la matriz antes de correr los contratos; detecta errores sintácticos de módulos Blender incluso en runners sin Blender. El workflow no se ejecutó localmente en esta ronda.

- Fase 3: el manifest PBR registra el índice UV del atlas por malla y el gate exige que todos los texture bindings GLB usen ese mismo `texcoord`; evita aceptar mapas correctos ligados a otro UV set. Schema actualizado; sólo revisión estática, bake/GLB funcional pendiente.
- Fase 3: aislé el cotejo UV↔GLB en un validador Python puro y añadí casos positivos/negativos a los contratos CLI para una referencia al UV set incorrecto. Sin ejecución de tests en esta ronda.

- Fase 1: `animations/manifest.json` ahora expone por clip el estado de round-trip, recuento de bindings verificados, nodo/ruta por canal y rango de frames FBX. El exportador y el gate staged cotejan ese resumen contra la inspección detallada; schema actualizado. Sólo revisión estática, falta export/reimport funcional.

- Fase 1: canales GLB con nodos sin nombre ya conservan binding usando `Node_<index>` y `source_node_index`; el export aborta si el total de bindings no iguala los canales inspeccionados. Para FBX el índice queda null cuando el inspector no lo aporta. Sin smoke funcional.
- Fase 1: el gate CLI verifica que los conteos de bindings y verificaciones coincidan con la evidencia por canal; GLB exige que todo canal inspeccionado esté representado y FBX exige estado `pass` sólo si todos los bindings pasaron el round-trip. Casos positivos/negativos añadidos, sin ejecutar la suite aún.
- Fase 1: amplié el enum del esquema de animación para admitir rutas GLTF `translation` y `rotation` junto a las rutas de origen Blender/FBX; añadí un contrato CLI con un manifest GLB mínimo. Sin ejecutar la suite en esta ronda.

- Fase 4: la detección de LOD articula también NLA tracks, no sólo acción activa/drivers/constraints; el pipeline además requiere el chequeo temporal si se declararon joints Roblox runtime aunque no tengan keys Blender. Los assets sin rig ni animación siguen exentos. Sin Blender funcional.
- Fase 1: el manifest GLB nombra el origen temporal absoluto y comprueba que duración = final − inicio; el rango real en segundos queda copiado al manifest de subida y el gate rechaza drift. Casos de contrato añadidos; suite/export funcional pendiente.

- Fase 4: benchmark `start` registra SHA-256 del diff tracked y el contenido de untracked no ignorado; `benchmark_series` incorpora esa huella y marca inelegible la serie si no puede obtenerla. README actualizado y cobertura de separación entre worktrees añadida; sin correr suite.
- Fase 0/4: la inspección GLB ahora rechaza URI de imagen externa vacías, absolutas, con traversal, esquema/host/query/fragment o barras invertidas, y bloquea symlinks que salen del directorio del GLB. El gate de texturas staged coteja cardinalidad, campos de recurso, identidad, URI y hash/tamaño del archivo externo empaquetado entre GLB, manifest e inventario. Compilación estática y `git diff --check` pasan; se posponen pruebas funcionales según la ronda acordada.
- Fase 2: el backend SDF añade toro de anillo orientado al eje Z y `offset` firmado (dilatación/erosión), con validación finita/radial; catálogo y README actualizados y asserts focales añadidos al fixture Blender. Sin ejecución funcional; `py_compile`, JSON del catálogo y `git diff --check` pasan.
- Fase 2: añadí al fixture SDF casos de transformación compuesta con rotación Z de 90° y escala no uniforme, verificando centro y superficie transformada; las pruebas quedan escritas pero sin ejecutar hasta la ronda funcional acordada. El toro conserva convención XY/eje Z de `geometry.torus`.
- Fase 2: `loft` y `sweep` aceptan `max_vertices` (default 500 000, hard cap configurable 1 000 000); el loft verifica el producto secciones×perfil y sweep uniforme estima el total antes de construir. El adaptativo aborta al emitir un anillo que rebase el cap. Añadí rechazos focales al fixture y documenté/cataló el presupuesto; sin ejecutar Blender/tests, conforme a la ronda aplazada.
- Fase 2: añadí a `revolve` el mismo `max_vertices` opcional (default 500 000); estima `len(profile) * segments` antes de construir anillos y transmite el límite a loft. Fixture y README actualizados. `py_compile`, catálogo JSON y `git diff --check` pasan; pruebas funcionales siguen aplazadas.
- Fase 2/4: `resample_sweep` ahora preflighta límites configurables de vértices, caras y loops (coste UV), antes de generar secciones; defaults 500k/500k/2M, hard caps 500k/1M/4M. El reporte registra cardinalidades de salida y budgets. Añadí casos focales de rechazo sin objetos parciales; fixture pendiente de ejecución funcional.
- Fase 2: corregí el orden del gate de `loft`: antes copiaba todas las secciones y sólo después comparaba el total con `max_vertices`. Ahora consume secciones y puntos incrementalmente, acota incluso el primer anillo según el mínimo de dos secciones y rechaza sin consumir los puntos de anillos que excederían el presupuesto; `closed_profile` también exige bool real. Añadí fixture con iterador prohibido para el anillo fuera de presupuesto. `py_compile` y `git diff --check` pasan; sin ejecución Blender.
- Fase 2: `revolve` ahora exige bools estrictos para `cap_start`/`cap_end`. Extendí el fixture de tapas para verificar shell manifold y volumen signed positivo en un revolve capped y en un sweep capped de perfil cóncavo, además del rechazo de flag no booleano. `py_compile` y `git diff --check` pasan; pruebas funcionales pendientes.
- Fase 2: adelanté budgets de asignación en `sweep` y `revolve`: perfil, ruta y escalas se consumen con límites antes de copiarlos completos; el count de path se deriva de max_vertices/profile/subdivisions, y el perfil de sweep se topa en 4096 por la validación cuadrática de polígonos cerrados. Fixtures con generators prohibidos cubren corte temprano; `py_compile` y `git diff --check` pasan, sin Blender.
- Fase 2: `membrane` acepta `max_vertices` (default 100k, máximo 100k), calcula primero el máximo de estaciones según chord/span y limita el consumo incremental de ambos bordes y de cada punto 3D antes de generar secciones. Valida nombre único y pasa el cap a loft; fixture verifica rechazo temprano sin objeto parcial. README y catálogo actualizados; estática pendiente de cierre, sin Blender.
- Fase 2: validé que coordenadas de `loft`/perfiles y puntos de `sweep`/`revolve` se mantengan en el rango representable de mallas float32 de Blender; `sweep` comprueba conservadoramente extensión centro+radio×escala en cada estación e interpolación Catmull-Rom, rechazando overflow antes de `loft`. Fixture añade escala 1e308 y verifica que no quede objeto. Sin Blender funcional.
- Fase 2: `membrane` ahora aplica rango float32 a camber, dirección y estaciones, y valida cada coordenada interpolada de borde+camber antes de materializar el loft; previene overflow aunque los argumentos individualmente sean finitos. Fixture añade camber límite que desborda al sumarse al borde. `py_compile`, JSON catálogo y `git diff --check` pendientes de cierre, sin pruebas funcionales.
- Fase 2: completé el gate float32 del sweep al validar los puntos ya calculados con el marco transportado justo antes de anexar cada sección, además del bound radial centro+escala. Así cubre rounding/frame math y previene pasar coordenadas no representables a loft. `py_compile` y `git diff --check` pasan; test funcional aplazado.
- Fase 2: el contrato de escalas de `sweep` ahora exige cada factor y cada interpolación positiva dentro del rango float32, además del límite geométrico perfil×escala. Añadí fixture con perfil diminuto y escala 1e308 para cubrir el caso en que el producto geométrico podría parecer finito aunque el factor no sea representable. README y estática actualizados; sin Blender/tests.
- Fase 1/2: `bind_weights_by_sections` valida metadatos sweep, atributo POINT FLOAT, uniformidad del parámetro dentro de cada anillo y avance estrictamente creciente entre anillos desde 0 hasta 1; rechaza antes de modificar pesos. Añadí fixture para anillos repetidos y no uniformes, verificando que los vertex groups/modifier no cambien. Docs actualizadas; `py_compile` y `git diff --check` pasan, Blender funcional pendiente.
- Fase 1/2: el binder limita spans a 1024 y consume `section_coordinates` hasta vértices+1 para detectar exceso, evitando copias de iterables no acotados; rechaza mallas vacías. Fixture comprueba el corte exacto de un iterable con valores extra y que el rig no se modifique. Docs de rigging actualizadas; `py_compile`/`git diff --check` pasan.
- Fase 1/2: optimicé `bind_weights_by_sections` con bisect sobre starts/ends validados: pesos evalúan solo span contenedor y vecinos (suficiente porque transition no supera media del span menor), etiquetas regionales seleccionan por end preservando la política de borde anterior. Coste por vértice baja de recorrer todos los spans a O(log spans)+constante. Documentación actualizada; py_compile y diff check pendientes de cierre, sin tests.
- Fase 1/2: el cálculo de `section_region_allowed_bones` ya no cruza cada región con todos los spans. Acumula bounds por región en una pasada y usa bisect en ends/starts para obtener exactamente los spans que intersectan los bounds expandidos por transition; preserva intervalos inclusivos previos. `py_compile` y `git diff --check` pendientes de cierre; no funcional.
- Fase 1/2: `bind_weights_by_sections` crea vertex groups solo para huesos presentes en spans; al limpiar, retira asignaciones previas de grupos deformables del mismo armature aunque estén fuera de spans, sin crear grupos vacíos ni tocar grupos ajenos. Fixture añade armature con hueso deformable no usado y comprueba que no se cree su grupo. `py_compile` y `git diff --check` pasan; runtime pendiente.
- Fase 1/2: quité las listas completas `planned_weights` y `old_assignments` del binder de secciones. Hace una pasada de preflight sin mutar y vuelve a calcular pesos por vértice al aplicar; limpia asignaciones previas por vértice. Mantiene rechazo antes de mutar para coordenadas/span/pesos inválidos y reduce memoria auxiliar de pesos de O(vertices×influencias) a O(influencias por vértice). Docs actualizadas; `py_compile` y `git diff --check` pasan, funcional pendiente.
- Fase 1/2: el binder ahora rechaza un hueso repetido en spans diferentes (evita pesos duplicados para el mismo vertex group) y valida transición/coordenadas/span numéricos grandes con helper finito seguro ante OverflowError. Fixture cubre hueso repetido y coordenada 10**1000; documentado. `py_compile` y `git diff --check` pasan, funcional pendiente.
- Fase 0/2: validate Roblox ahora emite `MESH_SURFACE_POLICY_REQUIRED` por cada malla sin `topology_validation.surface_policy`; falla si el asset ya declara `parts`, mientras manifests legacy sin grafo reciben warning de migración para conservar compatibilidad. La documentación de geometría explica la política. No se ejecutó Blender ni suite funcional por la ronda aplazada; falta incorporar cobertura a la siguiente ejecución focal.
- Fase 1: endurecí el harness Roblox de animación: cache descarta tracks invalidados, `setId` libera una carga previa, `play` valida fade/weight/speed finitos, y el ciclo conecta `Ended` al iniciar reproducción para limpiar la instancia Animation al terminar. La limpieza desconecta eventos y `release` detiene/limpia. Basado en la API oficial actual de Animator/AnimationTrack; añadido contrato textual. Sin ejecución Studio ni tests funcionales.


- Louvre / iteración de interiores: contrasté el briefing con el mapa oficial del museo de diciembre de 2026. La fuente confirma cinco niveles comunicados, tres alas y recepción/Hall Napoléon bajo la pirámide en −2; la pirámide invertida corresponde al acceso subterráneo Carrousel. Extendí el modelo procedural con losas de galerías en −2/−1/0/1/2, particiones, escaleras/ejes de elevador conceptuales, marcos de obras, vasijas, figuras estáticas de visitante/cámara y relleno de luz interior. `asset.json` declara nuevas partes y altura total declarada 71 m. Blender 5.2.2 `studio.py quality louvre ... --force-target`: build/validate/render/export pasan; walkability exterior/patio vuelve a pasar (5,497 celdas alcanzables, 93.2% patio). Se generaron siete vistas y `evidence/louvre-20261218/louvre-vistas-estudio.png`. Inspección visual revela que el nivel subterráneo es todavía bloque esquemático y la galería/interconexión vertical no está validada en Roblox; pirámide principal ajustada a 35×21 m y añadí tres corredores bajo rasante más una pirámide invertida conceptual en el trayecto hacia Carrousel; el nuevo volumen bajo rasante mide 70.45 m y el manifiesto declara 71 m. No marcar listo ni como reproducción exacta. Referencias oficiales consultadas: mapa diciembre 2026 https://api-www.louvre.fr/sites/default/files/2026-12/Plan_%20Louvre%20_EN_%2012-2026.pdf y ficha de pirámide https://musee.louvre.fr/en/explore/the-palace/a-pyramid-for-a-symbol.


- Ronda de verificación V3 (19 dic 2026): pasaron `test_geometry_v2.py` (4), `test_cli.py` (36, repetida con `ResourceWarning` elevado a error), `test_glb_inspect.py` (4), `test_roblox_animation.py` (2), `test_roblox_effects_serialization.py` (1), `test_v3_regressions.py` (1), `test_rocket_launcher.py` (5) y `test_scar_l.py` (4). El test de bake PBR se omite por falta de Cycles en Blender 5.2.2. Detecté y corregí el cierre del pipe `git diff` en `repository_worktree_fingerprint`, eliminado el `ResourceWarning`; los 36 tests CLI pasan después del arreglo. Además, `test_generate_from_registered_library_creates_editable_asset` pasó aislado en 98.777 s: el run anterior estaba trabajando en renders/exports y no era un bloqueo. La suite completa de integración aún no está certificada en esta ronda. `quality serpent --target roblox --force-target` pasa sin warnings después de declarar políticas topológicas solid para cuerpo skinned, cabeza y ojos. La pose/skinning pasa; GLB conserva 27 canales, FBX idle pasa round-trip y el motion sheet muestra poses de frames 1/7/13/19/25. Playback Roblox sigue pendiente. Louvre no tiene todavía walkability multinivel ni prueba de colisiones Studio.

- Revisión Louvre (18 dic 2026): corregí las losas de galería para dejar huecos compactos de núcleo, incorporé la planta 0, di suelo continuo al Hall Napoléon bajo la pirámide y rehice las escaleras como U con huella 28 cm/contrahuella 18 cm; los árboles del acceso ahora apoyan su copa sobre el tronco y quedan en una sola fila sobre la explanada. Eliminé las franjas verdes que cruzaban la Cour y reduje vasijas a escala de visitante. `quality louvre --target roblox --force-target` pasa con Blender 5.2.2. `check_walkability.py` exige soporte de suelo por raycast a la cota esperada y mide cinco cotas con clearance a paso de 2 m: las alas pasan su conectividad interna (95–100%). Esto no certifica cruces entre alas ni locomoción por escaleras en Roblox. Regeneré siete PNG y la hoja `projects/geometry-v2-demo/assets/louvre/evidence/louvre-20261218/louvre-vistas-estudio.png`. La revisión visual todavía clasifica escaleras/vestíbulo subterráneo como blockout esquemático; el test de suelo elevado de Roblox Studio sigue pendiente.

- Fase 1: añadí `compile_motion_actions` y `schemas/motion-actions.schema.json`: compila `bend`, `coil`, `flutter`, `idle`, `open_close` y `hover` dirigidos a huesos explícitos en pistas completas del `RigMotionSpec`, y reutiliza `build_rig_motion` para producir clips Blender editables. Prueba focal Blender 5.2.2 `test_motion_action_compiler_builds_complete_editable_rig_clips` pasa (incluye fase de cola, flap, apertura/cierre, root hover preservado y rechazos sin efectos secundarios); suite CLI 36/36 pasa. Los verbos `look_at`, `reach`, `step`, IK, eventos/contactos y el harness/playback Studio siguen abiertos; esto no cierra fase 1.

- Fase 1: amplié `compile_motion_actions` con `look_at`: usa la pose de reposo (dirección head→tail, roll y punto objetivo en espacio local del armature) para hornear una transición no cíclica con blend suave, sin tracking por frame. Blender 5.2.2 evalúa dos orientaciones ortogonales y un hueso con roll no cero hacia los targets (prueba focal pasa); rechazo de target coincidente con el head y de clip loop. Se documenta que un padre animado rompe el supuesto estático. La validación del schema con Draft 2020-12 y CLI 36/36 pasan después del cambio; todavía falta verificar un export/reimport real del clip look_at y no hay playback en Studio.

- Louvre: quité las tres pirámides pequeñas que aparecían sobre las fuentes, despejé el eje del pórtico y corregí el apoyo de las figuras. Cubrí los túneles bajo rasante con 2.1 m de altura libre; el clearance en −1 había fallado cuando el techo invadía el piso y vuelve a pasar tras bajar la cubierta. Separé marco, lienzo y pigmentos de los cuadros; actualicé cámaras y PNG de evidencia. Blender 5.2.2 `quality louvre --target roblox --force-target` y `check_walkability.py` pasan en cinco cotas (95.3–100% de conectividad por ala). La lámina sigue mostrando una maqueta estilizada, no una réplica interior realista; cruces entre alas, escaleras y colisiones siguen pendientes de Studio.

## V4 — inicio de animación universal

- Añadido `library/blender/motion.py`, evaluador independiente de Blender con bindings semánticos, clips temporizados, canales escalares de articulación, estados discretos, interpolación lineal/suave/escalón, prioridad override y eventos. Rechaza canales no implementados y escrituras con prioridad ambigua. Es una base parcial: aún faltan integración con el pipeline, puerta, backend Roblox y demás fases V4.
- Pruebas funcionales aplazadas por instrucción del usuario para la sesión con Luna; no se afirma validación de ejecución ni compatibilidad Studio.

- V4: agregado generador `library/blender/roblox_mechanism.py` para un controlador Luau reutilizable de articulaciones Motor6D existentes: binding explícito por `AssetGeneratorJointId`, exclusión de controladores duplicados, transición suave desde posición actual, interrupción, reset y liberación. Es código preparado; aún no está conectado al export ni verificado en Studio. Pruebas aplazadas por petición del usuario.

- V4: el exportador acepta `mechanism_motion` con bindings a Motor6D declarados y clips de valores finales; valida referencias y números, genera runtime/config, incluye ambos en el inventario y registra sus salidas e invalidación en CLI. La guía de rigging documenta configuración y uso. Pendiente fixture de puerta, esquema/CLI de autoría y verificación funcional en Blender/Studio; pruebas aplazadas para Luna por indicación del usuario.

- V4: creado proyecto `motion-reference` y fuente editable `industrial-door`: marco, hoja, pivote, ciclo Blender y configuración de clips Motor6D open/close. Es preparación sin build ni verificación; el eje de destino, contacto con marco y reproducción requieren comprobación posterior en Blender/Studio. Pruebas aplazadas por indicación del usuario.

- V4: añadido `animate --spec` al CLI y compilación desde MotionSpec a `mechanism_motion`, con binding a Motor6D declarados, escritura atómica y dependencia del JSON para invalidación. La puerta incluye `motion.json`; el backend rechaza timelines, loops y eventos que aún no puede representar fielmente. No se ejecutó el comando ni pruebas por la instrucción de reservarlas para Luna.

- V4: `animate` registra ruta y SHA-256 del MotionSpec; `check_metadata` exige dependencia segura, hash vigente y equivalencia con la compilación actual. Cambiar el JSON obliga a recompilar antes del flujo estándar. Sin ejecución funcional por solicitud de pruebas posteriores con Luna.

- V4: `inspect_motion` ahora mide articulaciones respecto al padre evaluado por defecto, conserva espacio mundial para raíces, anchors y contactos, y admite `motion_check.joint_space=world` explícito. El reporte declara los espacios; se rechazan matrices de padre singulares. Pendiente prueba Blender del hijo inmóvil con padre animado y regresión de rigs existentes, aplazadas para Luna.

- V4: añadido `retarget_rigid_gait` al núcleo independiente de Blender para remapear roles/cadenas explícitas de una marcha IK, escalar stride, clearance y tolerancia por longitud de pierna y conservar fases/cadencia. El resultado se conecta con `apply_rigid_gait_spec`; falta ejecutarlo y evaluar contactos sobre dos proporciones, reservado para Luna.

- V4: añadido generador `roblox_destruction.py` para reproducir trayectorias cinemáticas locales de hasta 64 piezas prefracturadas mediante un solo Heartbeat, bindings por ruta única, protección contra doble ownership y reset de pose/colisión/anclaje. Es una ruta A preparada; faltan integración/export, preview Blender, ejemplo y prueba en Studio. La ruta física/híbrida sigue pendiente. Pruebas reservadas para Luna.

- V4: `destruction_motion` ahora se valida al exportar y genera sidecar JSON y controlador cinemático Luau, incluidos en inventario e invalidación. La validación limita piezas/claves, exige pose inicial intacta y coteja nombres únicos en GLB; paths de importación aún requieren revisión Studio. No se ejecutaron build ni pruebas, reservados para Luna.

- V4: creado `motion-reference/collapse-pavilion` con pabellón modular de 16 piezas, preview de derrumbe por keyframes y trayectorias cinemáticas de 15 fragmentos para el export. Ejes de runtime y paths son supuestos pendientes de comprobación en Studio; caída y contactos no han sido validados. Sin simulación física ni polvo todavía. Pruebas aplazadas para Luna.

- V4: agregado generador de release físico server-side para piezas independientes y ancladas, con límite de 32, ownership del servidor, reset y protección frente a conexiones. Es una base para ruta B; no libera welds ni está integrada al export ni probada en Studio. Pendiente ruta híbrida y ejecución con Luna.

- V4: integrado `physical_release` en el paquete con validación de nombres exportados, presupuesto y exclusión de piezas cinemáticas. Pabellón distribuye tres techos a física y doce paneles a trayectoria; los controladores se invocan por separado, sin coordinación automática aún. Sin pruebas ni importación; pendientes para Luna.

- V4: agregado coordinador híbrido generado cuando un asset declara destrucción cinemática y liberación física; agrupa inicio/reset/destrucción y trata de revertir ambos grupos si falla el inicio. El estado de asentamiento solo cubre el grupo cinemático. Sin ejecutar en Studio ni probar, según instrucción de reservar pruebas para Luna.

- V4: preparado fixture `gait-biped` con dos cadenas de piernas, gait IK existente y parámetro de altura para dos escalas. Es fuente sin ejecutar: movimientos, contactos, alcance del solver y export no verificados; faltan clips y runtime. Pruebas y revisión visual reservadas para Luna.

- V4: el fixture bípedo ahora declara rig rígido, Motor6D para rodillas/caderas y WeldConstraint para pies/cuerpo, con Attachments en pivotes y root de ensamblaje. Fuente reorganizada para conservar componentes rígidos separados. Rebuild y cotejo del mapping pendientes tras detectar que la exportación previa no contenía joints de Studio.

- V4: extendido el backend MotionSpec de mecanismos a estado `effect_state` (Light/Neon por ID semántico) y eventos booleanos sobre el mismo timeline; `animate` comprueba IDs de efecto declarados, y el runtime conserva el estado solicitado al alternar el master. Continúa rechazando loops, root motion y eventos no booleanos, que aún requieren otros backends. Prueba Studio de identidad de FX y replicación aún pendiente.

- Louvre (18 dic 2026): continué la revisión por los objetos raros reportados. Blender 5.2.2 `quality --target roblox --force-target` pasó con build, validate, render y export actuales; el muestreo `check_walkability.py` sobre el modelo recién construido pasó en cinco niveles, con 100% de conectividad local norte/sur y 95.3–95.6% en alas este/oeste. Regeneré nueve PNG de detalle y los inspeccioné: las vistas subterráneas y la galería siguen fallando por oclusión/recortes y escala; cambiar cámara no arregló la geometría/layout, así que descarté esas imágenes como evidencia. Actualicé README, changelog y `evidence/.../README.md` con el defecto y el trabajo necesario. La revisión visual de la entrega exportable quedó `current`, pero evalúa solo el exterior y no aprueba interior. Pendiente: rediseñar planta y secciones interiores, colocar arte dentro de habitaciones transitables, probar conexión de alas/escaleras y colisiones en Studio; no afirmar terminado.


## V4 - validación Blender 5.2.2 (18 dic 2026)

- Puerta industrial: build/validate/render/export pass; dos clips FBX con round-trip verificado. GIF/MP4 de poses disponible. El Luau de Motor6D/efectos no se ejecutó en Studio en esta sesión.
- Bípedo: gait IK pasa con pies conectados y hombros animados; metadatos Motor6D/canales incluidos. Retarget del mismo source a 8 studs pasó con dimensiones escaladas; fixture restaurado a 6. GIF, MP4 y comparación PNG guardados. Bloqueo: sigue siendo blockout; faltan mirada dirigida, idle/turn y prueba de runtime Studio.
- Pabellón: quality completo pass; hoja y GIF/MP4 confirman secuencia intacto->colapso. Ruta híbrida declarada: 12 fragmentos cinemáticos + 3 techos liberados a física; no hay polvo. Requiere ejecutar colisiones, aterrizaje, reset y cleanup en Studio.
- Araña multipodal: quality pass luego de expresar `expected_motion=0` y `joint_space=local`; se conservan rotación mínima por articulación y contactos en espacio mundial. Deriva máxima observada <0.0001 frente a tolerancia 0.01. GIF/MP4 de muestras generado.
- La conexión de Roblox Studio no respondió durante esta ronda; según el flujo acordado, la prueba real se hará cuando el usuario cambie a Luna. `git diff --check`, la suite focalizada y la compilación estática pasan en esta actualización.
- V4 Fase 4: regenerados dragón y serpiente en Blender 5.2.2. El dragón pasa con FBX `idle` round-trip y seis pivotes locales de cola/alas; la serpiente pasa su canal skinned `idle`. Se guardaron hojas y GIF/MP4 de poses. La araña multipodal también pasa con 24 articulaciones y contactos mundiales. Ninguno tiene playback runtime en Studio confirmado.
- Cierre técnico de esta ronda: `pytest tests/test_motion.py` 6/6; `compileall library/blender tools` y `git diff --check` pasan. Puerta, bípedo, pabellón, araña, dragón y serpiente cuentan con previews de movimiento; hay seis MP4 muestreados y contact sheet general. Esta evidencia procede de Blender, no de Studio. Pendiente empaquetar/ejecutar las verificaciones Studio de Motor6D, root motion, efectos, física/reset, rig y animación deformada; el conector de Studio no respondió en esta sesión y el usuario avisará al cambiar a Luna.
- V4 generalidad: `mechanical-jellyfish` también pasa quality 5.2.2 tras actualizar su target profile y deja MP4/GIF de flotación del root. No cuenta como movimiento de tentáculos: esas curvas permanecen estáticas; no se amplía su rig en esta vuelta.

- V4 Fase 2: añadido neck Motor6D y canal de estabilización de cabeza al bípedo; el FBX `walk` sigue pasando round-trip. Retarget 6/8 studs volvió a pasar tras escalar explícitamente el delta de root junto con stride. Tres configuraciones de `run` fallaron con 64 iteraciones; la misma marcha pasó al subir a 128 iteraciones sin cambiar tolerancia ni geometría.
- V4 runtime: revisión de `roblox_mechanism.py` detectó que `effectRequested` se indexaba antes de inicializarse, bloqueando `bind` con efectos. Se movió su inicialización antes del resolver y se agregó una aserción focal de orden; `tests/test_motion.py` (6/6), `compileall` y quality puerta pasan, incluido módulo exportado actualizado. Requiere repetir comportamiento real en Studio con Luna.

- V4 Fase 2, continuación: `run` ahora está integrado como clip FBX separado de 0.75 s, mientras `walk` dura 1.0 s; ambos round-trip pasan a 6 studs y 8 studs con el mismo source/retarget. La hoja de movimiento distingue ambos ciclos y el fixture queda a 6 studs. Idle, turn y reproducción Studio siguen pendientes.


- V4 Fase 2, biped completo en Blender: se agregaron `fbx_clips[].active_joints` al contrato de asset y a manifests de importación/animación. El export comprueba unicidad, pertenencia al inventario Motor6D y bindings round-trip por clip; si se omite, conserva el gate legacy de todos los joints. Prueba de schema focal añadida. `quality gait-biped --target roblox --force-target` pasó en Blender 5.2.2 con walk (7 nodos), run (7), idle (3; piernas quietas), 12/12, 12/12 y 3/3 bindings verificados. El mismo fixture pasó a 6 y 8 studs y quedó restaurado a 6. Hojas PNG, GIF muestreado, MP4 y comparación de escalas actualizados. Playback sigue pendiente de Studio/Luna; turn y mirada dirigida siguen pendientes.

- V4 runtime de mecanismos: corregí dos fallos de estado. `Play` ya no borra `effectRequested` después de aplicar los valores iniciales del clip; el master switch conserva el estado pedido durante la transición. `bind` ahora resuelve todos los IDs y verifica duplicados antes de reservar joints o cambiar efectos, para que un binding fallido no deje recursos bloqueados. Prueba focal ampliada dentro de `test_runtime_preserves_master_state_and_physical_properties`; `tests/test_motion.py` 6/6, `py_compile` y `git diff --check` pasan. `quality industrial-door --target roblox --force-target` pasó (build/validate/render/export) y el módulo incluido refleja la corrección; la validación de comportamiento Roblox sigue para Luna.

- Preparé `projects/motion-reference/STUDIO_VALIDATION.md` como checklist único para la siguiente sesión con Luna: import/IDs, orden de módulos, repetición e interrupción de puerta, master de efectos, publicación/playback de los tres clips del bípedo, física/reset/cleanup del pabellón y registro de evidencia. Está marcado pendiente, no simula aprobación Studio.

- V4 Fase 2: añadido clip one-shot `look` de 1 s al bípedo (yaw local del cuello, hold breve y retorno suave), declarado con `active_joints=[neck]`. Hoja visual inspeccionada; corregí el eje inicial que cabeceaba y generé yaw vertical. `quality gait-biped --target roblox --force-target` pasó con los cuatro clips en 6 y 8 studs, round-trip FBX incluido; el fixture se restauró a 6. Se actualizaron GIF/MP4/PNG comparativo y contact sheet general. El giro corporal completo y look-at a target aún faltan; Studio pendiente de Luna.

- V4 Fase 3 runtime: release físico ahora monitorea reposo con una sola conexión Heartbeat compartida, transición a `settled` tras 0.75 s por debajo de 0.1 studs/s y rad/s, y cleanup de conexión al reset/interrupción. Reset pone velocidades lineal/angular en cero y restaura la pose/propiedades. El coordinador híbrido diferencia fin cinemático, físico y conjunto. `tests/test_motion.py` 6/6 y `quality collapse-pavilion --target roblox --force-target` pasan; la física/umbral real siguen pendientes de Studio/Luna.

- V4 Fase 2: probé un giro corporal one-shot en el bípedo, pero el export falló la validación de inventario de objetos animados. Retiré el clip experimental y reconstruí el set estable: Blender 5.2.2 `quality gait-biped --target roblox --force-target` vuelve a pasar con walk/run/idle/look. El gate ahora registra la declaración y la jerarquía que recibe el inspector para localizar la discrepancia en la siguiente iteración. No hubo prueba en Studio.

- V4 Fase 2: añadí `create_look_at_action`, un autor de acciones aisladas para apuntar una articulación rígida (`-Y` adelante, `+Z` arriba) a un objetivo mundial con transición de entrada y hold. El bípedo ahora declara un clip `look-at` de neck con target escalado por altura. Es código sin ejecutar según la planificación de pruebas con Luna; build, dirección visual, FBX round-trip y playback aún no están verificados.

- V4 Fase 2: reutilicé el aim en el root para un clip `turn` independiente de 180° que transforma la jerarquía completa, y amplié `active_joints` con los siete joints movidos por herencia. El manifest/checklist ahora contienen seis clips. No ejecuté build, FBX inspection ni Studio; turn queda explícitamente sin verificar con Luna.

- V4 Fase 3: añadí bursts de polvo ParticleEmitter al release físico híbrido. Los bindings se validan contra IDs reales de `roblox-effects.json`, exigen emisores desactivados/Rate 0 y limitan número de bursts y partículas; el runtime emite al liberar y `Reset()` llama `Clear()`. El pabellón configura tres bursts de 36 partículas alojados en los techos. No ejecuté Blender ni Studio; emisión, visibilidad y reset quedan pendientes con Luna.

- V4 Fase 3: el coordinador híbrido ahora propaga `interrupted`, `reset_failed` y errores de subcontrolador; conserva actualizándose los estados transitorios `kinematic_settled`/`physical_settled` hasta que ambos terminen, y reporta `destroyed` tras cleanup completo. El checklist añade interrupción/recovery. No ejecuté pruebas Luau/Studio, reservadas para Luna.

- V4 efectos: amplié `effect_state` de mecanismos a bindings `particles` además de Light/Neon. El export valida que el `kind` corresponda al registro real del `roblox-effects.json`; Luau resuelve el ParticleEmitter por ID, mantiene atributos `IntendedEnabled` alineados con el master switch y restaura valores/atributos originales en Reset/Destroy. El mismo cleanup corrige la restauración previa de neón en `Destroy`. Schema y docs actualizados. No probé el backend, reservado para Luna.

- V4 efectos: extendí `effect_state` a `Beam` y `Trail` además de Light/Neon/ParticleEmitter; validación de tipo, binding por ID, master switch y restauración de `Enabled`/atributos usan el mismo runtime. Sin pruebas de compilación ni Roblox, reservadas para Luna.

- V4 MotionSpec: el backend de mecanismos ahora compila clips cíclicos sin root motion, interpola curvas numéricas multi-clave con extremos coincidentes, repite pistas escalonadas de efectos y eventos por ciclo, y limita saltos extremos de ciclo. El root motion sigue reservado para otro backend. No ejecuté pruebas ni Luau, reservados para Luna.
- V4 MotionSpec: añadí `warning-cycle` al ejemplo de puerta para ejercitar curva cíclica de joint, pulsos de luz y eventos repetibles sobre bindings reales; actualicé el checklist Studio. El rebuild/preview/export de este nuevo clip y la reproducción quedan pendientes de Luna.

- V4 Fase 4 flexible: el caso `mechanical-jellyfish` ahora define cuatro tentáculos como cadenas rígidas de tres segmentos con retraso de fase base-punta, doce bindings Motor6D, acciones y clip FBX `wave`; conserva cuatro tentáculos curvos estáticos y el float del root. Manifest, canales GLB, validación de movimiento y checklist Studio añadidos. Los videos existentes son previos al cambio; build, round-trip y playback siguen pendientes de Luna.
- Revisión de ensamblaje del mismo fixture: añadí `shell` a `parts` con rol `root`/`root_container` y los doce segmentos con rol `body_part`; el contrato rígido exige que cada endpoint de Motor6D esté en el inventario. El root de ensamblaje queda declarado para el export; falta confirmarlo en Blender/Studio.
- Handoff de la medusa: precisé el uso de `AnimationController`/`Animator` y separé la verificación de los doce canales Motor6D de la traslación del Empty raíz. El export incluye root motion Blender, pero su reproducción Roblox aún no está demostrada ni tiene controlador dedicado.

- V4 MotionSpec: implementé el canal `root_translation` en compilación y runtime Luau de mecanismos. El export enlaza un solo root con `PrimaryPart`, acepta clips root-only y combinado con joints/efectos, interpola offsets locales y evita acumular desplazamiento entre reproducciones; `Reset`/`Destroy` restauran el pivot original. La conversión de unidades/ejes del sidecar se documenta en la entrada siguiente. La prueba Blender/serialización y Studio quedan pendientes para Luna; no ejecuté pruebas ni builds en Terra.

- V4 MotionSpec, integración de coordenadas y preview: las pistas root ahora generan acciones Blender de traslación local y el paquete Roblox convierte Blender Z-up a `(x,z,-y)` Y-up y aplica `export_scale` antes de escribir el sidecar. El MotionSpec conserva una sola curva fuente para preview y runtime. Pendiente regenerar/evaluar un fixture y probar en Studio con Luna; no corrí pruebas ni build.
- Añadí `mechanical-jellyfish/motion.json` como primer consumidor del canal: define `float-runtime` desde `jellyfish_root` hasta el binding Roblox `shell`; la guía ordena compilar el spec antes del rebuild y probar el root separado del Animator. Se deja como fuente pendiente, sin ejecutar `animate`, build o pruebas en Terra.
- El comando `animate` ahora coteja los root bindings con el único `parts[].role=root` declarado, además de validar Motor6D. Un ID root mal asignado se detecta antes de modificar `asset.json`, en vez de esperar al export. Sin pruebas ejecutadas.
- El handoff `roblox-import-manifest.json` ahora resume los clips del runtime de mecanismos, sus targets y la conversión Blender→Roblox aplicada al sidecar, y añade un checklist de Play/interrupción/Reset/Destroy. Su schema acepta el campo opcional para compatibilidad con manifests previos. Studio sigue pending; no corrí export ni validación de schema en Terra.
- El manifiesto de mecanismos ahora enlaza cada clip MotionSpec con su FBX de preview cuando existe; los clips solo de eventos/runtime declaran `preview_file: null`. El gate staged comprueba que todo preview anunciado aparezca entre las animaciones FBX empaquetadas. Sin export ni pruebas.
- El export genera también `motion-runtime-config.luau`, un ModuleScript que decodifica el JSON canónico y entrega la tabla requerida por `Runtime.bind`; se agrega a inventario/outputs y el checklist de Studio ya muestra el orden y llamadas `apply`/`bind`/`Play`. Pendiente probar el módulo en Studio; no corrí build ni pruebas.
- El gate staged ahora regenera de forma determinista el ModuleScript desde `motion-runtime.json` y compara su contenido exacto con `motion-runtime-config.luau`; una discrepancia en la tabla empaquetada rechaza el handoff. `git diff --check` pasó; Studio/Blender siguen sin ejecutar.
- El resumen por clip ahora incluye bindings concretos con IDs y tipos, eventos completos y mapeo del preview (target semántico → objeto Blender/track), además del archivo FBX. El gate staged reconstruye esos datos desde el JSON runtime y MotionSpec para detectar divergencias. Sin pruebas ni export.
- Los campos nuevos del resumen de clips y del ModuleScript quedan opcionales en el schema para conservar lectura de manifests generados por commits previos; el gate staged sí exige todos en exports nuevos. Sin validación de schema en Terra.
- Cada clip ahora separa `preview_export_status`, `fbx_round_trip_status` y `studio_playback_status`; el handoff deja el último como pending y la lista Studio aclara que un FBX existente/round-trip no prueba playback Roblox. El gate staged coteja los estados con sus artefactos y deja Studio pendiente hasta revisión real.
- El manifiesto incluye una ficha aún vacía para Studio (`studio_version`, `place_version`, `verified_at`, evidencia global) y estado/notas/evidencia por clip, más estado agregado pending/partial/pass/fail. La guía define fecha ISO 8601 y rutas de evidencia relativas al proyecto; todo se genera sin aprobar nada. Pendiente Studio.
- El schema ahora impide declarar playback pass/fail de un clip sin evidencia propia, exigir metadatos globales al cerrar la sesión y evita estados agregados contradictorios (por ejemplo `pass` con clips pendientes). Los exports nuevos siguen saliendo enteramente pending.
- El controlador de mecanismos ahora expone `Pause()`/`Resume()` sin reiniciar el tiempo de clip; `GetState()` incluye el indicador de pausa. Añadido el paso de Studio para verificar la pausa sobre una puerta real. Sin pruebas/builds; Luna debe comprobar pausa, continuidad y limpieza de conexiones.
- El compilador de mecanismos extrae el estado del evento de tiempo cero como `initial_state`; `Play()` lo publica inmediatamente. La puerta ahora declara `opening`/`closing` y mantiene `open`/`closed` como estados finales, para invertir el movimiento desde la pose vigente con dirección lógica explícita. Sin recompilar el paquete ni ejecutar pruebas; comprobar contrato y reproducción en Luna.
- MotionSpec acepta `joint_limits` relativos a la pose de reposo; la compilación rechaza curvas fuera de rango y Luau vuelve a exigir esos límites al aplicar el joint. La puerta declara tope de −0.02 a π/2 rad, que admite su pequeña oscilación y limita la apertura. Pendiente de comprobar visualmente eje/topes en Blender y playback en Studio con Luna.
- Corregí un desajuste de coordenadas entre preview y runtime: MotionSpec declara el eje de Blender, la preview conserva ese eje y el compilador transforma eje/signo al sistema Roblox (X→X, Y→−Z, Z→Y); límites y curvas siguen la misma conversión. El manifiesto declara conversión también para joints y el fixture de puerta usa Z local vertical. Sin regenerar renders/export ni pruebas; hay que confirmar dirección de apertura en Blender y Studio con Luna.
- `Stop()` ahora marca `stopped` cuando cancela un clip activo y conserva la pose alcanzada, sin reportar una transición aún activa; el checklist incluye reanudar otro clip desde esa pose. Sin pruebas/Studio.
