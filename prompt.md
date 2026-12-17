# Universal 3D Asset Agent
## Master Goal — Codex-powered Technical Artist

## 1. Objetivo general

Construir una infraestructura local, universal, modular y reutilizable que permita utilizar Codex como un agente especializado en modelado 3D, arte técnico, generación procedural, composición de escenarios, materiales, renderizado y optimización de assets para videojuegos.

El sistema debe permitir solicitar objetos mediante lenguaje natural y obtener modelos tridimensionales reales, editables, visualmente atractivos, funcionales y preparados para integrarse en diferentes motores gráficos.

El primer proyecto será Stone Tycoon, un videojuego de Roblox con estética industrial estilizada.

Sin embargo, toda la infraestructura debe ser independiente de dicho videojuego.

Debe ser posible utilizarla posteriormente para crear vehículos, edificios, herramientas, criaturas, personajes, vegetación, mundos, planetas, interiores, escenarios, mobiliario y otros tipos de assets.

## 2. Principio arquitectónico fundamental

Codex es el agente principal.

No construir un agente LLM adicional.

No implementar un chatbot propio.

No utilizar APIs externas de inteligencia artificial obligatoriamente.

No desarrollar un orquestador multiagente innecesario.

No construir un motor gráfico propio.

No implementar nuevamente funciones que Blender ya proporciona.

Construir herramientas, instrucciones, skills, scripts, validadores y bibliotecas que permitan a Codex realizar trabajos de modelado 3D de manera autónoma.

El sistema debe funcionar correctamente utilizando modelos económicos, sin depender de modelos de razonamiento costosos para tareas rutinarias.

## 3. Entorno de desarrollo

El entorno principal será:

- macOS.
- Apple Silicon.
- Codex local.
- Blender.
- Python.
- Blender Python API, bpy.
- Roblox Studio.
- Roblox Studio MCP.
- Git.
- Archivos JSON, Markdown y Python.

Utilizar raea únicamente como integración opcional para prototipos o visualización.

No utilizar raea como requisito para generar assets.

No requerir GPU NVIDIA.

No requerir servicios externos de pago.

No requerir servidores dedicados.

No desarrollar una aplicación web durante la primera fase.

Priorizar una arquitectura local basada en archivos y herramientas de línea de comandos.

Detectar las versiones y capacidades realmente instaladas antes de implementar integraciones.

Consultar documentación oficial actualizada para evitar utilizar APIs inexistentes u obsoletas.

## 4. Experiencia esperada

El flujo de trabajo debe permitir instrucciones como:

- Genera una camioneta amarilla para un videojuego low-poly.
- Construye una excavadora con componentes móviles.
- Genera veinte variantes de piedras de granito.
- Construye una fábrica industrial modular.
- Genera un bosque utilizando vegetación procedural.
- Construye una ciudad medieval estilizada.
- Genera un planeta con océanos, continentes y atmósfera.
- Mejora el modelo anterior utilizando la imagen de referencia.
- Reduce el número de polígonos manteniendo la silueta.
- Genera una miniatura transparente para el inventario.
- Exporta este vehículo a Roblox.
- Construye un mapa completo utilizando los assets existentes.

Codex debe interpretar la solicitud, seleccionar una estrategia, utilizar las herramientas disponibles, generar el asset, inspeccionarlo, corregir defectos y guardar el resultado.

No debe limitarse a devolver código o instrucciones al usuario.

Debe ejecutar las operaciones dentro de los permisos y herramientas disponibles.

## 5. Estructura del repositorio

Implementar una estructura similar a:

```text
universal-3d-studio/
├── AGENTS.md
├── GOAL.md
├── README.md
├── PROGRESS.md
├── config/
│   ├── studio.json
│   └── targets/
│       ├── roblox.json
│       └── generic.json
├── .agents/
│   └── skills/
│       ├── asset-design/
│       ├── blender-modeling/
│       ├── procedural-modeling/
│       ├── asset-assembly/
│       ├── scene-composition/
│       ├── material-design/
│       ├── rendering/
│       ├── geometry-validation/
│       ├── visual-review/
│       └── roblox-export/
├── tools/
│   ├── studio.py
│   ├── blender/
│   ├── rendering/
│   ├── validation/
│   └── exporters/
├── library/
│   ├── components/
│   ├── generators/
│   ├── materials/
│   ├── palettes/
│   └── presets/
├── projects/
│   └── stone-tycoon/
│       ├── STYLE.md
│       ├── style.json
│       ├── references/
│       ├── assets/
│       └── scenes/
├── schemas/
├── benchmarks/
├── tests/
└── docs/
```

La estructura podrá simplificarse si existen alternativas mejores.

No crear archivos vacíos ni módulos innecesarios únicamente para cumplir la estructura.

## 6. AGENTS.md

Crear un archivo AGENTS.md conciso que establezca las reglas permanentes de trabajo de Codex.

Debe indicar:

- Cómo localizar las herramientas.
- Cómo ejecutar Blender.
- Cómo seleccionar una estrategia de generación.
- Cómo consultar los perfiles artísticos.
- Cómo reutilizar componentes.
- Cómo crear un asset.
- Cómo renderizarlo.
- Cómo validarlo.
- Cómo exportarlo.
- Cómo registrar errores.
- Cómo evitar consumo innecesario de tokens.
- Cuándo solicitar intervención del usuario.

No almacenar toda la documentación dentro de AGENTS.md.

Mantenerlo breve y utilizar referencias hacia skills y documentación especializada.

El agente solamente debe cargar las instrucciones necesarias para la tarea actual.

## 7. Skills especializadas

Crear skills reutilizables compatibles con Codex.

Cada skill debe incluir un SKILL.md con nombre, descripción, instrucciones y referencias a scripts o recursos necesarios.

Las skills deben utilizar divulgación progresiva: proporcionar primero instrucciones breves y cargar documentación adicional solamente cuando corresponda.

### Asset Design

Interpretar solicitudes y diseñar objetos.

Determinar:

- Categoría.
- Función.
- Silueta.
- Proporciones.
- Componentes.
- Dimensiones.
- Materiales.
- Nivel de detalle.
- Requisitos funcionales.
- Plataforma de destino.

### Blender Modeling

Utilizar bpy para construir, editar y combinar geometrías.

Consultar documentación cuando sea necesario.

Aplicar correctamente transformaciones, normales, modificadores, materiales y jerarquías.

No limitar el modelado a cubos y cilindros.

### Procedural Modeling

Crear generadores paramétricos reutilizables.

Permitir variaciones mediante semillas, dimensiones, parámetros y restricciones.

Utilizar modificadores, Geometry Nodes cuando aporten valor, curvas, extrusiones y operaciones geométricas.

### Asset Assembly

Crear objetos mediante componentes independientes.

Implementar puntos de conexión, pivotes, jerarquías y relaciones geométricas.

Especialmente importante para vehículos, maquinaria y objetos interactivos.

### Scene Composition

Construir escenarios completos mediante assets existentes.

Organizar terreno, edificios, carreteras, vegetación, iluminación y elementos decorativos.

Utilizar reglas de distribución y composición.

Evitar colocar objetos arbitrariamente sin verificar escala y contexto.

### Material Design

Crear materiales coherentes con el estilo artístico.

Gestionar colores, rugosidad, metalicidad, transparencias, emisión y texturas.

Priorizar reutilización de materiales.

### Rendering

Configurar iluminación, cámaras y renders automáticamente.

Generar vistas de inspección y miniaturas.

Utilizar configuraciones ligeras durante el desarrollo.

### Geometry Validation

Comprobar dimensiones, geometría, transformaciones, componentes, pivotes, presupuesto de polígonos y requisitos de exportación.

### Visual Review

Inspeccionar imágenes renderizadas.

Evaluar silueta, proporciones, materiales, coherencia artística y defectos visibles.

No afirmar haber inspeccionado imágenes si el modelo activo no dispone de acceso visual.

### Roblox Export

Preparar assets para Roblox Studio.

Validar requisitos actuales de importación, escala, orientación, materiales y separación de componentes.

Utilizar Roblox Studio MCP cuando esté disponible.

## 8. Selección de estrategias

Antes de generar cualquier objeto, determinar qué estrategia es más adecuada.

### Estrategia A: reutilización

Buscar componentes o modelos existentes dentro de la biblioteca local.

Adaptar un modelo previamente aprobado cuando sea suficiente.

### Estrategia B: modelado procedural

Utilizar código Python y Blender para generar objetos con geometrías estructuradas.

Adecuado para:

- Edificios.
- Vehículos.
- Maquinaria.
- Herramientas.
- Mobiliario.
- Rocas.
- Cristales.
- Planetas.

### Estrategia C: modelado libre mediante código

Permitir que Codex escriba programas específicos utilizando bpy cuando un generador existente sea insuficiente.

No limitar al agente mediante un lenguaje JSON cerrado.

El código generado deberá mantenerse como fuente editable del asset.

### Estrategia D: generación neuronal

Integrar opcionalmente herramientas especializadas de text-to-3D o image-to-3D.

Utilizar esta estrategia cuando la geometría orgánica o irregular sea difícil de producir proceduralmente.

Detectar disponibilidad, coste, requisitos y licencias antes de utilizar cada herramienta.

No instalar modelos neuronales pesados durante la primera fase.

### Estrategia E: ensamblaje híbrido

Combinar geometrías generadas, componentes reutilizados y meshes existentes.

Priorizar esta estrategia para objetos complejos con partes funcionales.

## 9. Representación de objetos

Utilizar un Scene Graph semántico como representación intermedia.

No utilizarlo como una limitación sobre la geometría que puede construirse.

Cada asset debe contener:

- Identificador.
- Nombre.
- Categoría.
- Proyecto.
- Descripción.
- Perfil artístico.
- Dimensiones objetivo.
- Sistema de coordenadas.
- Escala.
- Semilla.
- Componentes.
- Jerarquía.
- Materiales.
- Puntos de conexión.
- Pivotes.
- Restricciones.
- Estrategia de generación.
- Configuración de renderizado.
- Configuración de exportación.
- Procedencia y licencia.

Ejemplo:

```json
{
  "id": "industrial_excavator_01",
  "category": "vehicle",
  "project": "stone-tycoon",
  "style": "stylized_industrial",
  "strategy": "hybrid",
  "dimensions_m": [5.0, 2.5, 3.0],
  "parts": [
    {
      "id": "chassis",
      "role": "root"
    },
    {
      "id": "cabin",
      "parent": "chassis",
      "attachment": "cabin_mount"
    },
    {
      "id": "boom",
      "parent": "chassis",
      "joint": "hinge"
    },
    {
      "id": "arm",
      "parent": "boom",
      "joint": "hinge"
    },
    {
      "id": "bucket",
      "parent": "arm",
      "joint": "hinge"
    }
  ],
  "constraints": [
    "connected_components",
    "valid_pivots",
    "consistent_scale",
    "game_ready"
  ]
}
```

Los programas Python serán responsables de producir la geometría definitiva.

## 10. Sistema de ensamblaje

Los objetos complejos deben construirse mediante componentes semánticamente identificables.

Por ejemplo, una camioneta debe contener:

- Chasis.
- Cabina.
- Carrocería.
- Ruedas.
- Ejes.
- Cristales.
- Luces.
- Puertas.
- Caja de carga.

No generar todos estos elementos como una única malla inseparable cuando necesiten movimiento independiente.

Crear utilidades para:

- Alinear componentes.
- Centrar objetos.
- Conectar puntos de anclaje.
- Aplicar simetría.
- Ajustar dimensiones.
- Distribuir componentes.
- Crear pivotes.
- Verificar contacto entre piezas.
- Organizar jerarquías.
- Crear grupos funcionales.

Las posiciones deben calcularse mediante relaciones geométricas siempre que sea posible.

Evitar colocar cada componente utilizando coordenadas arbitrarias.

## 11. Biblioteca geométrica

Crear funciones reutilizables de alto nivel para Blender.

Incluir progresivamente:

### Geometría básica

- Box.
- RoundedBox.
- Cylinder.
- Cone.
- Sphere.
- Torus.
- Wedge.
- Prism.
- Extrusion.
- Curve.
- CustomMesh.

### Operaciones

- Bevel.
- Boolean.
- Mirror.
- Array.
- Solidify.
- Subdivision.
- Decimate.
- Join.
- Separate.
- Smooth.
- Align.
- Displace.

### Componentes industriales

- Wheel.
- Axle.
- Gear.
- Bearing.
- Bolt.
- Pipe.
- HydraulicCylinder.
- Conveyor.
- Motor.
- Tank.
- Valve.
- IndustrialFrame.

### Componentes arquitectónicos

- Wall.
- Door.
- Window.
- Roof.
- Stair.
- Beam.
- Column.
- Floor.
- Fence.

### Componentes naturales

- Rock.
- Crystal.
- Tree.
- Bush.
- Grass.
- Terrain.
- Planet.

No implementar todos los componentes anticipadamente.

Crear primero los que se necesiten para los assets de validación.

Promover a la biblioteca cualquier función reutilizable que haya demostrado funcionar correctamente.

## 12. Generación procedural

Los generadores deben producir múltiples variantes sin requerir nuevas llamadas a Codex.

Por ejemplo:

- Cien rocas diferentes.
- Cincuenta árboles.
- Veinte tipos de cristales.
- Edificios de diferentes alturas.
- Cintas transportadoras de diferentes longitudes.
- Vehículos con diferentes colores.
- Planetas con diferentes superficies.

Cada generador debe tener:

- Parámetros documentados.
- Rangos válidos.
- Semilla determinista.
- Valores predeterminados.
- Validación de parámetros.
- Ejemplos de uso.

Mantener reproducibilidad.

Una misma semilla y configuración deben producir resultados equivalentes bajo el mismo entorno.

## 13. Perfiles artísticos

Cada proyecto debe poseer su propia dirección artística.

Definir:

- Paleta de colores.
- Proporciones.
- Siluetas.
- Complejidad geométrica.
- Nivel de biselado.
- Materiales.
- Texturas.
- Densidad de detalles.
- Iluminación.
- Convenciones de escala.
- Presupuesto de rendimiento.
- Referencias visuales.
- Elementos prohibidos.

No utilizar una estética genérica para todos los proyectos.

Un mismo generador debe poder producir variantes industriales, medievales, futuristas, cartoon, voxel o low-poly.

## 14. Perfil artístico inicial: Stone Tycoon

Crear una dirección visual original para Stone Tycoon.

Referencias conceptuales:

- Lumber Tycoon 2.
- Juegos sandbox industriales.
- Maquinaria de juguete.
- Entornos low-poly estilizados.
- Construcciones modulares.

Características:

- Geometrías claras y reconocibles.
- Proporciones ligeramente exageradas.
- Formas sólidas.
- Bordes suavemente biselados.
- Siluetas legibles desde lejos.
- Colores industriales vivos.
- Materiales sencillos.
- Detalles funcionales visibles.
- Apariencia juguetona, no hiperrealista.

Paleta inicial:

- Industrial Yellow: #FFBE32.
- Charcoal: #29313A.
- Stone Gray: #6E757D.
- Jade Green: #43C96D.
- Cream: #FFFAF0.
- Steel Blue: #6B8CA8.
- Safety Red: #B83C42.

Utilizar esta paleta como referencia, no como limitación absoluta.

Las máquinas deben parecer funcionales.

Los vehículos deben tener ruedas, chasis y zonas de carga coherentes.

Las rocas deben diferenciarse mediante silueta, material, color y acabado.

Evitar objetos excesivamente simples que parezcan conjuntos aleatorios de primitivas.

## 15. Pipeline de generación

Para cada solicitud ejecutar el siguiente proceso.

### Paso 1: comprender

Analizar el objeto solicitado, su función y plataforma.

### Paso 2: recuperar contexto

Consultar únicamente:

- Perfil artístico activo.
- Skills relevantes.
- Componentes relacionados.
- Assets similares.
- Referencias necesarias.

### Paso 3: planificar

Definir dimensiones, componentes, estrategia y criterios de aceptación.

### Paso 4: generar

Crear o modificar programas Blender Python.

Ejecutar Blender y producir un modelo tridimensional real.

### Paso 5: validar

Ejecutar comprobaciones automáticas.

Corregir errores técnicos antes de realizar renders costosos.

### Paso 6: renderizar

Generar una hoja de contacto con las vistas relevantes.

### Paso 7: inspeccionar

Evaluar visualmente el resultado cuando exista capacidad para ello.

### Paso 8: corregir

Modificar solamente los componentes defectuosos.

No regenerar completamente el objeto si una corrección localizada es suficiente.

### Paso 9: exportar

Generar los formatos requeridos por el proyecto.

### Paso 10: registrar

Guardar el asset, su fuente, versiones, parámetros, validaciones y procedencia.

## 16. Integración con Blender

Utilizar Blender como motor principal de modelado.

Detectar automáticamente su ejecutable o permitir configurarlo.

En macOS puede encontrarse en:

```text          
/Volumes/david
```

Ejecutar Blender en modo background para operaciones automatizadas.

Ejemplo de referencia:

```bash
blender --background --factory-startup \
  --python-exit-code 1 \
  --python tools/blender/build.py \
  -- --asset projects/stone-tycoon/assets/excavator
```

Adaptar el comando a la versión y ruta instalada.

Guardar logs estructurados.

Detectar códigos de salida incorrectos.

Establecer límites razonables de ejecución.

No considerar una operación exitosa únicamente porque Blender terminó.

Verificar que los archivos generados realmente existen y contienen información válida.

Blender MCP puede utilizarse opcionalmente para editar escenas abiertas, pero no será una dependencia obligatoria del núcleo.

## 17. Renderizado automático

Crear un sistema de cámaras e iluminación reutilizable.

Calcular automáticamente el bounding box del objeto y ajustar las cámaras.

Generar según la tarea:

- Vista frontal.
- Vista posterior.
- Vista lateral.
- Vista superior.
- Vista isométrica.
- Vista de detalle.
- Vista de componentes separados.
- Miniatura de inventario.
- Vista dentro de un escenario.

Durante iteraciones utilizar resoluciones ligeras, aproximadamente entre 384 y 768 píxeles.

Generar imágenes de mayor resolución únicamente cuando el asset haya sido aprobado.

Crear una hoja de contacto que combine varias vistas en una única imagen.

Esto reduce el número de imágenes que Codex necesita inspeccionar.

Utilizar fondo neutro para inspección y fondo transparente para iconos.

Mantener una iluminación coherente.

No confundir un render atractivo con un modelo técnicamente utilizable.

## 18. Validación geométrica

Implementar validadores deterministas.

Comprobar:

- Existencia del modelo.
- Existencia de geometría.
- Dimensiones.
- Escala.
- Transformaciones inválidas.
- Coordenadas no finitas.
- Número de vértices.
- Número de triángulos.
- Número de objetos.
- Número de materiales.
- Normales.
- Caras degeneradas.
- Geometría duplicada.
- Pivotes.
- Jerarquías.
- Componentes desconectados.
- Presupuesto de rendimiento.
- Compatibilidad con el formato de salida.

No considerar automáticamente erróneas todas las intersecciones, superficies abiertas o piezas separadas.

Distinguir intersecciones intencionales de defectos.

Utilizar reglas específicas para cada categoría de asset.

Generar un reporte JSON y un resumen breve para Codex.

## 19. Validación visual

La evaluación visual debe considerar:

- Reconocimiento inmediato del objeto.
- Silueta.
- Proporciones.
- Coherencia artística.
- Composición.
- Materiales.
- Detalles.
- Conexiones entre componentes.
- Apariencia desde diferentes ángulos.
- Fidelidad a las referencias.
- Legibilidad en tamaños pequeños.

Si el modelo activo dispone de visión, inspeccionar directamente los renders.

Si no dispone de visión, conservar los renders para revisión humana y utilizar validaciones geométricas.

Nunca inventar observaciones visuales.

El estado de validación visual debe ser independiente del estado de validación técnica.

## 20. Validación funcional

Los modelos para videojuegos deben verificarse según su función.

Para vehículos:

- Ruedas correctamente orientadas.
- Ejes alineados.
- Chasis coherente.
- Componentes móviles independientes.
- Pivotes funcionales.
- Zona de carga utilizable.

Para máquinas:

- Entrada de materiales identificable.
- Salida de materiales identificable.
- Partes móviles separadas.
- Dimensiones compatibles.
- Puntos de conexión.

Para edificios:

- Pisos nivelados.
- Puertas accesibles.
- Escala compatible con personajes.
- Componentes modulares.

Para herramientas:

- Empuñadura.
- Orientación.
- Pivote de agarre.
- Tamaño apropiado.

Para accesos y partes móviles, declarar volúmenes de despeje medibles y comprobar que los meshes pertinentes no los invadan. Usar esta prueba como filtro geométrico conservador; no sustituye navegación, colisiones o simulación dentro del motor.

Para escenarios:

- Espacios transitables.
- Distribución coherente.
- Escalas compatibles.
- Presupuesto global de rendimiento.

No afirmar que un objeto funciona físicamente dentro del juego si solamente se verificó en Blender.

## 21. Optimización para videojuegos

Separar el modelo artístico del modelo de colisión cuando corresponda.

Implementar progresivamente:

- Reducción de polígonos.
- Eliminación de geometría innecesaria.
- Consolidación de materiales.
- Simplificación de colisiones.
- Niveles de detalle.
- Reutilización de meshes.
- Instancing.
- Optimización de texturas.
- Aplicación correcta de modificadores.
- Limpieza de archivos.

Utilizar presupuestos configurables según categoría y plataforma.

No aplicar el mismo límite de triángulos a una piedra, un vehículo y un edificio.

No reducir automáticamente la calidad visual sin comparar el resultado.

## 22. Integración con Roblox Studio

Utilizar el MCP oficial de Roblox Studio cuando esté disponible.

Descubrir las herramientas reales expuestas por el servidor MCP.

No asumir nombres de herramientas sin verificar su existencia.

Utilizar las capacidades disponibles para:

- Inspeccionar escenas.
- Crear objetos nativos.
- Ejecutar Luau.
- Generar materiales.
- Generar meshes.
- Importar modelos.
- Configurar pivotes.
- Organizar modelos.
- Capturar imágenes.
- Ejecutar pruebas.
- Inspeccionar errores.

Para geometrías simples, utilizar Parts y otras instancias nativas cuando aporten ventajas.

Para geometrías complejas, exportar meshes desde Blender.

Para maquinaria y vehículos, mantener componentes móviles independientes.

Verificar la compatibilidad de materiales, escalas y geometrías.

Definir una convención explícita de conversión entre metros de Blender y studs de Roblox.

No inventar identificadores de assets.

No publicar modelos ni subir recursos permanentes a Roblox sin autorización.

Si una importación requiere intervención manual, documentar exactamente los pasos pendientes.

## 23. Exportadores

Implementar inicialmente:

- BLEND.
- GLB o glTF.
- FBX.
- PNG.
- Metadata JSON.

Agregar posteriormente:

- OBJ.
- Luau para objetos construibles mediante instancias nativas.
- Otros formatos cuando exista una necesidad real.

Cada exportador debe utilizar convenciones de orientación, unidades y jerarquías apropiadas.

Los materiales procedurales complejos deberán simplificarse o convertirse cuando el formato de destino no los soporte.

No asumir que exportar un modelo garantiza la conservación de todos sus materiales o comportamientos.

## 24. Formato de entrega de assets

Cada asset debe conservar:

```text
industrial-excavator/
├── asset.json
├── source.py
├── model.blend
├── exports/
│   ├── model.glb
│   └── model.fbx
├── renders/
│   ├── contact-sheet.png
│   └── thumbnail.png
├── validation.json
├── provenance.json
└── CHANGELOG.md
```

Los archivos adicionales dependerán del tipo de asset.

El archivo fuente debe permitir reconstruir o editar el objeto.

No conservar únicamente la malla final.

Registrar dependencias, versiones, semillas y componentes utilizados.

## 25. Biblioteca reutilizable

Crear una biblioteca local de:

- Modelos.
- Componentes.
- Generadores.
- Materiales.
- Texturas.
- Presets.
- Escenarios.
- Configuraciones de renderizado.

Cada recurso debe incluir metadata y etiquetas.

Permitir búsquedas por:

- Categoría.
- Función.
- Estilo.
- Dimensiones.
- Nombre.
- Compatibilidad.
- Proyecto.
- Estado de aprobación.

Comenzar con un índice JSON.

No utilizar bases de datos vectoriales durante la primera versión.

Agregar SQLite o búsqueda semántica únicamente cuando la cantidad de recursos lo justifique.

Reutilizar componentes aprobados antes de generar otros nuevos.

Registrar la licencia de cualquier recurso externo.

## 26. Sistema de aprendizaje operativo

El agente debe mejorar mediante acumulación de recursos reutilizables, no mediante entrenamiento de modelos.

Después de completar un asset:

- Identificar funciones reutilizables.
- Guardar componentes aprobados.
- Registrar errores relevantes.
- Documentar soluciones.
- Actualizar skills cuando exista conocimiento generalizable.
- Crear pruebas para defectos recurrentes.

No convertir cada error específico en una instrucción permanente.

Evitar que AGENTS.md y las skills crezcan indefinidamente.

Mantener conocimiento breve, verificable y organizado.

## 27. Optimización del consumo de tokens

Este requisito es prioritario.

Codex debe:

- Leer únicamente los archivos necesarios.
- Evitar cargar documentación completa innecesariamente.
- Utilizar funciones existentes.
- Reutilizar scripts aprobados.
- Consultar resúmenes de validación antes de logs extensos.
- Inspeccionar hojas de contacto compactas.
- Modificar archivos existentes en lugar de reescribirlos.
- Evitar generar vértices manualmente cuando Blender pueda calcularlos.
- Delegar operaciones repetitivas a algoritmos.
- Utilizar semillas para generar variantes.
- Aplicar correcciones localizadas.
- Evitar explicaciones redundantes durante la ejecución.

Establecer un máximo inicial de tres iteraciones automáticas por asset.

Si persisten defectos importantes, detener el ciclo de corrección, guardar el mejor resultado y reportar los problemas.

No ejecutar ciclos infinitos de refinamiento.

No cambiar automáticamente a modelos más costosos.

No utilizar APIs adicionales sin autorización.

## 28. CLI

Construir una herramienta sencilla de línea de comandos.

Interfaz objetivo:

```bash
python tools/studio.py doctor

python tools/studio.py new excavator \
  --project stone-tycoon

python tools/studio.py generate modular-frame \
  --project stone-tycoon \
  --generator structural-frame \
  --parameters '{"width":4,"depth":2}' \
  --seed 17

python tools/studio.py build excavator

python tools/studio.py render excavator

python tools/studio.py validate excavator

python tools/studio.py variants granite-rock \
  --count 20

python tools/studio.py export excavator \
  --target roblox

python tools/studio.py catalog --category vehicle
```

La CLI debe ejecutar operaciones deterministas.

No necesita llamar al LLM.

Codex será responsable de interpretar solicitudes, escribir programas y utilizar la CLI.
`generate` es un atajo opcional para símbolos registrados: conserva una llamada editable en `source.py`; no restringe el código libre ni el ensamblaje híbrido.

Los comandos deben devolver errores claros y resultados estructurados.

## 29. Pruebas comparativas

Crear un pequeño benchmark para evaluar si el sistema mejora realmente la generación con modelos económicos.

Comparar:

### Baseline A

Codex generando Blender Python directamente, sin biblioteca especializada.

### Baseline B

Codex utilizando skills, documentación y herramientas reutilizables.

### Baseline C

Codex utilizando ensamblaje, biblioteca, validadores y revisión iterativa.

Utilizar los mismos objetos, requisitos y modelo siempre que sea posible.

Registrar:

- Tiempo de generación.
- Número de iteraciones.
- Errores técnicos.
- Cumplimiento de dimensiones.
- Triángulos.
- Calidad visual evaluada.
- Funcionalidad.
- Reutilización de componentes.
- Consumo de tokens cuando esté disponible.
- Necesidad de intervención humana.

No inventar resultados de benchmark.

No utilizar puntuaciones estéticas como evidencia científica sin definir su metodología.

## 30. Assets de validación inicial

Utilizar Stone Tycoon para validar la arquitectura.

Generar inicialmente:

### Naturaleza

- Roca de caliza.
- Roca de granito.
- Cristal de amatista.
- Árbol estilizado.

### Herramientas

- Pico.
- Taladro.

### Vehículos

- Carretilla.
- Camioneta de carga.

### Maquinaria

- Cinta transportadora.
- Cortadora de piedra.
- Pulidora.
- Trituradora.

### Arquitectura

- Pared modular.
- Almacén industrial.
- Tienda de herramientas.

### Escenario

Una pequeña cantera con carretera, zona de extracción, centro de venta y parcela industrial.

Utilizar los modelos previamente generados para construir el escenario.

No generar cada objeto desde cero si existen componentes compatibles.

## 31. Fases de implementación

### Fase 1 — Núcleo

- Detectar Blender.
- Crear AGENTS.md.
- Crear skills esenciales.
- Ejecutar Blender Python.
- Generar una malla.
- Guardar un archivo BLEND.
- Renderizar vistas.
- Exportar GLB.
- Ejecutar validaciones básicas.

Validar con una roca, un pico y una máquina sencilla.

### Fase 2 — Modelado reutilizable

- Biblioteca de geometrías.
- Materiales.
- Perfiles artísticos.
- Generadores paramétricos.
- Scene Graph.
- Ensamblaje.
- Puntos de conexión.

Validar con una camioneta y una cinta transportadora.

### Fase 3 — Inspección y corrección

- Hojas de contacto.
- Reportes de validación.
- Correcciones localizadas.
- Versionado.
- Registro de componentes.

### Fase 4 — Roblox

- Exportación compatible.
- Integración MCP.
- Importación de prueba.
- Configuración de pivotes.
- Validación funcional.
- Capturas del entorno real.

### Fase 5 — Escenarios

- Terreno.
- Distribución procedural.
- Arquitectura modular.
- Composición de escenas.
- Reutilización de biblioteca.

### Fase 6 — Evaluación

- Ejecutar benchmark.
- Comparar alternativas.
- Identificar cuellos de botella.
- Reducir complejidad.
- Optimizar consumo de tokens.

### Fase 7 — Extensiones opcionales

Agregar generación neuronal, recuperación externa de assets, visor web o interfaz gráfica solamente cuando exista una necesidad demostrada.

## 32. Seguridad y estabilidad

Ejecutar scripts generados dentro de los permisos disponibles.

No modificar archivos fuera del proyecto sin autorización.

No deshabilitar mecanismos de seguridad.

No ejecutar código descargado sin inspección.

No introducir modelos externos con scripts desconocidos en Roblox.

No almacenar secretos en el repositorio.

No realizar compras.

No utilizar servicios de pago sin autorización.

No publicar contenido automáticamente.

Mantener logs y estados recuperables.

## 33. Criterios de aceptación

El proyecto se considera funcional cuando Codex puede recibir una descripción en lenguaje natural y:

1. Interpretar el objeto solicitado.
2. Seleccionar una estrategia adecuada.
3. Recuperar componentes existentes.
4. Crear o modificar código de generación.
5. Ejecutar Blender.
6. Producir un modelo tridimensional real.
7. Validar su geometría.
8. Generar renders.
9. Identificar defectos cuando pueda inspeccionarlos.
10. Realizar correcciones localizadas.
11. Exportar formatos compatibles.
12. Registrar el asset.
13. Reutilizar sus componentes posteriormente.

Cada resultado debe conservar su fuente editable.

Debe existir evidencia verificable de la generación y validación.

No considerar terminada una fase solamente porque existen archivos, interfaces o documentación.

## 34. Instrucciones finales para Codex

Comienza inspeccionando el entorno local.

Determina qué herramientas están instaladas y cuáles requieren configuración.

Crea el repositorio siguiendo esta especificación.

Mantén GOAL.md como objetivo general.

Mantén AGENTS.md como instrucciones operativas breves.

Mantén PROGRESS.md como registro verificable del avance.

Construye primero el núcleo mínimo funcional.

Ejecuta pruebas reales.

Genera assets reales.

Inspecciona sus resultados utilizando las capacidades disponibles.

Corrige los problemas antes de continuar.

No sobrediseñes la arquitectura.

No implementes servicios, interfaces o dependencias que no aporten valor directo.

No construyas una plataforma de inteligencia artificial independiente.

Tú, Codex, eres el agente.

Las herramientas que desarrolles deben permitirte actuar como un artista técnico 3D reutilizable en cualquier proyecto.

El objetivo es maximizar la calidad de los assets, minimizar el coste de generación y conservar su editabilidad, funcionalidad y consistencia artística.
