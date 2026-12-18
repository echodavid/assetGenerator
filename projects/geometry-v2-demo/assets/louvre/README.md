# Louvre — maqueta procedural de cinco niveles

Maqueta editable a escala métrica inspirada en el complejo del Louvre: alas palaciegas alrededor de Cour Napoléon, pirámides acristaladas, galerías procedurales de circulación y salas en los niveles −2, −1, 0, 1 y 2, salas con marcos, vasijas, figuras humanas estáticas de 1.72 m con cámaras y circulación vertical conceptual.

## Referencias y alcance

La disposición general sigue el mapa oficial del museo de diciembre de 2026: tres alas (Sully, Richelieu y Denon), cinco niveles comunicados y Hall Napoléon/recepción bajo la pirámide en el nivel −2. La pirámide principal ahora usa 35 m de base y 21 m de alto, conforme a las dimensiones oficiales. Se añadió una pirámide invertida esquemática en la ruta subterránea occidental que representa el acceso Carrousel, no su planta exacta. Las habitaciones y rutas interiores son una interpretación procedural de la organización por niveles; no copian la planta real sala por sala.

Fuentes: [plano oficial del Louvre, diciembre de 2026](https://api-www.louvre.fr/sites/default/files/2026-12/Plan_%20Louvre%20_EN_%2012-2026.pdf); [datos oficiales de la pirámide](https://musee.louvre.fr/en/explore/the-palace/a-pyramid-for-a-symbol).

## Escala y validación

- Envolvente declarada: 260 × 190 × 71 m, incluida la extensión bajo rasante; el área y el detalle son simplificaciones para Roblox.
- Calidad Blender 5.2.2: `python3 tools/studio.py quality louvre --project geometry-v2-demo --target roblox --force-target` (build, validate, render y export: pass).
- `check_walkability.py` exige suelo por raycast a la cota de cada nivel y comprueba clearance de radio 0.55 m y altura 1.9 m, a paso de 2 m, además de continuidad dentro de cada ala por separado en cinco niveles. Último resultado: pass; las galerías norte/sur llegan al 100% y las alas este/oeste superan 95% en sus muestreos.
- No certifica conexiones entre alas, recorridos por escaleras/elevadores ni colisiones/CharacterController de Roblox; esas pruebas requieren Studio. Los visitantes son figuras de evidencia estáticas, no NPC con locomoción.
- Las luces de galería y materiales PBR precisan inspección dentro de Roblox Studio; los renders Blender no certifican reflejos en el motor.

## Evidencia

Las siete vistas reproducibles están en `renders/details/`; cámara y parámetros en `renders/details/views.json`. La hoja de evidencia contiene seis vistas en `evidence/louvre-20261218/louvre-vistas-estudio.png`. El corte del vestíbulo es esquemático; la escena es un blockout procedural a escala aproximada, no una réplica arquitectónica verificable sala por sala. Los visitantes son utilería estática y las pinturas son composiciones geométricas de color, no reproducciones de obras reales.

Para reproducir: primero ejecutar `quality` para regenerar `model.blend`, después abrir ese archivo en Blender y lanzar `check_walkability.py` o `render_details.py`.

La lámina de evidencia se regeneró el 18 de diciembre de 2026; contiene vistas exteriores y un corte conceptual del interior, no una certificación visual de arquitectura terminada.

## Correcciones visuales recientes

- Se retiraron las pirámides pequeñas que estaban sobre las fuentes; quedan la pirámide principal y la invertida esquemática del acceso Carrousel.
- El eje del pórtico queda libre de árboles. Los visitantes de evidencia ahora apoyan los pies sobre la superficie de cada piso.
- Los túneles inferiores tienen techo a escala humana y las vistas aisladas muestran un solo nivel para que las losas no parezcan flotantes.
- Las obras ahora tienen marcos, lienzos y pigmentos diferenciados. La hoja `evidence/louvre-20261218/louvre-vistas-estudio.png` reúne vista general, pirámide, planta abierta del patio, pórtico, túnel y detalle de galería.

La comprobación Blender de caminabilidad vuelve a pasar en cinco cotas; la simulación de colisiones y subida de escaleras en Roblox Studio sigue pendiente.

## Revisión de defectos — 18 dic 2026

La inspección de los PNG regenerados encontró artefactos en la presentación interior que siguen abiertos: las tomas del túnel/pirámide invertida quedan bloqueadas por placas de piso; las galerías aisladas muestran figuras y obras diminutas al fondo y grandes superficies vacías; el render de sección exterior es un corte conceptual saturado de losas. Las iteraciones de cámara no corrigen la causa geométrica, así que estas vistas no deben usarse como evidencia de interior terminado. El chequeo de suelo por nivel sí pasa, pero solo demuestra cobertura muestreada y conectividad interna por ala. Pendiente: rehacer la disposición interior y su corte de render antes de volver a evaluar artefactos, habitación por habitación.
