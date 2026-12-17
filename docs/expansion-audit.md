# Auditoría de `expansion.md`

**Revisión:** 17 de diciembre de 2026. La matriz cubre las 49 secciones. “Implementado” describe una capacidad existente; “parcial” separa esa capacidad del alcance completo propuesto. Los estados se basan en código, pruebas y artefactos locales, no implican validación universal en Roblox Studio.

## Resultado ejecutivo

El generador ya es una base funcional para empezar el prototipo del juego: construye assets editables con Blender, comprueba límites geométricos, renderiza, exporta GLB/FBX y escribe sidecars Roblox para luces y efectos. Todavía no cumple la aceptación universal de las secciones 48–49. Las brechas de mayor impacto son rigging/skinning arbitrario, validación de importación en Studio, validación orgánica/topológica más profunda y medición comparativa de generalización.

La suite completa pasó con las pruebas nuevas: **95 tests**. Los 16 demos tienen informes `pass` y operaciones actuales. Inspeccioné visualmente cinco hojas de contacto; no marqué manualmente los 16 como revisados.

## Matriz de cobertura

| Secciones | Estado | Evidencia y límite principal |
|---|---|---|
| 1–4 Objetivo, principios, inspección y problemas | Parcial | CLI local y flujo compatible; persisten brechas de las fases inferiores. |
| 5–6 Entidades y selección de estrategia | Parcial | `EntityGraph`, metadatos semánticos y generadores; no existe planificador autónomo para cualquier prompt. |
| 7 Motor geométrico | Parcial | Curvas, loft, sweep, revolve, deformación y scatter. Sin modelado SDF general; perfiles/autointersecciones tienen límites documentados. |
| 8–10 Composición, plantillas y componentes orgánicos | Parcial | Ensamble semántico y componentes reutilizables con ejemplos; no hay anatomía universal. |
| 11–12 Continuidad y topología | Parcial | Unión voxel estática y diagnósticos de componentes, bordes y triángulos; voxel descarta UV/materiales/pesos y no garantiza mallas deformables. |
| 13 Ensamblaje y restricciones | Parcial | Anclajes, offsets, pivotes y clearance acotado; sin solver persistente de restricciones CAD. |
| 14 Dependencias paramétricas | Parcial | Hashes de fuentes/configuración y estado reproducible; no hay grafo paramétrico interno general. |
| 15–16 Rigging y skinning | Parcial | `rigging.py` crea armatures jerárquicos arbitrarios, aplica pesos por distancia con límite de influencias, normaliza y valida cobertura/sumas/grupos. `skinning_check.pose_check` muestrea topología, desplazamiento, razones de aristas y áreas triangulares; pruebas negativas detectan colapso. Faltan pesos por regiones manuales, transferencia, IK/FK, colisiones de poses y reproducción en el destino. |
| 17–18 Animación y validación | Parcial | Ciclos procedurales y muestreo de transformaciones/deformación; sin suite general de poses, colisiones, velocidad o reproducción Roblox. |
| 19–20 Materiales, UV y texturas | Parcial | Materiales nodales, paletas, ruido y utilidades UV/round-trip; sin autoría PBR completa ni atlas/packing universal. |
| 21–28 Luces, neón y VFX | Implementado en Blender/sidecar; Studio parcial | Point/Spot/Surface, Neon, ParticleEmitter, Beam y Trail con serialización Luau/JSON y pruebas. Falta verificar exhaustivamente su apariencia/comportamiento en Studio. |
| 29–31 Render de inspección y perfiles | Parcial | Seis vistas, contacto, thumbnail y cuatro PNG diagnósticos; luz fija y encuadre común ON/OFF/emisor. Faltan pases técnicos y perfiles reutilizables completos. |
| 32–35 Precisión, razonamiento, crítico y presupuesto | Parcial | Brief, revisión registrada y presupuesto de iteración; sin ajuste cuantitativo a referencias ni crítico multimodal fiable. |
| 36 Validadores especializados | Parcial | Geometría, ensamblaje acotado, animación, deformación skinned declarada, export y efectos; cobertura orgánica, materiales y motor incompleta. |
| 37 Optimización para juego | Parcial | Presupuestos por perfil, decimación y LOD estático; sin simplificación consciente de deformación ni límites universales. |
| 38 Integración Roblox | Parcial | Exportadores, sidecars e inspección de contenedores; importación y reproducción sistemática en Studio no automatizadas. |
| 39–40 Módulos y skills | Parcial | Biblioteca Blender y skills en `.agents/skills`; no cubre todos los módulos especializados propuestos. |
| 41 GPT-6 Luna | Parcial | Herramientas deterministas locales compatibles con contexto reducido; no hay benchmark de tokens, latencia o calidad de Luna. |
| 42 Generación neuronal opcional | Opcional, no instalada | Se omite para mantener el pipeline local y reproducible; no es necesaria para las capacidades actuales. |
| 43 Assets obligatorios | Implementado como set de demostración | 20 assets locales: los 16 requeridos más Coliseo romano, Torre Eiffel reticulada, Machu Picchu sobre montaña y Pirámides de Giza. No prueba generalización. |
| 44 Generalización | Parcial | Categorías variadas; falta conjunto independiente de prompts evaluado con criterios comunes. |
| 45 Benchmark | Parcial | Tareas y registro A/B/C/D presentes; no hay resultados comparativos cargados. |
| 46 Estado del arte | Implementado como documentación | `docs/state-of-the-art.md` registra fuentes y límites; no integra esos modelos. |
| 47 Fases de trabajo | Parcial | Estabilización, geometría expresiva, entidades y demo VFX; rigging, Studio y benchmark siguen pendientes. |
| 48–49 Aceptación final | No cumplida completamente | Demos generan y exportan, pero falta estrategia universal autónoma, validación general del motor, skinning y evidencia cuantitativa de generalización. |

## Verificación reproducible

- `python3 -m unittest discover -s tests -v`: **93 tests OK** (694.288 s).
- `python3 -m unittest discover -s tests -v`: **95 tests OK** (996.940 s), incluyendo armature arbitrario, pesos por distancia y gate de `skinning_check`; se incorporó después validación geométrica de poses con pruebas unitarias y de integración focalizadas (2/2).
- `PYTHONPATH=tests python3 -m unittest test_integration.BlenderPipelineTest.test_roman_colosseum_scene_has_seating_circulation_fire_and_budgeted_exports -v`: OK; comprueba asientos, pasillos, losas con aberturas reales, escaleras al hipogeo, muros de unión, presupuesto, efectos y round-trip GLB/FBX con 19 mallas.
- Pruebas de integración dirigidas para Torre Eiffel, Machu Picchu y Giza: **3/3 OK**. Verifican ray-casting de contactos, topología cerrada donde corresponde y round-trip GLB/FBX. Estas pruebas no constituyen una pasada de la suite completa.
- `PYTHONPATH=tests python3 -m unittest test_integration.BlenderPipelineTest.test_roblox_effect_markers_generate_luau_and_json_sidecars -v`: OK. Verifica diferencias de píxeles, límites ocupados ON/OFF, igualdad exacta de cámara/escala y alineación del plano con la luz.
- `python3 tools/studio.py quality <asset> --project geometry-v2-demo`: 16/16 assets en `pass`; build, validate, render y export están actuales.
- Hay 16 hojas de contacto y 172 PNG. Cada contacto mide 1152×768. La medusa incluye MP4 H.264, 960×720, 4 segundos.
- Hay GLB y FBX por asset. Los efectos se incluyen cuando los declara el manifest.
- Los 11 assets luminosos incluyen `lighting-diagnostics.json`: cámaras ON/OFF/emisor idénticas y normal de cobertura alineada con la luz (dot > 0.999). La prueba de píxeles comprueba el encuadre común ON/OFF.
- El Coliseo pasa quality con 99,856 triángulos/66,068 vértices y medidas 57.39 × 46.15 × 18.62 m dentro de 5% de su brief actualizado. Inspeccioné las vistas exteriores/interiores y el corte del hipogeo. La validación de export reimporta GLB/FBX; no se verificó aún en Roblox Studio.
- Torre Eiffel: 50,520 triángulos/33,680 vértices, medidas 125 × 125 × 330.8 m, ocho mallas y ray-casting correcto en 4 apoyos y 16 intersecciones pata-plataforma. Machu Picchu: 9,584/5,118, medidas 240 × 190 × 142.92 m, terreno con 0 bordes y 1 componente. Giza: 27,798/13,931, medidas 340 × 290 × 98.9 m, las tres pirámides son shells cerrados de una componente. Los tres pasan quality sin warnings y tienen revisión visual actual. Falta importación y juego real en Roblox Studio.

## Prioridad recomendada

Empieza ya el prototipo y valida el loop de juego con los assets actuales. Para criaturas deformables ya hay armature/skinning y una prueba geométrica de poses; falta revisión de movimiento en Studio. En paralelo, establece un caso Roblox repetible para importación, materiales, jerarquía, luces y animación; luego mide generalización con tareas nuevas y ejecuciones A/B/C/D. No hace falta pausar gameplay para implementar generación neuronal ni completar cada idea opcional.

## Limitaciones visuales observadas

La muestra incluye dragon, portal, skeleton, desk-lamp y organic-sample. El dragón muestra silueta delgada, escamas, alas, cuernos, espinas y garras; el portal mantiene el centro abierto y su remolino no cruza el aro; las vistas frontal y trasera de la lámpara son del mismo objeto, no duplicados. El esqueleto es un blockout estilizado, no un asset anatómico final. El fantasma es legible pero sencillo. Las hojas son inspección de presentación, no sustituyen la revisión dentro del juego.
