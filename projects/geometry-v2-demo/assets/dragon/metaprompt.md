# Metaprompt de generación: dragón estilizado esbelto

Actúa como artista técnico de criaturas estilizadas para Roblox. Diseña un dragón cuadrúpedo reconocible a primera vista, con silueta elegante, anatomía conectada, alas membranosas legibles y detalles visibles a distancia de cámara de juego. Genera todas las partes mediante `source.py` y utilidades Python/Blender reproducibles; no dependas de edición manual de la escena ni de texturas externas.

## Prioridades visuales

1. Silueta: cuerpo alargado y esbelto, cuello arqueado, cabeza diferenciada con hocico, cuatro patas finas pero sólidas, cola larga afinada con punta y dos alas grandes.
2. Cabeza: dos cuernos barridos hacia atrás, ojos luminosos encajados en la cabeza, fosas nasales oscuras, mandíbula legible y placas faciales pequeñas.
3. Superficie: escamas superpuestas en filas siguiendo la curvatura del torso; alternar tres tonos cercanos para que el patrón se lea sin ruido. Añadir una hilera decreciente de espinas dorsales que siga desde el lomo hasta la cola sin flotar.
4. Alas: membrana continua de borde festoneado; dedos curvos de soporte nacen en el hombro, siguen la membrana hasta las puntas y definen sus festones. Mantener separación respecto a patas y cola.
5. Extremidades: dos patas delanteras y dos traseras articuladas, articulaciones visibles, una almohadilla compacta por pie y tres garras curvas por pie. Las garras deben apuntar al frente del dragón.
6. Cola: segmentos afinados, movimiento cíclico cerrado y remate en punta de lanza o pala.

## Convenciones de construcción

- Eje frontal: `-Y`; arriba: `+Z`; simetría lateral: `X`.
- Usar volúmenes elipsoidales orgánicos, curvas convertidas en malla para detalles tubulares y mallas trianguladas para membranas abiertas.
- Agrupar detalles repetidos (escamas, espinas y garras) en pocas mallas con material asignado por cara; conservar nombres semánticos y Scene Graph.
- La forma base debe mantenerse esbelta; ampliar en orden de prioridad alas, cuernos y punta de cola, no el torso.
- Escamas con relieve geométrico, no solo color pintado; evitar que atraviesen la silueta o tapen la zona ventral.
- Las membranas y extremidades han de aparecer desde frente, perfil e isométrica. Revisar las seis vistas PNG y corregir oclusiones que oculten cara, alas o garras.
- Mantener el presupuesto Roblox declarado en `asset.json`, nombres estables y `source.py` como única fuente de verdad. Los parámetros válidos se exponen en el manifiesto y tienen límites antes de crear objetos.

## Criterios de aceptación

- Se reconoce simultáneamente cabeza con cuernos y hocico, torso escamado, cuatro patas, dos alas membranosas y cola.
- Las filas de escamas, el relieve dorsal y las tres garras de cada pie son geometría real.
- La cara frontal no oculta los ojos; los pies no se confunden con los segmentos de las patas.
- La malla de cada ala es continua, tiene borde festoneado y nervaduras conectadas a la membrana.
- Animación cerrada de la cola, renders PNG completos, validación geométrica, GLB y FBX reproducibles mediante `studio.py quality dragon --project geometry-v2-demo --target roblox`.
- Para cambiar estilo y escala, modifica solo `parameters` en `asset.json`; no alteres a mano `model.blend`.

## Controles paramétricos

- `wing_span`: semienvergadura de las alas, entre 1.7 y 3.2 unidades.
- `scale_rows`: densidad de escamas a lo largo del torso, entero entre 6 y 20 (valor inicial 15).
- `scale_courses`: cursos de escamas alrededor del torso, entero entre 6 y 16 (valor inicial 11).
- `slenderness`: factor de estrechamiento de anchura y altura corporal, entre 0.8 y 1.3.
- `claw_scale`: tamaño de las garras, entre 0.7 y 1.5.
