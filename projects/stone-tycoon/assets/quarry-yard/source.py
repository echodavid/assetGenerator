"""Escena de muestra: compone assets del proyecto sin reconstruir sus mallas."""
import os
import bpy
from assembly import append_blend_asset
from geometry import box
from materials import palette_material

scene_root = bpy.data.objects.new('quarry-yard', None)
bpy.context.collection.objects.link(scene_root)
scene_root['layout'] = 'extraction loading bay, road junction, sales kiosk, office, and boundary planting'

ground_material = palette_material(
    'Quarry yard ground', 'stone_gray', STYLE['palette'], roughness=0.92)
ground = box('yard_ground', (45, 32, 0.3), location=(3.75, -1, -0.4))
ground.data.materials.append(ground_material)
ground.parent = scene_root

def reuse(asset_id, instance_name, location, rotation=(0, 0, 0), scale=1.0):
    path = os.path.join(ASSET_DIR, '..', asset_id, 'model.blend')
    root, objects = append_blend_asset(instance_name, path, location=location,
                                       rotation=rotation, scale=scale)
    root.parent = scene_root
    root['source_asset'] = asset_id
    return root

# The road's start cross-section is at (0, 0); the junction's +X mouth ends
# there with matching width and elevation, as verified by the generator tests.
road = reuse('quarry-road', 'yard_road', (0, 0, 0))
crossing = reuse('quarry-crossing', 'yard_crossing', (-4, 0, 0))
office = reuse('yard-office', 'yard_office', (10, -11, -0.25))
cart = reuse('rolling-platform', 'yard_cart', (15, -11, -0.25))
tree = reuse('pine-tree', 'yard_tree', (21, 11, -0.25))

# Zona de carga/extracción: plataforma de servicio con límites de seguridad
# y una cinta reutilizada que entrega material hacia el cruce central.
yard_safety = palette_material(
    'Quarry yard safety yellow', 'industrial_yellow', STYLE['palette'], roughness=0.62)
yard_apron_material = palette_material(
    'Quarry extraction apron', 'charcoal', STYLE['palette'], roughness=0.9)
extraction_pad = box('yard_extraction_pad', (15, 10, 0.2),
                     location=(-9, 6, -0.1))
extraction_pad.data.materials.append(yard_apron_material)
extraction_pad.parent = scene_root
for side, x in (('left', -16.35), ('right', -1.65)):
    stripe = box('yard_extraction_limit_' + side, (0.12, 9.6, 0.025),
                 location=(x, 6, 0.0125))
    stripe.data.materials.append(yard_safety)
    stripe.parent = scene_root
for side, y in (('front', 1.15), ('rear', 10.85)):
    stripe = box('yard_extraction_limit_' + side, (14.8, 0.12, 0.025),
                 location=(-9, y, 0.0125))
    stripe.data.materials.append(yard_safety)
    stripe.parent = scene_root
conveyor = reuse('quarry-conveyor', 'yard_extraction_conveyor',
                 (-9, 6, 0.02), rotation=(0, 0, -1.57079632679))
cabinet = reuse('tool-cabinet', 'yard_control_cabinet',
                (-3.0, 5.8, 0.0), scale=1.5)

# Punto de venta cubierto con mostrador y rótulo orientado al acceso -Y.
sales_shelter = reuse('shelter-module', 'yard_sales_shelter',
                      (15.5, -6.0, 0.0), scale=1.35)
counter_material = palette_material(
    'Quarry sales counter', 'cream', STYLE['palette'], roughness=0.76)
sales_counter = box('yard_sales_counter', (2.8, 0.8, 0.9),
                    location=(15.5, -6.45, 0.45), bevel=0.04)
sales_counter.data.materials.append(counter_material)
sales_counter.parent = scene_root
sign_material = palette_material(
    'Quarry sales sign', 'industrial_yellow', STYLE['palette'], roughness=0.68)
sign_board = box('yard_sales_sign_board', (3.4, 0.16, 0.72),
                 location=(15.5, -7.52, 4.5), bevel=0.04)
sign_board.data.materials.append(sign_material)
sign_board.parent = scene_root
sign_text_material = palette_material(
    'Quarry sales sign lettering', 'charcoal', STYLE['palette'], roughness=0.7)
bpy.ops.object.text_add(location=(15.5, -7.615, 4.5), rotation=(1.57079632679, 0, 0))
sign_text = bpy.context.object
sign_text.name = 'yard_sales_sign_text'
sign_text.data.body = 'VENTAS'
sign_text.data.align_x = 'CENTER'
sign_text.data.align_y = 'CENTER'
sign_text.data.size = 0.48
sign_text.data.extrude = 0.008
bpy.ops.object.convert(target='MESH')
sign_text = bpy.context.object
sign_text.name = 'yard_sales_sign_text'
sign_text.data.materials.append(sign_text_material)
sign_text.parent = scene_root

bpy.context.view_layer.update()
