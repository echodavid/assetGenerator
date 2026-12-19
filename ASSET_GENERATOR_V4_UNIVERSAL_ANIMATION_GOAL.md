# AssetGenerator V4 — Universal Motion & Animation Engine
## Goal de implementación para Codex / GPT Luna 6.0

**Proyecto:** https://github.com/echodavid/assetGenerator
**Base auditada:** `a815088a664c1ad81f43a1f82562aa59310bb78a` — feat: implement V3 asset generation pipeline
**Fecha de la especificación:** 18 de diciembre de 2026
**Entorno objetivo:** macOS, Blender instalado localmente, Python, Codex con un modelo económico y Roblox Studio.
**Carácter:** instrucciones de implementación, no reporte de una implementación ya ejecutada.

---

# 1. MISIÓN

Continúa el desarrollo de AssetGenerator desde su implementación V3 existente. Convierte el proyecto en una herramienta capaz de producir **objetos, entidades y escenas tridimensionales animadas**, no solamente en un generador de modelos estáticos.

El usuario describe libremente qué quiere y qué debe suceder. Codex interpreta la intención, crea o reutiliza el modelo 3D, identifica qué partes pueden moverse y cómo deben comportarse, genera una animación coherente con el objeto, la visualiza, la corrige y entrega un paquete funcional para Roblox Studio.

Ejemplos de órdenes válidas:

- «Una puerta de madera antigua que se abre lentamente, rechina y se vuelve a cerrar».
- «Un portón industrial corredizo con pistones, dos hojas y luces de advertencia».
- «Un edificio de tres plantas que se derrumba en una secuencia cinematográfica, con escombros de tamaño razonable y polvo».
- «Un puente que se rompe por el centro, dos segmentos se inclinan y algunos fragmentos caen».
- «Un humano asustado que corre, tropieza, recupera el equilibrio y mira atrás».
- «Una araña gigante de ocho patas que camina, gira y se prepara para atacar».
- «Un dragón que bate las alas, aterriza, abre la mandíbula y agita la cola».
- «Un fantasma sin piernas que levita, ondea, aparece y se desvanece».
- «Una caja que se abre y expulsa una moneda que rebota».
- «Una máquina de minería con una cinta transportadora, ruedas motrices y una palanca».
- «Una lámpara que se balancea, se enciende y parpadea, sin emitir luz cuando está apagada».
- «Una cadena que cuelga y oscila, una bandera al viento, una planta creciendo».
- «Un ascensor, un robot, una grúa, un tren, un planeta en órbita, un cristal que levita».
- «Una estatua que cobra vida, un golem que pierde un brazo, un objeto que se transforma».
- «Un tentáculo con veinte articulaciones que alcanza un objetivo».
- «Una escena con una criatura que abre una puerta y entra, sincronizando su mano con la manija».

No limites el sistema a estas categorías. Son ejemplos de composición de capacidades, **no una lista cerrada de generadores**. Una puerta nueva, un mecanismo desconocido o una criatura inventada deben reutilizar el mismo núcleo.

## 1.1 Resultado esperado

Para cada pedido soportado, obtener:

1. Modelo .blend editable con jerarquía, pivotes, materiales y, cuando proceda, esqueleto y pesos.
2. Movimiento reproducible: clips, estados, mecanismos, simulaciones o una combinación explícita.
3. Vista previa corta de la animación completa y de poses significativas.
4. Exportación del modelo y las animaciones adecuadas al destino.
5. Artefactos Luau y configuración de montaje cuando el movimiento deba ejecutarse nativamente en Roblox.
6. Un procedimiento de prueba real en Roblox Studio, con indicación inequívoca de qué fue verificado.
7. Una ruta para modificar duración, velocidad, estilo, escala, amplitud, dirección o intensidad sin reconstruir manualmente todo el asset.

**El producto no es un entrenador de IA, un motor de videojuegos completo ni una plataforma de simulación científica. Es un compilador de intención artística y funcional a assets animados y ejecutables.**

---

# 2. CONTEXTO REAL DEL REPOSITORIO Y DECISIÓN DE ALCANCE

Antes de escribir, inspecciona el HEAD actual, las interfaces y el código del repositorio. Si el usuario hizo nuevos commits, adapta esta especificación a ese estado; no reimplantes módulos cuyo propósito ya esté satisfecho.

La auditoría de V3 encontró las siguientes bases aprovechables:

| Módulo o contrato existente | Función que debes conservar y extender |
| --- | --- |
| `tools/studio.py` | CLI, generación, perfiles de destino, construcción, validación, render, exportación, estados del pipeline. |
| `tools/blender/pipeline.py` | Construcción Blender, exportación GLB/FBX, inspección de clips/reimportación, import manifest, render. |
| `library/blender/rigging.py` | Armatures, `build_rig_motion`, pesos por regiones/secciones/distancia, normalización y validación. |
| `library/blender/articulated.py` | IK de dos huesos, FABRIK, cadenas rígidas, gait por fases, gait IK rígido con contactos, oscilaciones. |
| `library/blender/animation_validation.py` | `inspect_motion`, continuidad, contactos, anchors, muestreo de deformación. |
| `library/blender/deformation.py` | Shape keys y deformaciones conservando topología; ejemplo `hem_wave`. |
| `library/blender/morphology.py`, `organic.py`, `surfaces.py` | Morfología, generación orgánica, membranas, superficies y formas procedurales. |
| `library/blender/assembly.py`, `collision.py` | Composición de componentes, conectividad, anclajes, proxies de colisión. |
| `library/blender/roblox_assembly.py` | Montaje de objetos y articulaciones para Roblox. |
| `library/blender/roblox_animation.py` | Manifiesto y reproductor de animaciones con recursos pendientes de publicar. |
| `library/blender/roblox_effects.py`, `lighting.py`, `vfx.py` | Efectos/Luces Roblox, marcadores y representación de efectos. |
| `tools/glb_inspect.py` | Inspección del binario GLB, skins, canales, animación y geometría. |
| `schemas/rig-motion.schema.json`, `gait.schema.json`, `rigid-gait.schema.json` | Contratos ya implementados de rig/movimiento. |
| `schemas/animation-manifest.schema.json`, `roblox-import-manifest.schema.json` | Contratos de entrega, importación y verificación. |

Evidencia específica de la última auditoría, en Blender 4.3.2 (entorno histórico no certificado por la V3):

- Araña: build/validate/export aprobaron; 24 articulaciones rígidas, GLB con 25 canales, clip FBX walk reimportado y 12 tramos de contacto revisados. Esto demuestra una base de locomoción procedural útil, **no certifica la animación en Studio**.
- Serpiente: build/validate/export aprobaron; skin GLB presente y clip FBX idle reimportado. La validación regional de pesos pasó en Blender.
- Dragón: la geometría de cuernos y línea de boca mostró degeneraciones en ese entorno. No presupongas que reproduce en la versión primaria. Resuélvelo solo si bloquea una nueva escena requerida.
- 40 de 61 manifests registrados estaban ligados a un perfil Roblox anterior. El bloqueo de metadatos se resolvió en las copias locales de la lámpara y el asset orgánico reaplicando el perfil. No es evidencia de que los generadores actuales estén todos rotos.
- `inspect_motion` tiene un caso reproducido de falso positivo: al mover únicamente el root, dos hijos sin keyframes locales pasan `require_all_joints_move` porque se evalúa su excursión mundial. Debe distinguirse movimiento heredado de articulación local.
- `humanoid_rig` se documenta como blockout poseable con piezas separadas, no rig R15 de producción ni sistema de retargeting terminado.
- Ni el éxito de Blender ni el round-trip FBX constituyen una prueba de funcionamiento en Roblox. Los manifests de la araña y la serpiente declaran explícitamente revisión de Studio pendiente.

## 2.1 Prioridad de esta versión

No repitas la expansión de V3 como una nueva fase infinita de infraestructura. La siguiente prioridad es **animar, exportar, importar y reproducir**.

- No migres decenas de demos históricas. Archiva o retira solo demostraciones generadas identificadas como obsoletas; conserva su historial Git y cualquier material original del usuario.
- No borres proyectos productivos (por ejemplo los del juego Stone Tycoon), generadores, referencias, licencia, lógica compartida, módulos que funcionan o pruebas rápidas.
- Antes de retirar ejemplos, consulta referencias en README, catálogo, scripts e integración. No ejecutes limpiezas destructivas globales sobre archivos no generados ni archivos sin commit. Haz cambios reversibles y con diff revisable.
- Genera los nuevos casos de referencia con la versión y el perfil actual del usuario, no reutilices manifests caducados.
- Usa la versión instalada de Blender acordada para el trabajo, consultada por `doctor`. La matriz actual declara 5.2.2 como verificada; no certifiques otro entorno por suposición ni gastes ciclos en compatibilidad histórica sin necesidad.
- Mantén el pipeline de modelos estáticos funcional. La animación es una extensión opt-in.
- No reconstruyas toda la CLI, no cambies de lenguaje, no añadas servidores o dependencias pesadas por defecto.

## 2.2 Instrucción de enfoque para Luna

Trabaja en incrementos verticales pequeños: **una funcionalidad completa que llegue a un asset reproducible** es más valiosa que diez contratos sin consumidor. Usa el contexto existente, funciones puras sencillas, mensajes de error accionables y archivos de tamaño razonable. No generes miles de líneas de validación preventiva antes de implementar el movimiento.

Cuando exista una dificultad, intenta dos correcciones razonadas y medibles. Si no convergen, elige un fallback explícito que el usuario pueda ejecutar, o registra el bloqueo y continúa con un incremento independiente. Nunca cambies límites, tolerancias o requisitos solo para hacer que una prueba aparezca en verde.

---

# 3. PRINCIPIOS TÉCNICOS Y ESTADO DEL ARTE

## 3.1 La dirección correcta no es un único algoritmo mágico

Una animación humana realista, una bisagra mecánica y el colapso de un edificio no obedecen al mismo problema matemático. Deben compartir representación, calendario, composición, validación y export, pero usar distintos **solvers y backends de ejecución**.

Adopta el enfoque contemporáneo de controles de alto nivel + restricciones + síntesis/optimización + baking + runtime. Separa intención, estilo y resultado numérico.

- **Animación basada en keyframes y restricciones:** control directo, reutilización y edición. Ideal para mecanismos, objetos estilizados, poses importantes e interacción.
- **IK/FK y cinemática articulada:** resolver posiciones de manos, pies, extremos de patas, bisagras y cadenas conservando sus dimensiones y grados de libertad. Aprovecha dos huesos y FABRIK existentes, más constraints Blender cuando sea útil.
- **Retargeting semántico y consciente del contacto:** adaptar acciones existentes a proporciones y esqueletos diferentes manteniendo poses, apoyos y restricciones. ReConForM (2025) demuestra la importancia conjunta de geometría, semántica y trayectorias de contacto. No implementes su paper completo.
- **Retargeting físico:** ReActor (SIGGRAPH 2026) integra simulación y aprendizaje para adaptar movimientos a cuerpos diferentes. Extrae el principio de correspondencia semántica y plausibilidad; no requieras RL ni entrenamiento para este proyecto.
- **In-betweening moderno:** Adaptive Interpolation-Synthesis (SIGGRAPH 2026) explora combinar interpolación y síntesis entre poses clave. Usa poses/anclas y corrección de restricciones como base sencilla. Los resultados de bajo costo no son equivalentes a los de un modelo entrenado.
- **Priori de movimiento y estilización:** Cartoon Motion Model (Disney Research Studios, noviembre de 2026) aprovecha una priori humana aprendida para movimiento estilizado. La lección es que el estilo debe conservar estructura y timing; una biblioteca de movimientos reutilizables es la opción económica. Un proveedor ML opcional puede mejorarla posteriormente.
- **Simulación física y fractura:** cuerpos rígidos, restricciones, fragmentación, caché y baking offline son la primera ruta práctica; investigaciones recientes sobre fractura de mallas voxelizadas ilustran una dirección adicional. No conviertas esta meta en el desarrollo de FEM/MPM o simulación estructural de ingeniería.
- **Reproducción en tiempo real:** la representación Blender no es necesariamente la representación Roblox. Deben resolverse por separado skinned meshes, joints rígidos, constraints físicas, eventos, VFX y estado de juego.

La investigación informa el diseño, no lo certifica como estado del arte alcanzado. No afirmes que implementar IK, SDF o animación procedural por sí solo produce calidad cinematográfica. Compáralo con referencias de movimiento y evidencia visual.

## 3.2 Decisión de implementación

| Problema | Primera opción | Mejora opcional, solo si aporta efecto visible |
| --- | --- | --- |
| Puertas, palancas, ruedas | Articulación revoluta/prismática + perfiles de tiempo | Acoplamiento de mecanismos, límites de aceleración, constraints de motor |
| Humano/animal | Clips reutilizables, retargeting, IK y contactos | Movimiento capturado con licencia, motion matching, proveedor de síntesis |
| Criaturas arbitrarias | Grafo morfológico, locomoción por fases, poses y efectores | Ajuste de trayectoria, optimización de contactos, solver más avanzado |
| Fantasmas, tela, tentáculos | Cadenas, deformación procedural, huesos | Simulación offline de tela; aproximación runtime |
| Colapso/destrucción | Componentes prefracturados y rigid bodies | Voronoi o fractura aproximada, simulación más compleja, LOD de fragmentos |
| Movimiento de escena | Curvas, keyframes, constraints y eventos | Optimización de trayectorias, interacción multiasset |
| Luz/VFX | Timelines y eventos semánticos | Emisión, trails, pulsos o partículas nativas Roblox |
| Topología cambiante | Estados discretos y fragmentos preparados | Cachés para preview; nunca asumir soporte de caché de vértices en Roblox |
| Control por texto/referencia | Codex convierte intención a datos explícitos | Adaptador ML externo, desacoplado y desactivado por defecto |

---

# 4. ARQUITECTURA UNIVERSAL DE MOTION

Conserva la separación actual entre fuentes, biblioteca Python, pipeline Blender y exportaciones. Introduce solo las abstracciones necesarias para tener una fuente de verdad de movimiento.

```
Pedido del usuario
     │
     ▼
 AssetPlan / geometría existente ──► Semantic Motion Graph
     │                                     │
     │                            Movimiento / capacidades
     │                                     │
     │                         MotionSpec / Timeline / eventos
     │                                     │
     │              ┌──────────────────────┴────────────────────────┐
     │              │                     Solvers                   │
     │              │ FK/IK · curvas · constraints · simulación   │
     │              │ retargeting · procedural · deformaciones     │
     │              └──────────────────────┬────────────────────────┘
     ▼                                     ▼
 Blender: modelo, rigs, acciones, preview y bake
     │                                     │
     ├──► FBX/GLB + .blend editable         └──► RuntimeSpec
     │                                               │
     └────────────────────────────► Roblox: Animator/constraints/Luau/VFX
                                                         │
                                             Importar y reproducir
```

## 4.1 No crear un motor por objeto

Habrá un motor de motion y un registro de capacidades pequeñas, no módulos gigantes llamados DragonEngine, SpiderEngine, DoorEngine, BuildingEngine. Cada capacidad recibe datos y opera sobre roles o canales genéricos.

Ejemplos:

- Puerta = hinge + easing + estado + evento de sonido.
- Ascensor = slider + señal + estados + control de seguridad.
- Araña = múltiples limb chains + gait phases + body offset + foot contacts.
- Dragón = cuadrúpedo + articulaciones de ala + cadena de cola + jaw + eventos.
- Fantasma = root float + deformación ondulatoria + opacity proxy/effects.
- Edificio = componentes y support graph + fractura preparada + rigid body bake o release runtime + partículas.
- Golem = rig híbrido + paso pesado + desprendimiento de piezas.
- Robot = articulaciones de bisagra y deslizamiento + IK + limits.
- Reloj = drive angular + relaciones de transmisión y fase.

## 4.2 Estructura propuesta, adaptable al repositorio

No crees todos estos archivos si una función existente ya satisface su rol. Los nombres son orientación, no requisitos de filesystem.

```
library/blender/
  articulated.py             # ampliar FK/IK/cadenas y gait existentes
  rigging.py                 # reutilizar pesos, armatures y rig-motion
  animation_validation.py    # corregir local/world y métricas críticas
  deformation.py             # operadores de topología fija
  assembly.py                # componentes, pivotes y anchors
  collision.py               # proxies, capas y exclusiones
  motion.py                  # evaluación y compilación del timeline
  motion_capabilities.py     # registro pequeño y operadores reutilizables
  retargeting.py             # solo cuando se implemente retarget real
  simulation.py              # rigid-body y prefractura limitada
  roblox_animation.py        # backend de clips
  roblox_assembly.py         # backend de joints/constraints
  roblox_effects.py          # backend de efectos y luces
tools/
  studio.py                  # comando animate integrado en CLI existente
  blender/pipeline.py        # ampliar build/render/export, no recrearlos
schemas/
  rig-motion.schema.json     # conservar/adaptar
  motion.schema.json         # contrato de intención y tracks si es necesario
  animation-manifest.schema.json
  roblox-import-manifest.schema.json
projects/
  motion-reference/          # ejemplos nuevos mínimos, no históricos
```

Usa un único punto de entrada que compile una animación sobre el asset. Los módulos que materializan Blender pueden depender de bpy, pero los contratos, evaluación matemática simple, curvas, eventos y selección de backend deben probarse sin Blender cuando sea fácil.

---

# 5. REPRESENTACIÓN SEMÁNTICA: QUÉ PUEDE MOVERSE Y POR QUÉ

## 5.1 Semantic Motion Graph

Amplía el grafo de componentes, rig-mode y anchors de V3 en vez de duplicarlos. Un grafo de motion describe:

- ID lógico estable por componente y articulación; nombre Blender y binding Roblox como adaptadores.
- Parent/child y transformación de reposo local; una raíz por ensamblaje, o varias raíces explícitas en una escena.
- Rol funcional/anatómico: root, pelvis, torso, head, jaw, limb, foot, wing, tail, door_leaf, frame, hinge, slider, rotor, gear, cable, fragment, support, light, target, etc.
- Representación: rigid part, skinned mesh/bone, morph target, curve, constraint, simulation body, effect, state.
- Pivote, eje, unidad, rest transform, límites, orientación de referencia.
- Anchors: puntos de contacto, sockets de interacción, agarres, bisagras, terminales de cadenas, centros de rueda, objetivos.
- Parámetros físicos cuando apliquen: masa aproximada, forma de colisión, centro de masa aproximado, anclado/dinámico, fricción/rebote, exclusiones de colisión.
- Relación entre geometría y partes móviles: qué debe seguir a qué. No dejes uñas, accesorios, ojos, placas, luces o membranas flotando.
- Capacidades compatibles: hinge, prismatic, rotate, chain_ik, gait, wave, fly, hover, deform, detach, fracture, light, effect, etc.
- Binding de destino: Bone, joint válido, MeshPart, Attachment, modelo, propiedad permitida o recurso publicado.

Para modelos generados desde cero, añade roles semánticos al producir las piezas. Para modelos externos o antiguos, crea un mapeo editable que Codex pueda completar leyendo la jerarquía/poses. No deduzcas automáticamente que cualquier malla es riggeable: una malla unida de una puerta puede requerir segmentación o una articulación de huesos. No autorigues con confianza ficticia.

## 5.2 Tipos de articulación y grados de libertad

- `fixed`: sin movimiento relativo.
- `revolute`: eje y rango angular; puerta, rodilla simplificada, engrane.
- `prismatic`: desplazamiento lineal acotado; ascensor, pistón, cajón.
- `ball`: rotación de varios ejes con orientación neutral y límites.
- `free`: cuerpo que puede cambiar posición y orientación.
- `chain`: serie de segmentos conectados, con límites y effector opcional.
- `deform`: canal de pesos, shape key, huesos o parámetro deformador.
- `breakable`: relación que puede eliminarse una vez disparada una transición.

No obligues a todos los joints a moverse en todos los clips. Una pose de guardia puede mantener rodillas fijas, una puerta puede tener piezas inmóviles y una caída solo activar algunos segmentos. Valida las articulaciones activas declaradas por clip.

## 5.3 Coordenadas y tiempo

- Espacio local jerárquico como representación principal de rotaciones/movimientos relativos.
- Espacio mundial para contactos, objetivos, trayectorias, colisiones y transferencia de poses.
- Usa matrices/quaternions para composición; conserva ejes y roll de reposo. Normaliza quaternions y corrige su continuidad de signo al interpolar.
- Unidades internas coherentes con V3. Explicita conversión de escala/ejes Blender → formato → Roblox; no apliques dos veces el cambio de unidades.
- Segundos como unidad semántica del timeline; fps declarado para baking, frames Blender derivados. Define t=0, inicio de clip y duración real. Los eventos no deben desplazarse al rebake.
- Escalas no uniformes y espejos requieren especial atención al skin y normalización. Evita heredar escala no uniforme en joints cuando pueda romper constraints.
- Pivotes consistentes entre mesh, joint, attachment y runtime, no solo una coordenada visual en el .blend.

---

# 6. MOTIONSPEC: DESCRIBIR QUÉ SUCEDE SIN ESCRIBIR KEYFRAMES A MANO

El usuario expresa una intención. Luna genera una especificación editable, compacta y verificable. No hace falta que el usuario escriba JSON.

No reemplaces `rig-motion.schema.json` sin necesidad: úsalo como formato compilado para escenas articuladas que ya maneja, y añade un MotionSpec de intención capaz de contener track de mecanismo, simulación, FX o escena. Los módulos deben compartir un solo contrato lógico, aunque los exports tengan schemas especializados.

## 6.1 Campos mínimos

- `version`, identificador del asset y, cuando aplique, escena o varios actores.
- `clips`/acciones: ID, duración, loop policy, fps sugerido, playback backend.
- `tracks`: target semántico, propiedad/tipo, operación, parámetros o keyframes.
- `constraints`: límites, contactos, targets, exclusiones, tolerancia cuando necesaria.
- `events`: ID, tiempo o marcador, clase de evento, target y parámetros permitidos.
- `root_motion`: in-place, baked displacement, runtime controlled o none, según la acción.
- `style`: peso, velocidad, energía, exageración, suavidad; valores con unidades o rangos.
- `seed` si hay variación o simulación con aleatoriedad.
- `bindings`: resolver roles semánticos sin nombres hard-coded.
- `output_policy`: backend aceptado/exigido, calidad preview, política de colisión, fallback.
- `expected_motion`: intenciones comprobables por clip, no una colección gigantesca de campos obligatorios.

Ejemplo conceptual (los nombres de campos son propuesta para el nuevo contrato, no API existente):

```json
{
  "version": 1,
  "asset": "industrial-door",
  "clips": [
    {
      "id": "open",
      "duration_s": 1.2,
      "loop": false,
      "root_motion": "none",
      "tracks": [
        {
          "target": "left_leaf.hinge",
          "type": "joint_angle",
          "unit": "degrees",
          "keys": [[0, 0], [0.15, 0], [1.05, 95], [1.2, 95]],
          "interpolation": "smooth"
        },
        {
          "target": "warning_light",
          "type": "effect_state",
          "keys": [[0, true], [1.2, false]]
        }
      ],
      "events": [
        {"id": "unlock", "time_s": 0.1, "type": "sound_cue", "target": "lock"},
        {"id": "opened", "time_s": 1.2, "type": "state", "value": "open"}
      ]
    }
  ],
  "output": {"preview": "blender", "runtime": "roblox_mechanism"}
}
```

Ejemplo conceptual de colapso ficticio:

```json
{
  "version": 1,
  "asset": "abandoned-building",
  "clips": [{
    "id": "collapse",
    "duration_s": 3.5,
    "loop": false,
    "tracks": [
      {"target": "assembly", "type": "simulation", "solver": "rigid_body",
       "parameters": {"seed": 42, "fragment_budget": 32, "prefractured": true}},
      {"target": "dust", "type": "effect_state", "keys": [[0, false], [0.3, true], [2.8, false]]}
    ],
    "events": [
      {"id": "release", "time_s": 0.25, "type": "release_component_group", "target": "breakable_structure"},
      {"id": "settled", "time_s": 3.5, "type": "state", "value": "destroyed"}
    ],
    "root_motion": "none"
  }],
  "output": {"preview": "baked_rigid_body", "runtime": "kinematic_or_physical"}
}
```

El ejemplo describe destrucción de utilería virtual, no análisis estructural del mundo real. Los parámetros son artísticos y presupuestos del juego.

## 6.2 Tracks y composición

Soporta de manera incremental:

- Transform translation/rotation/scale local o mundial declarada.
- Joint angle / joint displacement.
- Path follow y orientación por tangente, con manejo de giros continuos.
- Pose skeletal/morph weight.
- IK target / contact.
- Procedural cycle/noise/wave/spring.
- Constraint drive.
- Visibility / estado discreto / attachment.
- Light intensity/color/enable y efectos/sound cues.
- Physics release, impulse artístico dentro del juego y estado de fragmentos.
- Eventos de escena sincronizados por timeline.

Los operadores generan canales numéricos o eventos, no controlan la totalidad del pipeline. Permite capas con masks para root, torso, cabeza, mandíbula, brazos, alas, cola, etc. Define orden determinista: base pose → capas aditivas → objetivo/constraints → corrección de contactos → bake o runtime. No superpongas escrituras contradictorias sobre el mismo canal sin una regla (override, additive o blend con prioridad).

Comienza con override/máscara y blend simple. Extiende a transición de clips cuando se use. No construyas un editor nodal gráfico ni un lenguaje de programación general.

---

# 7. NÚCLEO DE MOVIMIENTO

## 7.1 Curvas, timing y calidad

Implementa/reutiliza interpolación step (estados), linear, smoothstep/ease-in-out y curvas Bezier de Blender; Hermite/Catmull-Rom solo si realmente necesitas tangentes editables para paths y transiciones. Rotación mediante SLERP o pose por quaternion, evitando saltos de Euler; un giro continuo de una rueda puede utilizar ángulo acumulado con wrap explícito.

Control de duración, offset, delay, phase, amplitude, frequency, damping y repeat. No uses ruido aleatorio frame a frame para simular animación orgánica. Usa ruido coherente o señales suavizadas con seed.

Distingue:

- Movimiento de masa pesada: aceleración y frenado graduales, anticipación y follow-through.
- Movimiento mecánico preciso: restricciones, eje y límites fijos, perfiles trapezoidales o suave aproximación en S.
- Impacto: respuesta rápida y amortiguación, no vibración infinita.
- Loop estacionario: coincidencia de pose y, cuando importa, velocidad de entrada/salida.
- Loop de locomoción con desplazamiento: continuidad relativa a root y delta de avance explícito.
- One-shot: estado final estable, sin retorno accidental a la pose inicial.

Exige que cambios de velocidad puedan retimar el clip respetando contactos y eventos. No estires simplemente todos los frames de forma indiscriminada cuando existen fases físicas.

## 7.2 FK, IK y constraints

Mantén `solve_two_bone_ik` y `solve_fabrik`. Usa FK para control local directo y poses de referencia. IK para satisfacer un target o mantener un apoyo. Selecciona solver por cadena y longitud, no por tipo de criatura.

- Longitud de segmentos conservada salvo mecanismo expresamente extensible.
- Pole vector o plano de flexión estable para rodillas/codos.
- Límites angulares locales, no clamp ingenuo en Euler mundial.
- Objetivos inalcanzables: reportar y elegir clamp/replanificación, no estirar huesos sin permiso.
- Evitar singularidades o flip discontinuo mediante orientación de reposo, solución del frame anterior y fallback determinista.
- Constraints de contacto mundo/objeto, constraints de orientación, look-at con límite.
- Acoplamientos útiles: transmisión angular (relación), slider impulsado por otro joint, pivotes dependientes, simetría, pistón enlazado a anchors.
- IK de manos/pies sobre targets fijos o móviles. En Roblox usar IKControl cuando sea adecuado, sin duplicar el control de Animator sobre la misma cadena.

No implementes de inicio un solver físico general ni un optimizador no lineal costoso. Utiliza Blender constraints o las funciones existentes y añade solo el soporte necesario para los casos de integración.

## 7.3 Clip library y retargeting

Los movimientos reconocibles necesitan poses y timing de referencia. El LLM no debe inventar miles de keyframes numéricos para cada modelo.

Crea una biblioteca pequeña de acciones semánticas reutilizables, versionada y editable; puede guardar un formato compacto (pose/trajectory + contacts) y referencias de clip con procedencia. Inicialmente crea acciones originales procedurales y, si el usuario proporciona mocap licenciado, admite su importación.

Retargeting mínimo:

1. Mapear roles de origen y destino (root, pelvis, spine, head, limbs, effectors). Permitir corrección humana.
2. Capturar poses de reposo y offsets relativos; transferir rotación local respecto a rest pose, no copiar todos los transforms globales.
3. Escalar stride y desplazamiento con proporciones pertinentes de la entidad, no multiplicar todos los canales.
4. Reubicar targets de contacto, resolver IK, aplicar límites y compensar pelvis/body para mantener alcance y soporte.
5. Conservar timing, eventos y intención.
6. Medir drift y errores antes de aceptar.
7. Para esqueletos muy distintos, transferir la intención/targets y regenerar la acción; no prometer equivalencia biomecánica.

Clip library humana mínima: idle, walk, run, turn y jump/land si el primer ejemplo los necesita. El resto se construye por demanda (crouch, fall, look, reach, attack, carry, hit reaction). No construir cien clips antes de importar el primero.

Proveedores opcionales futuros: BVH/FBX de captura o clips licenciados, modelos de generación de motion, estimación pose de vídeo autorizado y motion matching para librerías extensas. Define una interfaz sencilla para producir poses/curvas/contacts. Ninguna dependencia ML obligatoria, GPU dedicada, modelo entrenado propio ni servicio de pago en la ruta principal.

## 7.4 Animación natural de humanos y criaturas

El rigging no equivale al movimiento. Esta capa tiene que introducir:

- Poses de soporte, paso y vuelo/swing.
- Centro de masa aproximado y desplazamientos de pelvis/torso compatibles con el apoyo. En estático, comprobar su proyección respecto al polígono de apoyo cuando aplique; en carrera/salto, usar fase dinámica y no exigir una condición cuasiestática falsa.
- Pie en stance fijo sobre suelo (foot lock), swing con arco de despeje, plantar y levantar con timing.
- Rotación de pelvis, hombros en oposición y contrabalance de brazos en bípedos.
- Adaptación a longitud, anchura, peso y velocidad aproximada. `speed ≈ stride_length × cycle_frequency` usando definiciones coherentes de stride/ciclo.
- Mirada, respiración, cabeza estable, anticipación, acciones secundarias y follow-through.
- Contacto sin deslizamiento aparente, sin atravesar el suelo o el propio cuerpo de forma relevante.
- Aceleración, frenado y giros que no hagan deslizar los pies de forma evidente.
- Blend entre idle/walk/run, inicio/fin/transición sin snap. Para locomoción in-place, compensar el desplazamiento real del gameplay; no medir contacto mundial suponiendo root quieto.
- Poses/estilo editables: realista, cartoon, torpe, pesado, ágil, monstruoso. No imponer anatomía humana a un ente sobrenatural.

Usa un humanoide como prueba de calidad, pero no conviertas todo el producto en un generador R15. Personajes humanoides son una capacidad más, no prioridad sobre enemigos, entornos y props.

---

# 8. CAPACIDADES DE MOVIMIENTO COMPOSABLES

Cada capacidad define entradas, precondiciones, parámetros, canales resultantes, fallback y restricciones. Implementa por demanda y no declare capacidades meramente mediante documentación.

## 8.1 Mecánica universal y objetos interactivos (prioridad alta)

- Rotación de puerta, tapa, compuerta, libro, manija, palanca; pivote y límites.
- Traslación de cajón, elevador, portón corredizo, pistón; eje y límites.
- Giro continuo de rotor, ventilador, rueda, engranes; dirección, velocidad, acople por fase/relación.
- Oscilación de péndulo, columpio, lámpara, placa, cadena; amplitud y damping.
- Acciones acopladas: cilindro/pistón, tijera de elevación, montaje de varias hojas, engranes visuales, bloqueo.
- Seguir trayectoria: plataforma, tren, vehículo estilizado, objeto transportado.
- Abrir/cerrar, activar/desactivar, reversible, detener/reanudar, interacción repetida.
- Estado lógico independiente del ángulo instantáneo: closed/opening/open/closing/jammed (solo si procede). Manejar interrupción desde pose actual sin teleport.
- Colisión y clearance del arco de movimiento en poses relevantes; collider funcional, no solo posición de reposo.
- No animar todas las piezas cuando solo se mueve la hoja; marco anclado, attachments correctos.

Implementación inicial: transform local alrededor de un eje con easing, export runtime nativo, preview Blender equivalente. Mantén un backend simple para movimiento cinemático; usa constraint física para mecanismos empujables o que interactúan realmente con fuerzas.

## 8.2 Locomoción por cadenas

- **Bípeda:** dos apoyos, brazos, pelvis, mirada. Caminar/correr/girar, luego saltos.
- **Cuadrúpeda:** cuatro limb chains, fases compatibles con walk/trot/gallop según se solicite, torso en roll/pitch moderado, apoyo.
- **Multipodal:** número arbitrario de patas y grupos alternantes (no if/else para 4, 6 u 8); algoritmo configurable de secuencia, duty factor y anchors.
- **Serpentina:** onda a lo largo de una cadena o spline, desfase espacial y propagación; locomoción por onda o desplazamiento artístico, no asumir modelo físico de fricción.
- **Voladora:** flapping, fold/unfold, dive/glide/landing mediante poses, phase, orientación y trayectoria. No reclamar aerodinámica real.
- **Acuática:** ondulación corporal/cola, ajuste de pitch/yaw, aletas; trayectoria estilizada con arrastre visual.
- **Flotación:** hover, bob, drift, tilt, variación de fase; sin piernas ni apoyos si la morfología no los necesita.
- **Tentáculos/colas/cables:** IK por cadena, spline o segmentos; objetivo, longitud y curvatura, wave/lag/amortiguación secundaria.

Todas comparten la misma capa de timeline, IK/FK, contactos y clips. Un personaje puede tener varias capacidades simultáneas. Un dragón con seis extremidades no requiere un motor exclusivo.

## 8.3 Acciones y actuación

Construir bloques combinables: reach, grab, release, push, pull, look_at, turn, bite, swipe, stomp, recoil, knockback estilizado, roar, hide, emerge, sit, carry, death/fall y recover. Seleccionar por roles existentes. Por ejemplo `bite` requiere mandíbula; el target puede ser una posición y el clip no define daño de gameplay.

Para interacciones con objetos:

- Resolver anchors (mano→manija, pie→suelo, herramienta→socket, cuerpo→asiento).
- Pose de aproximación, contacto, acción y liberación.
- En Blender mostrar la interacción sincronizada.
- En Roblox, el juego decide si está autorizada y ejecuta eventos correspondientes. No desencadenar daño, recompensas o propiedad del objeto por un marcador cliente.
- Trayectoria y colisión suficientemente creíbles dentro del estilo visual.

## 8.4 Deformación y movimiento secundario

Conservar malla de topología fija cuando destino lo requiera. Reutiliza `hem_wave` y extiende mediante:

- Bend, twist, wave, squash/stretch deliberado, pulsación/respiración.
- Máscaras regionales, falloff coherente, límites de desplazamiento y volumen aproximado.
- Deformación mediante huesos (preferente cuando Roblox necesite mover una malla skinned).
- Shape keys con topology constante para Blender/GLB; verificar por separado si Studio importa y reproduce el caso. Si no, usar huesos, partes separadas, estados intercambiables o un FX nativo.
- Tela, bandera, cola, tentáculos, cuerda o persiana: aproximaciones de cadena/spring para runtime, simulación Blender opcional para render.
- Lag, overshoot, damping, follow-through en pelo, antenas, accesorios, cuero y ropa estilizada.
- Movimiento de ojo, párpado, mandíbula y expresión simple con rig cuando proceda. No obligar a un sistema facial complejo en un monstruo sin rostro.

Si se usa simulación de tela/soft body, caches o Geometry Nodes, conserva un preview editable y decide explícitamente si se convierte a movimiento de hueso/partes, si se usa un sustituto runtime o si se clasifica como preview-only. No prometas reproducir topología cambiante mediante FBX.

## 8.5 Escenas y entornos dinámicos

- Timeline que coordina varios modelos sin fusionarlos necesariamente.
- Elementos de ambiente: ramas, hojas, lluvia visual, molinos, neones, señalizaciones, engranajes, puertas, ventanas, suelo/plataformas, elevadores, hélices y ventiladores.
- Astronomía estilizada: órbitas, rotación planetaria, inclinación, fases/señales; usa fórmulas simples y tiempo escalable. No exigir simulación gravitatoria realista.
- Crecimiento de una planta, cristal o edificio: scale local/morph/segmentos activados, evitando escalas cero que rompan matrices. Usa transiciones de estado si la geometría cambia.
- Transformaciones visuales: transición de modelos, desprendimiento, skin/bones, crossfade por FX o swap. No forzar morph entre topologías incompatibles.
- Cámara opcional para preview/cinemática con path, target, easing, sin obligar al juego a utilizar cámaras de Blender.

---

# 9. SIMULACIÓN, ROTURA Y DESTRUCCIÓN DE ASSETS VIRTUALES

No toda animación destructiva debe simularse de la misma manera. Diseña tres rutas claramente separadas y selecciona la que corresponda al pedido.

## 9.1 Ruta A — Destrucción cinemática predeterminada

Para secuencias repetibles, móviles de bajos recursos y escenas cinematográficas:

- Prepara componentes/fragmentos con IDs, pivotes y estado intacto.
- Crea una trayectoria o simula offline cuerpos rígidos en Blender y hornea transforms a keyframes.
- Usa el paquete exportado y una timeline Luau eficiente o un rig rígido adecuado para reproducir el colapso.
- Todos los fragmentos parten de pose intacta coherente. No aparecen desalineados antes del evento.
- Reproduce duración y orden de eventos de forma determinista a partir de la versión de clip.
- Usa proxies de colisión o desactiva colisión de fragmentos puramente decorativos. Si la secuencia necesita interacción real con jugador, elige Ruta B para las partes relevantes.
- Permite reinicio sin regenerar la malla; restaurar transforms/estado, efectos, colisión y ownership acordes.
- Ahorra instancias mediante grouping, reutilización y swaps a modelo de escombros estático tras asentarse.

## 9.2 Ruta B — Destrucción física interactiva en Roblox

Cuando el jugador deba empujar escombros o activar una rotura cuyo resultado dependa del entorno:

- Prefractura offline por piezas constructivas estilizadas o fragmentos geométricos aproximados.
- Exporta cada fragmento que deba moverse de manera independiente más colliders/proxies apropiados.
- Construye un grafo de uniones virtuales y estados de liberación. Al disparar un evento autorizado del juego, libera constraints/welds y permite simulación física nativa para el presupuesto activo.
- Las propiedades de masa, fricción y restitución son aproximaciones artísticas ajustables; no simular ingeniería estructural real.
- Selecciona ownership de red con criterio de autoridad y rendimiento. Los estados importantes para gameplay requieren validación en servidor.
- Fragmentos puramente visuales pueden reproducirse en cliente y tener colisión desactivada; no confundirlos con colliders autoritativos.
- Presupuesta cuerpos activos, reduce colisiones innecesarias, pausa/asienta/recicla fragmentos; controla fan-out de instancias y efectos.
- Operaciones nuevas sobre un modelo ya destruido no duplican escombros; estado y reset idempotentes.
- Los resultados físicos reales de Roblox pueden diferir del preview Blender; documenta esa diferencia. Si exactitud visual es indispensable, ruta A.

## 9.3 Ruta C — Híbrida económica (predeterminada para destrucción jugable)

Unos fragmentos grandes e importantes se simulan físicamente. El resto se anima de forma cinemática o aparece como partículas/polvo, seguido por un modelo de escombros optimizado. Controla distancias, límites y LOD de la destrucción.

Ejemplo edificio de juego:

1. Estado intacto por componentes separados.
2. Evento de secuencia `collapse_start`.
3. Animaciones de componentes grandes/rotación y liberación virtual de grupos seleccionados.
4. Polvo, partículas, pequeños fragmentos visuales con duración limitada.
5. Escombros principales asentados, collider y modelo final coherentes.
6. Reset opcional que limpia cuerpos/FX y restaura componentes.

No calcules fractura adaptativa en cada cliente, no generes cientos de piezas por defecto, no hornees una malla distinta para cada frame, no apliques simultáneamente keyframes y física dinámica al mismo cuerpo.

## 9.4 Solver Blender mínimo

Utiliza el motor de rigid bodies existente de Blender en vez de programar colisiones desde cero. Crea la simulación en una colección/escena auxiliar o copia reproducible; conserva fuente intacta. Configura shapes simples, margen adecuado, escala coherente, suelo de referencia, comienzo/fin, seed donde aplique y sample rate. Bake cache, luego extrae y hornea transforms de los cuerpos independientes.

Comprueba:

- Pose intacta y pose final.
- Ausencia de NaN/Inf o explosiones numéricas.
- Ningún fragmento relevante atraviesa sistemáticamente suelo/colliders.
- No generación accidental de miles de fragmentos.
- Duración, visibilidad, eventos y coherencia física visual.
- Los datos exportados conservan la transformación de cada fragmento en los frames clave.

Para prefractura, comienza con piezas modulares (muros, paneles, bloques, vigas visuales). Añade separación geométrica limitada por planos, Voronoi o un mecanismo disponible en Blender únicamente si es reproducible, no destructivo y necesario para el resultado artístico. No instales addons desconocidos automáticamente. Un edificio de referencia con pocas decenas de piezas es suficiente al principio.

La belleza de la destrucción se evalúa con composición, progresión, masa aparente, timing, polvo y claridad de silueta. No únicamente con precisión de simulación.

# 10. ILUMINACIÓN, MATERIALES Y VFX ANIMADOS

La intención de iluminación del proyecto incluye crear **assets luminosos funcionales** (lámparas, tiras, neones, focos, pantallas), no solo configurar el render de estudio.

Extiende los contratos existentes de `lighting.py`, `roblox_effects.py` y `vfx.py`. El source Blender describe la apariencia y el timeline; Roblox usa instancias y propiedades que realmente entiende.

- Luz puntual, spot y de superficie cuando aplique, unidas a un Attachment/BasePart identificable.
- Emisión/Neon con geometría visible apropiada, estado on/off, intensidad, color y pulsación. Una lámpara apagada no conserva luz invisible activa ni bloom como si estuviera encendida.
- Señalización: warning, charging, activated, damaged, destroyed; transiciones entre estados.
- Movimiento de fuente con su host (cabeza de un robot, lámpara oscilante, ala, arma virtual, prop, neón de una puerta).
- Particles, Beams, Trails, color/size curves y duración. Usa APIs nativas y assets de textura válidos; no implique que las partículas Blender se importarán como partículas Roblox.
- Sincronización con clips: footstep, wing flap, lock click, impact, dust burst, spark, light toggle, spawn/despawn. Usa marcadores en animación cuando corresponda y eventos de timeline para lo demás.
- Placeholders de audio e imágenes cuando no exista recurso autorizado. Nunca inventes IDs de recursos publicados. Entrega un slot explícito pendiente.
- Un fragmento, puerta o personaje clonado debe mantener identidad única de host en runtime, sin efectos que accidentalmente queden vinculados al original.
- Instancias de luz y partículas limitadas por el perfil de destino y relevancia en pantalla. No añadas una luz real por cada pixel emisor.

La animación del material no debe mezclarse con el contrato de skin. Una propiedad que solo existe en Blender recibe fallback nativo, variante discreta o clasificación preview-only.

---

# 11. TARGET BACKENDS: BLENDER NO ES ROBLOX

La representación de autoría puede ser distinta de la de ejecución. Define backend por track/clip, no solo por asset. Un dragón puede reproducir su pose vía Animator, mover su trayectoria con gameplay y emitir fuego con FX nativos; la puerta puede usar una constraint y un evento luminoso.

## 11.1 Matriz de decisión obligatoria

| Tipo de movimiento | Autoría y preview Blender | Entrega recomendada Roblox | Evitar |
| --- | --- | --- | --- |
| Skeletal character | Actions, armature, skinning, bake FK | Mesh rig + FBX de clips, Animator; Bone e IK cuando proceda | Afirmar que un GLB animado garantiza importación del clip |
| Piezas rígidas articuladas | Jerarquía/empties/armature | Joints adecuados al rig o animación de transforms | Dar por supuesto que empties Blender se vuelven Motor6D |
| Puerta cinemática/slider | Transform local, constraint, timeline | Luau con pivote, interpolación/estado, o joint animado | Tween en torno al origen del mundo, deformar hoja |
| Mecanismo físico | Rigid bodies/constraints | Attachment + HingeConstraint/PrismaticConstraint/constraints adecuadas | Fuerzas y animador luchando sobre el mismo grado de libertad |
| Movimiento del root | Trayectoria/canal root | Offset in-place o movimiento de gameplay en servidor; escena cinemática controlada | Doble desplazamiento por animación y controlador |
| Fractura horneada | Simulación, transform bake | Secuencia de partes/poses o rig rígido, FX nativo | Exportar un caché Blender y asumir reproducción Studio |
| Fractura interactiva | Prefractura, preview de física | Fragmentos + constraints/liberación + física nativa | Pretender reproducibilidad bit a bit entre motores |
| Shape keys | Morph weights con topología fija | Solo soporte probado en Studio; si no, bone/part/FX/state fallback | Garantizar morphs porque se ven en GLB |
| Tela/líquidos/Geometry Nodes | Modificadores, cachés, simulación | Aproximación skinned, partículas/Beam/Trail, modelos discretos | Simular o exportar por frame geometría dinámica infinita |
| Material/luz/partículas | Timeline de propiedades | Luau y clases nativas, materiales adecuados | Animar propiedades Blender y darlas por importadas |
| Objetos apareciendo/desapareciendo | Visibilidad/escala/estado | Transparency/Enabled/estado/swap explícito | Escala cero o depender de un canal de visibilidad de GLB core |

glTF 2.0 core contempla animación de transforms de nodos y pesos de morph targets. No contiene de forma general acciones de gameplay, simulaciones, destrucción, luces animadas arbitrarias ni constraints Roblox funcionales. FBX tampoco garantiza transportar todos los modificadores o semánticas de Blender. Conserva GLB como salida útil e inspeccionable y el flujo FBX de clips existente para Studio cuando esté soportado.

## 11.2 API Roblox actual y compatibilidad

Lee la documentación vigente del Creator Hub y prueba las APIs en la versión de Studio usada por el usuario.

- Usa `Animator` y `Animator:LoadAnimation()` para clips publicados, bajo Humanoid o AnimationController según el modelo. No dependas de métodos obsoletos de carga.
- No confundas `Motor6D` y `AnimationConstraint`. La documentación actual describe Avatar Joint Upgrade: los nuevos rigs R15 del jugador usan AnimationConstraint con la opción activa por defecto. Los Motor6D siguen siendo apropiados para ciertos rigs no avatar, como puertas/torretas cinemáticas. Mantén soporte de rigs existentes y añade una ruta por tipo de joint real y capabilities verificadas, no una sustitución global de clases.
- Para skinned meshes, reutiliza Bones y clips siguiendo su jerarquía; IKControl puede resolver manos/pies o cadenas cuando soporte y constraints coincidan.
- Para mecanismos físicos, utiliza HingeConstraint, PrismaticConstraint y otras constraints documentadas, con Attachments alineados, límites y actuadores según la escena.
- Para movimientos sencillos, TweenService puede interpolar propiedades soportadas; para mover modelos con pivote usa `Model:PivotTo` o mecanismo apropiado. No tweenear directamente una función ni un Model como si tuviera propiedad CFrame equivalente a BasePart.
- En un clip skeletal usa markers y `GetMarkerReachedSignal` cuando se hayan importado/publicado o configurado correctamente. Eventos de timeline propios para mecanismos y cinemáticas.
- Animación cliente/server: considera replicación de Animator y creación server-side cuando corresponda. `Motor6D.Transform` no debe tratarse como un canal que replica automáticamente cualquier escritura local. No toda modificación local de joint/pose es autoritativa ni se replica.
- Mantén servidor en control de colisiones o estados que importan a gameplay, daño, recompensas, bloqueo y acciones destructivas. Los eventos cliente pueden controlar FX locales y solicitar acciones, no autorizar estados por sí mismos.
- Establece una política de network ownership adecuada para ensamblajes físicos. Evita transferir autoridad de estados críticos arbitrariamente.

No habilites backend no probado solo por encontrar la clase en la documentación. Primero una prueba mínima de import/ejecución.

## 11.3 Root motion

Declara por clip cómo se interpreta la traslación y orientación del root. La ruta Luau de mecanismos acepta desplazamiento 3D y `root_yaw` escalar en radianes; `root_yaw` se autoría alrededor de Z vertical en Blender y se convierte a Y en Roblox. Ambos canales pueden coexistir y componer sobre el pivote del modelo. Los clips que no declaren un canal conservan su offset actual.

Declara por clip cómo se interpreta el movimiento del root:

- `in_place`: clips reutilizables con locomoción controlada por juego. Expón velocidad de referencia/stride para sincronizar con gameplay.
- `baked`: recorrido real de una cinemática u objeto; conserva delta y curva en el export.
- `runtime_controlled`: root recibe trayectoria/velocidad del controlador, capas resuelven pose/contacts.
- `none`: no debe existir traslación raíz significativa, útil para mecanismos anclados.

Mapea estas opciones a las políticas preservadas de rig-motion V3 donde corresponda. No cambies el contrato de root_motion existente de forma incompatible sin adaptador.

## 11.4 Reproductor y montaje

Amplía los módulos Luau que ya genera el pipeline en lugar de generar un script artesanal completamente diferente para cada asset. Cada módulo debe exponer una interfaz pequeña y accionable, por ejemplo:

```lua
local motion = MotionRuntime.bind(model, manifest, resourceIds)
motion:Play("open", {speed = 1})
motion:Stop()
motion:SetState("closed")
motion:Play("collapse")
motion:Reset()
motion:Destroy()
```

La interfaz es propuesta; no exige crear un reproductor universal enorme. Implementa métodos relevantes. Si un clip skeletal necesita publicar recursos, `resourceIds` es un mapa lógico → ID real, sin IDs ficticios.

- Binding por ID estable y mapeo explícito; detecta faltantes y nombres duplicados antes de mover.
- Clip playback, loops, velocidad, transiciones, markers y finalización.
- Para mecanismos: estado actual, interrupción, apertura parcial, reversión desde pose actual. No snap a la pose inicial.
- Para destrucción: comienzo único por instancia, cleanup/reset, límites y ownership configurables.
- Para FX: mismos markers y estado lógico; evita dobles disparos en loops/cancelaciones.
- Cancelación/Destroy desconecta conexiones, cancela tweens/tareas y limpia instancias temporales.
- No ejecutar Lua generado arbitrario desde strings remotos ni incluir código ofensivo/no relacionado.
- Un runtime debe controlar solo canales de su propiedad. Evita que un Animator, tween y constraint escriban simultáneamente la misma pose.
- En runtime de muchas instancias, centraliza actualizaciones solo cuando sea necesario. Evita un bucle por cada fragmento o hueso como predeterminado. Reduce frecuencia y actividad a distancia, apaga FX fuera de uso. No generes un Part por frame.

La calidad se mide también por lo fácil que sea integrar el modelo en un juego nuevo: un asset y su módulo de ejemplo, sin dependencia de todo el repositorio o de plugins propietarios.

---

# 12. CLI Y WORKFLOW PARA CODEX

Conserva los comandos `project init`, `new`, `generate`, `design`, `build`, `validate`, `render`, `export`, `quality`, `inspect`, `review` y los flags documentados actuales.

Introduce solo una interfaz nueva para animación, o adapta una existente si proporciona lo mismo. Ejemplo de UX objetivo (la sintaxis es propuesta, no afirma que hoy exista):

```bash
python3 tools/studio.py project init motion-reference
# Generar/editar el asset con los comandos disponibles.
python3 tools/studio.py animate industrial-door --project motion-reference --spec motion.json
python3 tools/studio.py render industrial-door --project motion-reference --clip open
python3 tools/studio.py export industrial-door --project motion-reference
```

El flujo debe ser sencillo tanto para Luna como para el usuario:

1. Entender pedido y estilo visual. Pregunta solo si una ambigüedad importante (por ejemplo destrucción repetible o física interactiva) cambia sustancialmente el resultado. En caso contrario elige un default explícito.
2. Consultar generadores y primitives existentes; preferir composición.
3. Crear `source.py` y metadatos si el modelo no existe; reutilizar fuente y artefactos vigentes cuando sí existe.
4. Resolver grafo semántico y animaciones declarativas.
5. Compilar con capacidades existentes y, si falta una, escribir un operador pequeño reutilizable, no una nueva arquitectura por asset.
6. Construir o recomponer modelo/rig.
7. Validación técnica focalizada.
8. Preview de poses y vídeo; inspeccionar visualmente y corregir hallazgos concretos.
9. Exportar archivos correctos según backend.
10. Preparar integración Studio y probar de verdad si el entorno lo permite.

Si solo modifica MotionSpec, no regenerar geometría/materiales costosos cuando su fuente y rig no hayan cambiado y el pipeline pueda reutilizarlos de manera segura. Incluir MotionSpec, clips externos, scripts, parámetros, versiones y dependencias pertinentes en el mecanismo de invalidación existente. No reutilizar un cache de rig incompatible ni export antiguo tras error.

## 12.1 Archivos de cada asset

Mantén convenciones de V3 y añade únicamente los necesarios para el modo solicitado. Ejemplo:

```
projects/motion-reference/assets/industrial-door/
  asset.json
  source.py
  motion.json                      # intención editable
  model.blend
  renders/
    contact-sheet.png
    motion-open.mp4                # si el entorno soporta vídeo
    motion-open-poses.png
  exports/
    model.fbx
    model.glb
    animations/
      manifest.json
      animation-player.luau        # cuando clips publicados
      open.fbx                     # solo si aplica este formato/rig
    roblox-import-manifest.json
    roblox-assembly.luau
    motion-runtime.luau            # cuando un timeline/procedural sea necesario
    motion-runtime.json
    roblox-effects.luau
    roblox-effects.json
    validation.json
```

No generes archivos redundantes o vacíos para aparentar soporte. No incluyas todos los artefactos si no aplican. Reutiliza manifest y player existentes, extendiéndolos con campos compatibles o versionados.

Manifiesto de entrega debe indicar por clip y track: backend, bindings, duración, loop, root policy, eventos, archivos, requisitos de import, recursos pendientes y verificación observada. Un archivo de runtime no es una prueba de que funciona en Studio.

Estados claros, adaptados a enums existentes:

- `generated` / `validated_blender`: construido y validado en Blender.
- `export_verified`: inspección del formato y/o round-trip aplicable.
- `prepared_pending_studio_review`: paquete listo para que usuario pruebe; no afirmar importada.
- `studio_imported`: solo evidencia real de import.
- `studio_playback_verified`: reproducción real con versión/fecha y resultado observado.
- `preview_only` o `unsupported`: requiere fallback o no es portable.
- `failed`: motivo concreto y acción siguiente.

Un backend nativo que no necesita subir animación no tiene que esperar un ID de animación. Sí requiere importar geometría y ejecutar su módulo.

## 12.2 Eficiencia en MacBook Air

- Trabajar headless con Blender local cuando sea adecuado, sin exigir GPU dedicada ni servicios.
- Configurar versión primaria y recursos; no instalar otra Blender sin necesidad.
- Fases de preview de resolución moderada, Eevee cuando esté disponible y compatible, baja cantidad de muestras. Mantener los presets actuales.
- Animación a 24/30 fps como punto inicial no normativo; hornear a otra tasa si el movimiento requiere detalle o export lo necesita.
- Motion preview de unos segundos; render en baja resolución antes del final. Una contact sheet con 6–9 poses clave + playback corto es generalmente suficiente para decidir.
- Cache de simulación y build por hash/inputs; costo mayor solo cuando una revisión lo justifica.
- Compresión de curvas y reducción de keys con tolerancias por canal, comprobando error de pose, contacto y continuidad después. No eliminar samples por porcentaje fijo.
- Mantén mallas de prefractura y contactos en budgets adecuados al juego. Los presets del proyecto son presupuestos artísticos, no límites oficiales de Roblox.
- Evita generar múltiples variantes y renderizar veinte cámaras para cada clip salvo que el usuario lo pida.

---

# 13. CALIDAD VISUAL: EVALUAR MOVIMIENTO, NO SOLO ARCHIVOS

El LLM debe revisar un **movimiento**, no únicamente una miniatura de la figura. La animación puede cumplir el esquema y ser horrible.

## 13.1 Qué mirar

- Pose inicial, anticipación, fase de acción, impacto/apoyo, recuperación, pose final.
- Silueta y legibilidad desde cámara lateral y tres cuartos; verificar simetría o asimetría intencional.
- Deformación de codos, rodillas, membranas, mandíbula, torso, accesorios.
- Pivote de puerta, alineación de bisagra, recorrido real, objetos que se intersectan de forma incorrecta.
- Contactos con suelo/manos, estabilidad de apoyo, pasos arrastrados.
- Lectura de masa/peso, ritmo, frenado, distribución de movimiento secundario.
- Fractura: separación, continuidad, caída y asentamiento, tamaño de fragmentos, ausencia de partes que desaparecen/surgen sin razón.
- Si hay efectos, que ocurran en el momento correcto y no oculten defectos de la malla.

La vista previa debe indicar si es in-place o con desplazamiento. Añade suelo y escala visual sencilla, pero no modifiques la geometría exportada por agregar luces/cámaras de presentación. Una pose estática no verifica el timing.

Puede usar referencia aportada por el usuario o de procedencia/licencia apropiada (vídeo de movimiento, foto de pose, esquema mecánico). No copies personajes/animaciones protegidos de un juego comercial. No almacenes movimiento capturado de referencia como si fuera una licencia para redistribuirlo.

## 13.2 Diagnóstico numérico mínimo, por intención

Corrige `inspect_motion`: mide transform relativo al padre para articulación local, y matriz mundial para desplazamiento del root y contactos. Utiliza la matriz del padre, incluyendo el espacio de pose/reposo pertinente; evita considerar rotación/traslación heredada como acción de un joint inmóvil.

Revisa también cuando un clip requiere algunos joints en lugar de todos. No desactives gates rígidos para ocultar un error: conserva la cobertura de joints declarados y permite una lista explícita de joints activos por clip.

Métricas que tienen valor práctico:

| Aspecto | Medida |
| --- | --- |
| Articulación esperada | Excursión angular/desplazamiento **local** por joint activo |
| Robustez | Valores finitos, matrices válidas, quaternions normalizados |
| Mecánica | Error de eje/pivote, rango, distancia entre anchors, pose final |
| Locomoción | Foot drift tangencial y error de altura durante stance, en espacio correcto |
| Deformación | Peso normalizado, no asignaciones erróneas, landmarks y estiramiento/colapso |
| IK | Error effector-target y longitudes de segmentos |
| Límites | Violaciones de ángulo/orientación y separación de componentes |
| Interpolación | Saltos de pose, velocidad/aceleración excesiva, discontinuidades |
| Loops | Gap de pose relativa, root delta y velocidad cuando sea relevante |
| Destrucción | Cuerpos/fragments válidos, colisión/penetración relevante, estado final y reset |
| Export | Canales, tiempos, joints/paths, transforms y poses clave en round-trip |
| Runtime | Binding correcto, clip/evento reproducido, estado final, cleanup/reset |

Las tolerancias escalan con unidades/tamaño del asset y su intención. Para escenarios de muestra puedes utilizar defaults como unos milímetros/centímetros relativos, pequeños errores angulares y budgets propios ajustables; documenta su significado. No impongas una tolerancia universal de 0.01 a todos los objetos y exportaciones. No se requiere detectar autointersecciones globales de todas las parejas en todos los frames; muestrea regiones relevantes y usa proxies para comprobaciones costosas.

Corrige el caso reproducido del root heredado con una sola prueba unitaria/integración focalizada. La prueba debe crear parent e hijos, animar únicamente el parent y fallar cuando se exige movimiento local del hijo; un clip con hijo animado debe aprobar.

## 13.3 Gates y advertencias

Bloquea por fallos que invalidan el pedido: geometría no exportable, references/bindings faltantes, joint requerido inmóvil, rotura de constraints importante, clip o recurso requerido no generado, crash, datos corruptos, backend de destino no disponible sin fallback, colisiones graves relevantes.

No bloquees por advertencias de menor prioridad no relacionadas con el objetivo. No marques topología abierta intencional como falla si su política la permite. Registra observación visual honestamente. No conviertas una limitación de entorno histórico en requisito de compatibilidad nuevo.

Un `pass_unverified_compatibility` no es igual a prueba funcional en Studio. Diferencia explícitamente build, render, export, import y playback.

---

# 14. INTEGRACIÓN STUDIO: ENTREGA QUE SE PUEDE USAR

El objetivo de esta fase no se cumple solo en Blender.

## 14.1 Preparar el primer harness

Reutiliza los módulos de assembly/animation/effects existentes. Crea un ejemplo de integración mínimo con instrucciones ejecutables:

1. Importar el modelo con el importer apropiado de Studio, conservando rig, partes o fragmentos según diseño.
2. Instanciar o localizar el modelo esperado y aplicar montaje nativo si procede.
3. Para clips FBX, importar el archivo en el editor de animación del rig correcto, comprobar poses y duración; publicar cuando el usuario tenga permiso y se necesite un AnimationId. Asignar ID real al mapa lógico.
4. Reproducir mediante el controlador, o activar mecanismo mediante una acción de demostración.
5. Validar estados/transformaciones observables y FX.
6. Comprobar interrupción/repetición/reset/cleanup.
7. En una prueba server/client, comprobar comportamiento compartido y autoridad de estados relevantes.

Para puertas, máquinas y destrucción con runtime propio, no hagas obligatoria la publicación de clips Roblox. Un ejemplo local debe poder ejecutarse con meshes importadas y módulo Luau.

Si no tienes acceso a Roblox Studio en el entorno de Codex, **no te detengas ni inventes una prueba**. Entrega el paquete, un procedimiento corto de tres a cinco pasos, comandos/scripts válidos y una salida que el usuario pueda observar. Pide una única validación manual consolidada al usuario o registra claramente qué no pudo verificarse. No crear otra semana de herramientas para automatizar lo que requiere una prueba humana de cinco minutos.

## 14.2 Criterios de juego

Además de reproducir, comprobar:

- El asset puede copiarse varias veces sin bindings cruzados.
- Los efectos temporales se limpian.
- Los mecanismos conservan estado tras play/stop/interrupción.
- La geometría, colliders y apariencia coinciden razonablemente.
- La animación no hace que los objetos se separen de sus pivotes.
- Los estados de gameplay no dependen únicamente de VFX/markers cliente.
- Diferentes instancias pueden iniciar en momentos distintos.
- La reproducción es aceptable en una escena de prueba y no añade trabajo innecesario cada frame.

No prometer rendimiento móvil universal ni calidad de AAA. Considerar complejidad de scene graph, CPU/física, materiales, joints y efectos activos. Si se puede, capturar medición simple en Studio del caso con varias instancias.

---

# 15. PLAN DE EJECUCIÓN: INCREMENTOS VERTICALES, NO UNA NUEVA AUDITORÍA INFINITA

Cada fase entrega artefactos funcionales. No empieces una fase escribiendo solo schemas, reportes o tests para todas las fases. Elige las clases de mayor valor y ejecuta de punta a punta.

## Fase 0 — Limpieza controlada y orientación (corta)

- Leer los contratos y módulos V3, verificar la versión de Blender, confirmar rutas.
- Identificar los demos generados obsoletos. Archivar/eliminar únicamente lo permitido, conservar referencias importantes y mantener README/catalog coherentes. No es necesario migrarlos.
- Configurar un nuevo proyecto `motion-reference` con perfil vigente.
- Mantener pruebas rápidas existentes; las pruebas históricas pesadas se ejecutan selectivamente, no se borran indiscriminadamente.
- Corregir el falso positivo de excursión mundial/local con una prueba focalizada.
- Hacer un smoke mínimo del pipeline principal en el entorno del usuario. Si el smoke de estáticos funciona, no volver a auditar toda la geometría.

**Salida:** entorno listo, una fuente de verdad de contrato, lista corta de capacidades existentes. Pasar inmediatamente a Fase 1.

## Fase 1 — Primera animación no orgánica realmente integrada (máxima prioridad)

Crear desde cero una puerta o portón industrial con:

- Marco fijo, hoja y bisagra/pivote funcionales.
- Clips/estados open, close; pausa o interrupción; movimiento lento al iniciar/finalizar.
- Luz de advertencia opcional ligada al estado.
- Preview Blender de la apertura y cierre.
- Modelo exportado y backend Luau o constraint nativa.
- Prueba real de reproducción Studio si disponible.

La puerta obliga a resolver posición relativa, root, pivot, easing, estado, interacción, export y runtime. Es más útil probarla primero que agregar veinte criaturas.

**Aceptación:** abre/cierra correctamente varias veces, sin desalinearse, sin atravesar innecesariamente el marco, con estado final coherente. Demuestra que el pipeline no depende de esqueletos humanoides.

## Fase 2 — Personaje articulado con movimiento creíble

Reutilizar rigging, IK y retargeting base. Construir un NPC humanoide estilizado o criatura bípeda con anatomía suficiente:

- Idle, walk, turn y, si es viable, run.
- Pelvis, rodillas, pies, brazos, mirada y pesos.
- Contacto y movimiento relativo de joints.
- Verificar transición, clips independientes y reproducción Studio.
- Probar una segunda proporción sobre el mismo esquema/clip para demostrar reutilización. No crear otro generador desde cero para la variante.
- Priorizar el movimiento natural y la silueta sobre detalles hiperrealistas o facial rigging.

**Aceptación:** el movimiento se reconoce como caminar, los apoyos son coherentes, no hay rodillas/codos doblados de forma absurda ni deslizamiento evidente, los clips exportados se reproducen en el rig importado. Si se necesita captura de referencia, usar una fuente autorizada y documentada, no descargar datasets indiscriminadamente.

## Fase 3 — Destrucción de entorno

Construir un edificio estilizado nuevo con componentes y una secuencia de derrumbe:

- Piezas modulares/prefracturadas, estado intacto, caída, polvo y estado de escombros.
- Ruta A cinemática y, al menos para un grupo pequeño, Ruta B o C interactiva.
- Bake Blender para preview.
- Runtime de activación y reset / limpieza.
- Presupuesto de pocas decenas de fragmentos para demostración; revisar coste.

**Aceptación:** el derrumbe se reconoce sin observar el título, las piezas importantes caen y quedan asentadas, el reset es coherente y la ejecución no requiere reconstruir el .blend. El mismo operador de release debe poder utilizarse en un puente o golem.

## Fase 4 — Demostrar generalidad mediante composición

Construir unos pocos casos nuevos que no sean variantes de la puerta:

- Araña u otra criatura multipodal: gait por grupos configurables y apoyos.
- Dragón, criatura alada o serpiente: movimiento combinado de cadenas y wing/cola.
- Fantasma/tentáculo/bandera: float/wave/deform, fallback portable.
- Opcional si se requiere para demostrar mecánica: cinta transportadora o ascensor con combinación de slider/rotor/estados.

No reconstruir todos los demos de la V3. Seleccionar el caso que presente una nueva capacidad real. Reutilizar las soluciones anteriores e implementar mejoras solo al detectar un límite específico.

**Aceptación:** se usan los mismos operadores de fases, cadena, pivot, easing, constraints, eventos y export; no un motor escrito de cero por cada criatura.

## Fase 5 — Consolidación mínima, UX y documentación

- Comando simple de animación y workflow de una orden.
- Una página de README con 3 comandos y procedimientos de export/Studio.
- Ejemplos nuevos de referencia; una vista de movimiento por ejemplo.
- Pipeline de integración funcional y lista de limitaciones actuales.
- Extender plugin/provider ML opcional solo si existe un pedido concreto que lo justifique y después de terminar las rutas deterministas.

**No son bloqueantes de esta meta**: Blender históricos, entrenamiento de modelos, simulación de fluidos realista, motion matching a gran escala, rig facial de cine, automatización remota completa de Studio, fractura universal perfecta, nuevas categorías de presets sin caso, cobertura exhaustiva de todo proyecto previo.

---

# 16. POLÍTICA DE PRUEBAS PARA NO PERDER TIEMPO

Conserva pruebas unitarias de lógica, contracts y serialización útiles; no confundas simplificar el proceso con eliminar mecanismos de seguridad.

## 16.1 Qué se ejecuta habitualmente

- Validación de import/syntax del módulo tocado.
- Pruebas de operadores matemáticos (pivote, unidades, contactos/IK, continuidad, eventos).
- Una prueba focalizada local/global que evite la regresión conocida.
- Una integración por nueva ruta funcional, no duplicar el mismo gate en diez tests.
- Un render/playback de baja calidad y una inspección visual.
- Export/round-trip del clip relevante y, si se puede, prueba Studio.

Agrupa los casos end-to-end caros en una suite/manual smoke que pueda correrse bajo demanda. No los ejecutes todos cada vez que ajustes un easing o una textura. CI puede seguir siendo de Python contracts y un smoke Blender explícito; no presentar skips como aprobación.

## 16.2 Casos de referencia definitivos

| Caso nuevo | Demuestra | Evidencia mínima |
| --- | --- | --- |
| Puerta | Revoluta, pivote, eventos, estados backend | Preview + open/close real |
| Criatura bípeda | Skin/rig, locomoción y contacto, retarget | Clip walk y variante |
| Edificio | Prefractura, bake, release, FX/reset | Colapso y reset |
| Multipodal | Cadenas N, fases, contactos | Walk |
| Alado/serpentino | Composición de cadenas, secundario | Flap/idle/desplazamiento |
| Fantasma u objeto flexible | Deformación/hover y fallback | Clip o ejecución nativa |

No exijas que cada caso pruebe todas las combinaciones posibles. Estos seis son un límite práctico de referencia inicial, no una obligación de mantener seis nuevos perfiles exclusivos.

La referencia de aceptación principal es el resultado visible y reproducible. Si un caso no puede probarse en Studio, marca pendiente y entrega instrucciones; no conviertas su ausencia en aprobar por simulación.

---

# 17. DEFINITION OF DONE GLOBAL

Termina esta meta cuando:

- [ ] El pipeline V3 existente continúa generando modelos estáticos.
- [ ] Los assets de demostración obsoletos han sido retirados/archivados de forma reversible según autorización; no se ha perdido trabajo original.
- [ ] Existe una entrada común de motion, contratos claros, IDs estables y operadores composables.
- [ ] Una puerta se abre y cierra con pivote y estado correctos, exportados y listos para usar en Studio.
- [ ] Un personaje demuestra locomoción articulada coherente, transferencia/reutilización simple de movimiento y contactos.
- [ ] Un edificio o estructura demuestra destrucción prefracturada y secuencia reproducible, con ruta runtime y cleanup.
- [ ] La arquitectura cubre más que los anteriores: cadenas, locomoción por fases, deformaciones, luces y eventos; al menos los casos seleccionados tienen implementación real, no stubs.
- [ ] Se distingue correctamente transform local de world y se documentan restricciones activas por clip.
- [ ] El paquete de cada caso separa preview Blender de funciones reproducibles en Roblox; no afirma soporte de morphs/cache/simulación no verificado.
- [ ] Los ejemplos cuentan con una inspección visual de movimiento, no solo thumbnail/JSON.
- [ ] Las pruebas esenciales pasan en el entorno objetivo o las limitaciones están claramente identificadas.
- [ ] Los resultados reales de Studio están registrados cuando el entorno está disponible; si no, hay una entrega preparada y una única lista compacta de validaciones manuales pendientes.
- [ ] El usuario puede pedir un asset nuevo animado sin definir su motor desde cero ni escribir manualmente toda la secuencia de keyframes.

Entregar resumen final corto: cambios concretos, archivos tocados, capacidades demostradas, comandos para regenerar, evidencia de preview/Studio, límites reales y siguiente paso. No declarar terminada la integración en Roblox si únicamente se reimportó en Blender.

---

# 18. REFERENCIAS TÉCNICAS Y ESTADO DEL ARTE (CONSULTA 18-12-2026)

Estas fuentes justifican principios del diseño y el backend, no representan requisitos de implementar todos los algoritmos de los papers. Antes de usar una API, consulta su documentación actual.

## Investigación reciente

1. Cheynel, T., Rossi, T., Bellot-Gurlet, B., Rohmer, D. y Cani, M.-P. (2025). **ReConForM: Real-time Contact-aware Motion Retargeting for more Diverse Character Morphologies.** Computer Graphics Forum / Eurographics. https://diglib.eg.org/items/fbcc11d9-7719-4771-a491-2df00e5fb343 — Retargeting con contactos y formas diferentes; inspira roles, anchors y corrección posterior.
2. **ReActor: Reinforcement Learning for Physics-Aware Motion Retargeting** (2026), ACM SIGGRAPH 2026, Disney Research. https://la.disneyresearch.com/publication/reactor-reinforcement-learning-for-physics-aware-motion-retargeting/ y https://arxiv.org/abs/2605.06593 — correspondencias semánticas y plausibilidad física; investigación avanzada, no dependencia local.
3. **Adaptive Interpolation-Synthesis for Motion In-Betweening on Keyframe-Based Animation** (2026), SIGGRAPH 2026. https://arxiv.org/abs/2605.02742 y https://s2026.conference-schedule.org/presentation/?id=papers_912&sess=sess114 — combinar guía de poses clave y síntesis; inspira interpolación dirigida, no reproducción del método aprendido.
4. Disney Research Studios (2026, 16 de noviembre). **Cartoon Motion Model.** https://studios.disneyresearch.com/2026/11/16/cartoon-motion-model/ — transferir una priori humana hacia movimiento estilizado; alternativa conceptual a inventar todas las poses desde cero.
5. **Real-time voxelized mesh fracture with Gram–Schmidt constraints** (2025), Computers & Graphics, DOI 10.1016/j.cag.2025.104382. https://doi.org/10.1016/j.cag.2025.104382 — línea de investigación en fractura; no implica que Roblox importe directamente simulaciones ni que deba implementarse un solver de fractura avanzado en V4.

## Estándares y documentación de Blender

6. Khronos Group. **glTF 2.0 Specification**, sección Animation. https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html — nodos, transforms, skins, morph target weights y límites del formato core.
7. Blender Manual. **Inverse Kinematics Constraint.** https://docs.blender.org/manual/en/latest/animation/constraints/tracking/ik_solver.html — constraints IK y dependencias.
8. Blender Manual. **Baking Physics Simulations.** https://docs.blender.org/manual/en/latest/physics/baking.html — simulación, caché y bake.
9. Blender Manual. **Transform Cache Constraint.** https://docs.blender.org/manual/en/latest/animation/constraints/transform/transform_cache.html — diferencia entre cached transforms y deformación, que requiere otra representación.

## Roblox Creator Hub (documentación vigente consultada)

10. Rigging and skinning: https://create.roblox.com/docs/art/modeling/rigging
11. General specifications: https://create.roblox.com/docs/art/modeling/specifications
12. Export settings: https://create.roblox.com/docs/art/modeling/export-requirements
13. Animation Editor: https://create.roblox.com/docs/animation/editor
14. Importación de clips para animation packs: https://create.roblox.com/docs/avatar/animation-packs
15. Inverse Kinematics: https://create.roblox.com/docs/animation/inverse-kinematics
16. Motor6D: https://create.roblox.com/docs/reference/engine/classes/Motor6D
17. AnimationConstraint y migración Avatar Joint Upgrade: https://create.roblox.com/docs/reference/engine/classes/AnimationConstraint
18. Bone: https://create.roblox.com/docs/reference/engine/classes/Bone
19. Mechanical constraints: https://create.roblox.com/docs/physics/mechanical-constraints
20. HingeConstraint: https://create.roblox.com/docs/physics/constraints/hinge
21. PrismaticConstraint: https://create.roblox.com/docs/physics/constraints/prismatic
22. TweenService: https://create.roblox.com/docs/reference/engine/classes/TweenService
23. Animation events: https://create.roblox.com/docs/animation/events
24. Network ownership: https://create.roblox.com/docs/physics/network-ownership
25. Network ownership, movement validation and physics security: https://create.roblox.com/docs/scripting/security/network-ownership
26. Effects: https://create.roblox.com/docs/effects
27. Beams y Trails: https://create.roblox.com/docs/effects/beams y https://create.roblox.com/docs/effects/trails

## Instrucción final para Codex

Implementa. No dediques la respuesta inicial a reescribir este documento ni a producir otro plan largo. Lee el repositorio, selecciona la primera ruta de alto valor y crea un asset nuevo que funcione de extremo a extremo. Continúa incrementos pequeños y mantén evidencia honesta.

Cuando tengas que elegir entre más infraestructura generalista y una animación funcional, elige la animación, a menos que falte un requisito técnico indispensable. Reutiliza lo que ya funciona. El objetivo es que AssetGenerator genere movimiento útil para el juego, no convertir el proyecto en un catálogo infinito de tests.
