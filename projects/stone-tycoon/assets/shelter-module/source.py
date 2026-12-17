"""Módulo industrial modular para depósitos y áreas de maquinaria."""
import bpy
from geometry import box, material
from generators import structural_frame
from assembly import anchor

# Acabados del perfil visual de Stone Tycoon.
yellow = material('Safety Yellow', (1.0, 0.47, 0.035, 1.0), roughness=0.68)
charcoal = material('Roof Charcoal', (0.075, 0.095, 0.12, 1.0), roughness=0.78)
steel = material('Footing Steel', (0.19, 0.24, 0.29, 1.0), roughness=0.58, metallic=0.35)

root, frame = structural_frame(
    'shelter_root', width=4.0, depth=2.0, height=3.0,
    bays=2, levels=1, thickness=0.14, material=yellow)

# Placas de apoyo bajo cada columna; separadas para facilitar recolocación.
footings = []
for side in range(2):
    y = (-1 if side == 0 else 1) * 0.93
    for col in range(3):
        x = -1.93 + col * 1.93
        plate = box('footing_{}_{}'.format(side, col), (0.42, 0.42, 0.12),
                    location=(x, y, 0.06), bevel=0.025)
        plate.data.materials.append(steel)
        plate.parent = root
        footings.append(plate)

# Cubierta en dos módulos reemplazables, con voladizo de seguridad.
roof = []
for index in range(2):
    x = -0.96 + index * 1.92
    panel = box('roof_panel_{}'.format(index), (2.02, 2.18, 0.10),
                location=(x, 0, 3.05), bevel=0.035)
    panel.data.materials.append(charcoal)
    panel.parent = root
    roof.append(panel)

# Conexiones de escena para colocar el módulo en una línea de edificios.
anchor(root, 'connection_front', (0, -1.0, 0))
anchor(root, 'connection_back', (0, 1.0, 0))
anchor(root, 'connection_left', (-2.0, 0, 0))
anchor(root, 'connection_right', (2.0, 0, 0))
