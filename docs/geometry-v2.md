# Geometría expresiva: primeras decisiones

`curves.tube` usa curvas nativas de Blender con radio por punto; `tube_mesh` evalúa la curva y la convierte en malla para los exportadores. La resolución transversal es aproximada porque Blender usa subdivisiones por cuadrante. `surfaces.loft` conecta secciones con igual número de puntos, sin tapas ni comprobación de autointersección. El llamador define el orden y la orientación de los perfiles.

La geometría de curvas y sus radios están documentados en el [manual de Blender](https://docs.blender.org/manual/en/5.0/modeling/curves/properties/geometry.html). Estas utilidades no resuelven aún interpolación entre perfiles diferentes, colisiones ni topología para deformación.

`surfaces.sweep` conecta un perfil 2D a lo largo de una polilínea, con escala por sección y marcos transportados. Se rechazan segmentos de longitud cero y giros de 180°, y no se detectan autointersecciones. El uso de marcos de rotación mínima en barridos se describe en [Balancing Rotation Minimizing Frames with Additional Objectives](https://giv.cpsc.ucalgary.ca/publication/j71/); esta implementación usa transporte discreto sencillo, no reproduce el método completo del artículo.

`morphology.EntityGraph` registra objetos Blender arbitrarios bajo un root semántico con IDs, rol y estrategia por componente. El agente mantiene libertad de `bpy`; no hay un vocabulario anatómico cerrado. Los enlaces de padre se resuelven con `parent_keep_world`; las restricciones persistentes siguen siendo responsabilidad de `assembly`.

El barrido acepta `subdivisions` para interpolar la trayectoria con Catmull-Rom y escala lineal entre puntos. La interpolación puede salirse de la envolvente de los puntos; se deben inspeccionar curvas cerradas o muy pronunciadas. `loft` rechaza caras completamente colapsadas, aunque no detecta todas las autointersecciones ni garantiza mallas válidas para deformación.

`assembly.connect_at_offset` posiciona un anclaje con un desplazamiento medido en el marco local de otro; conserva la orientación del componente. Es una operación puntual, no una restricción persistente ni un solver de conflictos.

El campo opcional `animation_check` del manifiesto activa en `validate` el muestreo de transformaciones mundiales. Acepta `objects`, `start`, `end`, `samples`, `position_tolerance`, `angle_tolerance`, `scale_tolerance`, `min_rotation`, `min_translation` y `require_closed`. Los umbrales mínimos se aplican a cada objeto; distancias están en unidades Blender y ángulos en radianes. No evalúa geometría deformada, velocidad del ciclo, colisiones ni animación importada en Roblox.

`organic.voxel_union` combina copias de mallas estáticas mediante vóxeles con un límite estimado de celdas; conserva las fuentes, pero descarta materiales, UV, pesos y shape keys. Utiliza las mallas base, no los modificadores evaluados. El [manual de Blender](https://docs.blender.org/manual/en/5.4/modeling/meshes/retopology.html) advierte que la topología voxel no es adecuada directamente para personajes deformables; se requiere retopología y rigging específicos.

Cada elemento de `parts` puede declarar `topology_validation` con `closed` y `max_components`; la validación exige esas condiciones solo para las mallas declaradas. Esto no detecta todas las autointersecciones ni garantiza topología apta para animación.

El manifiesto puede declarar `deformation_check` con `object`, `start`, `end`, `samples`, `tolerance`, `min_displacement` y `require_closed`. La comparación muestrea vértices evaluados en espacio local y exige conectividad y número de vértices constantes; limita el tamaño evaluado a 100 000 vértices. No detecta autointersecciones ni garantiza reproducción en otro motor.

Para exportar una toma conjunta de las animaciones de escena en GLB, establece `gltf_animation_mode: "SCENE"` en el manifiesto. El modo predeterminado `ACTIONS` conserva clips separados. La opción de escena muestrea un único clip y puede perder la separación de acciones. En el fantasma, el round-trip GLB en Blender conservó y reprodujo a la vez la flotación y la shape key; el FBX del perfil actual tiene horneado de animación desactivado. Esto no prueba la importación ni reproducción en Roblox. El [manual de glTF de Blender](https://docs.blender.org/manual/en/5.4/addons/scene_gltf2.html) describe los modos de exportación.

`python3 tools/glb_inspect.py ruta/model.glb` resume mallas, triángulos, morph targets y canales de animación sin abrir Blender. Es una inspección del contenedor; no prueba que un motor acepte o reproduzca esos datos. Para el fantasma, informa tres mallas y un clip `Scene` con canales `translation` y `weights`.

`lighting.neon_curve` crea una geometría tubular emisiva desde una polilínea y permite muestrear un máximo de ocho PointLights reales, además de la malla Neon. `roblox_effects` exporta perfiles de luces (evaluados por una sola llamada `Effects.update` del juego), SurfaceLight, y emisores Beam/Trail anclados. Estos tipos necesitan Roblox Studio para confirmar orientación y apariencia.

`glb_required_channels` permite declarar pares `{ "node": "nombre", "path": "translation|rotation|scale|weights" }`. La exportación falla si ningún clip contiene todos los canales declarados. Comprueba presencia y agrupación, no los valores ni reproducción real en Roblox.
