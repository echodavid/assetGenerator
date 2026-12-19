"""Editable mine circulation blockout; metres, Z up, entrance at negative Y."""
import bpy
from assembly import append_scene_instances
from materials import palette_material
from roblox_effects import add_roblox_light, mark_roblox_neon


def material(name, color):
    value = bpy.data.materials.new(name)
    value.diffuse_color = (*color, 1)
    value.use_nodes = True
    value.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (*color, 1)
    return value


def box(name, location, size, mat):
    # The Roblox profile maps one source unit to 0.28 metres. Author the
    # layout in metres, then convert once to source units for the exporter.
    scale = 1 / METADATA['unit_scale_m']
    bpy.ops.mesh.primitive_cube_add(size=1, location=tuple(v * scale for v in location))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = tuple(v * scale for v in size)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    obj['surface_policy'] = 'solid'
    return obj

rock = palette_material('Faceted mine basalt', 'secondary', STYLE['palette'], roughness=0.94)
ground = palette_material('Mine path slate', 'light', STYLE['palette'], roughness=0.9)
wood = palette_material('Mine timber', 'wood', STYLE['palette'], roughness=0.88)
metal = palette_material('Mine iron', 'iron', STYLE['palette'], roughness=0.62, metallic=0.45)
ore = palette_material('Abyss crystal', 'ore', STYLE['palette'], roughness=0.28, metallic=0.18)
scene_assets = append_scene_instances(
    METADATA['scene_instances'], ASSET_DIR.parent, METADATA['unit_scale_m'])
# Continuous 4 m wide corridor leads into an 8 m wide chamber.
box('corridor_floor', (0, -5, -0.15), (4.8, 12, 0.3), ground)
box('chamber_floor', (0, 5, -0.15), (10, 8, 0.3), ground)
for side in (-1, 1):
    box('tunnel_wall_' + str(side), (side * 2.3, -4, 2), (0.4, 14, 4), rock)
    box('chamber_wall_' + str(side), (side * 4.8, 5, 2), (0.4, 8, 4), rock)
    box('chamber_front_' + str(side), (side * 3.55, 1.2, 2), (2.5, 0.4, 4), rock)
box('tunnel_roof', (0, -4, 4.15), (5, 14, 0.3), rock)
box('chamber_roof', (0, 5, 4.15), (10, 8, 0.3), rock)
box('chamber_end', (0, 8.8, 2), (10, 0.4, 4), rock)


# Functional entry gate: fixed frame, separate leaf and a vertical hinge Empty.
gate_y = -10.72
frame = [box('gate_frame_left', (-0.82, gate_y, 1.1), (0.16, 0.22, 2.2), wood),
         box('gate_frame_right', (0.82, gate_y, 1.1), (0.16, 0.22, 2.2), wood),
         box('gate_frame_header', (0, gate_y, 2.12), (1.8, 0.22, 0.16), wood)]
bpy.ops.object.select_all(action='DESELECT')
for obj in frame:
    obj.select_set(True)
bpy.context.view_layer.objects.active = frame[0]
bpy.ops.object.join()
frame = bpy.context.object
frame.name = 'mine_gate_frame'
leaf = box('mine_gate_leaf', (0, gate_y + 0.08, 1.02), (1.42, 0.10, 2.0), rock)
hinge = bpy.data.objects.new('mine_gate_hinge', None)
bpy.context.collection.objects.link(hinge)
hinge.location = (-0.72 / METADATA['unit_scale_m'],
                  (gate_y + 0.08) / METADATA['unit_scale_m'],
                  1.02 / METADATA['unit_scale_m'])
bpy.context.view_layer.update()
leaf_world = leaf.matrix_world.copy()
leaf.parent = hinge
leaf.matrix_world = leaf_world

# Reused modular assets are placed by the JSON scene plan above.
bench_root, bench_parts = scene_assets['maintenance_bench']
pick_root, pick_parts = scene_assets['wall_pickaxe']
biped_root, biped_parts = scene_assets['player_biped']
biped_root['source_approval'] = 'local_fixture'
# Dress the scale actor with the project's wood/iron/stone palette.
for actor_part in biped_parts:
    if actor_part.type != 'MESH':
        continue
    label = actor_part.name.lower()
    tone = 'wood' if any(word in label for word in ('leg', 'arm', 'hand')) else 'secondary'
    actor_part.data.materials.clear()
    actor_part.data.materials.append(palette_material('Miner ' + tone, tone,
        STYLE['palette'], roughness=0.8, metallic=0.05))
# Small embedded basalt plates break the box silhouette without obstructing circulation.
for side in (-1, 1):
    inner = side * 2.08
    for i, (y, z, width, height, color_key) in enumerate((
        (-8.5, 2.5, 0.9, 0.65, 'primary'), (-3.8, 1.15, 1.1, 0.55, 'dark'),
        (2.8, 2.7, 1.25, 0.8, 'primary'), (6.4, 1.0, 0.85, 0.6, 'dark'))):
        facet = box('basalt_facet_%d_%d' % (side, i),
                    (inner, y, z), (0.16, width, height),
                    palette_material('Basalt facet ' + color_key, color_key,
                                     STYLE['palette'], roughness=0.96))
        facet.rotation_euler[0] = (i % 2 - 0.5) * 0.12

for rail_x in (-3.69, -2.51):
    box('ore_rail_' + ('left' if rail_x < -3.1 else 'right'),
        (rail_x, 5.1, 0.08), (0.11, 3.7, 0.16), metal)

# Two local ceiling fixtures keep the main tunnel illuminated in Roblox; the
# reusable cage lantern remains a separate instance in the scene plan.
cart_scale = 1 / METADATA['unit_scale_m']
for index, y in enumerate((-7.0, -1.5)):
    host = box('amber_lantern_host_%02d' % index,
               (0, y, 3.72), (0.34, 0.44, 0.18), metal)
    add_roblox_light(host, 'mine-lantern-%02d' % index, kind='point',
                     color='#DFA55B', brightness=1.6, range_studs=17.0,
                     shadows=True, location=(0, 0, -0.15 * cart_scale))
