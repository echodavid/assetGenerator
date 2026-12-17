# Monte Fuji y paisaje regional

Escena procedural regional de 40 × 40 km, con el Fujisan a escala física: la cumbre del volcán mide aproximadamente 3,776 m. Incluye perfil estratovolcánico, cráter con cuenco y rim, bandas de nieve y escoria, barrancos radiales, cono lateral Hoei, cinco lagos, bosque de coníferas/Aokigahara, cuatro rutas de ascenso, veinte refugios, santuarios y torii.

## Unión y topología

- La malla regional es un solo shell cerrado y conectado. Un fondo triangulado compacto cierra la carcasa sin gastar otro grid completo bajo la superficie.
- Un BVH de la malla final sitúa cada árbol, tramo de sendero, refugio, santuario y marcador de cumbre sobre la superficie real interpolada. Los caminos tienen volumen cerrado y se solapan ligeramente con el suelo.
- Los cinco lagos tienen orilla anular y superficie/fondo cerrados; el agua ocupa cuencas deprimidas bajo la superficie para evitar agujeros en el terreno.
- Los tejados a dos aguas se solapan con los muros; las puertas de refugio están abiertas; las bases se solapan con el terreno. Las piedras de la ruta del cráter comparten la pendiente local.
- La escena exporta diez mallas combinadas, con materiales separados y árbol raíz `MountFujiLandscapeRoot`.

## Presupuesto y verificación

Con Blender 5.2.2: 98,440 triángulos, 55,872 vértices, diez mallas, cero degenerados, cero warnings; dimensiones físicas validadas 40,000 × 40,000 × 3,785 m (los 3,776 m corresponden a la elevación de la montaña, sin contar el espesor de la base cerrada). La integración reconstruye el asset y comprueba terreno cerrado, cráter, cinco cuencas, contactos de ruta y de las veinte bases, límite Roblox, y round-trip GLB/FBX con escala/materiales.

`python3 render_mount_fuji_views.py` genera PNG de conjunto, cráter, refugio en sendero y orilla del Kawaguchiko para revisión cercana. La integración de modelo no sustituye una prueba de colisiones, rendimiento, navegación o importación real en Roblox Studio.
