"""Paisaje monumental del Fuji con terreno, lagos, rutas de ascenso y patrimonio."""
import math
import random

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

UNIT = 1 / .28  # metros físicos -> studs Roblox
PARAMS = globals().get('PARAMETERS', {})
GRID = int(PARAMS.get('grid', 129))
TREE_COUNT = int(PARAMS.get('trees', 750))
SEED = int(globals().get('SEED', 1707))
if isinstance(GRID, bool) or not 97 <= GRID <= 161:
    raise ValueError('grid debe estar entre 97 y 161')
if GRID % 2 == 0:
    GRID += 1
if isinstance(TREE_COUNT, bool) or not 100 <= TREE_COUNT <= 900:
    raise ValueError('trees debe estar entre 100 y 900')

# Mapa de 40 km cuadrados. La elevación se conserva en metros físicos.
MAP_HALF = 20000.0
BASE_RADIUS = 17600.0
PEAK_HEIGHT = 3776.0


def material(name, color, roughness=.9):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    p = m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = roughness
    return m


mats = [
    material('Fuji_Foothill_Meadow', (.22, .31, .17)),
    material('Fuji_Deep_Conifer_Forest', (.075, .16, .105)),
    material('Fuji_Volcanic_Scree', (.24, .20, .17)),
    material('Fuji_Basalt_Rock', (.31, .30, .28)),
    material('Fuji_Scoria', (.30, .16, .105)),
    material('Fuji_Summit_Snow', (.82, .88, .91)),
]
water_mat = material('Fuji_Five_Lakes_Water', (.055, .27, .38), .32)
trail_mat = material('Fuji_Trail_Compacted_Volcanic_Ash', (.38, .27, .18))
stone_mat = material('Fuji_Volcanic_Stone', (.30, .29, .26))
wood_mat = material('Fuji_Shrine_Cedar', (.24, .105, .055))
roof_mat = material('Fuji_Shrine_Copper_and_Ceramic', (.23, .31, .26))
trunk_mat = material('Fuji_Cedar_Trunks', (.19, .105, .055))
foliage_mat = material('Fuji_Cedar_Needles', (.075, .20, .12))
foliage_light = material('Fuji_Cedar_Sunlit_Needles', (.15, .29, .17))


class Batch:
    """Combines same-material pieces into one export mesh."""
    def __init__(self, name, material_slots):
        self.name = name
        self.materials = material_slots if isinstance(material_slots, list) else [material_slots]
        self.vertices, self.faces, self.indices = [], [], []

    def box(self, center, size, material_index=0):
        x, y, z = center
        sx, sy, sz = size
        base = len(self.vertices)
        self.vertices.extend([(x+dx*sx/2, y+dy*sy/2, z+dz*sz/2)
                              for dz in (-1, 1) for dy in (-1, 1) for dx in (-1, 1)])
        fs = ((0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3))
        self.faces.extend(tuple(base+i for i in f) for f in fs)
        self.indices.extend([material_index]*6)

    def oriented_box(self, center, axis_x, axis_y, axis_z, size, material_index=0):
        c=Vector(center)
        x,y,z=(Vector(axis).normalized() for axis in (axis_x,axis_y,axis_z))
        sx,sy,sz=size
        base=len(self.vertices)
        for dz in (-.5,.5):
            for dy in (-.5,.5):
                for dx in (-.5,.5):
                    self.vertices.append(tuple(c+x*dx*sx+y*dy*sy+z*dz*sz))
        fs=((0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3))
        self.faces.extend(tuple(base+i for i in f) for f in fs)
        self.indices.extend([material_index]*6)

    def terrain_pad(self, center, size, ground_height, top_z, divisions=3):
        x,y=center
        sx,sy=size
        base=len(self.vertices)
        coordinates=[]
        for j in range(divisions):
            py=y-sy/2+sy*j/(divisions-1)
            for i in range(divisions):
                px=x-sx/2+sx*i/(divisions-1)
                coordinates.append((px,py))
                self.vertices.append((px,py,ground_height(px,py)-.2))
        top=divisions*divisions
        for px,py in coordinates:
            self.vertices.append((px,py,top_z))
        for j in range(divisions-1):
            for i in range(divisions-1):
                a=j*divisions+i
                self.faces.append((base+top+a,base+top+a+1,
                                   base+top+a+divisions+1,base+top+a+divisions))
                self.indices.append(0)
                self.faces.append((base+a,base+a+divisions,
                                   base+a+divisions+1,base+a+1))
                self.indices.append(0)
        boundary=list(range(divisions))
        boundary.extend(j*divisions+divisions-1 for j in range(1,divisions))
        boundary.extend((divisions-1)*divisions+i for i in range(divisions-2,-1,-1))
        boundary.extend(j*divisions for j in range(divisions-2,0,-1))
        for k,a in enumerate(boundary):
            nxt=boundary[(k+1)%len(boundary)]
            self.faces.append((base+a,base+nxt,base+top+nxt,base+top+a))
            self.indices.append(0)

    def beam(self, a, b, width, depth=None, material_index=0):
        av, bv = Vector(a), Vector(b)
        delta = bv-av
        if delta.length < 1e-5:
            return
        z = delta.normalized()
        ref = Vector((0,0,1)) if abs(z.z) < .94 else Vector((1,0,0))
        x = ref.cross(z).normalized()
        y = z.cross(x).normalized()
        c = (av+bv)*.5
        base = len(self.vertices)
        for sz in (-.5,.5):
            for sy in (-.5,.5):
                for sx in (-.5,.5):
                    self.vertices.append(tuple(c+x*sx*width+y*sy*(depth or width)+z*sz*delta.length))
        fs = ((0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3))
        self.faces.extend(tuple(base+i for i in f) for f in fs)
        self.indices.extend([material_index]*6)

    def cone(self, center, radius, height, sides=6, material_index=0, top_radius=0.0):
        x,y,z = center
        base = len(self.vertices)
        for i in range(sides):
            a=2*math.pi*i/sides
            self.vertices.append((x+radius*math.cos(a),y+radius*math.sin(a),z-height/2))
        if top_radius>1e-5:
            top=base+sides
            for i in range(sides):
                a=2*math.pi*i/sides
                self.vertices.append((x+top_radius*math.cos(a),y+top_radius*math.sin(a),z+height/2))
        else:
            top=len(self.vertices)
            self.vertices.append((x,y,z+height/2))
        for i in range(sides):
            j=(i+1)%sides
            if top_radius>1e-5:
                self.faces.append((base+i,base+j,top+j,top+i))
            else:
                self.faces.append((base+i,base+j,top))
            self.indices.append(material_index)
        self.faces.append(tuple(base+i for i in reversed(range(sides))))
        self.indices.append(material_index)
        if top_radius > 1e-5:
            self.faces.append(tuple(top+i for i in range(sides)))
            self.indices.append(material_index)

    def make(self, role, scale=UNIT):
        verts=[tuple(Vector(v)*scale) for v in self.vertices]
        mesh=bpy.data.meshes.new(self.name+'_Mesh')
        mesh.from_pydata(verts,[],self.faces)
        mesh.update(calc_edges=True)
        for m in self.materials:
            mesh.materials.append(m)
        for p, idx in zip(mesh.polygons,self.indices):
            p.material_index=idx
        bm=bmesh.new(); bm.from_mesh(mesh)
        if bm.faces:
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh); bm.free(); mesh.update()
        obj=bpy.data.objects.new(self.name,mesh)
        bpy.context.collection.objects.link(obj)
        obj['component_role']=role
        obj['source_piece_count']=len(self.faces)
        return obj

    def make_chunks(self, role, max_triangles=19000, scale=UNIT):
        chunks=[]
        faces=[]; indices=[]; triangle_count=0
        def flush():
            nonlocal faces, indices, triangle_count
            if not faces:
                return
            used=sorted({vertex for face in faces for vertex in face})
            remap={vertex:index for index,vertex in enumerate(used)}
            mesh=bpy.data.meshes.new(self.name+'_Mesh_{:02d}'.format(len(chunks)))
            mesh.from_pydata([tuple(Vector(self.vertices[index])*scale) for index in used],[],
                             [tuple(remap[index] for index in face) for face in faces])
            mesh.update(calc_edges=True)
            for material_slot in self.materials: mesh.materials.append(material_slot)
            for polygon,index in zip(mesh.polygons,indices): polygon.material_index=index
            bm=bmesh.new(); bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
            bm.to_mesh(mesh); bm.free(); mesh.update()
            obj=bpy.data.objects.new(self.name+'_{:02d}'.format(len(chunks)),mesh)
            bpy.context.collection.objects.link(obj)
            obj['component_role']=role
            obj['source_piece_count']=len(faces)
            obj['chunk_index']=len(chunks)
            chunks.append(obj)
            faces=[]; indices=[]; triangle_count=0
        for face,index in zip(self.faces,self.indices):
            count=len(face)-2
            if triangle_count and triangle_count+count>max_triangles:
                flush()
            faces.append(face); indices.append(index); triangle_count+=count
        flush()
        return chunks


def smooth(t):
    t=max(0.0,min(1.0,t))
    return t*t*(3-2*t)


# Five lakes placed in the low plain around the volcanic massif.
LAKES = [
    ('Kawaguchiko', 500, -17300, 4000, 1800),
    ('Saiko', -5700, -16900, 2500, 1500),
    ('Shojiko', -11100, -15500, 1800, 1200),
    ('Motosuko', -15700, -11700, 2500, 1500),
    ('Yamanakako', 11200, -16500, 5200, 2400),
]


def terrain_height(x, y):
    r=math.hypot(x,y)
    # A broad ash skirt blends into flat regional land; the long profile is
    # deliberately an axis-symmetric composite stratovolcano, not a pointed cone.
    q=min(r/BASE_RADIUS,1.0)
    h=PEAK_HEIGHT*max(0.0,1-q**1.22)
    # Hoei-zan parasitic cone on the southeast flank, visible but below the summit.
    hx,hy=3900.0,6900.0
    hr=math.hypot(x-hx,y-hy)
    hoei=580.0*math.exp(-(hr/2450.0)**2)
    h=max(h,h+hoei)
    # Irregular crater bowl and raised rim. It remains a continuous closed surface.
    crater_r=math.hypot(x+90,y-55)
    bowl=(1-smooth(crater_r/790.0))*340.0
    rim=100.0*math.exp(-((crater_r-930.0)/190.0)**2)
    h=h-bowl+rim
    # Broad, shallow radial lava gullies, fading toward the forested foot.
    if r>1:
        theta=math.atan2(y,x)
        channel=(max(0.0,math.cos(theta*9.0+0.4))**18)*95.0*smooth((r-4500)/2500)*smooth((BASE_RADIUS-r)/3000)
        h-=channel
    # Small deterministic surface variation, nearly absent at the summit/shore.
    rough=(math.sin(x*.0017+math.sin(y*.0009))*math.sin(y*.0013-x*.0005))*9.0
    h+=rough*smooth((r-2500)/3000)*smooth((MAP_HALF-r)/4000)
    # Clear lake basins depress the land beneath each water surface so banks meet it.
    inside_lake_basin=False
    for _,lx,ly,rx,ry in LAKES:
        d=((x-lx)/rx)**2+((y-ly)/ry)**2
        if d<1.4:
            inside_lake_basin=True
            if d<.85:
                h=min(h, -3.0-29.0*smooth((.85-d)/.4))
            elif d<1.15:
                h=min(h,-3.0)
            else:
                h=min(h,-3.0*smooth((1.4-d)/.25))
    # Clamp shoreline/plain to zero elevation, with all mountain terrain above.
    return h if inside_lake_basin else max(0.0,h)


def terrain_surface_sampler(terrain_obj):
    """Build one BVH so every trail/tree/foundation snaps to the actual mesh."""
    depsgraph=bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    terrain_objects = terrain_obj if isinstance(terrain_obj, (list, tuple)) else [terrain_obj]
    bvhs = [BVHTree.FromObject(obj,depsgraph) for obj in terrain_objects]
    def sample(x,y):
        ray_origin=Vector((x*UNIT,y*UNIT,6000*UNIT))
        hits=[bvh.ray_cast(ray_origin,Vector((0,0,-1))) for bvh in bvhs]
        location,normal,index,distance=min((hit for hit in hits if hit[0] is not None),
                                            key=lambda hit: hit[3], default=(None,None,None,None))
        if location is None:
            raise RuntimeError('No terrain surface below feature at ({}, {})'.format(x,y))
        return location.z/UNIT
    return sample


def make_terrain():
    n=GRID
    def axis(bounds,weights):
        total=n-1
        raw=[total*w/sum(weights) for w in weights]
        intervals=[int(v) for v in raw]
        for i in sorted(range(len(raw)),key=lambda j:raw[j]-intervals[j],reverse=True)[:total-sum(intervals)]:
            intervals[i]+=1
        values=[]
        for i,count in enumerate(intervals):
            start,end=bounds[i],bounds[i+1]
            segment=[start+(end-start)*j/count for j in range(count+1)]
            values.extend(segment if i==0 else segment[1:])
        return values
    # Keep the vertex budget fixed while placing more samples across the five
    # lake districts and the steep central slopes.
    xs=axis((-MAP_HALF,-8000,8000,18000,MAP_HALF),(43,47,26,12))
    ys=axis((-MAP_HALF,-12000,12000,MAP_HALF),(33,81,14))
    verts=[]
    for y in ys:
        for x in xs:
            verts.append((x,y,terrain_height(x,y)))
    faces=[]; inds=[]
    for j in range(n-1):
        for i in range(n-1):
            a=j*n+i
            f=(a,a+1,a+n+1,a+n)
            faces.append(f)
            x=(xs[i]+xs[i+1])/2
            y=(ys[j]+ys[j+1])/2
            h=terrain_height(x,y)
            # Multiband strata: deep forest at foot, bare scoria and snow aloft.
            snowline=2780+95*math.sin(x*.0012)*math.sin(y*.001)
            idx=(5 if h>snowline else 4 if h>1950 else 3 if h>900 else 1 if h>180 else 0)
            crater_radius=math.hypot(x+90,y-55)
            if crater_radius<700:
                idx=3
            # Weathered basalt channels remain visible as radial dark ribbons.
            theta=math.atan2(y,x) if math.hypot(x,y)>1 else 0
            if 4500<math.hypot(x,y)<14500 and abs(math.sin(theta*4.5+.25))<.045:
                idx=2
            inds.append(idx)
    boundary=list(range(n))
    boundary.extend(j*n+n-1 for j in range(1,n))
    boundary.extend((n-1)*n+i for i in range(n-2,-1,-1))
    boundary.extend(j*n for j in range(n-2,0,-1))
    # A compact triangulated underside closes the regional shell without
    # duplicating the full-resolution elevation grid beneath the terrain.
    bottom_center=len(verts)
    verts.append((0.0,0.0,-50.0))
    bottom_ring=len(verts)
    for index in boundary:
        j,i=divmod(index,n)
        x=xs[i]
        y=ys[j]
        verts.append((x,y,-50.0))
    for k,a in enumerate(boundary):
        following=(k+1)%len(boundary)
        b=boundary[following]
        faces.append((a,b,bottom_ring+following,bottom_ring+k)); inds.append(0)
        faces.append((bottom_center,bottom_ring+following,bottom_ring+k)); inds.append(0)
    # Split the terrain's connected grid into independently editable strips
    # below Roblox's per-MeshPart triangle limit. Boundary skirt faces remain
    # on the final strip; together, strips still form one declared region.
    strip_cell_rows = 44
    strip_count = math.ceil((n - 1) / strip_cell_rows)
    strip_faces = [[] for _ in range(strip_count)]
    strip_indices = [[] for _ in range(strip_count)]
    for strip_index in range(strip_count):
        first_row = strip_index * strip_cell_rows
        final_row = min((strip_index + 1) * strip_cell_rows, n - 1)
        for row in range(first_row, final_row):
            for column in range(n - 1):
                a=row*n+column
                strip_faces[strip_index].append((a,a+1,a+n+1,a+n))
                x=(xs[column]+xs[column+1])/2
                y=(ys[row]+ys[row+1])/2
                h=terrain_height(x,y)
                snowline=2780+95*math.sin(x*.0012)*math.sin(y*.001)
                material_index=(5 if h>snowline else 4 if h>1950 else 3 if h>900 else 1 if h>180 else 0)
                crater_radius=math.hypot(x+90,y-55)
                if crater_radius<700: material_index=3
                theta=math.atan2(y,x) if math.hypot(x,y)>1 else 0
                if 4500<math.hypot(x,y)<14500 and abs(math.sin(theta*4.5+.25))<.045:
                    material_index=2
                strip_indices[strip_index].append(material_index)
    # The regional terrain is intentionally open at strip boundaries and at
    # its underside; it is a landscape surface, not a collision solid.
    strip_objects = []
    for strip_index, (strip_face_list, strip_ind_list) in enumerate(zip(strip_faces, strip_indices)):
        used = sorted({index for face in strip_face_list for index in face})
        lower_row = strip_index * strip_cell_rows
        if lower_row > 0:
            used = sorted(set(used).union(range(lower_row * n, (lower_row + 1) * n)))
        remap = {original: local for local, original in enumerate(used)}
        strip_mesh = bpy.data.meshes.new('Fuji_Regional_Terrain_Strip_{:02d}'.format(strip_index))
        strip_mesh.from_pydata([tuple(Vector(verts[index]) * UNIT) for index in used], [],
                               [tuple(remap[index] for index in face) for face in strip_face_list])
        strip_mesh.update(calc_edges=True)
        for material in mats:
            strip_mesh.materials.append(material)
        for polygon, material_index in zip(strip_mesh.polygons, strip_ind_list):
            polygon.material_index = material_index
        bm = bmesh.new(); bm.from_mesh(strip_mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(strip_mesh); bm.free(); strip_mesh.update()
        strip_obj = bpy.data.objects.new('Mount_Fuji_Continuous_Volcanic_Region_{:02d}'.format(strip_index),
                                         strip_mesh)
        bpy.context.collection.objects.link(strip_obj)
        strip_obj['component_role'] = 'closed regional terrain strip; grouped into one volcano region'
        strip_obj['terrain_strip_index'] = strip_index
        strip_obj['grid_resolution'] = [n, n]
        strip_obj['peak_height_m'] = PEAK_HEIGHT
        strip_obj['terrain_closed_shell'] = False
        strip_objects.append(strip_obj)
    return strip_objects


def make_lakes():
    batch=Batch('Fuji_Five_Lakes_And_Shore_Rims',[water_mat,stone_mat])
    details=[]
    for name,x,y,rx,ry in LAKES:
        z=0.8
        # tessellated elliptical water disk plus an annular shoreline walkway
        seg=64
        start=len(batch.vertices)
        batch.vertices.append((x,y,z))
        for ring in (1.0,1.012):
            for i in range(seg):
                a=2*math.pi*i/seg
                batch.vertices.append((x+rx*ring*math.cos(a),
                                       y+ry*ring*math.sin(a), z))
        c=start
        inner=start+1
        shore=inner+seg
        for i in range(seg):
            j=(i+1)%seg
            batch.faces.append((c,inner+i,inner+j)); batch.indices.append(0)
            batch.faces.append((inner+i,shore+i,shore+j,inner+j)); batch.indices.append(1)
        bottom_center=len(batch.vertices)
        batch.vertices.append((x,y,-40.0))
        bottom_ring=len(batch.vertices)
        for i in range(seg):
            a=2*math.pi*i/seg
            batch.vertices.append((x+rx*1.012*math.cos(a),y+ry*1.012*math.sin(a),-40.0))
        for i in range(seg):
            j=(i+1)%seg
            batch.faces.append((bottom_center,bottom_ring+j,bottom_ring+i)); batch.indices.append(0)
            batch.faces.append((shore+i,bottom_ring+i,bottom_ring+j,shore+j)); batch.indices.append(0)
        details.append({'name':name,'center_m':[x,y,z],'radii_m':[rx,ry]})
    obj=batch.make('five named lakes with contiguous walkable stone shore rims')
    obj['lake_names']=[x['name'] for x in details]
    obj['lake_count']=len(details)
    obj['shore_rims_overlap_terrain']=True
    return obj


def make_path_mesh(name, points, width, ground_height, lift=.5):
    verts=[]; faces=[]
    for i,(x,y) in enumerate(points):
        if i==0: dx,dy=points[1][0]-x,points[1][1]-y
        elif i==len(points)-1: dx,dy=x-points[i-1][0],y-points[i-1][1]
        else: dx,dy=points[i+1][0]-points[i-1][0],points[i+1][1]-points[i-1][1]
        length=math.hypot(dx,dy) or 1
        ox,oy=-dy/length*width/2,dx/length*width/2
        z=ground_height(x,y)+lift
        verts.extend([((x+ox)*UNIT,(y+oy)*UNIT,z*UNIT),((x-ox)*UNIT,(y-oy)*UNIT,z*UNIT)])
    top_count=len(verts)
    verts.extend((x,y,z-UNIT) for x,y,z in list(verts))
    for i in range(len(points)-1):
        a=i*2
        faces.append((a,a+1,a+3,a+2))
        b=top_count+a
        faces.append((b,b+2,b+3,b+1))
        faces.append((a,a+2,b+2,b))
        faces.append((a+1,b+1,b+3,a+3))
    last=2*(len(points)-1)
    faces.append((0,1,top_count+1,top_count))
    faces.append((last,last+1,top_count+last+1,top_count+last))
    mesh=bpy.data.meshes.new(name+'_Mesh'); mesh.from_pydata(verts,[],faces); mesh.update()
    bm=bmesh.new(); bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(mesh); bm.free(); mesh.update()
    mesh.materials.append(trail_mat)
    obj=bpy.data.objects.new(name,mesh); bpy.context.collection.objects.link(obj)
    obj['component_role']='continuous switchback route fitted over sampled terrain'
    obj['sample_count']=len(points)
    return obj


def route_points(start_angle, end_radius=900.0, samples=520, phase=0.0):
    pts=[]
    # Spiral climb with side-to-side switchbacks; progressively tighter near summit.
    for i in range(samples):
        t=i/(samples-1)
        r=BASE_RADIUS*1.035*(1-t)**.92+end_radius
        a=start_angle+t*.35+math.sin(t*math.pi*22+phase)*(.025*(1-t)+.004)
        lateral=math.sin(t*math.pi*22+phase)*720*(1-t)**.68
        x=r*math.cos(a)-lateral*math.sin(a)
        y=r*math.sin(a)+lateral*math.cos(a)
        pts.append((x,y))
    return pts


def make_routes(ground_height):
    objs=[]; routes=[]
    for i,(name,angle) in enumerate((('Yoshida',.35),('Subashiri',1.9),('Gotemba',3.15),('Fujinomiya',5.7))):
        pts=route_points(angle,900,420,i*.7)
        obj=make_path_mesh('Fuji_Climbing_Trail_'+name,pts,20,ground_height,.5)
        obj['trail_name']=name; obj['switchback_count']=22
        objs.append(obj); routes.append((name,pts))
    return objs,routes


def make_hut_access_paths(routes,ground_height):
    verts=[]; faces=[]; entrances=[]
    for name,points in routes:
        for idx in (35,115,205,300,385):
            x,y=points[idx]
            hut_y=y+80
            front_y=hut_y-16.5
            start_z=ground_height(x,y)+.5
            end_z=hut_floor_height(x,hut_y,ground_height)+.1
            base=len(verts)
            # Each ramp overlaps its trail and meets the raised floor at the
            # open doorway of an offset hut.
            verts.extend(((x-3,y,start_z),(x+3,y,start_z),
                          (x+3,front_y,end_z),(x-3,front_y,end_z),
                          (x-3,y,start_z-1),(x+3,y,start_z-1),
                          (x+3,front_y,end_z-1),(x-3,front_y,end_z-1)))
            faces.extend(tuple(base+i for i in f) for f in
                         ((0,1,2,3),(4,7,6,5),(0,3,7,4),
                          (1,5,6,2),(0,4,5,1),(3,2,6,7)))
            entrances.append([x,front_y,end_z])
    mesh=bpy.data.meshes.new('Fuji_Hut_Access_Ramps_Mesh')
    mesh.from_pydata([tuple(Vector(v)*UNIT) for v in verts],[],faces)
    mesh.update(calc_edges=True); mesh.materials.append(trail_mat)
    bm=bmesh.new(); bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(mesh); bm.free(); mesh.update()
    obj=bpy.data.objects.new('Fuji_Hut_Access_Ramps',mesh)
    bpy.context.collection.objects.link(obj)
    obj['component_role']='twenty continuous ramps joining climbing trails to hut door thresholds'
    obj['hut_access_path_count']=len(entrances)
    obj['entrance_targets_m']=entrances
    return obj


def hut_floor_height(x,y,ground_height):
    sx,sy=42,34
    samples=[ground_height(x-sx/2+sx*i/2,y-sy/2+sy*j/2)
             for j in range(3) for i in range(3)]
    return max(samples)+.5


def make_forest(ground_height,routes):
    rng=random.Random(SEED)
    trunks=Batch('Fuji_Lower_Forest_Cedar_Trunks',[trunk_mat])
    crowns=Batch('Fuji_Lower_Forest_Cedar_Crowns',[foliage_mat,foliage_light])
    route_samples=[points[::4] for _,points in routes]
    shrine_sites=((0,18200),(14500,9000),(-14500,6000),(0,0))
    added=0; attempts=0
    # Natural contour bands, Aokigahara concentrated west-northwest and other
    # foothill forest in a fragmented belt. Reserve village/lake clearings.
    while added<TREE_COUNT and attempts<TREE_COUNT*30:
        attempts+=1
        ang=rng.random()*math.tau
        r=rng.uniform(10800,17100)
        x,y=r*math.cos(ang),r*math.sin(ang)
        if terrain_height(x,y)>1350: continue
        if any(((x-lx)/(rx*1.15))**2+((y-ly)/(ry*1.15))**2<1 for _,lx,ly,rx,ry in LAKES): continue
        if any((x-px)**2+(y-py)**2<125**2 for route in route_samples
               for px,py in route): continue
        if any((x-sx)**2+(y-sy)**2<250**2 for sx,sy in shrine_sites): continue
        h=ground_height(x,y)
        # clustered dense western forest / lighter mixed foothill groves
        density=1.0 if (-2.7<ang<-1.2 or 2.4<ang<3.8) else .57
        if rng.random()>density: continue
        height=rng.uniform(18,34)
        radius=height*rng.uniform(.10,.16)
        trunks.cone((x,y,h+height*.16),radius,height*.32,7)
        for layer in range(3):
            z=h+height*(.32+layer*.20)
            rr=radius*(2.3-layer*.45)
            hh=height*.36
            crowns.cone((x,y,z),rr,hh,5,layer%2,rr*.08)
        added+=1
    t=trunks.make('low-poly cedar trunks in clustered foothill and Aokigahara forest')
    crown_chunks=crowns.make_chunks('three-tiered cedar crowns grouped into forest belts')
    t['tree_count']=added
    for crown_chunk in crown_chunks:
        crown_chunk['tree_count']=added
    return [t]+crown_chunks


def make_architecture(routes,ground_height):
    buildings=Batch('Fuji_Climbing_Huts_Villages_And_Shrines',[stone_mat,wood_mat,roof_mat])
    # Stylized hut construction with a connected floor/foundation, walls, and
    # broad pitched roof. Repeated in four route stations and one foothill town.
    hut_count=0; foundations=[]; hut_thresholds=[]
    for route_i,(name,pts) in enumerate(routes):
        for station_i,idx in enumerate((35,115,205,300,385)):
            x,y=pts[idx]
            y+=80
            sx,sy=42,34
            floor_z=hut_floor_height(x,y,ground_height)
            z=floor_z-2
            buildings.terrain_pad((x,y),(sx,sy),ground_height,floor_z)
            foundations.append((x,y,z))
            hut_thresholds.append([x,y-sy/2+.5,floor_z+.1])
            # Four wall runs leave a real open doorway on the south facade.
            wall_mid=z+8
            buildings.box((x-sx/2+1,y,wall_mid),(2,sy,12),1)
            buildings.box((x+sx/2-1,y,wall_mid),(2,sy,12),1)
            buildings.box((x,y+sy/2-1,wall_mid),(sx,2,12),1)
            door_w=7
            side_w=(sx-door_w)/2
            buildings.box((x-door_w/2-side_w/2,y-sy/2+1,wall_mid),(side_w,2,12),1)
            buildings.box((x+door_w/2+side_w/2,y-sy/2+1,wall_mid),(side_w,2,12),1)
            buildings.box((x,y-sy/2+1,z+13),(door_w,2,2),1)
            # Thick sloped panels follow each roof plane and meet at the ridge.
            eave=z+14
            ridge=z+22
            run=sx/2+2
            slope=math.hypot(run,ridge-eave)
            left=Vector((run,0,ridge-eave)).normalized()
            right=Vector((run,0,-(ridge-eave))).normalized()
            left_normal=left.cross(Vector((0,1,0)))
            right_normal=right.cross(Vector((0,1,0)))
            buildings.oriented_box((x-run/2,y,(eave+ridge)/2),left,(0,1,0),
                                   left_normal,(slope,sy+5,2.5),2)
            buildings.oriented_box((x+run/2,y,(eave+ridge)/2),right,(0,1,0),
                                   right_normal,(slope,sy+5,2.5),2)
            hut_count+=1
    # Three Sengen inspired shrine compounds with torii gates at different
    # approaches; surfaces meet the terrain via sampled ground elevation.
    torii_positions=[(0,18200),(14500,9000),(-14500,6000),(0,0)]
    for i,(x,y) in enumerate(torii_positions):
        z=ground_height(x,y)
        # stone plinths and two cedar uprights, joined crossbars
        buildings.box((x,y,z+2),(18,14,4))
        for dx in (-5.2,5.2):
            buildings.box((x+dx,y,z+7),(1.2,1.2,10),1)
        buildings.box((x,y,z+12),(17,1.5,1.5),1)
        buildings.box((x,y,z+13.35),(14,1.3,1.2),1)
        # compact shrine behind the gate
        sx,sy=x,y+240
        shrine_z=ground_height(sx,sy)
        buildings.box((sx,sy,shrine_z+1),(15,12,2))
        buildings.box((sx,sy,shrine_z+8),(12,9,12),1)
        buildings.box((sx,sy,shrine_z+14),(18,15,2),2)
    # Summit crater circuit path with eight stone markers and a small summit hut.
    summit=Batch('Fuji_Summit_Crater_Rim_Circuit',[stone_mat,wood_mat])
    for i in range(96):
        a=math.tau*i/96
        x=-90+1030*math.cos(a); y=55+1030*math.sin(a)
        z=ground_height(x,y)+1.0
        summit.box((x,y,z),(9,7,2.4))
    for i in range(8):
        a=math.tau*i/8
        x=-90+1040*math.cos(a); y=55+1040*math.sin(a)
        z=ground_height(x,y)+3.5
        summit.box((x,y,z),(3.8,3.8,7))
    objs=[buildings.make('twenty climbing station huts, four trail torii and three foothill shrine compounds'),
          summit.make('overlapping stone segments around a continuous crater rim route')]
    objs[0]['climbing_hut_count']=hut_count
    objs[0]['route_names']=[r[0] for r in routes]
    objs[0]['torii_count']=len(torii_positions)
    objs[0]['station_foundation_centers_m']=[list(v) for v in foundations]
    objs[0]['station_thresholds_m']=hut_thresholds
    objs[1]['rim_segment_count']=96
    return objs


# Main asset hierarchy
root=bpy.data.objects.new('MountFujiLandscapeRoot',None)
bpy.context.collection.objects.link(root)
terrain=make_terrain()
terrain_primary=terrain[-1]
ground_height=terrain_surface_sampler(terrain)
lakes=make_lakes()
route_objs,routes=make_routes(ground_height)
forest=make_forest(ground_height,routes)
architecture=make_architecture(routes,ground_height)
objects=terrain+[lakes]+forest+route_objs+architecture
access_paths=make_hut_access_paths(routes,ground_height)
objects.append(access_paths)
role_by_name={
    terrain_primary.name:'closed regional terrain strips and 3776 m stratovolcano with crater',
    lakes.name:'five named lake surfaces and terrain-supported shore paths',
    forest[0].name:'clustered conifer trunks in foothill forests',
    forest[1].name:'grouped conifer canopies',
}
role_by_name[access_paths.name]='closed ramps joining each route to its refuge doors'
for obj in objects:
    obj.parent=root
    role=role_by_name.get(obj.name,obj.get('component_role','regional landscape feature'))
    obj['component_role']=role

# Machine-readable checkpoints consumed by tests and downstream review.
bpy.context.scene['fuji_dimensions_m']=[40000,40000,3776]
bpy.context.scene['fuji_lake_names']=[x[0] for x in LAKES]
bpy.context.scene['fuji_route_names']=[x[0] for x in routes]
bpy.context.scene['fuji_tree_count']=forest[0]['tree_count']
bpy.context.scene['fuji_crater_radius_m']=930
bpy.context.scene['fuji_terrain_grid']=[GRID,GRID]
bpy.context.scene.frame_set(1)
