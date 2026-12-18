# Louvre — maqueta procedural de cinco niveles

Maqueta editable a escala métrica inspirada en el complejo del Louvre: alas palaciegas alrededor de Cour Napoléon, pirámides acristaladas, galerías esquemáticas en los niveles −2, −1, 0, 1 y 2, salas con marcos, vasijas, figuras humanas estáticas de 1.72 m con cámaras y circulación vertical conceptual.

## Referencias y alcance

La disposición general sigue el mapa oficial del museo de diciembre de 2026: tres alas (Sully, Richelieu y Denon), cinco niveles comunicados y Hall Napoléon/recepción bajo la pirámide en el nivel −2. La pirámide principal ahora usa 35 m de base y 21 m de alto, conforme a las dimensiones oficiales. Se añadió una pirámide invertida esquemática en la ruta subterránea occidental que representa el acceso Carrousel, no su planta exacta. Las habitaciones y rutas interiores son una interpretación procedural de la organización por niveles; no copian la planta real sala por sala.

Fuentes: [plano oficial del Louvre, diciembre de 2026](https://api-www.louvre.fr/sites/default/files/2026-12/Plan_%20Louvre%20_EN_%2012-2026.pdf); [datos oficiales de la pirámide](https://musee.louvre.fr/en/explore/the-palace/a-pyramid-for-a-symbol).

## Escala y validación

- Envolvente declarada: 260 × 190 × 71 m, incluida la extensión bajo rasante; el área y el detalle son simplificaciones para Roblox.
- Calidad Blender 5.2.2: `python3 tools/studio.py quality louvre --project geometry-v2-demo --target roblox --force-target` (build, validate, render y export: pass).
- `check_walkability.py` comprueba clearance de 3.2 m × 4 m y conectividad de la planta exterior/patio a paso de 2 m. Último resultado: pass, 5,497 celdas alcanzables, 93.2% del patio y todas las galerías exteriores muestreadas alcanzables.
- Esa prueba no valida todavía el navmesh entre cinco plantas, la rampa/escaleras en Roblox ni colisiones en Studio. Los visitantes son figuras de evidencia estáticas, no NPC con locomoción.
- Las luces de galería y materiales PBR precisan inspección dentro de Roblox Studio; los renders Blender no certifican reflejos en el motor.

## Evidencia

Las siete vistas reproducibles están en `renders/details/`; cámara y parámetros en `renders/details/views.json`. La hoja de cuatro vistas está en `evidence/louvre-20261218/louvre-vistas-estudio.png`. El corte del vestíbulo está etiquetado como esquemático porque no representa arquitectura subterránea exacta.

Para reproducir: primero ejecutar `quality` para regenerar `model.blend`, después abrir ese archivo en Blender y lanzar `check_walkability.py` o `render_details.py`.
