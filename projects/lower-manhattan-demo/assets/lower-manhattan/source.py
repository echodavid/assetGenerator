"""Procedural historical Lower Manhattan blockout, including original WTC towers."""
import math
import bpy
import bmesh

from assembly import parent_keep_world
from materials import palette_material


STUD_M = 0.28
TO_STUD = 1.0 / STUD_M
SEED = int(SEED)
PALETTE = STYLE['palette']
P = PARAMETERS


def mat(name, key, roughness=0.82, metallic=0.0):
    return palette_material(name, key, PALETTE, roughness=roughness, metallic=metallic)


M = {
    'land': mat('district_land', 'land'),
    'island_side': mat('island_cut_stone', 'concrete'),
    'water': mat('harbor_water', 'water', 0.46, 0.08),
    'road': mat('asphalt', 'road'),
    'sidewalk': mat('sidewalk_stone', 'concrete'),
    'marking': mat('street_marking', 'marking'),
    'plaza': mat('world_trade_center_plaza', 'concrete'),
    'park': mat('battery_park_green', 'park'),
    'tower_wall': mat('twin_towers_aluminum', 'tower', 0.54, 0.12),
    'tower_window': mat('twin_towers_blue_glass', 'tower_glass', 0.38, 0.16),
    'tower_window_light': mat('tower_reflected_sky', 'water_light', 0.42, 0.08),
    'brick': mat('city_brick', 'brick'),
    'limestone': mat('city_limestone', 'limestone'),
    'glass': mat('city_blue_glass', 'glass', 0.42, 0.08),
    'window': mat('city_windows', 'window', 0.38, 0.05),
    'window_light': mat('city_lit_windows', 'warm_window', 0.48, 0.0),
    'roof': mat('rooftop_plant', 'roof'),
    'tree_trunk': mat('park_tree_trunk', 'brick'),
    'tree_leaf': mat('park_tree_canopy', 'park'),
    'pier': mat('pier_timber', 'limestone'),
    'bridge': mat('bridge_steel', 'tower'),
}

ROOT = bpy.data.objects.new('lower-manhattan', None)
bpy.context.collection.objects.link(ROOT)
ROOT['scene_role'] = 'root'
ROOT['district'] = 'Lower Manhattan, New York City'
ROOT['historical_reading'] = 'original World Trade Center era; no destruction depiction'
ROOT['seed'] = SEED
ROOT['building_count'] = 34
ROOT['twin_tower_count'] = 2
ROOT['unit_scale_m'] = STUD_M


class MeshBuilder:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.material_ids = []

    def v(self, point):
        index = len(self.vertices)
        self.vertices.append(tuple(float(value) for value in point))
        return index

    def face(self, points, material_id=0):
        self.faces.append(tuple(self.v(point) for point in points))
        self.material_ids.append(material_id)

    def box(self, center, size, material_id=0):
        x, y, z = center
        sx, sy, sz = (value / 2 for value in size)
        pts = [(x-sx,y-sy,z-sz),(x+sx,y-sy,z-sz),(x+sx,y+sy,z-sz),(x-sx,y+sy,z-sz),
               (x-sx,y-sy,z+sz),(x+sx,y-sy,z+sz),(x+sx,y+sy,z+sz),(x-sx,y+sy,z+sz)]
        ids = [self.v(point) for point in pts]
        for face in ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
            self.faces.append(tuple(ids[index] for index in face))
            self.material_ids.append(material_id)

    def quad(self, a, b, c, d, material_id=0):
        self.face((a,b,c,d), material_id)

    def cone(self, center, radius, height, material_id=0, sides=7):
        cx, cy, cz = center
        bottom, top = [], []
        for index in range(sides):
            angle = 2 * math.pi * index / sides
            bottom.append((cx + math.cos(angle)*radius, cy + math.sin(angle)*radius, cz))
            top.append((cx + math.cos(angle)*radius*0.08, cy + math.sin(angle)*radius*0.08, cz + height))
        self.face(tuple(reversed(bottom)), material_id)
        self.face(tuple(top), material_id)
        for index in range(sides):
            nxt = (index + 1) % sides
            self.quad(bottom[index], bottom[nxt], top[nxt], top[index], material_id)


def make_object(name, builder, materials, location_m=(0, 0, 0), parent=ROOT):
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata([tuple(value * TO_STUD for value in point) for point in builder.vertices], [], builder.faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for material in materials:
        mesh.materials.append(material)
    for polygon, material_id in zip(mesh.polygons, builder.material_ids):
        polygon.material_index = material_id
    bm=bmesh.new(); bm.from_mesh(mesh)
    if bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh); bm.free(); mesh.update()
    obj.location = tuple(value * TO_STUD for value in location_m)
    if parent:
        parent_keep_world(obj, parent)
    return obj


# Harbor surface and the chamfered Manhattan land slab.
water = MeshBuilder()
water.box((0, 0, -5.12), (1900, 1600, 0.24), 0)
water_obj = make_object('hudson_and_east_river', water, [M['water']])
water_obj['scene_role'] = 'waterfront'

land_builder = MeshBuilder()
outline = [(-730,-650),(730,-650),(750,-630),(750,630),(730,650),(-730,650),(-750,630),(-750,-630)]
for index, point in enumerate(outline):
    nxt = outline[(index+1) % len(outline)]
    land_builder.face(((0,0,0),(point[0],point[1],0),(nxt[0],nxt[1],0)),0)
for index, point in enumerate(outline):
    nxt = outline[(index+1) % len(outline)]
    land_builder.quad((point[0],point[1],0),(nxt[0],nxt[1],0),(nxt[0],nxt[1],-5),(point[0],point[1],-5),1)
for index, point in enumerate(reversed(outline)):
    outline_list = list(reversed(outline))
    nxt = outline_list[(index+1) % len(outline_list)]
    land_builder.face(((0,0,-5),(point[0],point[1],-5),(nxt[0],nxt[1],-5)),1)
land = make_object('manhattan_island', land_builder, [M['land'], M['island_side']])
land['scene_role'] = 'ground'
land['surface_dimensions_m'] = [1500,1300]

# Streets preserve a recognizable island grid, with a wide open WTC plaza.
roads = MeshBuilder()
road_x = [-700,-510,-320,-175,175,320,510,700]
road_y = [-600,-410,-220,220,410,600]
for x in road_x:
    roads.box((x,0,0.07),(16,1280,0.12),0)
for y in road_y:
    roads.box((0,y,0.07),(1480,16,0.12),0)
road_obj = make_object('street_grid', roads, [M['road']])
road_obj['scene_role'] = 'roads'

sidewalks = MeshBuilder()
for x in road_x:
    for side in (-1,1):
        sidewalks.box((x + side*11,0,0.09),(4,1280,0.15),0)
for y in road_y:
    for side in (-1,1):
        sidewalks.box((0,y + side*11,0.09),(1480,4,0.15),0)
sidewalk_obj = make_object('continuous_sidewalks', sidewalks, [M['sidewalk']])
sidewalk_obj['scene_role'] = 'circulation'

marks = MeshBuilder()
for x in road_x:
    for y in range(-570,571,80):
        marks.box((x, y, 0.16),(0.65,13,0.04),0)
for y in road_y:
    for x in range(-660,661,80):
        marks.box((x, y, 0.16),(13,0.65,0.04),0)
mark_obj = make_object('lane_markings', marks, [M['marking']])
mark_obj['scene_role'] = 'road_detail'

plaza_builder = MeshBuilder()
plaza_builder.box((0,0,0.11),(270,390,0.18),0)
# A low raised terrace and two simple fountains make the WTC campus read clearly.
plaza_builder.box((0,0,0.24),(182,146,0.16),0)
plaza_builder.box((0,-104,0.29),(38,21,0.18),1)
plaza_builder.box((0,104,0.29),(38,21,0.18),1)
plaza = make_object('world_trade_center_plaza', plaza_builder, [M['plaza'],M['water']])
plaza['scene_role'] = 'public_space'

# The two original towers sit as independent, named buildings within the plaza.
def tower_builder(name, width, depth, roof_height, stories, antenna=False):
    builder = MeshBuilder()
    builder.box((0,0,roof_height/2),(width,depth,roof_height),0)
    floor_step = roof_height / stories
    window_h = floor_step * 0.56
    columns = 6
    for side in ('front','back','left','right'):
        horizontal = width if side in ('front','back') else depth
        columns = 7 if width >= 60 else 6
        cell = horizontal / columns
        for row in range(stories):
            z = (row + 0.5) * floor_step
            for column in range(columns):
                center = -horizontal/2 + (column + 0.5)*cell
                win_width = cell * 0.56
                if side == 'front':
                    points = [(center-win_width/2,-depth/2-0.025,z-window_h/2),(center+win_width/2,-depth/2-0.025,z-window_h/2),(center+win_width/2,-depth/2-0.025,z+window_h/2),(center-win_width/2,-depth/2-0.025,z+window_h/2)]
                elif side == 'back':
                    points = [(center+win_width/2,depth/2+0.025,z-window_h/2),(center-win_width/2,depth/2+0.025,z-window_h/2),(center-win_width/2,depth/2+0.025,z+window_h/2),(center+win_width/2,depth/2+0.025,z+window_h/2)]
                elif side == 'right':
                    points = [(width/2+0.025,center-win_width/2,z-window_h/2),(width/2+0.025,center+win_width/2,z-window_h/2),(width/2+0.025,center+win_width/2,z+window_h/2),(width/2+0.025,center-win_width/2,z+window_h/2)]
                else:
                    points = [(-width/2-0.025,center+win_width/2,z-window_h/2),(-width/2-0.025,center-win_width/2,z-window_h/2),(-width/2-0.025,center-win_width/2,z+window_h/2),(-width/2-0.025,center+win_width/2,z+window_h/2)]
                material_id = 1 if (row + column*3) % 11 else 2
                builder.face(points,material_id)
    if antenna:
        builder.box((0,0,roof_height + 54.5),(1.8,1.8,109),3)
    else:
        # Simple rooftop mechanical penthouse, kept below the stated 415 m roof.
        builder.box((0,0,roof_height-4),(width*0.45,depth*0.45,8),0)
    return builder


north = make_object('north_tower_1_world_trade_center', tower_builder('north',63,63,417,110,True),
                    [M['tower_wall'],M['tower_window'],M['tower_window_light'],M['bridge']],(-48,0,0))
north['scene_role'] = 'twin_tower'
north['historical_roof_height_m'] = 417
north['floor_count'] = 110
north['antenna_tip_m'] = 526
south = make_object('south_tower_2_world_trade_center', tower_builder('south',63,63,415,110,False),
                    [M['tower_wall'],M['tower_window'],M['tower_window_light'],M['bridge']],(48,0,0))
south['scene_role'] = 'twin_tower'
south['historical_roof_height_m'] = 415
south['floor_count'] = 110

# Thirty-two surrounding office and financial buildings fill the grid blocks.
# The outer rows step down toward the harbor and Battery Park.
outer_xy = [-605,-415,-225,225,415,605]
outer_y = [-505,-315,-125,125,315,505]
perimeter_heights = [70,110,145,90,125,75,120,95,160,85,130,175,95,80,140,115,
                     150,90,125,105,165,100,135,80,115,145,75,130]
city_positions = [(x,y) for y in outer_y for x in outer_xy]
# Omit the four lots bordering the central plaza; the two WTC towers anchor that campus.
city_positions = [(x,y) for x,y in city_positions if not (abs(x)==225 and abs(y)==125)]
assert len(city_positions) == 32

building_objects = []
for index,(x,y) in enumerate(city_positions):
    ring = max(abs(x),abs(y))
    base_height = perimeter_heights[index % len(perimeter_heights)]
    if ring <= 225:
        height = 150 + (index*37 % 91)
    elif ring <= 415:
        height = 95 + (index*29 % 101)
    else:
        height = base_height
    width = 86 + (index*17 % 31)
    depth = 72 + (index*23 % 33)
    floors = max(8, round(height/9.0))
    builder = MeshBuilder()
    builder.box((0,0,height/2),(width,depth,height),0)
    floor_step = height/floors
    window_height = floor_step*0.58
    for side in ('front','back','left','right'):
        length = width if side in ('front','back') else depth
        columns = max(4,min(6,int(length/16)))
        cell = length/columns
        for row in range(floors):
            z = (row+0.5)*floor_step
            for column in range(columns):
                center = -length/2 + (column+0.5)*cell
                win_w = cell*0.63
                if side == 'front':
                    points=[(center-win_w/2,-depth/2-0.02,z-window_height/2),(center+win_w/2,-depth/2-0.02,z-window_height/2),(center+win_w/2,-depth/2-0.02,z+window_height/2),(center-win_w/2,-depth/2-0.02,z+window_height/2)]
                elif side == 'back':
                    points=[(center+win_w/2,depth/2+0.02,z-window_height/2),(center-win_w/2,depth/2+0.02,z-window_height/2),(center-win_w/2,depth/2+0.02,z+window_height/2),(center+win_w/2,depth/2+0.02,z+window_height/2)]
                elif side == 'right':
                    points=[(width/2+0.02,center-win_w/2,z-window_height/2),(width/2+0.02,center+win_w/2,z-window_height/2),(width/2+0.02,center+win_w/2,z+window_height/2),(width/2+0.02,center-win_w/2,z+window_height/2)]
                else:
                    points=[(-width/2-0.02,center+win_w/2,z-window_height/2),(-width/2-0.02,center-win_w/2,z-window_height/2),(-width/2-0.02,center-win_w/2,z+window_height/2),(-width/2-0.02,center+win_w/2,z+window_height/2)]
                builder.face(points,1 + ((row*3+column*5+index)%2))
    # Low mechanical roof volume differentiates several silhouettes.
    if index % 3 == 0:
        builder.box((0,0,height-3),(width*0.42,depth*0.42,6),3)
    facade_key = ('brick','limestone','glass')[(index*7+SEED)%3]
    materials = [M[facade_key],M['window'],M['window_light'],M['roof']]
    obj = make_object('district_building_{:02d}'.format(index+1),builder,materials,(x,y,0))
    obj['scene_role']='office_building'
    obj['building_index']=index+1
    obj['facade_course_count']=floors
    obj['roof_height_m']=height
    obj['footprint_m']=[width,depth]
    building_objects.append(obj)

assert len(building_objects) == 32
assert len([obj for obj in (north,south) if obj.get('scene_role')=='twin_tower']) == 2

# Battery Park and green waterfront pockets, with 22 low-poly grouped trees.
parks = MeshBuilder()
park_sites = [(-380,-590,110,72),(-580,10,70,160),(580,5,72,170),(-250,565,100,55)]
for x,y,w,d in park_sites:
    parks.box((x,y,0.1),(w,d,0.18),0)
park_obj = make_object('battery_park_and_waterfront_greens',parks,[M['park']])
park_obj['scene_role']='park'

flora = MeshBuilder()
for site_index,(x,y,w,d) in enumerate(park_sites):
    for tree_index in range(5 if site_index==0 else 4):
        # deterministic jitter keeps paths and water edges open
        dx = ((tree_index*31+site_index*17)%61)/61*w - w/2
        dy = ((tree_index*43+site_index*11)%59)/59*d - d/2
        tx,ty=x+dx,y+dy
        flora.box((tx,ty,4),(1.8,1.8,8),0)
        flora.cone((tx,ty,8),5.4,12,1,7)
        flora.cone((tx,ty,15),4.1,11,1,7)
foliage_obj = make_object('park_tree_group',flora,[M['tree_trunk'],M['tree_leaf']])
foliage_obj['scene_role']='park_trees'
foliage_obj['tree_count']=17

# Two short schematic bridge approaches, piers, and bulkheads identify the harbor edge.
waterfront = MeshBuilder()
for x in (-700,700):
    for y in (-260,260):
        waterfront.box((x + (1 if x>0 else -1)*35,y,-0.4),(100,18,1.0),0)
        waterfront.box((x + (1 if x>0 else -1)*82,y,2.5),(5,5,5),1)
        waterfront.box((x + (1 if x>0 else -1)*35,y,5),(95,1.2,1.2),1)
waterfront_obj=make_object('harbor_piers_and_bridge_approaches',waterfront,[M['pier'],M['bridge']])
waterfront_obj['scene_role']='waterfront_access'

# Parent all declared roots under a single scene node for predictable transforms.
components=[land,water_obj,road_obj,sidewalk_obj,mark_obj,plaza,north,south,park_obj,foliage_obj,waterfront_obj]
components.extend(building_objects)
for obj in components:
    assert obj.parent == ROOT, (obj.name,obj.parent.name if obj.parent else None)
ROOT['declared_component_count']=len(components)+1
ROOT['mesh_object_count']=sum(obj.type=='MESH' for obj in bpy.context.scene.objects)
ROOT['surrounding_building_count']=len(building_objects)
ROOT['twin_tower_names']=[north.name,south.name]
ROOT['waterfront_detail_count']=4
bpy.context.view_layer.update()
