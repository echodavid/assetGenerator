"""Editable mine circulation blockout; metres, Z up, entrance at negative Y."""
import bpy
from assembly import append_scene_instances, build_scene_blocks
from materials import palette_material
from roblox_effects import add_roblox_light


rock = palette_material('Faceted mine basalt', 'secondary', STYLE['palette'], roughness=0.94)
ground = palette_material('Mine path slate', 'light', STYLE['palette'], roughness=0.9)
wood = palette_material('Mine timber', 'wood', STYLE['palette'], roughness=0.88)
metal = palette_material('Mine iron', 'iron', STYLE['palette'], roughness=0.62, metallic=0.45)
scene_assets = append_scene_instances(
    METADATA['scene_instances'], ASSET_DIR.parent, METADATA['unit_scale_m'])
block_materials = {
    'secondary': rock, 'light': ground, 'wood': wood, 'iron': metal,
    'rock_mid': palette_material('Basalt rock mid', 'rock_mid', STYLE['palette'], roughness=0.96),
    'rock_shadow': palette_material('Basalt rock shadow', 'rock_shadow', STYLE['palette'], roughness=0.97),
    'rock_highlight': palette_material('Basalt rock highlight', 'rock_highlight', STYLE['palette'], roughness=0.94),
    'charcoal': palette_material('Basalt charcoal face', 'charcoal', STYLE['palette'], roughness=0.97),
    'primary': palette_material('Basalt primary facet', 'primary', STYLE['palette'], roughness=0.96),
    'dark': palette_material('Basalt dark facet', 'dark', STYLE['palette'], roughness=0.96),
}
scene_block_objects = build_scene_blocks(
    METADATA['scene_blocks'], block_materials, METADATA['unit_scale_m'],
    max_triangles_per_mesh=METADATA.get('target_profile_values', {}).get(
        'max_triangles_per_mesh', 20000))


# Functional entry gate: fixed frame, separate leaf and a vertical hinge Empty.
gate_y = -10.72
frame = [scene_block_objects[name] for name in
         ('gate_frame_left', 'gate_frame_right', 'gate_frame_header')]
bpy.ops.object.select_all(action='DESELECT')
for obj in frame:
    obj.select_set(True)
bpy.context.view_layer.objects.active = frame[0]
bpy.ops.object.join()
frame = bpy.context.object
frame.name = 'mine_gate_frame'
leaf = scene_block_objects['mine_gate_leaf']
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

# The two local ceiling hosts are scene_blocks; attach runtime lights by stable ID.
cart_scale = 1 / METADATA['unit_scale_m']
for index in range(2):
    host = scene_block_objects['amber_lantern_host_%02d' % index]
    add_roblox_light(host, 'mine-lantern-%02d' % index, kind='point',
                     color='#DFA55B', brightness=1.6, range_studs=17.0,
                     shadows=True, location=(0, 0, -0.15 * cart_scale))
