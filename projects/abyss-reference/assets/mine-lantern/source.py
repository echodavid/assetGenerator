"""Compact cage lantern with separate Roblox host, warm emissive lens and real Light."""
import bpy
import json
from geometry import box
from materials import palette_material
from roblox_effects import add_roblox_light, mark_roblox_neon

unit = 1 / METADATA['unit_scale_m']
iron = MATERIALS['Mine lantern iron']
amber = bpy.data.materials.new('Lantern amber lens temporary')
amber.diffuse_color = (0.72, 0.32, 0.055, 1.0)
amber.use_nodes = True
amber.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (0.72, 0.32, 0.055, 1.0)
root = bpy.data.objects.new('mine_lantern_root', None)
bpy.context.collection.objects.link(root)
parts = []
def piece(name, dims, loc, mat):
    obj = box(name, dims, location=loc)
    obj.data.materials.append(mat)
    obj.parent = root
    parts.append(obj)
    return obj
# The envelope is 0.50 × 0.32 × 0.55 m after target-profile unit conversion.
host = piece('lantern_housing', (1.78, 1.12, 0.18), (0, 0, 0.88), iron)
piece('lantern_bottom_cap', (1.55, 0.98, 0.16), (0, 0, -0.88), iron)
for x in (-0.76, 0.76):
    piece('lantern_cage_rail_' + str(x), (0.12, 0.12, 1.58),
          (x, -0.20, 0), iron)
lens = piece('lantern_lens', (1.25, 0.16, 1.38), (0, -0.08, 0), amber)
mark_roblox_neon(lens, color='#DFA55B', off_color='#293438')
add_roblox_light(host, 'mine-amber-lantern', kind='point',
                 location=(0, 0, 0), color='#DFA55B', brightness=2.4,
                 range_studs=17, shadows=True)
rows=[{'id':root.name,'role':'root'}]
for obj in parts:
    rows.append({'id':obj.name,'parent':root.name,'role':'structural_component'})
bpy.context.scene['asset_generated_parts']=json.dumps(rows)
