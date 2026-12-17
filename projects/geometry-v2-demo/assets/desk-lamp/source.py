"""Lámpara de escritorio con pantalla de revolución y luz Roblox."""
import bpy
from geometry import cylinder, sphere
from curves import tube_mesh
from surfaces import revolve
from roblox_effects import add_roblox_light

metal = bpy.data.materials.new('painted_metal')
metal.diffuse_color = (0.055, 0.18, 0.22, 1)
metal.use_nodes = True
metal.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = metal.diffuse_color
warm = bpy.data.materials.new('bulb')
warm.diffuse_color = (1, 0.75, 0.35, 1)
warm.use_nodes = True
shader = warm.node_tree.nodes['Principled BSDF']
shader.inputs['Base Color'].default_value = warm.diffuse_color
shader.inputs['Emission Color'].default_value = warm.diffuse_color
shader.inputs['Emission Strength'].default_value = 1.5
base = cylinder('base', radius=0.55, depth=0.12, location=(0, 0, 0.06))
base.data.materials.append(metal)
arm = tube_mesh('arm', [(0,0,0.12), (0,0,0.85), (0.35,0,1.5), (0.8,0,1.65)], [0.055]*4)
arm.data.materials.append(metal)
shade = revolve('shade', [(0.45,0), (0.36,0.25), (0.12,0.4)], segments=32, cap_end=True)
shade.location = (0.8, 0, 1.35)
shade.data.materials.append(metal)
bulb = sphere('bulb', radius=0.16, location=(0.8, 0, 1.36))
bulb.data.materials.append(warm)
add_roblox_light(bulb, 'desk_light', location=(0,0,-0.12), brightness=1.5, range_studs=12)
