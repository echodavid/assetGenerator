# Referencias actuales para geometría procedural y agentes 3D

Consulta realizada el 17 de diciembre de 2026. Estas referencias ayudan a ubicar decisiones del generador; no implican que sus modelos, datos o pipelines formen parte de este repositorio.

## Modelado procedural asistido por agentes

[Procedura: Agentic 3D Modeling with Procedural Control](https://arxiv.org/abs/2608.26238) representa piezas nombradas en ensamblajes paramétricos con uniones tipadas verificables. La idea respalda componentes editables y restricciones comprobables. Este proyecto conserva Blender/Python como vía abierta y añade un registro semántico ligero; no replica el sistema ni afirma equivalencia con sus benchmarks.

[3DCodeBench](https://arxiv.org/abs/2606.01057) evalúa agentes que escriben scripts de modelado procedural, incluyendo generación iterativa y evaluación humana. Motiva guardar fuentes reproducibles, ejecutar verificaciones deterministas y conservar renders como evidencia inspeccionable, en vez de medir calidad solo por que el script termine.

[BlenderArena](https://arxiv.org/abs/2612.19785) estudia entregas completas de agentes dentro de etapas profesionales de Blender. Es reciente y sus tareas enfatizan handoffs técnicos; por ello los benchmarks de este repositorio cubren además formato de salida, validación y ejemplos renderizados.

## Generación 3D aprendida y límites de integración

[TRELLIS](https://microsoft.github.io/TRELLIS/) y [TRELLIS.2](https://microsoft.github.io/TRELLIS.2/) son generadores aprendidos de alta capacidad para reconstrucción/generación desde imagen, con geometría y apariencia texturizada. TRELLIS.2 describe topologías abiertas y atributos PBR. Son referencias externas, no dependencias: los modelos grandes, requisitos de GPU, procedencia de texturas y preparación para Roblox deben evaluarse por separado.

[StdGEN](https://openaccess.thecvf.com/content/CVPR2025/papers/He_StdGEN_Semantic-Decomposed_3D_Character_Generation_from_Single_Images_CVPR_2025_paper.pdf) genera personajes con componentes semánticos separados desde una imagen. Apoya la utilidad de mantener piezas editables, pero el pipeline local no pretende generar personajes mediante un modelo neuronal.

## Rigging

[UniRig](https://arxiv.org/abs/2504.12451) aborda rigging automático para categorías diversas y presenta Rig-XL como conjunto de evaluación. El generador actual valida transformaciones/animaciones y permite componentes articulados, pero no resuelve automáticamente esqueletos o pesos de deformación de producción. Para avatares Roblox todavía hace falta una etapa de rigging específica y prueba en Studio.

## Consecuencia práctica

Se prioriza la representación explícita y editable, utilidades deterministas en Blender, comprobaciones acotadas y previews PNG. No se añade un modelo neuronal externo como requisito, coherente con el alcance ligero y sin API de pago de `expansion.md`. Los límites de cada utilidad y de validación Roblox están descritos en [geometry-v2.md](geometry-v2.md) y [roblox-lighting-vfx.md](roblox-lighting-vfx.md).
