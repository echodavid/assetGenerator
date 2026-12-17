# Torre Eiffel procedural

Fuente editable y determinista de una Torre Eiffel estilizada completa en el proyecto `geometry-v2-demo`.

## Geometría

- Escala física de referencia 125 × 125 × 330 m; coordenadas Blender Z-up convertidas a studs Roblox según `unit_scale_m=0.28`.
- Cuatro patas curvas con cuatro cordones cada una y celosía diagonal en sus caras.
- Cruces de celosía entre las cuatro patas, con 4 portales basales parabólicos despejados.
- Cuatro plataformas anulares con barandales, dos bastidores guía de ascensor no funcionales y antena.
- Ocho mallas semánticas bajo `EiffelTowerRoot` para mantener el DataModel y la exportación compactos.

## Aceptación y límites

`python3 tools/studio.py quality eiffel-tower --project geometry-v2-demo` valida geometría, presupuesto y round-trip GLB/FBX. La prueba focal también lanza rayos en uniones seleccionadas entre pata, pedestal y plataformas. La estructura es un landmark de escena: los bastidores de elevador son visuales y todavía no se ha comprobado circulación, colisión ni apariencia final en Roblox Studio.
