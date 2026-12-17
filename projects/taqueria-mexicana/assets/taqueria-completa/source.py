"""Taquería mexicana completa, modelada como escena de piezas editables."""
import math
import bpy
from mathutils import Vector
from geometry import box, rounded_box, cylinder, sphere, extruded_polygon, material
from materials import hex_to_linear_rgba
from assembly import anchor, parent_keep_world


PARTS = []
PALETTE = STYLE['palette']
MATS = {}


def color(key, fallback):
    value = PALETTE.get(key, fallback)
    return hex_to_linear_rgba(value)


def mat(key, roughness=0.7, metallic=0.0, fallback='#FFFFFF'):
    if key not in MATS:
        MATS[key] = material('taqueria_' + key, color(key, fallback), roughness, metallic)
    return MATS[key]


def put(obj, material_key, roughness=0.7, metallic=0.0, fallback='#FFFFFF'):
    obj.data.materials.append(mat(material_key, roughness, metallic, fallback))
    PARTS.append(obj)
    return obj


def cube(name, dimensions, location, material_key, bevel=0.0, roughness=0.7,
         metallic=0.0, fallback='#FFFFFF'):
    safe_bevel = min(bevel, min(dimensions) * 0.22) if bevel else 0.0
    obj = (rounded_box(name, dimensions, radius=safe_bevel, segments=2, location=location)
           if safe_bevel else box(name, dimensions, location=location))
    return put(obj, material_key, roughness, metallic, fallback)


def cyl(name, radius, depth, location, material_key, vertices=16,
        rotation=(0, 0, 0), roughness=0.7, metallic=0.0, fallback='#FFFFFF'):
    obj = cylinder(name, radius=radius, depth=depth, vertices=vertices,
                   location=location, rotation=rotation)
    return put(obj, material_key, roughness, metallic, fallback)


def ball(name, scale, location, material_key, segments=12, rings=8):
    obj = sphere(name, radius=1.0, segments=segments, rings=rings, location=location)
    obj.scale = scale
    return put(obj, material_key)


def label(name, body, size, location, material_key, rotation=(math.pi / 2, 0, 0),
          align='CENTER'):
    curve = bpy.data.curves.new(name + '_font', type='FONT')
    curve.body = body
    curve.size = size
    curve.align_x = align
    curve.extrude = 0.008
    curve.bevel_depth = 0.002
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation
    return put(obj, material_key)


def perforated_papel_flag(name, x, y, top_z, material_key,
                          width=0.72, height=0.72, thickness=0.018):
    """Papel picado as a thin perforated lattice, with an open diamond motif."""
    rows = columns = 9
    cell_x, cell_z = width / columns, height / rows
    vertices, faces = [], []

    def keep_cell(row, column):
        if row == 0 or column in (0, columns - 1):
            return True
        if row == rows - 1:
            return column % 2 == 0  # zigzag/scalloped lower edge
        distance = abs(column - columns // 2) + abs(row - rows // 2)
        return distance in (1, 3)  # a punched flower around a real open center

    for row in range(rows):
        for column in range(columns):
            if not keep_cell(row, column):
                continue
            x0 = -width / 2 + column * cell_x
            x1 = x0 + cell_x
            z1 = -row * cell_z
            z0 = z1 - cell_z
            y0, y1 = -thickness / 2, thickness / 2
            base = len(vertices)
            vertices.extend(((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
                             (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)))
            faces.extend(tuple(base + index for index in face) for face in (
                (0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
                (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))

    mesh = bpy.data.meshes.new(name + 'Mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = (x, y, top_z)
    return put(obj, material_key)


def span_wire(name, start, end, material_key='charcoal', width=0.025):
    direction = Vector(end) - Vector(start)
    obj = cube(name, (direction.length, width, width),
               (Vector(start) + Vector(end)) / 2, material_key)
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = Vector((1, 0, 0)).rotation_difference(direction.normalized())
    return obj


def taco(name, location):
    shell = extruded_polygon(
        name + '_shell',
        [(-0.28, 0.02), (-0.33, 0.13), (-0.29, 0.27), (-0.18, 0.37),
         (-0.08, 0.35), (0.0, 0.29), (0.08, 0.35), (0.18, 0.37),
         (0.29, 0.27), (0.33, 0.13), (0.28, 0.02), (0.15, 0.075),
         (0.0, 0.12), (-0.15, 0.075)], 0.62, axis='X', location=location)
    put(shell, 'maize', fallback='#F2BC45')
    x, y, z = location
    toppings = [(-0.18, 0.00, 0.27, 'jade'), (-0.08, 0.04, 0.31, 'chile_red'),
                (0.04, -0.02, 0.30, 'cream'), (0.16, 0.03, 0.27, 'jade'),
                (0.22, -0.015, 0.25, 'chile_red')]
    for index, (dx, dy, dz, key) in enumerate(toppings):
        ball(name + '_filling_' + str(index), (0.10, 0.075, 0.055),
             (x + dx, y + dy, z + dz), key, segments=8, rings=6)


def chair(name, x, y, rotation=0.0):
    c, s = math.cos(rotation), math.sin(rotation)
    def local(px, py, pz):
        return (x + px * c - py * s, y + px * s + py * c, pz)
    for dx in (-0.2, 0.2):
        for dy in (-0.2, 0.2):
            cube(name + '_leg_' + str(dx) + '_' + str(dy), (0.075, 0.075, 0.56),
                 local(dx, dy, 0.45), 'wood', bevel=0.025)
    cube(name + '_seat', (0.53, 0.48, 0.12), local(0, 0, 0.74), 'turquoise', bevel=0.05)
    cube(name + '_back', (0.53, 0.10, 0.67), local(0, 0.23, 1.08), 'terracotta', bevel=0.05)
    cube(name + '_back_inlay', (0.34, 0.035, 0.44), local(0, 0.17, 1.08), 'maize', bevel=0.035)


def table(name, x, y):
    cyl(name + '_top', 0.78, 0.14, (x, y, 0.92), 'maize', vertices=24, fallback='#F2BC45')
    cyl(name + '_pedestal', 0.12, 0.78, (x, y, 0.48), 'charcoal', vertices=12)
    cube(name + '_foot_x', (0.88, 0.13, 0.10), (x, y, 0.09), 'charcoal', bevel=0.04)
    cube(name + '_foot_y', (0.13, 0.72, 0.10), (x, y, 0.09), 'charcoal', bevel=0.04)
    taco(name + '_taco_a', (x - 0.20, y, 1.02))
    taco(name + '_taco_b', (x + 0.15, y + 0.10, 1.02))
    cyl(name + '_salsa', 0.10, 0.18, (x + 0.38, y - 0.12, 1.09), 'jade', vertices=12)


def planter(name, x, y, kind='agave'):
    cyl(name + '_pot', 0.36, 0.62, (x, y, 0.31), 'terracotta', vertices=12)
    cyl(name + '_soil', 0.31, 0.06, (x, y, 0.63), 'wood', vertices=12)
    if kind == 'cactus':
        cyl(name + '_stem', 0.15, 1.05, (x, y, 1.16), 'jade', vertices=10)
        for side in (-1, 1):
            cyl(name + '_arm_' + str(side), 0.09, 0.48,
                (x + side * 0.20, y, 1.13), 'jade', vertices=10,
                rotation=(0, side * 0.42, 0))
    else:
        for index in range(7):
            angle = index * math.tau / 7
            leaf = ball(name + '_leaf_' + str(index), (0.12, 0.11, 0.58),
                        (x + math.cos(angle) * 0.20, y + math.sin(angle) * 0.20, 1.16),
                        'jade', segments=8, rings=6)
            leaf.rotation_euler.z = angle


# Plaza, foundation and interior floor.
cube('plaza_foundation', (15.0, 15.0, 0.24), (0, -0.05, -0.16), 'cream', bevel=0.10)
cube('taqueria_floor', (10.6, 8.4, 0.20), (0, 3.0, 0.08), 'tile_blue', bevel=0.03)
cube('dining_floor_inlay', (10.2, 3.0, 0.025), (0, -0.45, 0.195), 'cream')

# Stucco shell: open front, a long left wall, rear wall, and a side access door.
cube('rear_stucco_wall', (10.6, 0.22, 3.65), (0, 7.02, 2.10), 'cream', bevel=0.06)
cube('left_stucco_wall', (0.22, 8.1, 3.65), (-5.28, 3.0, 2.10), 'cream', bevel=0.06)
cube('right_wall_front', (0.22, 3.15, 3.65), (5.28, 0.57, 2.10), 'cream', bevel=0.06)
cube('right_wall_rear', (0.22, 3.33, 3.65), (5.28, 5.34, 2.10), 'cream', bevel=0.06)
cube('right_door_header', (0.22, 1.62, 1.28), (5.28, 2.96, 3.28), 'cream', bevel=0.04)

# Close both lateral gables under the roof planes instead of leaving triangular gaps.
gable_profile = [(-1.02, 3.88), (7.02, 3.88), (3.0, 5.16)]
for side, x in (('left', -5.39), ('right', 5.17)):
    gable = extruded_polygon('gable_infill_' + side, gable_profile, 0.22,
                             axis='X', location=(x, 0, 0))
    put(gable, 'cream')

# Blue and cream tile dado wraps the visible walls.
for index in range(18):
    x = -4.48 + index * 0.52
    key = 'tile_blue' if index % 2 == 0 else 'turquoise'
    for row in range(2):
        cube('rear_tile_' + str(index) + '_' + str(row), (0.48, 0.035, 0.34),
             (x, 6.885, 0.48 + row * 0.38), key, bevel=0.006)
for side, x in (('left', -5.145), ('right', 5.145)):
    for index in range(13):
        y = -0.45 + index * 0.56
        for row in range(2):
            key = 'tile_blue' if (index + row) % 2 == 0 else 'turquoise'
            cube(side + '_tile_' + str(index) + '_' + str(row), (0.035, 0.52, 0.34),
                 (x, y, 0.48 + row * 0.38), key, bevel=0.006)

# Front portals and painted sign band.
for x in (-5.08, 5.08):
    cube('front_column_' + str(x), (0.34, 0.38, 3.68), (x, -1.04, 2.08), 'terracotta', bevel=0.07)
    cube('front_column_base_' + str(x), (0.52, 0.52, 0.30), (x, -1.04, 0.30), 'turquoise', bevel=0.06)
    cube('front_column_cap_' + str(x), (0.52, 0.52, 0.26), (x, -1.04, 3.79), 'maize', bevel=0.05)
cube('front_fascia', (10.15, 0.42, 0.56), (0, -1.02, 3.62), 'turquoise', bevel=0.08)
cube('sign_inset', (8.35, 0.08, 0.39), (0, -1.255, 3.63), 'terracotta', bevel=0.05)
label('main_sign', 'EL COMAL', 0.43, (0, -1.315, 3.49), 'cream')
label('sign_subtitle', 'TACOS  •  QUESADILLAS  •  AGUAS', 0.15,
      (0, -1.32, 3.35), 'maize')

# Clay gable roof with individual overlapping tile blocks.
roof_angle = math.atan2(1.42, 4.0)
for side, y, angle in (('front', 1.0, roof_angle), ('back', 5.0, -roof_angle)):
    slab = cube('roof_' + side + '_slope', (11.1, 4.62, 0.22),
                (0, y, 4.53), 'terracotta', bevel=0.04)
    slab.rotation_euler.x = angle
    for row in range(4):
        local_y = (1.65 - row * 1.10) * (1 if side == 'front' else -1)
        normal_offset = 0.17
        tile_y = y + local_y * math.cos(angle) - normal_offset * math.sin(angle)
        tile_z = 4.53 + local_y * math.sin(angle) + normal_offset * math.cos(angle)
        for column in range(8):
            tile_x = -4.83 + column * 1.38 + (0.18 if row % 2 else 0)
            tile = cube('roof_tile_' + side + '_' + str(row) + '_' + str(column),
                        (1.26, 1.02, 0.075), (tile_x, tile_y, tile_z),
                        'chile_red' if (row + column) % 3 == 0 else 'terracotta', bevel=0.04)
            tile.rotation_euler.x = angle

# Fascia along both eaves and rake boards on the two exposed gable ends.
cube('roof_front_eave_fascia', (11.18, 0.18, 0.20), (0, -1.27, 3.82),
     'chile_red', bevel=0.035)
cube('roof_back_eave_fascia', (11.18, 0.18, 0.20), (0, 7.27, 3.82),
     'chile_red', bevel=0.035)
front_eave = (-1.27, 3.82)
ridge_point = (3.0, 5.22)
back_eave = (7.27, 3.82)
front_rake_length = math.dist(front_eave, ridge_point)
back_rake_length = math.dist(ridge_point, back_eave)
front_rake_angle = math.atan2(ridge_point[1] - front_eave[1],
                              ridge_point[0] - front_eave[0])
back_rake_angle = math.atan2(back_eave[1] - ridge_point[1],
                             back_eave[0] - ridge_point[0])
for side, x in (('left', -5.42), ('right', 5.42)):
    front_rake = cube('roof_rake_' + side + '_front',
                      (0.18, front_rake_length, 0.18),
                      (x, (front_eave[0] + ridge_point[0]) / 2,
                       (front_eave[1] + ridge_point[1]) / 2),
                      'chile_red', bevel=0.03)
    front_rake.rotation_euler.x = front_rake_angle
    back_rake = cube('roof_rake_' + side + '_back',
                     (0.18, back_rake_length, 0.18),
                     (x, (ridge_point[0] + back_eave[0]) / 2,
                      (ridge_point[1] + back_eave[1]) / 2),
                     'chile_red', bevel=0.03)
    back_rake.rotation_euler.x = back_rake_angle
cyl('roof_ridge_cap', 0.15, 11.25, (0, 3.0, 5.30), 'chile_red',
    vertices=16, rotation=(0, math.pi / 2, 0))

# Sloped striped canvas awning, supported at the wall and finished with scallops.
for index in range(12):
    x = -4.58 + index * 0.835
    key = 'chile_red' if index % 2 == 0 else 'cream'
    awning = cube('awning_stripe_' + str(index), (0.84, 1.88, 0.09),
                  (x, -1.95, 3.15), key, bevel=0.025)
    awning.rotation_euler.x = 0.15
    scallop = extruded_polygon(
        'awning_valance_' + str(index),
        [(0, -0.42), (0, 0.42), (-0.27, 0.42), (-0.34, 0), (-0.27, -0.42)],
        0.10, axis='Y', location=(x, -2.90, 3.08))
    put(scallop, key)

for side, x in (('left', -4.72), ('right', 4.72)):
    support = cube('awning_support_' + side, (0.09, 1.98, 0.09),
                   (x, -1.95, 3.15), 'steel', metallic=0.55)
    support.rotation_euler.x = 0.15

# Rear kitchen line, steel plancha and exhaust hood.
cube('kitchen_base', (8.6, 0.90, 0.88), (0, 5.45, 0.72), 'wood', bevel=0.08)
cube('kitchen_countertop', (8.85, 1.05, 0.16), (0, 5.38, 1.23), 'charcoal', bevel=0.06)
for index in range(8):
    x = -3.76 + index * 1.08
    cube('kitchen_cabinet_door_' + str(index), (0.90, 0.055, 0.62),
         (x, 4.985, 0.72), 'terracotta' if index % 2 else 'wood', bevel=0.035)
    cyl('cabinet_knob_' + str(index), 0.035, 0.07, (x + 0.30, 4.94, 0.74),
        'maize', vertices=8, rotation=(math.pi / 2, 0, 0), metallic=0.3)
cube('plancha_body', (3.25, 1.24, 0.38), (-1.25, 4.62, 1.50), 'charcoal', bevel=0.10)
cube('plancha_surface', (3.06, 1.08, 0.095), (-1.25, 4.58, 1.73), 'steel',
     bevel=0.035, roughness=0.32, metallic=0.75, fallback='#A8B2B3')
for index in range(4):
    cyl('plancha_control_' + str(index), 0.075, 0.09,
        (-2.25 + index * 0.66, 3.98, 1.49), 'maize', vertices=12,
        rotation=(math.pi / 2, 0, 0), metallic=0.2)
cube('hood_canopy', (3.65, 0.92, 0.40), (-1.25, 5.75, 3.12), 'steel',
     bevel=0.12, roughness=0.38, metallic=0.65, fallback='#A8B2B3')
cube('hood_lip', (3.92, 0.22, 0.16), (-1.25, 5.25, 2.90), 'charcoal', bevel=0.05)
cyl('hood_stack', 0.22, 1.30, (-1.25, 5.82, 3.91), 'steel', vertices=16,
    roughness=0.4, metallic=0.65, fallback='#A8B2B3')
cube('hood_mount', (1.15, 0.25, 0.14), (-1.25, 6.71, 3.47), 'charcoal', bevel=0.04)

# Salsa, tortilla station, cookware and shelves make the kitchen read as active.
cube('tortilla_press_base', (0.62, 0.58, 0.14), (2.85, 5.16, 1.37), 'turquoise', bevel=0.05)
cyl('tortilla_press_post', 0.07, 0.63, (2.85, 5.16, 1.74), 'charcoal', vertices=12)
cube('tortilla_press_top', (0.58, 0.54, 0.13), (2.85, 5.16, 2.05), 'turquoise', bevel=0.05)
for index, key in enumerate(('chile_red', 'jade', 'maize')):
    x = 3.63 + index * 0.55
    cyl('salsa_bowl_' + str(index), 0.20, 0.12, (x, 5.0, 1.38), key, vertices=16)
    ball('salsa_' + str(index), (0.16, 0.16, 0.07), (x, 5.0, 1.46), key)
cyl('stock_pot', 0.42, 0.58, (3.75, 5.52, 1.58), 'steel', vertices=16,
    roughness=0.35, metallic=0.7, fallback='#A8B2B3')
cyl('stock_pot_lid', 0.44, 0.07, (3.75, 5.52, 1.90), 'charcoal', vertices=16,
    roughness=0.38, metallic=0.65)
for side in (-1, 1):
    cyl('pot_handle_' + str(side), 0.045, 0.24,
        (3.75 + side * 0.39, 5.52, 1.68), 'steel', vertices=10,
        rotation=(0, math.pi / 2, 0), roughness=0.35, metallic=0.7, fallback='#A8B2B3')
cube('rear_shelf', (5.2, 0.40, 0.14), (2.6, 6.52, 2.63), 'wood', bevel=0.04)
for index in range(5):
    x = 0.65 + index * 0.88
    cyl('shelf_jar_' + str(index), 0.17, 0.42, (x, 6.40, 2.92),
        ('jade', 'chile_red', 'maize')[index % 3], vertices=12)
    cyl('shelf_jar_lid_' + str(index), 0.18, 0.06, (x, 6.40, 3.16),
        'charcoal', vertices=12)

# Menu boards and legible Spanish dish labels.
for index, x in enumerate((-3.30, 0.0, 3.30)):
    cube('menu_board_' + str(index), (2.65, 0.13, 1.44), (x, 6.82, 3.55),
         'charcoal', bevel=0.09)
    cube('menu_face_' + str(index), (2.48, 0.055, 1.28), (x, 6.735, 3.55),
         'wood', bevel=0.06)
    label('menu_title_' + str(index), ('TACOS', 'ANTOJITOS', 'BEBIDAS')[index],
          0.24, (x, 6.695, 4.02), 'maize')
    lines = (('PASTOR  35', 'ASADA   40', 'SUADERO 40'),
             ('QUESADILLA 45', 'NOPALES     30', 'GRINGA      55'),
             ('HORCHATA 25', 'JAMAICA  25', 'AGUA     20'))[index]
    for row, text in enumerate(lines):
        label('menu_line_' + str(index) + '_' + str(row), text, 0.145,
              (x, 6.69, 3.72 - row * 0.28), 'cream')

# Service counter with open pass-through, taco display, and aguas frescas.
cube('service_counter_body', (8.5, 0.78, 1.08), (0, -0.02, 0.84), 'turquoise', bevel=0.08)
cube('service_counter_front', (8.2, 0.07, 0.78), (0, -0.44, 0.82), 'terracotta', bevel=0.04)
cube('service_counter_top', (8.78, 1.02, 0.17), (0, -0.05, 1.43), 'wood', bevel=0.07)
for index in range(8):
    x = -3.55 + index * 1.02
    cube('counter_tile_' + str(index), (0.83, 0.035, 0.56),
         (x, -0.485, 0.83), 'maize' if index % 2 else 'cream', bevel=0.04)
for index in range(3):
    taco('counter_taco_' + str(index), (-1.4 + index * 0.70, -0.05, 1.53))
for index, key in enumerate(('chile_red', 'jade', 'maize')):
    x = 2.25 + index * 0.63
    cyl('agua_glass_' + str(index), 0.19, 0.54, (x, -0.08, 1.78), key,
        vertices=16, fallback='#FFFFFF')
    cyl('agua_lid_' + str(index), 0.20, 0.06, (x, -0.08, 2.08), 'cream', vertices=16)
    cyl('agua_straw_' + str(index), 0.018, 0.38, (x + 0.06, -0.08, 2.26),
        'cream', vertices=8, rotation=(0.08, 0, 0))

# Perforated papel picado hangs below and in front of the awning edge.
flag_colors = ('chile_red', 'turquoise', 'maize', 'jade', 'cream')
cord_points = []
for index in range(13):
    t = index / 12
    cord_points.append((-4.4 + 8.8 * t, -3.30, 2.96 - 0.12 * 4 * t * (1 - t)))
for index, (start, end) in enumerate(zip(cord_points, cord_points[1:])):
    span_wire('papel_picado_cord_' + str(index), start, end, 'wood', width=0.025)
for index in range(9):
    x = -4.0 + index * 1.0
    key = flag_colors[index % len(flag_colors)]
    perforated_papel_flag('papel_flag_' + str(index), x, -3.30, 2.88, key)

# Separate patio string lights from the paper flags so both rows read clearly.
light_points = []
for index in range(9):
    t = index / 8
    light_points.append((-4.0 + 8.0 * t, -4.10, 3.72 - 0.10 * 4 * t * (1 - t)))
for index, (start, end) in enumerate(zip(light_points, light_points[1:])):
    span_wire('patio_light_cord_' + str(index), start, end, 'charcoal', width=0.022)
for index in range(9):
    x = -4.0 + index * 1.0
    cyl('patio_bulb_socket_' + str(index), 0.055, 0.13,
        (x, -4.10, 3.53), 'charcoal', vertices=8)
    ball('patio_bulb_' + str(index), (0.10, 0.10, 0.13),
         (x, -4.10, 3.35), 'maize', segments=8, rings=6)

# Outdoor seating, planters and walking access.
table('patio_table_left', -3.05, -4.65)
chair('left_chair_a', -4.28, -4.65, math.pi / 2)
chair('left_chair_b', -3.05, -5.92, math.pi)
table('patio_table_right', 3.05, -4.65)
chair('right_chair_a', 4.28, -4.65, -math.pi / 2)
chair('right_chair_b', 3.05, -5.92, math.pi)
planter('agave_left', -5.95, -2.55, 'agave')
planter('agave_right', 5.95, -2.55, 'agave')
planter('cactus_entry', 6.45, 2.95, 'cactus')

# Side entry: jambs, lintel, and leaf fitted to the clear opening between wall segments.
for side, y in (('front', 2.20), ('rear', 3.62)):
    cube('door_frame_jamb_' + side, (0.34, 0.14, 2.30),
         (5.28, y, 1.425), 'turquoise', bevel=0.035)
cube('door_frame_lintel', (0.34, 1.62, 0.13), (5.28, 2.91, 2.575),
     'turquoise', bevel=0.03)
cube('door_frame_inlay', (0.045, 1.42, 0.045), (5.47, 2.91, 2.55),
     'maize', bevel=0.012)
cube('side_door', (0.08, 1.24, 2.20), (5.34, 2.91, 1.38), 'wood', bevel=0.035)
cube('side_door_panel', (0.035, 0.92, 1.58), (5.3975, 2.91, 1.38),
     'terracotta', bevel=0.012)
cube('side_door_handle', (0.09, 0.065, 0.20), (5.43, 3.31, 1.38),
     'maize', bevel=0.015)
cube('side_entry_step', (1.25, 1.65, 0.20), (5.88, 2.96, 0.08), 'tile_blue', bevel=0.06)
for index, (x, y) in enumerate(((-4.45, -1.25), (4.45, -1.25), (4.96, 5.7))):
    cube('wall_lantern_' + str(index), (0.35, 0.20, 0.55), (x, y, 2.88), 'wood', bevel=0.06)
    ball('wall_lantern_glass_' + str(index), (0.14, 0.10, 0.20),
         (x, y - 0.12, 2.90), 'maize', segments=8, rings=6)

# Anchor groups for future scene assembly and interaction setup.
root = bpy.data.objects.new('taqueria_root', None)
bpy.context.collection.objects.link(root)
for obj in PARTS:
    parent_keep_world(obj, root)
anchor(root, 'entrance_front', (0, -1.0, 0.15))
anchor(root, 'service_counter', (0, -0.05, 1.5))
anchor(root, 'kitchen_line', (0, 5.3, 1.2))
anchor(root, 'patio_dining', (0, -4.8, 0.2))
root['scene_type'] = 'open_front_mexican_taqueria'
root['front_direction'] = '-Y'
root['component_count'] = len(PARTS)
root['units'] = 'meters'
bpy.context.scene['asset_root'] = root.name
assert len(PARTS) == root['component_count']
assert all(obj.parent == root for obj in PARTS)
assert all(bpy.data.objects[name].parent == root for name in
           ('entrance_front', 'service_counter', 'kitchen_line', 'patio_dining'))
assert all(bpy.data.objects.get(name) is not None for name in
           ('plancha_surface', 'hood_canopy', 'service_counter_top', 'main_sign',
            'menu_title_0', 'patio_table_left_top', 'side_door', 'door_frame_lintel',
            'door_frame_jamb_front', 'door_frame_jamb_rear', 'roof_front_slope',
            'gable_infill_left', 'gable_infill_right', 'roof_front_eave_fascia',
            'roof_back_eave_fascia', 'roof_rake_left_front', 'roof_rake_left_back',
            'roof_rake_right_front', 'roof_rake_right_back'))
for name in ('gable_infill_left', 'gable_infill_right'):
    gable = bpy.data.objects[name]
    z_values = [(gable.matrix_world @ vertex.co).z for vertex in gable.data.vertices]
    assert min(z_values) <= 3.881 and max(z_values) >= 5.159
door = bpy.data.objects['side_door']
door_half_width = door.dimensions.y / 2
assert door.location.y - door_half_width > 2.20
assert door.location.y + door_half_width < 3.62
assert door.location.z - door.dimensions.z / 2 >= 0.275
assert door.location.z + door.dimensions.z / 2 < 2.51
