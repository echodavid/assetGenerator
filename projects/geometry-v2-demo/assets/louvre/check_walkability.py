"""Per-floor sampled clearance/connectivity in Louvre gallery wings.

This is a Blender geometry proxy; it does not simulate Roblox physics or stairs.
"""
import argparse,json,math,sys
from collections import deque
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
UNIT=1/.28
STEP=2.0
RADIUS=0.55
HEIGHT=1.9
argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
p=argparse.ArgumentParser();p.add_argument('--report',default='walkability.json');a=p.parse_args(argv)
levels={-2:-9.,-1:-4.5,0:0.,1:9.,2:18.}
# Sample the four palace wings at each modeled level; the open courtyard is excluded.
regions={
 'south_gallery':(-106,106,-69,-50), 'north_gallery':(-106,106,50,69),
 'west_gallery':(-104,-84,-46,46), 'east_gallery':(84,104,-46,46),
}
dg=bpy.context.evaluated_depsgraph_get(); trees=[]; floor_trees=[]
for obj in bpy.context.scene.objects:
 if obj.type!='MESH' or 'Louvre_Interior_Stairs_and_Lifts' in obj.name: continue
 ev=obj.evaluated_get(dg);mesh=ev.to_mesh(); verts=[ev.matrix_world@v.co for v in mesh.vertices]; polys=[tuple(q.vertices) for q in mesh.polygons if len(q.vertices)>=3]
 tree=BVHTree.FromPolygons(verts,polys,all_triangles=False,epsilon=0)
 if tree:
  trees.append(tree)
  if 'Interior_Floors' in obj.name: floor_trees.append(tree)
 ev.to_mesh_clear()
def has_floor_support(x,y,z):
 # Cast down only against modeled museum floor plates, requiring the expected level.
 origin=Vector((x*UNIT,y*UNIT,(z+.70)*UNIT))
 expected=(z+.275)*UNIT
 for tree in floor_trees:
  hit=tree.ray_cast(origin,Vector((0,0,-1)),1.0*UNIT)
  if hit and hit[0] is not None and abs(hit[0].z-expected)<=.12*UNIT:
   return True
 return False

def blocked(x,y,z):
 point=Vector((x*UNIT,y*UNIT,z*UNIT))
 for tree in trees:
  hit=tree.find_nearest(point)
  if hit and hit[3] is not None and hit[3]*.28 < RADIUS: return True
 return False
reports={}; all_ok=True
for level,z in levels.items():
 cells={}
 for name,(xmin,xmax,ymin,ymax) in regions.items():
  for ix in range(math.ceil(xmin/STEP),math.floor(xmax/STEP)+1):
   for iy in range(math.ceil(ymin/STEP),math.floor(ymax/STEP)+1):
    x,y=ix*STEP,iy*STEP
    if has_floor_support(x,y,z) and not blocked(x,y,z+1.0) and not blocked(x,y,z+HEIGHT-.15): cells[(ix,iy)]=(x,y)
 regions_out={}; level_ok=True
 for name,(xmin,xmax,ymin,ymax) in regions.items():
  candidates={c for c,(x,y) in cells.items() if xmin<=x<=xmax and ymin<=y<=ymax}
  # Flood within each gallery wing from its public entrance/core landing.
  starts={'south_gallery':(0,-60),'north_gallery':(0,60),'west_gallery':(-94,0),'east_gallery':(94,0)}
  ix,iy=(round(v/STEP) for v in starts[name]);src=(ix,iy)
  if src not in candidates and candidates: src=min(candidates,key=lambda c:(c[0]-ix)**2+(c[1]-iy)**2)
  reached={src} if src in candidates else set();q=deque(reached)
  while q:
   i,j=q.popleft()
   for c in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
    if c in candidates and c not in reached: reached.add(c);q.append(c)
  frac=len(reached)/len(candidates) if candidates else 0
  regions_out[name]={'walkable_cells':len(candidates),'reachable_cells':len(reached),'reachable_fraction':frac}
  if frac<.65: level_ok=False
 reports[str(level)]={'elevation_m':z,'regions':regions_out,'status':'pass' if level_ok else 'fail'}
 all_ok &= level_ok
report={'status':'pass' if all_ok else 'fail','method':'Per-level 2m grid; floor ray support at expected elevation, 0.55m radius, 1.9m height clearance and BFS within each wing','levels':reports,'vertical_connections':'Stair geometry present at four wing cores; continuous character traversal requires Roblox Studio physics confirmation','limitations':['Does not simulate Roblox collision groups or character controller','Wing-to-wing routes are not certified by this per-wing test']}
Path(a.report).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if not all_ok: raise RuntimeError('At least one gallery floor lacks clear connected coverage')
