# Roblox Studio validation — pendiente con Luna

Los gates de Blender y los round-trips FBX no certifican importación ni ejecución Roblox. Usa los modelos y módulos de `exports/` de cada asset; registra versión de Studio, resultado y cualquier diferencia visual/runtime. No asignes IDs inventados: publica cada FBX cuando se necesite y completa el ID real en `animations/animation-player.luau` con `setId`.

## Orden común

1. Importa el modelo usando `roblox-import-manifest.json` y conserva nombres/atributos `AssetGeneratorJointId`, `AssetGeneratorEffectId` y `AssetGeneratorHostId`.
2. Reproduce los controladores desde el servidor cuando cambien estado, joints o colisiones de gameplay. Comprueba que el runtime y `Animator` no escriban el mismo joint.
3. Ejecuta las comprobaciones por asset y guarda captura/log; marca cada resultado `pass`, `fail` o `not_run`.

## Puerta industrial

- Ejecuta `roblox-assembly.luau` antes de vincular `motion-runtime.luau`; aplica `roblox-effects.luau` antes de `Runtime.bind`.
- Carga `motion-runtime.json`, enlaza el Motor6D `door-hinge` y la luz `ag-3ad5cbcec127af811baa0282::door_warning`.
- Reproduce `open` → `close` al menos dos veces; invierte `open` a mitad de recorrido con `close` y confirma que continúa desde el ángulo actual.
- Alterna `SetMasterEnabled(false/true)` mientras la luz está solicitada ON y mientras está OFF. Al restaurar el master, conserva la solicitud lógica previa.
- Comprueba alineación del pivote, no intersección con el marco, estados finales, `Reset()` y `Destroy()` sin conexiones/propiedades residuales.

## Bípedo

- Sube y mapea los FBX `walk`, `run`, `idle`, `look`, `look-at` y `turn` usando los `logical_id` de `exports/animations/manifest.json`.
- Reproduce los seis con `Animator`; confirma locomoción/contactos, cambio de clip sin salto inesperado, `idle` con piernas quietas, `look` con giro lateral y retorno, `look-at` apuntando al objetivo y `turn` rotando el cuerpo completo 180° sobre el root.
- El round-trip FBX y la dirección visual de `look-at` y `turn` aún no tienen validación Blender; confirma esos gates antes de publicarlos en Studio.
- Repite el import con la variante visual de 8 studs si el flujo de retarget está disponible; confirma proporciones y root delta.

## Pabellón híbrido

- Aplica `roblox-effects.luau` antes de vincular `hybrid-destruction.luau`. Confirma pose intacta y `Anchored` al importar; al iniciar, comprueba los tres bursts de polvo en los techos junto con la trayectoria cinemática de paneles.
- Consulta `GetState()` durante el colapso: verifica `kinematic_settled`/`physical_settled` transitorios, `settled` final y `interrupted` si se saca el modelo de Workspace; confirma que `Reset()` recupera el estado.
- Revisa suelo/colisiones, no duplicación al repetir, `Reset()` (incluida limpieza inmediata de partículas) y `Destroy()` idempotentes; comprueba que no queden Heartbeat/conexiones activos.

## Registro

Por cada asset registra `pass/fail/not_run`, build de Studio, evidencia PNG/video y defectos. La evidencia Blender existente está en `assets/<asset>/evidence/`; no la etiquetes como captura Roblox. No declares el runtime aceptado hasta completar estos pasos dentro de Studio.
