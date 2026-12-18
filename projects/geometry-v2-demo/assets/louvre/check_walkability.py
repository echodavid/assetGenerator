"""Geometry-based capsule-clearance and connectivity check for the Louvre blockout.

Run with Blender:
  blender --background model.blend --python check_walkability.py -- --report walkability.json
The test measures in meters and reports sampled reachable regions, not a Roblox navmesh.
"""
import argparse
import json
import math
import sys
from collections import deque
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


UNIT = 1.0 / 0.28
GROUND_NAMES = {
    'Louvre_Palace_Grounds_and_Cour_Napoleon',
    'Louvre_Tuileries_Garden_Parterres',
    'Louvre_Courtyard_Fountain_Water',
}
STEP = 2.0
BODY_RADIUS_M = 1.6
BODY_HEIGHT_M = 4.0

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument('--report', default='walkability.json')
args = parser.parse_args(argv)

depsgraph = bpy.context.evaluated_depsgraph_get()
obstacles = []
for obj in bpy.context.scene.objects:
    if obj.type != 'MESH' or obj.name in GROUND_NAMES:
        continue
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    vertices = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    polygons = [tuple(poly.vertices) for poly in mesh.polygons if len(poly.vertices) >= 3]
    tree = BVHTree.FromPolygons(vertices, polygons, all_triangles=False, epsilon=0.0)
    if tree:
        obstacles.append((obj.name, tree, evaluated.matrix_world.inverted()))
    evaluated.to_mesh_clear()


def point_is_clear(x, y):
    """Require a 3.2 m wide, 4 m tall clearance column at the sample location."""
    for z in (1.0, BODY_HEIGHT_M - 0.25):
        point = Vector((x * UNIT, y * UNIT, z * UNIT))
        for _, tree, inverse in obstacles:
            result = tree.find_nearest(inverse @ point)
            if result and result[3] is not None and result[3] * 0.28 < BODY_RADIUS_M:
                return False
    return True


# Candidate floor covers the south forecourt, interior gallery loop, and open court.
regions = {
    'forecourt_approach': (-14, 14, -94, -76),
    'south_gallery': (-106, 106, -74, -44),
    'north_gallery': (-106, 106, 42, 74),
    'west_gallery': (-106, -72, -44, 44),
    'east_gallery': (72, 106, -44, 44),
    'cour_napoleon': (-72, 72, -42, 42),
}
points = {}
region_counts = {name: 0 for name in regions}
for name, (xmin, xmax, ymin, ymax) in regions.items():
    ix0, ix1 = math.ceil(xmin / STEP), math.floor(xmax / STEP)
    iy0, iy1 = math.ceil(ymin / STEP), math.floor(ymax / STEP)
    for ix in range(ix0, ix1 + 1):
        for iy in range(iy0, iy1 + 1):
            x, y = ix * STEP, iy * STEP
            if point_is_clear(x, y):
                points[(ix, iy)] = (x, y)
                region_counts[name] += 1

start = (0, -88)
start_cell = (round(start[0] / STEP), round(start[1] / STEP))
if start_cell not in points:
    raise RuntimeError('La entrada central del patio exterior no tiene clearance caminable')
reachable = {start_cell}
queue = deque([start_cell])
while queue:
    ix, iy = queue.popleft()
    for cell in ((ix+1,iy),(ix-1,iy),(ix,iy+1),(ix,iy-1)):
        if cell in points and cell not in reachable:
            reachable.add(cell)
            queue.append(cell)

waypoints = {
    'entry_passage': (0, -60),
    'courtyard_south': (0, -20),
    'courtyard_north': (0, 40),
    'gallery_south': (0, -60),
    'gallery_north': (0, 60),
    'gallery_east': (90, 0),
    'gallery_west': (-90, 0),
}
waypoint_results = {}
for name, (x, y) in waypoints.items():
    cell = (round(x / STEP), round(y / STEP))
    waypoint_results[name] = {'position_m': [x, y], 'reachable_from_forecourt': cell in reachable,
                              'walkable': cell in points}

region_reachability = {}
for name, (xmin, xmax, ymin, ymax) in regions.items():
    candidates = [cell for cell, (x,y) in points.items()
                  if xmin <= x <= xmax and ymin <= y <= ymax]
    region_reachability[name] = {
        'walkable_samples': len(candidates),
        'reachable_samples': sum(cell in reachable for cell in candidates),
        'reachable_fraction': (sum(cell in reachable for cell in candidates) / len(candidates)
                               if candidates else 0.0),
    }

required = ('entry_passage','courtyard_south','courtyard_north','gallery_south',
            'gallery_north','gallery_east','gallery_west')
errors = ['Waypoint no transitable: ' + name for name in required
          if not waypoint_results[name]['reachable_from_forecourt']]
for name in ('forecourt_approach','south_gallery','north_gallery','west_gallery',
             'east_gallery','cour_napoleon'):
    if region_reachability[name]['reachable_fraction'] < 0.65:
        errors.append('Cobertura de circulación menor al 65% en ' + name)

report = {
    'status': 'fail' if errors else 'pass',
    'method': '2D 2m grid, BVH nearest-surface clearance column (3.2m wide x 4m high), BFS connectivity',
    'blender_version': bpy.app.version_string,
    'obstacle_meshes': len(obstacles),
    'body_radius_m': BODY_RADIUS_M,
    'body_height_m': BODY_HEIGHT_M,
    'grid_step_m': STEP,
    'reachable_cells': len(reachable),
    'waypoints': waypoint_results,
    'regions': region_reachability,
    'errors': errors,
    'limitations': ['Grid approximation; does not simulate Roblox collision geometry or navigation agents.',
                    'Largest gallery and courtyard dimensions are represented at a 2m sampling interval.'],
}
Path(args.report).write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
if errors:
    raise RuntimeError('Walkability check failed')
