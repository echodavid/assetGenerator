# Machu Picchu sobre montaña andina

Fuente procedural editable para `geometry-v2-demo`, con cumbres, ciudadela, andenes, escaleras y monumento de cumbre.

## Geometría y unión

- Terreno de 240 × 190 m con dos cumbres; una sola malla cerrada con paredes de borde y cara inferior.
- Cuatro terrazas macizas encajadas y solapadas; la montaña mantiene una meseta de apoyo bajo toda la terraza inferior.
- Tres vuelos con treinta peldaños solapados conectan las cuatro alturas.
- Doce casas con cimientos, puertas abiertas y techos a dos aguas; un templo semicircular ocupa la plaza.
- El monumento de cumbre usa ray-casting del terreno para colocarse sobre su superficie.

La integración verifica bordes cerrados del terreno, solape entre terrazas, escaleras y plataformas, cimientos de casas, monumento y round-trip GLB/FBX. La escena se conserva como landmark: no se ha verificado locomoción, colisiones ni recorrido en Roblox Studio.
