# Roblox Studio validation — pendiente con Luna

Los gates de Blender y los round-trips FBX no certifican importación ni ejecución Roblox. Usa los modelos y módulos de `exports/` de cada asset; registra versión de Studio, resultado y cualquier diferencia visual/runtime. No asignes IDs inventados: publica cada FBX cuando se necesite y completa el ID real en `animations/animation-player.luau` con `setId`.

## Orden común

1. Con exports actuales, ejecuta `python3 tools/package_roblox_scripts.py <asset> --project motion-reference`. Para incluir un harness añade `--studio-script studio/<archivo>.server.luau` (y repítelo para cada archivo). Importa `exports/roblox-scripts.rbxmx`, que contiene los ModuleScripts y, si se pidieron, una carpeta `StudioSmoke`; importa el modelo por separado desde `exports/model.glb`, conserva los nombres/atributos `AssetGeneratorJointId`, `AssetGeneratorEffectId` y `AssetGeneratorHostId`. Mueve cada Script de `StudioSmoke` al nivel raíz del paquete junto al modelo/módulos, salvo LocalScripts que el checklist destine a `StarterPlayerScripts`. El paquete verifica jerarquía, clase y fuente serializada; no valida sintaxis Luau ni playback.
2. Reproduce los controladores desde el servidor cuando cambien estado, joints o colisiones de gameplay. `Motor6D.Transform` no replica: los mecanismos server-driven usan `jointWriteMode = "replicated_c0"`; `transform` es solo local. Los clips de junta del mecanismo no se mezclan con Animator. Para reproducir root motion junto con clips esqueléticos Animator, enlaza `motion-runtime` con `{rootMotionOnly = true}`; esa instancia no enlaza ni escribe Motor6D.
3. Ejecuta las comprobaciones por asset y guarda captura/log; marca cada resultado `pass`, `fail` o `not_run`.
4. En el manifiesto, `preview_export_status` y `fbx_round_trip_status` solo describen el artefacto/export Blender; solo cambia `studio_playback_status` tras importar y reproducir esa ruta concreta en Studio. Un FBX de preview nunca cuenta por sí solo como playback Luau o Animator verificado. Registra `studio_version`, `place_version`, fecha ISO 8601, `studio_notes` por clip y las rutas de capturas/video relativas a la raíz del proyecto en `studio_evidence_files`. Cada clip `pass` o `fail` requiere evidencia propia. El estado agregado `pass` exige todos los clips aprobados; `partial` requiere mezcla de clips ejecutados y pendientes; `fail` requiere al menos un clip fallido. Al marcar el agregado distinto de `pending`, completa la versión, lugar, fecha y evidencia global.

Las referencias de puerta, portón corredizo, bípedo, pabellón y rotor pasaron build/validate/render/export en Blender 5.2.2; revisa el estado visual individual con `status`. Antes de importar, confirma el estado de los paquetes. Si un cambio posterior los deja `stale`, ejecuta `quality` para ese asset; si cambia el MotionSpec, ejecuta `animate --quality`.

```bash
python3 tools/studio.py status industrial-door --project motion-reference
python3 tools/studio.py status gait-biped --project motion-reference
python3 tools/studio.py status collapse-pavilion --project motion-reference
python3 tools/studio.py status rotor-fan --project motion-reference
python3 tools/studio.py status paired-sliding-door --project motion-reference
python3 tools/studio.py status mechanical-jellyfish --project geometry-v2-demo
```

## Relación de engranes

- Empaqueta con `python3 tools/studio.py animate gear-pair --project motion-reference --quality --package-roblox --studio-script studio/gear-pair-smoke.server.luau`. Importa `exports/model.glb` y el RBXMX; mueve el Script `gear-pair-smoke` desde `StudioSmoke` al paquete junto al modelo y ModuleScripts.
- En servidor local, el smoke verifica ambos Motor6D, sentido contrario, relación angular −1:2 a 0.8 s y restauración al llamar `Reset()`. Guarda Output y una captura del engrane en movimiento; el runtime usa `replicated_c0` para observar joints server-driven desde cliente en la validación complementaria.

## Rotor continuo

- Importa `assets/rotor-fan/exports/model.glb` en un Model `rotor-fan`; añade los ModuleScripts exportados `roblox-assembly.luau`, `motion-runtime.luau` y `motion-runtime-config.luau` al mismo paquete. El modelo usa un `Motor6D` `fan-rotor-motor` entre `fan_frame` y `fan_rotor`.
- Desde un Script de servidor ejecuta:

  ```lua
  local package = script.Parent
  local model = package:WaitForChild("rotor-fan")
  require(package["roblox-assembly"]).apply(model)
  local config = require(package["motion-runtime-config"])
  local motion = require(package["motion-runtime"]).bind(model, config, {
      jointWriteMode = "replicated_c0",
  })
  motion:Play("spin")
  task.wait(2.2)
  assert(motion:GetState() == "spin")
  assert(motion:Pause())
  task.wait(0.5) -- las aspas deben quedar congeladas
  assert(motion:Resume())
  ```

- Con el servidor y un cliente local, confirma que el cliente ve girar las aspas durante más de una vuelta y que no hay pausa/salto al cerrar el loop de dos segundos. Repite `Pause`/`Resume`, `Stop`, `Reset` y `Destroy`; registra captura o video, versión de Studio y resultado. El paquete actual solo tiene validación Blender/FBX: playback real permanece `pending_studio_verification`.

## Puerta industrial

- Empaqueta ambos harnesses con `python3 tools/package_roblox_scripts.py industrial-door --project motion-reference --studio-script studio/door-smoke.server.luau --studio-script studio/door-replication.client.luau`. Importa el modelo y el paquete, mueve `door-smoke` desde `StudioSmoke` a `Workspace.AssetGeneratorDoorSmoke` junto a `industrial-door` y los ModuleScripts; mueve `door-replication` a `StarterPlayerScripts`. Ejecuta un servidor local con un cliente. Comprueba open/close repetidos, reversión, pausa/reanudación, stop, reset, cleanup, recepción única de `latch-release`/`latch-contact` mediante `onMarker`, dos ocurrencias exactas de `warning-pulse` en dos ciclos y que la pausa de más de un ciclo congele su conteo; confirma que el cliente observe un cambio de `Motor6D.C0`. Imprime `PASS` en Output del servidor. Si falla, conserva el traceback de Output.

- El preflight común ya compila MotionSpec antes de reconstruir puerta, bípedo y pabellón. No pruebes `exports/` históricos si la operación `export` de la puerta aún figura `stale`.

- Antes de Studio, revisa `validation.json`: `motion_clearance_check.status` debe ser `pass` y cubrir `open`, `close` y `warning-cycle`, con 25 muestras por clip para `door-leaf-frame-sweep`. Si falla, inspecciona los frames reportados y corrige geometría, pivote o trayectoria; no aumentes `allowed_triangle_pairs` para ocultar un cruce. Es muestreo discreto de superficies en Blender, así que la comprobación visual y de colisiones en Studio sigue siendo necesaria.

- En un Script de servidor, ejecuta ensamblaje y efectos antes del binding; el módulo de configuración ya decodifica el JSON exportado:

  ```lua
  local package = script.Parent
  require(package["roblox-assembly"]).apply(model)
  require(package["roblox-effects"]).apply(model)
  local config = require(package["motion-runtime-config"])
  local motion = require(package["motion-runtime"]).bind(model, config, {jointWriteMode = "replicated_c0"})
  motion:Play("open")
  ```

- Confirma que el binding resuelve el Motor6D `door-hinge` y la luz `ag-3ad5cbcec127af811baa0282::door_warning`.
- Verifica que Blender anima alrededor de Z vertical y que Roblox recibe Y vertical; el giro debe abrir la hoja hacia el lado libre del marco. Comprueba que el límite de −0.02…π/2 rad permite el pulso de aviso y la apertura completa sin cruzar topes.
- En `roblox-import-manifest.json`, confirma que cada clip de hoja enumera su eje runtime y el rango `[-0.02, π/2]` en `roblox_joint_local_offset`; la misma restricción debe aparecer en `motion-runtime.json`.
- Reproduce `open` → `close` al menos dos veces; consulta `GetState()` y confirma `opening`/`closing` inmediatamente al iniciar, y `open`/`closed` al finalizar. Invierte `open` a mitad de recorrido con `close` y confirma que el estado pasa a `closing` sin salto del ángulo actual.
- Pausa `open` a mitad de recorrido con `motion:Pause()`, verifica que hoja, luz y tiempo quedan congelados; reanuda con `motion:Resume()` y confirma que termina sin saltos. Comprueba que `GetState()` devuelve el indicador `paused`; detén otra reproducción a mitad, confirma que conserva el ángulo parcial y cambia a `stopped`, e inicia luego otro clip desde esa pose.
- Al iniciar un clip cíclico desde otra pose o una trayectoria root desde una pose desplazada, confirma la entrada continua. `Play(name, {fadeTime = 0.2})` usa una mezcla inicial de 0.2 s en tiempo real; `fadeTime = 0` la desactiva y se aceptan valores hasta 10 s.
- Con la hoja cerrada, reproduce `warning-cycle` durante cinco ciclos y confirma la oscilación simétrica de ±0.02 rad y los cuatro pulsos de luz por ciclo; el marker `warning-pulse` debe dispararse una vez por ciclo, congelarse al pausar incluso más de un ciclo y dispararse una sola vez al reanudar.
- Alterna `SetMasterEnabled(false/true)` mientras la luz está solicitada ON y mientras está OFF. Al restaurar el master, conserva la solicitud lógica previa; al `Destroy()`, confirma que se restaura el atributo master original (incluido nil si no existía).
- Comprueba alineación del pivote, no intersección con el marco, estados finales, `Reset()` y `Destroy()` sin conexiones/propiedades residuales.
- Inicia el controlador desde servidor con `jointWriteMode = "replicated_c0"`; el binding debe aceptar `Transform` identidad y observar la apertura desde al menos un cliente. Confirma que el cambio de `C0` llega a clientes y que `Reset()`/`Destroy()` restauran el C0 original. No añadas `Animator` a este modelo mientras el modo esté activo.
- Interrumpe una reproducción sacando el modelo de `Workspace` y, en una segunda ejecución, retirando un joint o efecto enlazado. Confirma `GetState() == "interrupted"`, que el playback ya no actualiza y que `Reset()`/`Destroy()` no fallan ni escriben sobre instancias eliminadas. `Model:Destroy()` debe finalizar el controlador automáticamente; `controller:Destroy()` posterior debe ser idempotente.

## Bípedo

- Sube y mapea los cinco FBX `walk`, `run`, `idle`, `look` y `look-at` usando los `logical_id` de `exports/animations/manifest.json`. `walk/run` declaran prioridad `Movement`, `idle` `Idle` y `look/look-at` `Action`; verifica que el módulo aplica `AnimationTrack.Priority` al cargar. `turn` es un clip de root yaw Luau, no un clip Animator.
- Reproduce los cinco FBX con `Animator`; para transicionar entre locomoción, llama `Player.play(model, "run", {fadeTime = 0.2, stopOthers = true})` (y lo mismo al volver a `walk`) y confirma que solo se desvanecen los tracks gestionados por ese módulo. Comprueba locomoción/contactos, cambio sin salto inesperado, `idle` con piernas quietas, `look` con giro lateral y retorno y `look-at` al objetivo. Prueba `turn` por separado mediante `motion-runtime`.
- Prueba composición real: deja `walk` reproduciéndose en `Movement`, inicia `look` simultáneamente en `Action` y observa que las piernas continúan el ciclo, el cuello ejecuta la mirada y vuelve al canal de walk cuando termina. Registra el estado/priority de ambos `AnimationTrack`; no uses `stopOthers` en este par.
- Harness reproducible: `studio/biped-layer-smoke.server.luau` requiere IDs reales publicados. Importa `model.glb` como el modelo `gait-biped` para obtener las piezas, conserva los nombres del manifest y añade `roblox-assembly.luau`; importa `walk.fbx` y `look.fbx` como Animation y sube cada clip para obtener sus IDs reales. Copia la carpeta exportada `animations/` (incluye `animation-player.luau`) y el Script dentro de `Workspace.AssetGeneratorBipedLayerSmoke`, junto al modelo; pega los IDs que correspondan a los `logical_id` de `walk` y `look`. Ejecuta un servidor local. Debe imprimir `[AssetGenerator] biped Movement + Action layer smoke PASS`; guarda Output junto con la evidencia del lugar. El harness valida prioridad, avance concurrente del track de marcha, movimiento de pierna, overlay de cuello y finalización de `look`, luego libera el reproductor.
- Los cinco FBX (`walk`, `run`, `idle`, `look`, `look-at`) tienen inspección y round-trip `pass` en el paquete actual; cada uno declara sus `active_joints` en el manifest. Para `turn`, usa `studio/biped-turn-smoke.server.luau`: aplica `roblox-assembly`, añade `AnimationController`/`Animator`, y enlaza `motion-runtime` con `{rootMotionOnly = true}`. El smoke confirma giro root yaw de 180° sin desplazamiento y `Reset()` de la pose raíz mientras Animator está presente; no publica `turn` como AnimationId. Guárdalo junto al modelo y los ModuleScripts en `Workspace.AssetGeneratorBipedSmoke` y busca `biped rootMotionOnly turn smoke PASS` en Output.
- Si el clip publicado incluye `KeyframeMarker`, conecta `Player.onMarker(model, logicalId, markerName, callback)` antes de reproducirlo. Confirma que la señal llega una vez por marker y que `Player.release(model)` desconecta listeners; reserva markers para sincronía/VFX y valida la lógica de gameplay en servidor.
- Repite el import con la variante visual de 8 studs si el flujo de retarget está disponible; confirma proporciones y root delta.

## Portón corredizo de dos hojas

- Empaqueta el smoke preparado con `python3 tools/package_roblox_scripts.py paired-sliding-door --project motion-reference --studio-script studio/paired-sliding-door-smoke.server.luau`. Importa `assets/paired-sliding-door/exports/model.glb` y `exports/roblox-scripts.rbxmx`; mueve `paired-sliding-door-smoke` fuera de `StudioSmoke` al mismo Model que contiene los ModuleScripts y el modelo.
- Ejecuta un servidor local. El harness aplica `roblox-assembly`, reproduce `open` y `close`, verifica ambos Motor6D y los desplazamientos esperados (−6.43/+6.43 studs), luego inicia una nueva apertura y llama `Reset()` a mitad para comprobar restauración de ambas hojas. Debe imprimir `[AssetGenerator] paired sliding door open/close/reverse-reset smoke PASS`; anota Studio build y captura el estado abierto/cerrado. Esta comprobación no mide colisiones de avatar ni replica observada por cliente, que requieren un cliente local.

## Pabellón híbrido

- Empaqueta ese harness con `python3 tools/package_roblox_scripts.py collapse-pavilion --project motion-reference --studio-script studio/pavilion-smoke.server.luau`; mueve `pavilion-smoke` de `StudioSmoke` al nivel raíz de `Workspace.AssetGeneratorPavilionSmoke`, junto al modelo `collapse-pavilion`, `roblox-effects`, `destruction-runtime`, `destruction-runtime-config`, `physical-release`, `physical-release-config` y `hybrid-destruction`. Ejecuta un servidor local. El smoke pone dos copias en paralelo, verifica binding independiente, reset a mitad de una secuencia sin parar la otra, asentamiento, pose/velocidad/Anchored restaurados y `Destroy()` idempotente; busca `dual-instance, physics, reset smoke PASS` en Output.
- El smoke crea un piso temporal bajo el modelo y emite los tres bursts. Revisa visualmente polvo y colisiones; la simulación real de Roblox puede diferir del bake Blender. Para la interrupción por sacar el modelo de Workspace, corre una segunda ejecución manual, confirma `interrupted`, y luego `Reset()`/`Destroy()` sin errores.

## Medusa mecánica articulada

- Regenera con `python3 tools/studio.py quality mechanical-jellyfish --project geometry-v2-demo --target roblox --force-target`; importa el modelo y confirma que `shell` es `PrimaryPart`.
- Ejecuta `roblox-assembly.luau`, verifica `PrimaryPart=shell` y doce Motor6D únicos; aplica después `roblox-effects.luau`. Añade/verifica `AnimationController` + `Animator`, publica `wave` y mapea su ID real.
- Reproduce `wave` y `settle` con IDs de animación publicados por separado; ambos son backend FBX/Animator. Confirma por clip los doce canales Motor6D, que cuatro tentáculos ondulan desde la base hacia la punta, y que `settle` pierde amplitud hasta su pose final; los otros cuatro tubos deben conservar su curva fija.
- Reproduce `float-runtime` mediante `motion-runtime`; verifica el root y los doce canales Luau. Registra si el import reproduce la traslación del root; si no, déjala pendiente de un controlador de root motion y no marques ese canal como aprobado.
- Comprueba que luces/partículas siguen su estado independiente y que ningún joint queda escrito a la vez por `Animator` y `motion-runtime`.

## Serpiente skinned

- Empaqueta `serpent` con `python3 tools/package_roblox_scripts.py serpent --project geometry-v2-demo --studio-script studio/serpent-idle-smoke.server.luau`. Importa `assets/serpent/exports/model.glb` y el RBXMX con `animations/animation-player`; conserva el cuerpo como MeshPart skinned con sus ocho Bones. Publica `idle.fbx`, copia el AnimationId real a `IDLE_ASSET_ID` y ejecuta el smoke en un Script servidor junto al modelo.
- El harness verifica `AnimationTrack.Length`, avance/loop y `Bone.Transform` local en `serpent_spine_00...07`; debe imprimir `[AssetGenerator] serpent skinned idle smoke PASS (8/8 Bones)`. Inspecciona además deformación visible del cuerpo y un cliente local; el transform óseo leído en servidor no sustituye observación de la malla ni replicación.

## Registro

Por cada asset registra `pass/fail/not_run`, build de Studio, evidencia PNG/video y defectos. La evidencia Blender existente está en `assets/<asset>/evidence/`; no la etiquetes como captura Roblox. No declares el runtime aceptado hasta completar estos pasos dentro de Studio.

## Portón corredizo de dos hojas

- Usa solo exports actuales después de `animate paired-sliding-door --project motion-reference --spec projects/motion-reference/assets/paired-sliding-door/motion.json --quality`. Importa `exports/model.glb` y añade los tres ModuleScripts `roblox-assembly`, `motion-runtime-config` y `motion-runtime`.
- Desde un Script de servidor, aplica ensamblaje, enlaza en modo replicado y ejecuta ambos sentidos:

  ```lua
  local package = script.Parent
  local model = package:WaitForChild("paired-sliding-door")
  require(package["roblox-assembly"]).apply(model)
  local config = require(package["motion-runtime-config"])
  local motion = require(package["motion-runtime"]).bind(model, config, {
      jointWriteMode = "replicated_c0",
  })
  motion:Play("open")
  task.wait(2.6)
  assert(motion:GetState() == "open")
  motion:Play("close")
  task.wait(2.6)
  assert(motion:GetState() == "closed")
  motion:Destroy()
  ```

- Confirma desde servidor y cliente que ambos `Motor6D` se resuelven (`left-prismatic`, `right-prismatic`), la hoja izquierda viaja −6.43 studs y la derecha +6.43 studs (1.8 m por hoja), el vano queda despejado, el cierre vuelve a cero y el perfil acelera/frena sin salto. Añade pruebas de interrupción, `Pause`/`Resume`, `Reset` y cleanup; guarda video/capturas por clip y anota versión de Studio. Blender ha comprobado BVH en 49 poses por clip, pero eso no sustituye colisión ni playback real del motor.

## Root motion Euler 3D

- Empaqueta el ejemplo con `python3 tools/package_roblox_scripts.py root-tilt-platform --project motion-reference --studio-script studio/root-tilt-smoke.server.luau`. Importa el modelo y paquete; mueve `root-tilt-smoke` desde `StudioSmoke` junto al modelo y ModuleScripts bajo `Workspace.AssetGeneratorRootTiltSmoke`. Ejecuta un servidor local y busca `[AssetGenerator] three-axis root rotation, state, reset smoke PASS`. El smoke comprueba los tres ejes, el estado final y `Reset()`; anota el build y captura el movimiento. Blender ya aprobó build/validate/render/export, pero Studio sigue sin verificar este clip.
