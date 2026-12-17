# Coliseo romano procedural

Escena de validación arquitectónica de `expansion.md`, con fuente editable en `source.py` y brief en `projects/geometry-v2-demo/designs/roman-colosseum.json`.

## Estructura

- Arena elíptica con piso de competición y una losa de cimentación de piedra de 1.2 m.
- **3,320 bloques asiento individuales** en 25 filas útiles, dos galerías y ocho escalinatas radiales.
- Fachada ovalada de tres niveles: 216 vanos arqueados, pilares, cornisas y ático.
- Muros continuos sobre las claves de los arcos que conectan los niveles; zócalo perimetral que apoya la arquería inferior.
- Hipogeo a cuatro metros bajo la arena: corredor principal con piso, un cruce con muros, doce cámaras laterales con puertas y dos escaleras de caracol que suben a la arena por aberturas en las losas.
- 16 braseros con llamas geométricas emisivas, 16 PointLights con perfil `flicker` y ocho emisores de chispas para Roblox.
- **19 mallas semánticas** bajo un único root editable.

## Validación

El test de integración reconstruye desde `source.py`, exige los asientos, pasillos, cimentación, muros de unión e hipogeo, verifica el presupuesto y los efectos, y reimporta GLB/FBX para comprobar las 17 mallas.

Renders automáticos en `renders/contact-sheet.png` y vistas heroicas en `renders/interior-arena-north.png`, `interior-arena-south.png`, `exterior-courtyard.png` y `hypogeum-cutaway.png`. La fachada exterior se debe revisar desde los renders tras la regeneración de esta iteración. El PNG estándar mira el Coliseo desde arriba y no enseña el hipogeo: para inspeccionar el subsuelo hace falta una vista de corte/cámara específica o verlo desde el modelo abierto.

Las plazas son bloques de piedra sin respaldos; todavía no hay avatares sentados ni prueba de locomoción dentro de Roblox Studio. El hipogeo es una propuesta visual/espacial y requiere validar accesos y colisiones en Studio antes de tratarlo como jugable.
