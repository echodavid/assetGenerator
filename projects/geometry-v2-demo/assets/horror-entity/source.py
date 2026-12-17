"""Entidad estilizada sin rostro, con extremidades orgánicas y manos largas."""
import bpy
from geometry import sphere
from curves import tube_mesh
from assembly import parent_keep_world

mat = bpy.data.materials.new('charcoal')
mat.diffuse_color = (0.045,0.06,0.085,1)
mat.use_nodes = True
mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = mat.diffuse_color
root=bpy.data.objects.new('entity',None)
bpy.context.collection.objects.link(root)

def organic(name, points, radii):
    obj=tube_mesh(name,points,radii,resolution=8,sides=8)
    obj.data.materials.append(mat)
    parent_keep_world(obj,root)
    for face in obj.data.polygons: face.use_smooth=True
    return obj

def mass(name,position,scale):
    obj=sphere(name,radius=1,segments=24,rings=12,location=position)
    obj.scale=scale
    obj.data.materials.append(mat)
    parent_keep_world(obj,root)
    for face in obj.data.polygons: face.use_smooth=True

mass('torso',(0,0,2.12),(.28,.21,.83))
mass('head',(.08,-.02,3.18),(.23,.21,.40))
organic('neck',[(0,0,2.65),(.06,-.02,2.90),(.08,-.02,3.05)],[.14,.11,.12])
for side in (-1,1):
    y = -.08 if side == -1 else .09
    organic('arm_'+str(side),[(side*.12,0,2.65),(side*.43,y,2.02),(side*.55,y-.08,1.34),(side*.71,y-.18,.76)],[.14,.11,.075,.06])
    organic('leg_'+str(side),[(side*.10,0,1.64),(side*.20,y,.91),(side*.29,y-.05,.20)],[.14,.10,.055])
    organic('foot_'+str(side),[(side*.29,y-.05,.20),(side*.30,y-.24,.08),(side*.30,y-.42,.07)],[.08,.09,.025])
    mass('palm_'+str(side),(side*.72,y-.18,.69),(.10,.065,.16))
    for i in range(4):
        x=side*(.64+i*.055)
        organic('finger_{}_{}'.format(side,i),[(x,y-.18,.62),(x+side*.025,y-.20,.44),(x+side*.045,y-.22,.28+(i%2)*.04)],[.025,.019,.007])

# Unir solo las masas principales; las manos finas permanecen separadas.
from organic import voxel_union
main_parts = [bpy.data.objects[name] for name in ('torso','head','neck','arm_-1','arm_1','leg_-1','leg_1')]
body = voxel_union('unified_body', main_parts, voxel_size=0.065)
body.data.materials.append(mat)
parent_keep_world(body, root)
for polygon in body.data.polygons: polygon.use_smooth = True
for obj in main_parts: bpy.data.objects.remove(obj, do_unlink=True)
