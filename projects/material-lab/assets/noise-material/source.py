import bpy
from geometry import box, smart_uv_unwrap
from materials import procedural_noise_material
obj = box('unwrapped-cube', (2, 2, 2))
for layer in list(obj.data.uv_layers):
    obj.data.uv_layers.remove(layer)
marker = bpy.data.objects.new('selection-marker', None)
bpy.context.collection.objects.link(marker)
obj.select_set(False)
marker.select_set(True)
bpy.context.view_layer.objects.active = marker
uv = smart_uv_unwrap(obj, uv_name='PackedIslands', angle_limit_degrees=66,
                island_margin=0.03)
assert uv.name == 'PackedIslands' and obj.data.uv_layers.active == uv
assert marker.select_get() and bpy.context.view_layer.objects.active == marker
mat, image = procedural_noise_material('seeded-surface', seed=27,
    color_low='#123456', color_high='#E0A040', resolution=64, scale=4, octaves=3,
    roughness=0.55, metallic=0.1)
obj.data.materials.append(mat)
assert image.source == 'FILE' and image.packed_file is not None
assert len(obj.data.uv_layers) > 0
assert obj.data.uv_layers.active.name == 'PackedIslands'
assert mat['procedural_seed'] == 27
texture = mat.node_tree.nodes['seeded-surface_image']
shader = mat.node_tree.nodes['Principled BSDF']
assert any(link.from_node == texture and link.to_node == shader for link in mat.node_tree.links)
pixels = list(image.pixels)
assert max(pixels[0::4]) - min(pixels[0::4]) > 0.1
_, repeat = procedural_noise_material('repeat-check', seed=27,
    color_low='#123456', color_high='#E0A040', resolution=64, scale=4, octaves=3)
assert list(image.pixels) == list(repeat.pixels)
before = (len(bpy.data.materials), len(bpy.data.images))
for kwargs in ({'resolution': 8}, {'scale': 0}, {'octaves': 9}, {'color_low': 'blue'}):
    try:
        procedural_noise_material('invalid-noise', **kwargs)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid')
assert before == (len(bpy.data.materials), len(bpy.data.images))
