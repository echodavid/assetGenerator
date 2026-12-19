# Changelog

## 2026-12-19
- Regenerado el handoff con Blender 5.2.2 tras el contrato de manifest actualizado: los clips `idle`/`flight` FBX quedan separados de `Scene` GLB. `quality`, schema del manifest y `studio check` pasan. Rojo serializó el harness de vuelo; no hubo instancia Studio disponible para playback.

## 2026-12-19
- Añadí un clip `flight` de alas y cola, independiente del `idle`, con prioridad `Movement`; `idle` declara `Idle`. Ambas acciones se exportan por el pipeline FBX usual con seis bindings verificables. Quality Blender 5.2.2 y round-trip pasaron; revisé la hoja/contact sheet, guardé PNG/MP4 versionados y preparé smoke Studio, pendiente de AnimationId real.

## 2026-12-18
- Perfil de movimiento declara joints en espacio local con excursión de traslación mínima cero y rotación mínima sin cambio.
- Blender 5.2.2 build/validate/render/export pasó; se inspeccionó visualmente el idle de cola/alas y el round-trip FBX se mantiene.
- Hoja y GIF de poses muestreadas agregados. Playback Roblox Studio pendiente.

## 2026-12-17
- Rehecho mediante el metaprompt local: proporciones más esbeltas, alas con membrana festoneada y nervaduras, escamas geométricas agrupadas, espinas que siguen lomo y cola, cuernos curvados, cara detallada, patas articuladas, pies y doce garras.
- Expuestos controles de envergadura, densidad de escamas, esbeltez y tamaño de garras en `asset.json`; validador de animación comprueba el ciclo cerrado de la cola.
- Regenerados BLEND, renders PNG, GLB y FBX. `quality` pasa con 50 mallas y 11.186 triángulos; sin advertencias de winding.

## 2026-12-19
- Revisé el motion sheet vigente, renové `visual_review` y serialicé el paquete con `dragon-flight-smoke` (Rojo 7.7.1). Blender 5.2.2 build/validate/render/export continúan `current`; playback Animator sigue pendiente.
