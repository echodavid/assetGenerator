# Changelog

## 2026-12-18
- Perfil de movimiento declara joints en espacio local con excursión de traslación mínima cero y rotación mínima sin cambio.
- Blender 5.2.2 build/validate/render/export pasó; se inspeccionó visualmente el idle de cola/alas y el round-trip FBX se mantiene.
- Hoja y GIF de poses muestreadas agregados. Playback Roblox Studio pendiente.

## 2026-12-17
- Rehecho mediante el metaprompt local: proporciones más esbeltas, alas con membrana festoneada y nervaduras, escamas geométricas agrupadas, espinas que siguen lomo y cola, cuernos curvados, cara detallada, patas articuladas, pies y doce garras.
- Expuestos controles de envergadura, densidad de escamas, esbeltez y tamaño de garras en `asset.json`; validador de animación comprueba el ciclo cerrado de la cola.
- Regenerados BLEND, renders PNG, GLB y FBX. `quality` pasa con 50 mallas y 11.186 triángulos; sin advertencias de winding.
