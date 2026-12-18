# AssetGenerator V3 — Goal de geometría, materiales, rigging, animación y exportación universal a Roblox

**Repositorio:** https://github.com/echodavid/assetGenerator
**Base auditada:** commit `6c0291758336c1cf7de800932dbfc7c65f360a0e` de `main`
**Fecha de investigación:** 17 de diciembre de 2026
**Modelo de trabajo:** Codex con GPT Luna 6.0, presupuesto limitado, Blender local, macOS (Apple Silicon cuando corresponda), Roblox Studio.
**Uso:** entregar este documento a Codex como Goal. Es una especificación de desarrollo, no una afirmación de que las mejoras ya estén implementadas.

---

## 1. Misión

Evoluciona AssetGenerator hasta convertirlo en un sistema de producción procedimental 3D asistido por un LLM que pueda transformar una descripción libre en un asset original, editable, coherente, optimizado y utilizable dentro de Roblox.

Debe servir para cualquier categoría razonable de objeto o entidad 3D: objetos cotidianos, maquinaria, armas ficticias de juego, herramientas, sistemas planetarios, minerales, vegetación, edificios, habitaciones, ruinas, vehículos, monstruos, fantasmas, arañas, animales, dragones, figuras mitológicas originales, seres abstractos, seres mecánicos, personajes no humanoides y, opcionalmente, humanoides. También debe crear lámparas, letreros de neón, pantallas, faroles, luces de emergencia, portales y assets con efectos integrables en Roblox. No confundir la creación de luminarias funcionales con la iluminación cinematográfica del render de inspección.

La meta no es agregar una plantilla específica para cada objeto concebible. La meta es que un modelo relativamente económico pueda combinar herramientas estables, parametrizar relaciones geométricas y semánticas, detectar errores y corregir únicamente lo necesario. Preserva la capacidad existente de escribir Python y utilizar bpy directamente cuando el caso exceda las abstracciones.

**Prioridad central:** calidad y precisión del asset, generalización, producción económica y exportación reproducible; la autonomía no justifica alucinar funcionalidades, ignorar errores o hacer decenas de iteraciones costosas.

### Resultado deseado

Un mismo flujo debe poder producir un farol, una araña de ocho patas con marcha coordinada, un fantasma con movimiento de tela estilizado, un dragón con alas y cola coherentes y una construcción transitables, sin cambiar el pipeline por cada tema. Para cada descripción, seleccionar la complejidad adecuada y conservar la libertad creativa.

## 2. Reglas de implementación

1. Lee primero el README, AGENTS.md, prompt.md, schemas, documentación, módulos de Blender, CLI, tests, ejemplos y configuración de destino. Inspecciona el HEAD actual y compara con la base auditada; evita rehacer correcciones posteriores.
2. No elimines capacidades actuales ni cambies el contrato de comandos por comodidad. Introduce extensiones compatibles y migraciones de schema explícitas, si hacen falta. Conserva manifiestos existentes, source.py editable, proyectos, catálogo y hash de dependencias.
3. No crees un segundo sistema paralelo de CLI, geometría, materiales, luces o animación. Extiende los módulos existentes y separa componentes cuando mejore realmente el mantenimiento.
4. La aplicación debe seguir funcionando sin API de inferencia adicional ni GPU NVIDIA. No entrenes modelos, no requieras servicios de pago, no presupongas acceso a un VLM distinto de Luna. Las integraciones aprendidas serán opcionales, con detección de disponibilidad y alternativa procedural.
5. No confundir una malla bonita con una malla apta para jugar. Separa validación geométrica, estética, funcional, animación, intercambio y Roblox Studio.
6. Trabaja en fases pequeñas, ejecuta pruebas focalizadas por cambio, conserva artefactos de diagnóstico y revisa regresiones. No declares una fase terminada si únicamente creaste archivos/documentación, sin pruebas funcionales.
7. Usa entradas validadas, resultados deterministas con semilla cuando aplique, errores estructurados, presupuestos de tiempo/memoria, rutas seguras y escritura atómica. Evita ejecutar Python externo no confiable; el código generado es código ejecutable, no datos.
8. Limita el contexto: catálogo resumido, firmas, ejemplos mínimos, retrieval por capacidad, logs compactos, inspección de imágenes bajo demanda. No cargues el repositorio completo al contexto para cada asset.
9. No publiques assets, no compres servicios, no subas recursos a Roblox ni modifiques producción sin autorización y credenciales explícitas. La preparación local y las pruebas de Studio en un lugar de prueba son distintas de publicar un juego.

---

## 3. Evidencia de auditoría y defectos P0

Estos resultados provienen de reconstrucciones reales de la base indicada, en Blender 4.3.2, y de inspección de código. No constituyen una ejecución completa de la suite ni una certificación de Roblox. Reproducirlos sobre el HEAD actual antes de cambiar código.

| Evidencia | Resultado observado |
|---|---|
| Pruebas de CLI, geometría V2 y serialización | 29/30 aprobadas; una falla en tapas de tubos |
| Cuatro pruebas de integración seleccionadas | 3 aprobaron; una falló en el render de efectos |
| Dragón | 11,186 triángulos, 50 mallas, 1,358 aristas abiertas, 12 shells invertidos (garras), 6 mallas sin UV |
| Araña gigante | 5,280 triángulos, 46 mallas, 8 clips GLB separados |
| Farol urbano | 1,396 triángulos, 5 mallas; 10 aristas abiertas en brazo |
| Fantasma | 798 triángulos, 3 mallas; animación GLB, 32 bordes abiertos |
| Dragón y araña | GLB sin skins; FBX reimportados sin acciones ni armatures |
| Dragón, frame 7 | último segmento cambia posición, punta de cola y espinas permanecen ligadas a dragon_root |
| Ejemplos | 59 manifiestos, ninguno declaraba skinning_check |
| Luz apagada | el preview Blender conservó 1200 W; neón deshabilitado conservó emisión 2.0 |
| Copias luminosas | dos hosts duplicados conservaron el mismo ID |
| Benchmark | resumen sin registros versionados; no hay evidencia comparativa suficiente para V2 |

### P0.1. Compatibilidad Blender

En `tools/blender/pipeline.py` se fija `scene.render.engine = 'BLENDER_EEVEE'`. La instalación auditada expone `BLENDER_EEVEE_NEXT`, lo que impide renderizar incluso assets válidos.

- Detecta las versiones y enums realmente disponibles mediante la API.
- Selecciona EEVEE/EEVEE Next válido; ofrece fallback documentado a Cycles CPU o Workbench únicamente si el perfil de revisión lo admite. Workbench no valida emisión/PBR ni reemplaza las pruebas de iluminación.
- Detecta errores de GPU/headless por separado de errores geométricos. No ocultes fallos de shaders.
- Registra versión Blender, Python, SO, engine, dispositivo, settings, seed y tiempos. Declara una matriz de versiones soportadas, incluyendo la versión que usa el usuario.
- Ejecuta smoke tests de build/validate/render/export en cada versión soportada, no solo imports.
- Agrega CI reproducible para tests que no precisan GPU; los tests de Blender pueden usar CPU o un entorno configurado. Documenta lo que no pueda verificarse.

### P0.2. Tubos, tapas y normales

`library/blender/curves.py`, `tube_mesh(..., smooth=False)`: prueba de dos puntos de radios 0.4 y 0.1 devolvió ocho bordes no manifold, mientras que smooth=True devolvió cero en el caso probado.

- Conserva tube y tube_mesh; garantiza tapas explícitas cuando caps=True. Usa anillos compartidos, orden coherente, soldadura con tolerancia relativa acotada y generación directa por sweep si la conversión nativa no es confiable.
- No tapes extremos intencionadamente abiertos; declara política por componente.
- Recalcula orientación por shell conectado de volumen cerrado; no voltees en bloque superficies abiertas.
- Corrige las 12 garras invertidas del dragón en `showcase.py`. Son conos orientados hacia abajo con winding incorrecto.
- Prueba caminos rectos, curvas Bézier, perfiles variables, radios decrecientes, vueltas cerradas, cambios abruptos, escalas distintas, input inválido y ambos estados de caps.
- Prueba positiva: todas las aristas de un tubo sólido cerrado válido son manifold; normales coherentes y sin triángulos degenerados. Prueba negativa: perforación intencional no declarada hace fallar el asset sólido.

### P0.3. Jerarquía visual y movimiento

El dragón anima el tail chain, pero la punta y las espinas traseras pertenecen a dragon_root. La araña anima pivotes iniciales, no una marcha completa. No considerar cierre de ciclo como éxito de movimiento.

- Vincula adornos, garras, escamas, ojos, espinas, dientes, accesorios y puntos de efectos a la región, hueso, unión o superficie móvil que deben seguir.
- Divide detalles agrupados en regiones cuando corresponda, o asigna pesos/parenting a sus vértices. No aumentes indiscriminadamente el número de MeshParts.
- Comprueba distancias de anclaje en pose de reposo y todos los frames muestreados.
- Ensaya rotación de cabeza, flexión de cola, extensión de alas y patas. Comprueba que el resto permanezca unido y las piezas rígidas no deformen sin querer.
- Asegura que partes visuales y collider correspondiente sigan la transformación prevista en el motor.

### P0.4. Exportación de animación real

El perfil actual incluye fbx_bake_animation=false. Los GLB del dragón y araña no contienen skins; los FBX reconstruidos no contienen acciones tras reimportación. No implica que FBX sea incapaz de guardar animación: la configuración y representación de estos assets son las limitaciones concretas.

- Rutas distintas: malla estática; rig deformable por huesos; articulación rígida animable; deformación de preview sin soporte de destino.
- Mantén exportación estática sin animación para props, pero activa baking deliberadamente para exportaciones animadas. No cambies indiscriminadamente todos los activos.
- Exporta modelo/rest pose y un archivo FBX por clip solicitado, con rango de frames, FPS, nombre y root motion definidos. Inspecciona por reimportación los huesos, jerarquía, pesos, poses, duración y canales.
- Para GLB, genera clips coherentes que incluyan los canales de todo el rig; la marcha de una araña no debe convertirse en ocho acciones inconexas.
- Implementa al menos un demo skinned real (serpiente o dragón) con skinning_check y un demo rígido (araña mecánica) con validación de articulaciones.
- No asumas que empty, driver, modifier, constraint o shape key de Blender se interpreta dentro de Roblox. Clasifica soporte: exportable directamente, horneable, reimplementable en Luau o no soportado. No afirmar soporte sin prueba.

### P0.5. Luces y VFX

En `roblox_effects.py` la vista de Blender ignora enabled=False, IDs se duplican al clonar y update puede reactivar una luz apagada con setEnabled.

- Separa estado de intención (enabled), master_enabled, perfil temporal, intensidad base y efectiva, emisión del material y estado efectivo de objeto. La actualización de perfiles nunca debe sobrescribir una orden de apagado.
- Crea identificadores estables por componente semántico y por instancia; asignación idempotente; detecta IDs duplicados antes de exportar. Resolver primero por identidad persistida, luego por ruta jerárquica única, nunca por nombre ambiguo silenciosamente. Incluye mapeo de importación si atributos no sobreviven a FBX.
- Previews ON/OFF deben reflejar estados reales, desactivar emisión y luces cuando corresponde y no medir el plano de cobertura de la luz de inspección confundida con la luminaria del asset.
- SurfaceLight sobre BasePart emite desde la cara escogida; montarla en Attachment equivale a una fuente direccional, por lo que hay que elegir explícitamente el comportamiento. Para SpotLight con Attachment, fija Face compatible con la orientación calculada. Referencias oficiales [R7–R9].
- Convierte posición/orientación local a espacio Roblox tras exportación, comprobando hosts rotados, escalados, pivotes, offsets, jerarquías, importadores y convenciones de ejes. El mapping correcto no se infiere únicamente de un cambio de signo/eje; se verifica con fixtures conocidos.
- Evita GetDescendants() y ordenamientos por frame: registra instancias al aplicar, mantiene cache invalidable y único scheduler con actualización limitada por frecuencia/distancia.
- Agrega tests de apagado permanente, clonación, reapply idempotente, limpieza, fallback de nombres ambiguos, rotación, scale, perfiles temporales y cambio de host. La ejecución Luau real requiere Studio o un harness representativo; no presentar igualdad textual de JSON como test de comportamiento.

### P0.6. Validadores y límites

Actualmente los bordes abiertos, orientación y otros diagnósticos pueden no provocar fail; la categoría creature recibe el presupuesto por defecto. Añade políticas dependientes del asset, visibilidad y uso; nunca bloquear intencionadamente una superficie no sólida sin ofrecer una estrategia de destino adecuada.

Roblox documenta un máximo de 20,000 triángulos por malla general, geometría cerrada con volumen y restricciones de rigs; accesorios y avatares tienen requisitos propios [R1]. Esto no sustituye presupuestos más conservadores del juego.

- Evalúa triángulos por malla **y por asset**, vértices reales después de split de UV/normales/materiales, primitivas, MeshParts, huesos, texturas, memoria aproximada, colisiones y luces.
- Agrega categoría creature y subperfiles low-poly, stylized, hero, crowd, scenery, emissive, VFX, skinned NPC y rigid rig.
- Diferencia límites oficiales de presets propios, no inventes límites de Roblox. Los umbrales configurables deben quedar versionados y permitir overrides justificados sin relajar los requisitos del destino.
- No declares closed=true para membranas de espesor cero; agrega grosor mínimamente visible o usa una representación admitida y validada, según el caso. No uses double-sided como sustituto universal de volumen.

---

## 4. Estado del arte: adopción práctica, no copia de papers

La investigación siguiente orienta el diseño. Los resultados de cada publicación pertenecen a sus propios experimentos; no deben extrapolarse a AssetGenerator ni a Luna. Algunos trabajos son preprints recientes, por lo que no se asume revisión por pares.

| Enfoque | Referencia | Qué adoptar realmente | Qué NO exigir |
|---|---|---|---|
| Modelado como código, ensamblajes y mates tipados | Procedura, 2026 [S1] | Plan de partes, relaciones comprobables, placement por anclajes, crítica localizada | Copiar su framework completo o métricas reportadas |
| Benchmark de agentes procedurales | 3DCodeBench, 2026 [S2] | Tareas aisladas, ejecutabilidad, medidas geométricas y visuales | Ejecutar modelos de embeddings pesados de forma obligatoria |
| Handoff de producción y especificaciones | BlenderArena, 2026 [S3] | Gates separados para UV, rig, materiales, deformación e intercambio | Dar éxito por una captura bonita |
| Referencias visuales diversas | BlenderWorld, 2026 [S4] | Briefs con imagen/dimensiones, evaluación multivista | Requerir referencias cuando el usuario solo quiere creatividad |
| Representación 3D rica con PBR | TRELLIS.2 [S5] | Separar forma, topología y atributos de superficie; adaptador opcional image-to-mesh | Requerir su modelo de 4B parámetros o velocidades de H100 en tu Mac |
| Rigging no dependiente de plantilla fija | UniRig y RigAnything, 2025 [S6–S7] | Jerarquía arbitraria por árbol, regiones, validación de pesos | Entrenar o integrar obligatoriamente redes neuronales |
| Rigging y animación desde mallas diversas | Puppeteer, NeurIPS 2025 [S8] | Separar predicción de esqueleto, skinning y movimiento; comprobaciones temporales | Requerir modelo de generación de vídeo |
| LLM animador de rigs ya existentes | GenRA, 2026 [S9] | Pasar resumen del rig, reposo, instrucciones y keyframes escasos; interpolación determinista | Enviar todos los vértices o pedir un script por frame |
| Generación de movimiento para rigs arbitrarios | Joints, Camera, Action!, 2026 [S10] | Representar movimiento por esqueleto independiente de apariencia; acciones y poses editables | Dependencia obligatoria de generador de vídeo o CUDA |
| IK procedural | FABRIK, 2011 y extensiones [S11] | Solver rápido, cadenas y restricciones para patas/tentáculos | Implementar física muscular completa desde cero |

**Decisión de arquitectura:** el enfoque principal seguirá siendo procedural y semántico. Las capacidades aprendidas se integrarán por interfaces opcionales para assets donde no alcance el pipeline (por ejemplo referencias muy complejas). No deben convertirse en la ruta estándar, ni bloquear la entrega de assets deterministas.

---

## 5. Arquitectura de destino

El sistema debe tener un flujo auditable:

```text
brief / referencia / medidas / estilo
        ↓
normalización de intención + selección de estrategia
        ↓
plan semántico + grafo de componentes / relaciones / restricciones
        ↓
módulos geométricos, superficies, composición, materiales
        ↓
rig / articulaciones / colliders / sockets / semántica de gameplay
        ↓
MotionSpec (poses y clips) + solucionadores automáticos
        ↓
build Blender → validadores → renders diagnósticos → crítica
        ↓                       ↑
correcciones localizadas ───────┘
        ↓
optimización por destino → exportación → reimportación
        ↓
paquete Roblox + test Studio + reporte de evidencia
```

### 5.1. Evolución del repositorio

Los nombres siguientes son orientativos. Revisa primero las responsabilidades actuales; agrega archivos únicamente donde falte una capacidad y reutiliza los registros, formatos y flujo de CLI.

- `morphology.py`, `assembly.py`: evolucionar EntityGraph y anclajes/relaciones.
- `geometry.py`, `curves.py`, `surfaces.py`, `organic.py`: motor de modelado expresivo, reparación y topología adaptativa; separar en `implicit_geometry.py` o `mesh_repair.py` si crecen demasiado.
- `rigging.py`, `articulated.py`, `deformation.py`: esqueleto, regiones de influencia, rigging de mecanismos, skinning y optimización de deformación.
- `animation_validation.py`: validar movimiento completo; crear `motion.py`/solvers para generar y hornear clips, evitando API duplicada.
- `materials.py`, `lighting.py`, `roblox_effects.py`: PBR, UV, baking, neón, runtime.
- `tools/blender/pipeline.py`: separar etapas en módulos reutilizables cuando facilite pruebas; mantener interfaz.
- `tools/glb_inspect.py`: lectura de skins, animaciones, accessors, materiales, extensiones señaladas; inspección robusta de contenedor y métricas post-export.
- `tools/studio.py`: versionado de operaciones, presupuesto, planes, reporte y comandos existentes; extender, no romper.
- `config/targets/roblox.json`: perfiles específicos, axes/escala, políticas de importación, export estático/animado.
- `schemas/`: planes, contratos de rigs, movimiento, salida, validación, materiales, luces, métricas y migración.
- `benchmarks/` y `tests/`: fixtures y casos independientes, evidencia reproducible.

### 5.2. Representation-first: el AssetPlan

Crea una representación declarativa **abierta** que sea ligera para Luna. No obligues a todos los assets a describirse exclusivamente en JSON. Mantén Python libre como escape controlado y permite composición de primitivas existentes.

Ejemplo conceptual de plan (no schema definitivo, completar y validar al implementarlo):

```json
{
  "schema_version": 1,
  "asset_id": "original-cave-creature",
  "kind": "creature",
  "style": {"id": "stylized-lowpoly", "seed": 42},
  "dimensions": {"unit": "stud", "width": 8, "height": 4, "depth": 12, "tolerance": 0.15},
  "components": [
    {"id": "body", "role": "primary_mass", "strategy": "implicit", "params": {"form": "elongated"}},
    {"id": "tail", "role": "appendage", "strategy": "sweep", "params": {"segments": 7}},
    {"id": "eye_cluster", "role": "emissive_detail", "strategy": "instances", "params": {"count": 6}}
  ],
  "relations": [
    {"type": "attach", "from": "tail.root", "to": "body.rear_socket"},
    {"type": "follow_deformation", "from": "eye_cluster", "to": "body.head_region"}
  ],
  "rig": {"mode": "skinned", "root": "root", "chains": ["spine", "tail", "legs"]},
  "motion_requests": [{"name": "idle", "loop": true}, {"name": "walk", "loop": true}],
  "target": {"engine": "roblox", "profile": "npc_stylized"}
}
```

Incluye unidades, transforms, rangos permitidos, nombres/IDs estables, roles físicos y visuales, referencias a componentes, prioridad de detalles, dependencia y criterios de aceptación. Utiliza las dimensiones y estilo del usuario. Si faltan restricciones, proceden defaults explícitos, revisables.

### 5.3. Grafo semántico y restricciones

El grafo admite múltiples raíces de composición en escenas, pero el rig deformable tiene una raíz coherente. Diferencia:

- Árbol de parentado (transform).
- Grafo de dependencia de parámetros (DAG; detecta ciclos).
- Relaciones geométricas (contacto, alineación, orientación, simetría, separación, apoyo, unión, interior, containment).
- Relaciones funcionales (bisagra, deslizamiento, giro, conexión eléctrica ficticia, conducto, socket, punto de interacción).
- Relaciones de rigging (región, hueso, influencia, unión rígida).
- Relaciones de exportación (mesh a MeshPart, parte a collider, socket a Attachment, material a SurfaceAppearance).

Soporta anclajes con frame 3D: origen, rotación y escala controlada. Resolver placement a partir de mate/alineación y dependencias, no coordenadas absolutas estimadas por LLM. Valida distancia, error angular, clearance, bounds, conexión y estados extremos de mecanismos. Iterar solo cuando existan constraints acopladas; preferir solución directa.

Cada cambio de un nodo invalida sus dependientes, no toda la escena arbitrariamente. Aprovecha hashes y estado existentes: source, plan, parámetros, herramientas, dependencias, mapas, perfil y versión. Si una relación geométrica requiere recalcular varias partes, hazlo de forma explícita y transaccional.

### 5.4. Selección de estrategia

Selecciona por propiedades de forma y uso, no por palabra clave única:

| Tipo de objeto | Estrategias candidatas |
|---|---|
| Rígido industrial | perfiles, extrusión, boolean, bevel, piezas y mates |
| Forma de revolución | revolve, perfiles con radios y material por sección |
| Orgánico continuo | barrido de secciones, loft, superficies implícitas, retopología |
| Criatura articulada | regiones morfológicas, skeleton tree, surface y detalles ligados |
| Ser amorfo | volúmenes, flujos, curvas y deformación soportable en destino |
| Edificio | módulos, restricciones, paredes, aberturas, accesibilidad |
| Vegetación | branching, instancias, hojas/raíces, silueta controlada |
| Estructura luminosa | geometría + material emisivo + anclaje de fuente real + state |
| Asset de escena | composición semántica, rutas, instancias, collider simple |
| Caso irregular | Python libre, referencia opcional, propiedad semántica y validación |

Comunica al LLM las capacidades relevantes con ejemplos mínimos. El agente produce un plan, no cientos de puntos de vértices ni keyframes si una función puede generarlos.

---

## 6. Motor geométrico universal

### 6.1. Primitivas y hard-surface

- Consolida aristas aptas para bevel, perfiles de extrusión arbitrarios, revolución, biselado controlado, booleans robustos, paneles, cajas estilizadas, láminas, marcos, conectores, tornillos, perfiles tubulares, grillas, piezas curvas, tuberías, escaleras y cavidades.
- Mantén escala, pivote y anclajes correctos. Valida polígonos simples, winding, rango, autointersección, huecos y clearance antes de construir.
- Usa boolean cuando cambia la topología de un sólido; no sustituir agujeros reales con planos negros si afectan silueta, colisión o navegación.
- Conserva modificadores y parámetros editables en el origen; conserva versión evaluada separada para export.
- No suavices todos los cantos. Controla hard edges, normals, bevel de tamaño relativo, silhouette y sombras.

### 6.2. Curvas, sweep y loft

Perfiles no circulares, radio/espesor variables, ramas, cintas, secciones elípticas, secciones asimétricas, torsión y atributos longitudinales. Usa marcos de transporte paralelo o una técnica de frames estable para evitar flipping y twisting; maneja colinealidad, giros extremos, cusps, caminos cerrados y ring alignment. No fuerces Frenet puro cuando produce inestabilidad en tramos rectos.

Interpolación configurable (lineal, Catmull-Rom/Bézier, suavizado limitado); muestreo adaptativo por curvatura y error de silueta, no densidad fija para todos. UV longitudinal por longitud de arco; seams explícitos; caps sólidos correctos, ends abiertos declarados; grosor para membranas donde corresponda.

Casos: tentáculos, cola, cuello, dedos, cuernos, raíces, cables, mangueras, tubos de neón, cabello estilizado, extremidades delgadas, perfiles de cuchillas ficticias y cintas.

### 6.3. Geometría implícita/SDF opcional y local

Introduce un backend procedural de campos de distancia firmada o una estrategia equivalente de superficies implícitas. No dependas de un modelo neuronal para ello.

- Esfera, elipsoide aproximado, cápsula, caja redondeada, segmento barrido, toro y formas combinables; transformadas coherentes, escalas no uniformes tratadas como distancias aproximadas con documentación.
- Unión, intersección, diferencia, unión suavizada y dilatación/erosión controlada cuando corresponda.
- Composición jerárquica de volúmenes con bounds y regiones semánticas: cuerpo de criatura, cuello, extremidad, cuernos, cavidades, piedras, coral, criatura abstracta.
- Mesh extraction por grid acotado/volume-to-mesh o método isosuperficie validado. Fija límite de resolución, memoria, tiempo y tamaño antes de alocar. Prefiere un backend Blender/Geometry Nodes accesible o librería CPU ligera opt-in; no escribas algoritmos complejos sin necesidad.
- Evalúa superficie, bordes, normales y volumen; detecta piezas desconectadas o puentes involuntarios. Usa resolución relativa a los detalles y presupuesto.
- Las superficies implícitas son adecuadas para continuidad orgánica, no para todos los bordes finos o piezas mecánicas. Conserva una representación híbrida.
- Identificadores/regiones deben transferirse al resultado mediante proximidad, máscaras o muestreo del campo y validar que no se pierdan. Si voxel remesh destruye UV/materiales/pesos, úsalo antes de rigging/UV/baking o transfiere atributos explícitamente; nunca después de forma silenciosa.

### 6.4. Morfología de entidades arbitrarias

No crear un único cuerpo humano que luego se estira. Construye una descripción de regiones, ejes y cadenas:

- Masa principal con una o varias regiones, simetría bilateral/radial/libre, centro de masa aproximado.
- Ramas y extremidades según la forma, N patas parametrizables, múltiples ojos, mandíbulas, cuellos, alas, apéndices y cola.
- Cada rama conoce raíz, articulaciones, longitud, grosor, taper, orientación, alcance y material.
- Piel continua cuando sea deseable; uniones rígidas para caparazón, cristales, robot, piedra, armadura y esqueleto.
- Detalles de superficie distribuidos con orientación normal, densidad, variación y exclusiones (escamas, plumas estilizadas, espinas, placas, pelaje geométrico simple, púas, cristales). Preservar expresión y no atiborrar la forma.
- No mezclar automáticamente mallas de escamas con piel si impide animar. Parentado rígido por región o pesos coherentes según caso.
- Modelar alas con esqueleto de nervios, membrana y articulaciones; cuernos y garras con orientación correcta; ojos colocados por sockets; telas espectrales estilizadas con controles de borde.
- Proporcionar operaciones de reflexión con transformadas y normales correctas; soportar asimetría sin forzar simetría.

### 6.5. Retopología y mallas aptas para deformación

No equiparar decimation con retopología. Define tres rutas:

1. **Superficie paramétrica:** generar loops/rings longitudinales con resolución controlada; colocar anillos extra cerca de articulaciones y preservarlos durante simplificación. Es la ruta preferida para colas, extremidades y tentáculos.
2. **Volúmenes orgánicos:** remesh como borrador; retopología aproximada mediante guías, proyección y/o herramientas Blender disponibles. Si no se logra una malla apta para deformación, declarar limitación y elegir representación más simple.
3. **Modelo rígido:** decimation controlada, preservación de silueta, UV seams, creases y materiales; no se requiere cuadrangulación perfecta para exportar triángulos.

Mide densidad, aspecto de triángulos, normales, bordes abiertos, shells, degenerate/wire, autointersecciones, volúmenes, UV degeneradas y distribución de aristas alrededor de joints. Diferencia superficie abierta intencional, shell cerrado y piezas independientes. No exigir quads para todo el mundo, pero favorecer estructura de deformación predecible.

### 6.6. Precisión y referencias

- Brief con tamaño, proporciones, silueta, número de partes, función, ejes y estilo. Cuando el usuario aporta imagen, crea medidas relativas y anclajes aproximados; no inventes profundidad desde una sola vista como hecho.
- Con referencias multivista, usa cámara conocida o aproximada, máscaras y proyección; calcula IoU de silueta, error de puntos clave 2D, dimensiones y encuadre. Si hay GT 3D alineado, Chamfer/surface distance normalizada y comparación de partes. No presentar métricas de parecido como prueba de calidad estética.
- Optimización local: identifica los parámetros responsables, propone rangos, evalúa candidato con función objetivo, conserva el mejor estado válido, detente si no mejora. Evita regenerar el asset entero.
- Documenta incertidumbre y pregunta solo cuando falte una restricción que realmente impida la entrega.

## 7. Sistema de rigging universal

### 7.1. Tipos de rig y decisión por asset

| Modo | Ejemplos | Implementación preferida |
|---|---|---|
| Static | Roca, muro, cartel | Malla, pivote funcional, sockets, collider |
| Rigid articulation | Escorpión mecánico, puerta, grúa, robot | Piezas rígidas, joints con transform y límites, manifest de ensamblaje |
| Skinned | Serpiente, dragón, bestia orgánica | Un esqueleto arbitrario, mallas vinculadas, pesos por región |
| Hybrid | Golem, insecto, criatura con armadura | Huesos deformables + piezas rígidas ligadas a regiones |
| Non-skeletal | Cristal flotante, orbe, espectro amorfo | Transformación, rig simple por controles o efecto Luau soportado |
| Avatar humanoide (opcional) | NPC de anatomía humana, avatar cuando sea solicitado | Rig requerido por su destino, sin imponerlo al resto |

Roblox tiene Bone para mallas con skinning, Animator y AnimationController para animaciones sin Humanoid. Motor6D sigue siendo apropiado para mecanismos no-avatar sin simulación física; las nuevas APIs de avatar pueden utilizar AnimationConstraint. Comprueba documentación y configuración del destino en el momento de implementar [R4–R6]. No crear un sistema de avatar R15 para cada animal.

### 7.2. SkeletonSpec

Árbol de huesos generado a partir del grafo de morfología. Identificador, padre, roll/orientación, head/tail, bind transform, región semántica, longitud, ejes de movimiento, límites, preferencia de pose, simetría y función. Un hueso raíz no deformable para el perfil Roblox; no asignar pesos al root según las specs generales [R1]. No confundir raíz del esqueleto con raíz lógica de un conjunto de props.

- Generación determinista directamente del plan, no inferir el esqueleto de una malla procedural cuya estructura ya conoces.
- Si se importa una malla sin semántica, permitir landmarks, guías por región y un backend de inferencia opcional con reporte de confianza.
- Construye cadenas de N segmentos, ramas radiales, parejas simétricas, espinas y colas, múltiples cuellos, mandíbula, alas y accesorios. Soporta longitud variable y proporciones libres.
- Valida parent inexistente/ciclo, huesos con longitud cero, transform inválido, nombre duplicado, root incorrecto, roll discontinuo, escalas no unitarias cuando sea requerido y dependencias que no se pueden exportar.
- Diferencia huesos de control (IK, pole, constraints) de deformables. Exporta únicamente lo riggable necesario, hornea su efecto.

### 7.3. Skinning semántico

El método por distancia euclidiana existente es un fallback, no la estrategia de producción. Puede asignar pesos a lados opuestos o apéndices próximos.

- Asigna regiones durante generación: torso, cuello, brazo, pata, cola, membrana, mandíbulas, apéndices, parte rígida. En cada región define lista de huesos candidatos, transiciones y exclusiones.
- Para superficies por sweep/loft, calcula pesos longitudinales por parámetro de sección; blend suave cerca de articulaciones.
- En mallas orgánicas fusionadas, utilizar pesos iniciales por región/proximidad, suavizado geodésico/topológico local y máscaras para no atravesar separaciones físicas. Permite Blender automatic weights/bone heat como alternativa con diagnóstico de fallo. Evalúa métodos más avanzados de difusión/biharmónicos o voxel binding solo si los casos los justifican.
- Piezas rígidas: 100% a un hueso deformable apropiado o parent rígido. No deformar dientes, cuernos, armadura o cristales si no se solicitó.
- Limita a cuatro influencias por vértice para Roblox, normaliza sumas a 1, limpia pesos infinitos/negativos, sin vértices huérfanos ni grupos extra. Al editar pesos, preservar grupos ajenos al rig cuando sean legítimos.
- Transferencia de pesos con correspondencia espacial/topológica para LOD o mallas de detalle. Verificar regiones difíciles, articulaciones y simetría; no guardar como éxito un peso transferido pero visualmente incorrecto.
- Dual quaternion / Preserve Volume de Blender puede ayudar en preview en algunas poses; verifica si el efecto corresponde a la deformación exportada. No asumir reproducción idéntica en Roblox.
- Agrega controles y herramientas de inspección: mapa de influencias por hueso, regiones, intensidad, hueso dominante, zonas sin peso, tests de poses extremas.

### 7.4. Runtime de articulaciones rígidas e híbridas

- Define joints con IDs de parte0/parte1, frames locales de pivot, eje, límites y transform de reposo; crear Motor6D o alternativa soportada según propósito.
- Ensamblar con WeldConstraint únicamente componentes estáticos; no soldar accidentalmente un componente animado que deba moverse.
- Mecanismos físicos utilizan constraints apropiados, límites y comportamiento testado de física; no sustituir simulación por keyframes simultáneos sin decidir autoridad.
- Genera un script idempotente de ensamblaje a partir del manifest. Permite configurar partes anchored/unanchored, collision groups y root.
- Mantén modelado y lógica de gameplay independientes. El asset entrega rig, accesorios y clips, no una IA de enemigo improvisada por defecto.

---

## 8. Motor de animación procedural y asistida por LLM

La animación no debe depender de escribir Python distinto para cada criatura. Separa el diseño de movimiento (decisión de Luna) de la realización numérica.

### 8.1. MotionSpec, poses y clips

Representa clips por semántica, duración en segundos, FPS de export, loop/no loop, root motion, pistas por joint o control, pose clave, easing/interpolación, restricciones de contacto y eventos.

```json
{
  "name": "walk",
  "duration_seconds": 1.0,
  "fps": 30,
  "loop": true,
  "root_motion": "in_place",
  "gait": {
    "period": 1.0,
    "duty_factor": 0.65,
    "step_length_studs": 1.2,
    "step_height_studs": 0.2,
    "phase_schedule": "alternating_groups"
  },
  "contacts": [
    {"role": "leg_left_0_end", "surface": "ground", "phase": [0, 0.65]}
  ],
  "events": [{"name": "footstep_left", "time_seconds": 0.12}]
}
```

El ejemplo no prescribe un gait universal ni es un clip final; el schema debe validar roles existentes, fases, intervalos y compatibilidad. El plan de movimiento contiene comandos abstractos (look_at, reach, bend, step, flutter, coil, hover, lunge, open/close, recoil ficticio, idle); el solver genera transformadas y Blender keyframes.

- LLM recibe solo el árbol de rig resumido, pose base, límites, capacidades, escala y, cuando exista, imágenes/render de poses. Devuelve intención y keyframes escasos en lugar de un valor para cada frame.
- Interpola posición y escala con límites, rotación con quaternions y continuidad de hemisferio; evita gimbal lock y overshoot. Soporta curvas y easing ajustables.
- Clips nombrados, reproducibles, editables, con duraciones/frames coherentes. Acciones discretas y loops no deben compartir las mismas condiciones de cierre.
- Root motion separado del movimiento local. Para NPC de Roblox preferir clips in-place y velocidad controlada por gameplay, salvo solicitud distinta; registrar velocidad esperada para evitar foot skating.
- Eventos asociables a sonidos, golpe ficticio de gameplay, partículas, pisadas, estado de luz o apertura de pieza; no mezclar lógica de daño con la exportación de malla.
- Reutiliza clips mediante retargeting semántico: rest pose, ejes, proporciones y roles correspondientes. Declara una incompatibilidad si faltan articulaciones; no asumir mismo número de huesos.

### 8.2. Solvers deterministas

- **FK**: jerarquía estable, útil para cola/espina y mecanismos simples.
- **IK de dos segmentos**: patas, brazos y otros chains cortos; pole vector, límites, objetivo alcanzable y prevención de inversión.
- Estado de implementación en este checkout: se añadió `solve_two_bone_ik` con alcance y pole explícitos; `solve_fabrik` para N segmentos, con `max_iterations` y error reportado. FABRIK conserva longitudes, pero aún no implementa límites angulares, pole control robusto ni foot locking; ambos requieren fixtures y revisión visual antes de aceptarse como solvers de producción.
- **FABRIK/CCD o solver Blender existente**: N segmentos, targets múltiples y restricciones. Usar la técnica más simple apropiada por rig; registrar convergencia/error, resolución de objetivos fuera de alcance.
- **Foot locking**: distinguir stance y swing; contacto del pie estable en espacio del suelo durante apoyo; trayectoria de elevación y aterrizaje suave; ajuste de altura del cuerpo. Para clips in-place medir en coordenadas compensadas por avance virtual.
- **Locomoción procedural**: gait según topología (parejas de patas, grupos alternantes, tetrapod, tripod u otras configuraciones, sincronía/asincronía). Calcular fases desde roles y estabilidad, no un seno idéntico para todos. Variar stride, frecuencia, dirección y altura.
- **Cuerpo dinámico**: inclinación, bob, respiración, transferencia de peso visual, rotación de cadera, follow-through, anticipación y settling. No requiere simulación muscular.
- **Ondas y secundaria**: movimiento con desfase a lo largo de cola, serpiente, tentáculos, aletas, antenas y espectros. Respeta longitud de cadena y anclajes, amortiguación, límites de amplitud y continuidad temporal.
- **Vuelo**: ala en fases con articulaciones, plegado, despegue, planeo, flap y aterrizaje; membrana asociada al rig. No girar ala completa como placa rígida salvo estilo requerido.
- **Mecanismos**: apertura/cierre con pivot real, pistones, rotación de engranaje visual, extensión/retracción, torretas, cadenas y ruedas. Valida restricciones cinemáticas y colisión.
- **Forma no esquelética**: ondear/respirar con bones simplificados o deformación preview. Si la forma depende de modifiers y shape keys no soportados en destino, proponer baking a huesos, piezas rígidas o VFX; conservar original y marcar degradación.

Estos controles priorizan animación legible en juegos, no fotorealismo biomecánico. Puede haber exageración estilística declarada.

### 8.3. Biblioteca de acciones composables

Construir movimientos por composición y parámetros; no generar todas estas acciones para todos los assets automáticamente.

- Terrestres: idle, walk, run, turn, stop, jump, land, crouch, climb cuando proceda.
- Criaturas: roar/alert, attack animado ficticio, recoil, stagger, fall/defeat, crawl, emerge, retract, tail swipe, aviso/amenaza.
- Voladoras: takeoff, flap, glide, hover, dive, land.
- Acuáticas: swim, turn, propel, tentacle pulse.
- Espectros/abstractos: hover, float, flicker, pulse, stretch, apparition, vanish, burst mediante representación soportada.
- Mecánicas: idle, rotate, open, close, deploy, retract, activate/deactivate, malfunction.
- Transiciones: mezcla de idle a walk/run, fase sincronizada, duración y prioridades; evita discontinuidades visuales en animaciones que se interrumpen.

Genera primero las acciones solicitadas, un conjunto mínimo útil y un preview. Agregar catálogo extendido de modo opt-in por presupuesto.

### 8.4. Bake y empaquetado de clips

- Define FPS, rango inclusivo/exclusivo consistente, muestreo, interpolación y escala temporal. Clip de 1 s debe durar 1 s independientemente del FPS.
- Hornea pose y constraints solo en una copia exportable, conserva rig editable y controles originales.
- Optimiza keyframes por error representacional, manteniendo frames de contacto, extremos, eventos y transiciones. No decimar por cantidad fija si rompe timing.
- En GLB inspecciona animation samplers, canales, tiempos finitos, nodo objetivo y quaternion; verifica que cada clip contenga todos los canales necesarios. Fallar si se exige skin y el GLB no lo tiene.
- FBX separado por clip para Roblox; configura bake_anim y rango; reimporta en escena de prueba y compara poses/transformadas sin nombres ambiguos.
- Un clip con formato válido puede requerir subida como Animation asset en Studio. Genera `animation_manifest.json` con ID lógico y campo de recurso remoto pendiente, sin inventar asset IDs.
- Genera harness Luau: crea/usa AnimationController + Animator (u objeto del destino adecuado), carga Animation con ID real cuando esté disponible, aplica prioridad/loop y reporta reproducción. No uses APIs deprecated sin motivo.
- Los motions rígidos pueden representarse mediante pistas de juntas en un sidecar Luau si el importador no acepta animación directa de empties. No mezclar arbitrariamente Animator y actualización manual del mismo joint.

### 8.5. Validación de movimiento más allá del loop

Muestrea en frame de inicio, final, extremos, mitad, contactos, cambios de dirección y un conjunto regular. Para animaciones simples usa todos los frames si el presupuesto lo permite. Reporta:

- Duración/FPS y canales presentes.
- Cierre de posición, orientación y velocidad para loops.
- Trayectoria, límites de joint, estabilidad de longitud y deformación.
- Distancia anchor/socket en todos los frames; partes y adornos no se separan.
- Error IK a objetivo; contacto, penetración del suelo y deslizamiento durante stance.
- Self-intersections no intencionales de regiones alejadas y colisiones significativas; usa BVH/colisión aproximada, no falsas alarmas por superficies conectadas.
- Ratios de aristas, área de triángulos, colapso, inversión, volumen local, stretching; umbrales relativos a tamaño y finalidad. No usar un límite absoluto min_triangle_area que falle microassets sin considerar escala.
- Cambio de pose mínimo solicitado, no considerar un rig estático que pasa edge checks como clip válido.
- Jerk/velocidad angular excesiva y jitter de puntos clave, con tolerancias adaptadas al estilo. Detectar saltos injustificados; permitir squash/stretch y anticipación cuando se declaren.
- Muestra de poses front/side/3/4 y tira de fotogramas; generar un MP4/GIF opcional con parámetros versionados y sin depender de códecs ausentes.
- Round-trip: comparar pose reimportada contra pose de origen normalizada, midiendo RMS/max de landmarks y transformadas con tolerancia. Si el formato no conserva una propiedad, reportarla, no fingir éxito.

Las métricas no certifican movimiento natural; revisión visual del clip, prueba dentro de juego y test de gameplay son gates distintos.

---

## 9. Materiales, UV, texturas PBR y acabado artístico

### 9.1. MaterialSpec

Describir no solo color sino clase de superficie, escala física/relativa de detalle, roughness, metalness, color base, normal detail, máscaras de desgaste y emisión. Conserva estilo global y variantes por asset; no usar ruido uniforme para todos.

Catálogo composable: madera y corte transversal, metal pintado/oxidado, piedra/roca, cristal, plástico, piel/escamas, hueso, cuero, tela, suciedad, vegetación, vidrio aproximado para Roblox, cerámica, papel, lava/magia/cuero fantástico, neón, señalética. Añadir parámetros de desgaste por bordes/rincones/suelo cuando proceda.

### 9.2. Mapas y UV

- UV automática por tipo: proyección cúbica/planar para objetos rígidos, cilíndrica para tubos, UV por longitud de arco para sweep, seams semánticos y atlas para formas orgánicas. No aplicar smart unwrap indiscriminado sin medir distorsión.
- Para cada mesh final que requiere textura, un UV set de destino en [0,1], padding calculado en píxeles, densidad relativa/texel density, minimizar overlap no intencional y distorsión; solapamiento de UV deliberado para repetición/simetría permitido si compatible con destino.
- Baking: albedo/color, normal tangente OpenGL Y+ (MikkTSpace según destino), roughness, metalness y máscara emisiva si procede. Mapas de dato en espacio no-color; convierte canales correctamente, evita doble gamma. AO opcional para workflow artístico (no asumir que SurfaceAppearance tiene slot AO).
- Si usa Blender nodos procedurales, convertirlos a texturas reproducibles para intercambio, no asumir que los nodos se importan. Guardar mapas y hashes; validación de dimensiones, formato, transparencia, rango, canales y color space.
- Normal bake high-to-low: controla cage/ray distance, seams, orientación y reproducibilidad. Comprueba detalles bajo iluminación neutra y adversa; si hay error visible reporta.
- Albedo no debe contener reflejos, luces direccionales, sombras duras de un render de inspección; PBR separa apariencia de iluminación.
- Para Roblox use Metalness/Roughness, SurfaceAppearance y referencias a IDs de mapas que existan. No anticipar que SurfaceAppearance puede mutar arbitrariamente en runtime; la documentación señala restricciones [R2–R3]. Usa variantes materiales/preparación autorizada y APIs soportadas.
- Roblox documenta resoluciones y presupuestos por tipo; consulta antes de congelar el perfil. Usa presets preferidos 256/512/1024 según tamaño y visibilidad; hasta mayor resolución solo por necesidad demostrada y compatibilidad oficial. No confundir máximo general de textura con presupuesto PBR específico.
- Roblox indica una sola asignación de material por mesh; decide un atlas para piezas visualmente compatibles o separa meshes por material si lo exige el importador. Cuenta el impacto en partes y rendimiento. Exportar sin resolver esto no equivale a compatibilidad.

### 9.3. Detalle económico

Prioriza silueta y forma primaria. Crea detalle secundario (placas, escamas, tornillos, remaches) donde se vea; detalle terciario en normal/bake cuando sea adecuado. Controla densidad y repeticiones. No generar 10,000 escamas individuales como MeshParts. Distingue hero asset y enemigo repetido.

Conserva la capacidad de Luna de definir materiales por un pequeño diccionario de parámetros y reutiliza el mismo sistema para props, personajes, edificios e iluminación.

---

## 10. Luminarias, neones y efectos para Roblox

El producto es responsable de **assets funcionales que iluminan**, no de replicar exactamente el motor de render de Blender en Roblox. Los valores fotométricos de Blender y Brightness/Range de Roblox no tienen equivalencia exacta, por lo que se calibran por perfil y se validan en destino [R7–R9].

### 10.1. LightAssetSpec

Cada luminaria se compone de geometría, superficies emisivas, fuentes reales, sockets/attachment, estado, perfiles de animación, alcance, ángulo, sombras, color, presupuesto, activación y punto de interacción. Declarar unidades de geometría, luz y espacio de coordenadas.

- Faroles, lámparas de techo, pared, escritorio, linternas, focos industriales, proyectores estilizados, luces de emergencia, tiras LED, neones con texto libre o símbolo original, señalética, semáforos ficticios, velas estilizadas, objetos mágicos.
- Genera pantallas y difusores, reflector, foco, soporte, carcasa, base, cable y anclaje funcional según el diseño. Evita que la fuente esté tapada por carcasa opaca; valida geometría y dirección.
- PointLight omnidireccional; SpotLight direccional; SurfaceLight para caras donde realmente corresponda. El attachment debe seguir al host, incluso en animación.
- Neón con tubos y perfiles, letra/forma mediante fuentes con licencia o trazos libres, tamaño y grosor adaptativos; no limitado al letrero NEON hardcodeado. Crea geometría y material, separa luz ambiental opcional.
- Material emisivo y luz real son conceptos distintos; no asumir que Material.Neon ilumina el entorno.
- Simulación de halo/bloom y efectos depende de escena/runtime. Exportar recomendaciones, no modificar Lighting global del juego por defecto.

### 10.2. Control de estados e iluminación temporal

- OFF, ON, pulse, breathe, flicker, broken lamp, warning, color cycle, sequential, fade, interacciones. El estado master manda sobre perfil.
- Funciones puras para evaluar una fuente a partir de seed y elapsed time; no depende del FPS (salvo muestreo). Usa LUT/cache o scheduler compartido.
- Mantén color base, emission mask, brillo base y rango; OFF debe apagar visual y luz real cuando se especifica. Diferencia lámpara con bombilla apagada de material que permanece brillante por decisión artística.
- Desactivar partículas/trails/beams si el modo incluye efectos completos, o permitir apagar solo luces explícitamente.
- Exporta configuraciones JSON versionadas y Luau idempotente. Permite aplicar a múltiples clones sin colisiones y cleanup. No crear una conexión Heartbeat por luz.
- Configura LOD de luz/efecto y prioridades: sombras solo donde sean importantes, rango limitado, actualización adaptativa/distancia. Valida carga de 10/100 instancias en escena pequeña; no establecer presupuesto universal sin probar.

### 10.3. VFX

- Attachment endpoints para Beam y Trail, presets de ParticleEmitter con duración, velocidad, tasa, tamaño, transparencia, ColorSequence y presupuesto.
- Texturas de efectos locales procedurales o provistas con licencia; si requieren upload, marcar ID pendiente.
- Portal, energía, aura, humo estilizado, chispas, fantasma, ojos brillantes, propulsión ficticia, neblina localizada.
- Control de pools y activación por distancia/eventos; no renderizar indiscriminadamente. Assets con VFX incluyen preview y test de Runtime de estado y mapeo del host.

### 10.4. Validación luminosa

Capturas ON/OFF con misma cámara, exposición y entorno; pass de emisor, preview en ambiente oscuro y luz neutra. Mide diferencia visual, área iluminada, orientación efectiva y obstrucción. Evalúa la **luz del asset**, no la luz area del estudio. Las mediciones Blender son aproximaciones; confirma función y apariencia en Studio con fixture de pared/suelo/hosts escalados/rotados.

---

## 11. Escenarios, arquitectura y objetos funcionales

Mantén y expande los avances en landmarks, entornos y escenas. El salto de calidad no depende de que el agente memorice edificios particulares.

- Componentes semánticos modulares para habitación, pared, ventana, cimiento, escalera, puerta, arco, techo, plataforma, pasillos, puentes, fachadas y muebles.
- Dimensiones, espacio útil, proporciones y acceso; raycasts de apoyo, aberturas reales, ausencia de bloqueadores, continuidad y altura libre. Parametrizar grosor de paredes y tolerancias.
- Semántica para poses/movimiento de puertas, mecanismos, puntos de interacción, sockets, conectividad eléctrica ficticia y anchors.
- Layout de escena por zonas, rutas, densidad, jerarquía del conjunto, instancias compartidas y presupuesto de vista. Generar un esquema antes de construir cientos de objetos.
- Reutilización de mobiliario, lámparas y props con variaciones de material/escala/posición; ID único por instancia, dependencias de los prototipos.
- Separar el asset estático de un mapa jugable. Si se solicita mapa, entregar collider/volúmenes funcionales, pivotes, puntos de aparición indicados por el usuario, rutas comprobables y test de navegación. No afirmar que una escena Blender es un nivel jugable.
- Collision mesh sencillo o primitives compuestas para cada caso. Importación de visuales y collider negociados con Studio; ajustar CanCollide, collision groups y Root según asset. Evitar colisiones excesivamente finas costosas.

---

## 12. Renderizador de inspección y sistema de crítica

### 12.1. Perfiles de render

- **Fast:** preview rápido de 256–384 px, 3/4 y vistas esenciales. Usado en primera iteración.
- **Inspect:** vistas ortográficas consistentes frontal, trasera, laterales, arriba, perspectiva y hoja de contacto; 512 px o configurable.
- **Detail:** acercamientos automáticos por región (cara, patas, ensamblajes, garras, material, unión, luminaria); maximizar superficie visible, no encuadrar un objeto enorme en 100 px.
- **Technical:** silueta, clay sin material, normales/wireframe, UV, regiones, huesos, pesos, colliders, intersections y pose sheet. Renderizar pases solo si aportan a la tarea.
- **Showcase:** iluminación artística opcional, cámara de perspectiva y fondo limpio. No utilizarlo como prueba de que la topología o juego funcionan.
- **Motion:** storyboard de frames seleccionados, clip ligero y overlays de contacto/anclaje. Uso bajo demanda para ahorrar tiempo.

Cámara estable por asset y vistas según eje declarado. Luz fija entre vistas de inspección; exposición, color management y fondo conocidos. Fitting por bounds, no por número de objeto. Guarda cámara y preview settings; permite comparar resultados sin confundir cambios de pose, escala y material.

### 12.2. Crítico y refinamiento

El crítico debe recibir brief, medidas, reglas, diagnóstico numérico y pocas imágenes significativas. Su salida es structured findings: código de error, componente, motivo, severidad, evidencia, modificación sugerida y condición de cierre.

- No usar modelo multimodal si no hay acceso; reporte técnico y revisión humana son alternativas. Marcar revisión visual pendiente.
- Primera iteración corrige errores deterministas mediante repair functions. Segunda solicita al LLM diagnóstico de aspectos cualitativos no resueltos. Aplicar cambios mínimos al parámetro/grafo/parte.
- Comparar antes/después bajo misma cámara y condición. No aceptar una mejora estética si rompe presupuesto, conexión, animación o función.
- Presupuesto por categoría: máximo de iteraciones, segundos por etapa, número de renders, tokens si disponibles y cap de complejidad. Ejemplo inicial: hasta 2 correcciones focalizadas, elevar con permiso/contexto si la tarea es compleja. No presentar estos valores como óptimos; medir.
- Hacer rollback a último candidato válido si empeora. Reportar limitación concreta cuando se agota presupuesto.
- No autoeditar scripts no relacionados; conserva un diff o registro por iteración y causas.

---

## 13. Optimización, exportación y Roblox Studio

### 13.1. Presupuestos iniciales propios (no son límites oficiales)

| Perfil | Triángulos totales orientativos | Mallas objetivo | Mapas sugeridos |
|---|---:|---:|---|
| Prop simple / roca | 100–2,000 | 1–4 | paleta o 256 |
| Vegetación / prop repetido | 300–3,000 | 1–5 | 256–512 |
| NPC de multitud | 1,000–5,000 | 1–6 | 256–512 |
| Criatura común | 3,000–10,000 | 1–12 si skinned | 512–1024 |
| Hero monster | 8,000–20,000, distribuidos según necesidad | 1–24 si skinned | 512–1024, excepcionalmente más si procede |
| Mecanismo segmentado | según articulaciones | una por unión física necesaria | atlas por grupo |
| Arquitectura | por módulo/bloque visible | por material, colisión y uso | 256–1024 |

Ajusta valores al brief, distancia, cantidad de instancias y dispositivos objetivo. 46 MeshParts para una araña puede ser aceptable en un hero ocasional, pero no necesariamente para un enjambre. No imponer una malla única si impide articulación, materiales o colisiones.

### 13.2. LODs y recursos

- LOD por distancia según uso, presupuesto y silueta; no crear todos los niveles por defecto para props minúsculos.
- Mesh reduction consciente de rigging: conservar huesos, weights, seams, material, borde articular, deformación y anclajes. No aplicar decimate destructivo a skinned mesh sin transferencia de atributos y testeos de poses.
- Agrupa detalles estáticos por material y región; para deformables agrupa por compatibilidad de rig y materiales. No agrupar partes que necesitan movimiento independiente.
- Texture atlas cuando permita reducir materiales y memoria; mip/padding adecuados. Presupuesto texture maps por cantidad, dimensiones, canales y memoria aproximada.
- Instancias/prototipos y clones en escena; runtime LOD específico de Roblox solo si aporta y es compatible. No afirmar que importar un GLB de LOD crea automáticamente LODs elegibles en Roblox.
- Generar collider simple, no duplicar el render de alto detalle como física por defecto.
- Métricas por asset y carga: triángulos finales, vértices exportados, MeshParts, texturas, huesos, VFX/luces activas, tiempo de frame en fixture si medido. No inferir FPS sin ejecutar.

### 13.3. Paquete final por asset

Mantén las rutas actuales y agrega solo artefactos necesarios. Un ejemplo de salida extendida:

```text
assets/original-creature/
  asset.json
  source.py
  plan.json                     # si la ruta utiliza plan declarativo
  dependencies.json             # o contrato de dependencias existente
  rig.json                      # si procede
  motions/                      # MotionSpec y metadatos de clips
  textures/                     # mapas necesarios con hashes
  model.blend                   # generado y editable
  renders/                      # hojas de contacto, motion sheet, etc.
  exports/
    model.glb
    model.fbx
    animations/idle.fbx         # solo para rig/clips requeridos
    animations/walk.fbx
    roblox-effects.json         # si procede
    roblox-effects.luau
    roblox-rig.luau             # si requiere ensamblaje
    roblox-import-manifest.json
  validation.json
  pipeline-state.json
  review.json                   # usa formato existente o migración compatible
  provenance.json
  README.md                     # uso, estado, limitaciones, pasos de Studio
```

Interfaces explícitas para mesh/rig/colliders/attachments/texture IDs/animation IDs y estados pendientes. La salida se versiona con perfil, escala, transform de coordenadas, ejes, unidades, hashes y métricas. No sobreescribir resultados válidos ante fallo de build/export.

### 13.4. Transformaciones, pivote y round-trip

- Test fixture con forma asimétrica, flechas de ejes, distancia conocida, pivot no centrado, transform padre/hijo, hueso orientado y FX direccional.
- Verificar geometría, bounds, handedness, ejes y escala (revisar convenciones de Blender, FBX/GLB y Studio; no asumir 1 m = 1 stud; conservar unidad definida por proyecto).
- Comparar transforms, huesos, weights/canales, materiales y UV del origen y reimportado dentro de tolerancia relativa configurable; registrar diferencias esperadas por split de malla y triangulación.
- Reimporta GLB/FBX en nueva escena y verifica archivos con inspectores sin confiar únicamente en que Blender export terminó con exit code 0.
- Si faltan huesos, canales, máscaras/texturas requeridas, IDs de host o dimensiones, fail de compatibilidad. No marcar ready solo por existir model.fbx.

### 13.5. Harness Studio

Crear lugar local de pruebas, plugin o script/herramienta de comando para importar/ensamblar assets preparados y ejecutar pruebas. No automatizar publicación de assets sin credenciales/autorización. Si importar requiere UI/manual, documenta pasos y exporta un checklist/marcadores de aceptación.

- Importación de model.fbx o GLB según importador documentado del destino. Registrar versión Studio y opciones; manejar cambios de nombre o pivote.
- Comprobar número de MeshParts, bounds en studs, attachments, atributos y jerarquía.
- Skinned: Bone instances, animación real con Animation asset autorizado, pose de reposo y extremos. Rigid: joints y movimiento/limits.
- PBR: SurfaceAppearance y resource IDs válidos; confirmar visualmente materiales con luces diferentes.
- Effects: apply dos veces y clonar, master OFF, iluminación orientada, VFX endpoints y perfiles.
- Physics: collider, anclaje, interacción de jugador cuando corresponda, caída/ensamble, suelo.
- Carga: escena con instancias configurables, medición real de rendimiento (si disponible) y reporte de entorno. No afirmar compatibilidad Roblox móvil mediante una prueba de escritorio.
- Estados: `blender_valid`, `visual_reviewed`, `exchange_valid`, `roblox_verified` independientes, con fecha/evidencia. Si Studio no está accesible, `roblox_verified=false/not_run` y ofrece instrucciones.

---

## 14. Validación, benchmark y optimización específicamente para Luna

### 14.1. Contrato de validación

Los validadores devuelven results por componente con código, severidad (error/warning/info), valores observados, límites, política, frame/pose si aplica, evidencia y sugerencia de reparación. Introducir presets de aceptación para sólido, lámina, shell, multi-mesh, rigged, mecanismo, FX, escena.

- **Geometría:** finitud, triángulos, winding, manifold, shells, self-intersection/overlap permitido, bounds, orientación, grosor, contacto y clearance.
- **Semántica:** partes obligatorias, cantidades correctas, relaciones, proporciones, función, accesibilidad, dependencias.
- **Material/UV:** mapas, UV, baking, memoria, color space, compatibilidad.
- **Rig:** raíz, jerarquía, huesos, pesos, influencias, deformación, rigid pieces y presupuesto.
- **Motion:** contactos, pose, separación, timing, cierre, jitter, penetración, clip y canales exportados.
- **Destino:** tamaño por mesh, export, textura, unidades, clips, import y runtime.
- **Visual:** revisión por brief, estilo y legibilidad con evidencia; no sustituye tests.

Definir thresholds sensibles al tamaño y estilo. Permitir excepciones justificadas en manifest (por ejemplo membrana abierta en origen, pero su salida incluye grosor), nunca una opción global ignore_errors. Validación negativa obligatoria por cada nuevo gate.

### 14.2. Benchmark A/B/C/D

Conserva esquema existente y agrega condiciones claramente aisladas:

- A: Luna + bpy directo + mismo tiempo de generación, sin herramientas nuevas.
- B: Luna + documentación/habilidades existentes.
- C: flujo anterior del repositorio (base versionada).
- D: V3 con planes, herramientas, validación y corrección localizada.

Congela prompts, seed cuando sea posible, versión/modelo exactos, settings, equipo, perfil Blender, límite de iteraciones, wall time y acceso a referencias. Usa sesiones independientes, orden alternado/aleatorio y no dejar soluciones anteriores dentro del contexto ni del árbol de trabajo. Registra errores y runs fallidos. Si tokens no disponibles, marcar null; no estimar como si fueran medidos.

Mínimo exploratorio: 3 repeticiones independientes por tarea/condición, luego aumentar cuando haya variabilidad; no declarar significación estadística con n pequeño. Separar métricas de tiempo del LLM y Blender. Comparar tasas de aceptación, error dimensional, reconocimiento, silueta, geometría, animación, costos medidos, iteraciones y correcciones humanas. Reportar mediana, rangos, dispersión y fallos, no solo mejor caso.

### 14.3. Categorías de prueba independiente

Construye prompts nuevos que no tengan source.py resuelto previamente y con combinaciones no presentes en el catálogo:

1. Criatura cavernícola de seis patas con placas y antenas.
2. Dragón original alargado con cuatro alas y cola flexible.
3. Fantasma con capucha/membranas, ausencia de piernas y flotación.
4. Entidad asimétrica con tres apéndices, órgano emisivo y movimiento ondulante.
5. Planta carnívora con mandíbula, raíces y hojas que reaccionan.
6. Araña mecánica con ocho patas articuladas y gait estable.
7. Criatura marina híbrida con cilios o tentáculos de distinto largo.
8. Golem pétreo con manos rígidas y articulaciones móviles.
9. Lámpara industrial con dos brazos y foco ajustable.
10. Letrero de neón con texto especificado por el usuario y animación de ON/OFF.
11. Farol con carcasa, difusor y luz direccional en una escena oscura.
12. Habitación con puerta y escalones transitables, mobiliario y luces.
13. Estructura arquitectónica con arcos, pasarela, paredes y accesos.
14. Objeto abstracto de múltiples anillos emisivos orbitando.
15. Herramienta mecánica con dimensiones, pivot y textura desgastada.
16. Árbol/vegetación con ramificación, semilla, LOD y presupuesto.
17. Opcional: NPC humanoide simple, solo para probar extensibilidad.

Los briefs deben contener función, estilo, dimensiones, criterios técnicos y acciones requeridas. Evalúa rig y animación solo en los que lo piden. No resuelvas todos agregando generadores de esos nombres. Evalúa también variaciones de cantidades, proporciones, asimetría, escala y combinaciones inéditas.

### 14.4. Métricas y evaluación

| Dimensión | Evidencia |
|---|---|
| Semántica | rúbrica ciega: reconocimiento, número y función de partes, estilo y brief |
| Forma | dimensiones, landmarks, silueta multivista, Chamfer si hay referencia 3D alineada |
| Malla | defectos, shell, UV, tris/verts/meshes/primitivas |
| Rig | pesos, influencia, jerarquía, error deformación/anchor, reimport |
| Movimiento | contacto, timing, loop, jitter, penetración; clip visual |
| Roblox | importación y harness (pass/fail/not_run) |
| Eficiencia | costo tokens medidos, tiempo LLM, tiempo Blender, segundos correcciones |
| Edición | cambiar parámetros sin romper relaciones y sin reescribir asset |
| Robustez | tasa de éxito en prompts nuevos y reproducibilidad |

No evaluar similitud por LLM como única métrica. Los embeddings visuales son opcionales si modelo/licencia/compute lo permiten; usar rúbrica humana ciega o crítica estructurada con su limitación. Si no hay GT, no inventar distancia real al objeto.

### 14.5. Eficiencia del agente y memoria de trabajo

No construir un enjambre de agentes por defecto. En Codex Luna, es suficiente un ciclo dirigido por herramientas con estados claros:

1. Recuperar catálogo/guía relevante mediante búsqueda semántica o tags/índice local barato.
2. Consultar firmas y pocos ejemplos del módulo.
3. Generar/actualizar plan o componente faltante.
4. Ejecutar build/validate focalizado.
5. Leer reporte compacto y un máximo de imágenes relevante.
6. Patch local, volver a medir si presupuesto lo permite.
7. Registrar aceptación y exportación, no volver a analizar todo.

Mantener un registro de decisiones, pruebas y dependencias. Evita que el LLM reutilice una conclusión invalidada por cambio de parámetros, source o target. Hashes + dependencias + invalidación selectiva; no usar memorias de "se veía bien" como evidencia vigente. Herramientas capaces de corregir errores conocidos con funciones deterministas ahorran tokens.

Cache de assets y resultados ligados a versión/seed/parámetros/brief/perfil; cache de renders y métricas sin reutilizar artefactos fuera de fecha. Mide rendimiento antes de complicar la arquitectura.

---

## 15. Roadmap ejecutable y criterios de salida

Trabaja en este orden. Cada etapa debe dejar una versión funcional y un reporte, no una reescritura masiva sin puntos de control.

### Fase 0 — Estabilización (bloqueante)

- [x] Reproducir problemas P0 sobre HEAD actual y repetir regresiones focales en el árbol actual (18 dic 2026; ver `PROGRESS.md`).
- [x] Implementar corrección del enum de render, tubos con caps, winding de garras, jerarquía de tail tip y spines (requiere repetir pruebas funcionales en el árbol actual).
- [x] Implementar OFF de preview, runtime master switch, rechazo de IDs duplicados y resolución de hosts (el comportamiento runtime se probó en Studio en una sesión anterior; repetir regresiones de export pendiente).
- [x] Implementar perfiles/categorías y presupuestos por mesh y asset, con diagnósticos estructurados (falta la ronda funcional amplia).
- [x] Verificar tests afectados, suite rápida y smoke Blender/render/export. Blender 5.2.2 LTS aprobado localmente; Studio sigue siendo gate separado.
- [x] Publicar internamente informe de pruebas con comandos, versión/entorno y resultados reales en `PROGRESS.md` y `blender-smoke-reports/20261218T-v3-final.json`.

**Salida:** las regresiones auditadas ya no se reproducen; artefactos anteriores válidos siguen reconstruyéndose. Si no es posible una prueba Studio, marcarla pendiente explícitamente.

### Fase 1 — Rig y animación end-to-end

- [ ] SkeletonSpec/rig modes y skinning semántico básico (por región/sweep, fallback validado).
- [x] Serpiente/flexible con rig de verdad, idle y movimiento ondulante, GLB skin, FBX clip, skinning_check (quality y round-trip Blender aprobados 18 dic 2026; playback Roblox Studio pendiente).
- [x] Araña mecánica con articulaciones de destino, gait mínimo, contacto y validación de anclaje (24 Motor6D; quality, FBX round-trip y 12 contactos pasan localmente en Blender 5.2.2; playback Studio pendiente).
- [x] Dragón con tail, alas y adornos coherentes, acciones solicitadas, deformación y export (6 Motor6D + 41 WeldConstraint; clip FBX 6/6 bindings y quality pasan localmente; playback Studio pendiente).
- [ ] MotionSpec, FK/IK básicos, baking de clips, round-trip y perfil de exportación.
- [ ] Harness Studio para reproducir una animación deformable y una rígida.

**Salida:** por lo menos un asset skinned y uno rígido pasan validación y round-trip, con playback Studio comprobado si se dispone de acceso. No declarar "Roblox-ready" si falta el test de motor.

### Fase 2 — Motor de formas complejas

- [ ] AssetPlan y relaciones/anchors comprobables.
- [ ] Sweep/loft estables, geometría implícita local, adaptación de densidad, transferencia de región.
- [ ] Retopología procedural para formas longitudinales y unión orgánica antes de rigging; casos límite.
- [ ] Morfología abierta y composición de ramas/patas/membranas, detalles ligados.
- [ ] Validación de superficie, volumen, contactos, proporciones y edición paramétrica.
- [ ] Crear pruebas nuevas desde briefs de categorías independientes sin hacer generadores hardcodeados por nombre.

**Salida:** construir, corregir y variar al menos una geometría rígida, una orgánica continua y una híbrida utilizando las mismas capacidades.

### Fase 3 — Materiales, luces y presentación

- [ ] MaterialSpec, UV generator, baking PBR, inspección de mapas y atlas.
- [ ] Luminarias originales, texto neón configurable, perfiles de estado y VFX.
- [ ] Render fast/inspect/technical y motion sheet, ON/OFF consistente, test Studio de luminaria.
- [ ] Presupuestos de estado visual e instancias, deduplicación de texturas.
- [ ] Ligado de FX a regiones/pivotes que se mueven y seguridad de master switch.

**Salida:** lámpara, neón, prop texturizado y criatura con FX generan paquetes completos y evidencia verificable, con calidad de presentación y compatibilidad diferenciadas.

### Fase 4 — Producción y evaluación

- [ ] LOD consciente de deformación, instancias, colliders, empaquetado y mapas de importación.
- [ ] Pruebas de compatibilidad en versiones Blender soportadas, documentación, CI y recuperación de fallos.
- [ ] Benchmark A/B/C/D con GPT Luna, tareas independientes, mediciones y revisión ciega cuando sea viable.
- [ ] Priorizar próximos módulos según fallos observados, no por popularidad del paper.
- [ ] Opcional: adaptadores neuronales para mallas/rig/moción de referencia; sin romper ruta local ni depender obligatoriamente de CUDA. Verificar licencias, reproducibilidad, coste de inferencia, compatibilidad de plataforma y robustez. No atribuir mejora hasta medir.

**Salida:** flujo repetible de prompt → plan → asset → animación/efectos → exports → verificación; evidencia de mejoras contra baseline y lista honesta de limitaciones.

---

## 16. Definition of Done por entrega

Un asset se puede marcar preparado para Blender cuando:

- [ ] Se construye con comando reproducible a partir de fuente editable y parámetros.
- [ ] Cumple brief, dimensiones, partes requeridas, presupuesto y geometría según política.
- [ ] No contiene errores críticos no resueltos.
- [ ] Manifiestos y archivos coinciden, no se perdieron efectos ni materiales.
- [ ] Si requiere movimiento, clip y poses son válidos, jerarquía y anclajes se preservan.
- [ ] Los renders de inspección se producen o queda documentado el bloqueo.

Un asset se puede marcar **listo para Roblox** solo cuando, además:

- [ ] Pasan inspección de archivos y round-trip de geometría y animación cuando aplique.
- [ ] Se verificaron requisitos del perfil y plataforma, incluidas mallas, materiales, pesos y transforms.
- [ ] Configuración de importación, luces, rig, clips, materiales y colliders aplicables está documentada.
- [ ] Prueba real en Studio confirma las funcionalidades requeridas. Si falta acceso o IDs de recursos, marcar pending/not_run, no fail artificial ni pass.
- [ ] El reporte separa calidad técnica, estética, comportamiento y rendimiento.
- [ ] Si existen limitaciones perceptibles, se describen y no se ocultan.

El objetivo global termina cuando los fixtures y casos nuevos de diferentes categorías se pueden producir con el pipeline común y se cuenta con una comparación honesta frente a la base. No es necesario resolver fotorealismo, captura de movimiento general ni todas las anatomías imaginables para declarar un hito útil. No prometer universalidad absoluta.

## 17. Instrucción final para Codex

Comienza hoy con la fase 0 y continúa incrementalmente con las demás. Antes de implementar cada módulo, verifica si ya existe algo equivalente en el HEAD. Utiliza los comandos existentes, añade pruebas negativas antes o junto con cada arreglo y conserva el estilo del repositorio.

No te detengas en una propuesta teórica. Modifica el código, construye assets de prueba, ejecuta pruebas verificables, inspecciona el resultado y deja documentación concisa. Si algo exige Roblox Studio, un permiso, modelo externo o recurso que no esté disponible, aíslalo detrás de una interfaz y deja un test reproducible pendiente para el usuario. No simules resultados ni publiques nada remotamente sin autorización.

La prioridad es que **Luna diseñe, componga y corrija; que el software resuelva la geometría y la animación repetibles; y que los resultados exportados sean verificables.**

---

## 18. Fuentes y fundamentos

Consultadas el 17 de diciembre de 2026. Enlaces a artículos, proyectos primarios y documentación oficial; los artículos 2026 recientes pueden ser preprints. Los algoritmos y umbrales propuestos en este Goal son decisiones de diseño, no resultados experimentales propios ni requisitos oficiales salvo indicación expresa.

### Investigación

- **[S1]** Lin et al. (2026). *Procedura: Agentic 3D Modeling with Procedural Control*. https://arxiv.org/abs/2608.26238 — ensamblajes procedurales, relaciones tipadas, verificación y crítica localizada.
- **[S2]** *3DCodeBench: Benchmarking Agentic Procedural 3D Modeling Via Code* (2026). https://github.com/gaoypeng/3dcodebench — evaluación de modelado procedural generado mediante código.
- **[S3]** *BlenderArena: A Professional-Pipeline Benchmark for 3D Agents* (2026). https://arxiv.org/abs/2612.19785 — evaluación de entregas de producción en Blender más allá de similitud visual.
- **[S4]** *BlenderWorld: Benchmarking Visual Agents for 3D Creation from Real-World References* (2026). https://arxiv.org/abs/2610.23986 — tareas de creación desde instrucciones y referencias.
- **[S5]** Microsoft. *TRELLIS.2: Native and Compact Structured Latents for 3D Generation*. https://microsoft.github.io/TRELLIS.2/ ; https://github.com/microsoft/TRELLIS.2 — generación image-to-3D con atributos PBR y topologías variadas; resultados hardware específicos.
- **[S6]** Zhang et al. (2025). *One Model to Rig Them All: Diverse Skeleton Rigging with UniRig*. https://arxiv.org/abs/2504.12451 — árboles esqueléticos y pesos para formas diversas.
- **[S7]** Liu et al. (2025). *RigAnything: Template-Free Autoregressive Rigging for Diverse 3D Assets*. https://arxiv.org/abs/2502.09615 — rigging no restringido a plantillas humanoides.
- **[S8]** Song et al. (2025). *Puppeteer: Rig and Animate Your 3D Models*. NeurIPS. https://proceedings.neurips.cc/paper_files/paper/2025/hash/689cffc97600f9deb8374fc8fa918b8e-Abstract-Conference.html ; https://arxiv.org/abs/2508.10898 — rigging, skinning, animación guiada y coherencia temporal.
- **[S9]** *GenRA: End-to-end Framework for LLM-Driven Animation of Rigged 3D Models* (2026). https://research.macpaw.com/publications/genra — keyframes escasos, descripción del rig e instrucciones de lenguaje.
- **[S10]** Rotstein et al. (2026). *Joints, Camera, Action! Co-Generating 3D Motion and Video for Arbitrary Rigs*. https://arxiv.org/abs/2610.28632 — movimiento explícito de esqueletos arbitrarios y control por keyframes.
- **[S11]** Aristidou & Lasenby (2011). *FABRIK: A fast, iterative solver for the Inverse Kinematics problem*. https://www.andreasaristidou.com/FABRIK.php — solver de IK como base algorítmica eficiente, no un método neuronal reciente.

### Documentación de plataforma y herramientas

- **[R1]** Roblox Creator Hub. General specifications. https://create.roblox.com/docs/art/modeling/specifications — requisitos de geometría, límites por mesh, skinning y animación; revisar categorías específicas.
- **[R2]** Roblox Creator Hub. Texture specifications. https://create.roblox.com/docs/art/modeling/texture-specifications — resoluciones, formatos, UV y presupuesto de mapas.
- **[R3]** Roblox Creator Hub. PBR textures. https://create.roblox.com/docs/art/modeling/surface-appearance ; https://create.roblox.com/docs/onboarding/artists — SurfaceAppearance y flujo metalness/roughness.
- **[R4]** Roblox Creator Hub. Rigging and skinning. https://create.roblox.com/docs/art/modeling/rigging
- **[R5]** Roblox Creator Hub. Bone y AnimationController. https://create.roblox.com/docs/reference/engine/classes/Bone ; https://create.roblox.com/docs/reference/engine/classes/AnimationController
- **[R6]** Roblox Creator Hub. Motor6D. https://create.roblox.com/docs/reference/engine/classes/Motor6D — articulaciones rígidas y distinción de nuevas APIs de avatares.
- **[R7]** Roblox Creator Hub. SurfaceLight. https://create.roblox.com/docs/reference/engine/classes/SurfaceLight
- **[R8]** Roblox Creator Hub. SpotLight. https://create.roblox.com/docs/reference/engine/classes/SpotLight
- **[R9]** Roblox Creator Hub. Custom 3D assets. https://create.roblox.com/docs/art/modeling
- **[R10]** Blender Manual. Armature modifier / Preserve Volume. https://docs.blender.org/manual/en/5.0/modeling/modifiers/deform/armature.html

### Evidencia de la base auditada

- Revisión: https://github.com/echodavid/assetGenerator/commit/6c0291758336c1cf7de800932dbfc7c65f360a0e
- Curvas: https://github.com/echodavid/assetGenerator/blob/6c0291758336c1cf7de800932dbfc7c65f360a0e/library/blender/curves.py
- Rigging: https://github.com/echodavid/assetGenerator/blob/6c0291758336c1cf7de800932dbfc7c65f360a0e/library/blender/rigging.py
- Render/export: https://github.com/echodavid/assetGenerator/blob/6c0291758336c1cf7de800932dbfc7c65f360a0e/tools/blender/pipeline.py
- Efectos: https://github.com/echodavid/assetGenerator/blob/6c0291758336c1cf7de800932dbfc7c65f360a0e/library/blender/roblox_effects.py
- Ejemplos: https://github.com/echodavid/assetGenerator/blob/6c0291758336c1cf7de800932dbfc7c65f360a0e/projects/geometry-v2-demo/showcase.py
- Presupuestos: https://github.com/echodavid/assetGenerator/blob/6c0291758336c1cf7de800932dbfc7c65f360a0e/config/targets/roblox.json
