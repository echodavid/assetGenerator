"""Componentes reutilizables para las demostraciones de Geometry V2."""
import math
import bpy
from mathutils import Vector

from geometry import box, cylinder, sphere, torus, material, cone
from curves import tube_mesh
from morphology import EntityGraph
from assembly import parent_keep_world
from articulated import float_cycle, rigid_chain, oscillate_joints
from roblox_effects import (add_roblox_light, add_roblox_particles,
                            add_roblox_beam, mark_roblox_neon)
from lighting import neon_curve


def _mat(name, color, metallic=0.0, roughness=0.45, emission=0.0):
    rgba = tuple(color) + (1.0,) if len(color) == 3 else tuple(color)
    mat = material(name, rgba, roughness=roughness, metallic=metallic)
    if emission:
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Emission Color'].default_value = (*color, 1)
        shader.inputs['Emission Strength'].default_value = emission
    return mat


def _ellipsoid(name, loc, scale, mat):
    obj = sphere(name, radius=1, segments=20, rings=12, location=loc)
    obj.scale = scale
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def _tube(name, points, radius, mat, smooth=True):
    obj = tube_mesh(name, points, [radius] * len(points), resolution=8, sides=8, smooth=smooth)
    obj.data.materials.append(mat)
    return obj


def _tapered_tube(name, points, radii, mat, sides=8):
    obj = tube_mesh(name, points, radii, resolution=10, sides=sides, smooth=True)
    obj.data.materials.append(mat)
    return obj


def _dragon_scale_mosaic(name, center, radii, material_set, longitudinal=11, around=9):
    """One editable mesh containing overlapping, domed scales on an ellipsoid."""
    cx, cy, cz = center
    rx, ry, rz = radii
    verts, faces, material_ids = [], [], []
    for row in range(longitudinal):
        t = -.84 + 1.68 * (row + .5) / longitudinal
        section = math.sqrt(max(.05, 1 - t * t))
        y = cy + ry * t
        half_length = ry * 1.68 / longitudinal * .43
        for col in range(around):
            theta = -2.25 + 4.5 * (col + .5) / around
            x = cx + rx * section * math.sin(theta)
            z = cz + rz * section * math.cos(theta)
            normal = Vector((math.sin(theta) / rx, t / ry, math.cos(theta) / rz)).normalized()
            along = Vector((0, 1, 0))
            across = Vector((math.cos(theta), 0, -math.sin(theta))).normalized()
            half_width = max(.052, rx * section * 4.5 / around * .40)
            # Rounded diamond with a raised center catches light as individual
            # keratin plates while remaining a single Roblox-efficient mesh.
            outline = [(-half_length, -.48), (-half_length*.58, -.92),
                       (half_length*.54, -.92), (half_length, -.34),
                       (half_length*.78, .72), (-half_length*.58, .84)]
            start = len(verts)
            for a, b in outline:
                p = Vector((x, y, z)) + along * a + across * (b * half_width) + normal * .008
                verts.append(tuple(p))
            verts.append(tuple(Vector((x, y, z)) + normal * .018))
            center_index = start + len(outline)
            for i in range(len(outline)):
                faces.append((start + i, start + (i + 1) % len(outline), center_index))
                material_ids.append((row * 3 + col) % len(material_set))
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for mat in material_set:
        mesh.materials.append(mat)
    for poly, material_index in zip(mesh.polygons, material_ids):
        poly.material_index = material_index
    return obj


def _dragon_spike_mesh(name, spikes, mat, sides=6):
    """Batch small tapered dorsal spines into one mesh."""
    verts, faces = [], []
    for x, y, z, radius, height in spikes:
        base = len(verts)
        for i in range(sides):
            angle = math.tau * i / sides
            verts.append((x + radius * math.cos(angle), y + radius * math.sin(angle), z))
        verts.append((x, y, z + height))
        tip = base + sides
        faces.append(tuple(base + i for i in reversed(range(sides))))
        faces.extend((base + i, base + (i + 1) % sides, tip) for i in range(sides))
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _dragon_claw_mesh(name, paws, mat, sides=5, scale=1.0):
    """Batch curved claw cones at every toe to preserve a low object count."""
    verts, faces = [], []
    for x, y, z, direction in paws:
        for toe in (-1, 0, 1):
            base = len(verts)
            toe_x = x + toe * .095
            toe_y = y - .045
            radius = (.046 if toe == 0 else .039) * scale
            for i in range(sides):
                angle = math.tau * i / sides
                verts.append((toe_x + radius * math.cos(angle), toe_y + radius * math.sin(angle), z + .045))
            # Talons point forward and slightly down, with a hooked tip.
            verts.append((toe_x, toe_y + direction * .17 * scale, z - .075 * scale))
            tip = base + sides
            # The tip lies below the XY base ring, so its outward winding is
            # the inverse of the upward-facing dorsal spikes.
            faces.append(tuple(base + i for i in range(sides)))
            faces.extend((base + (i + 1) % sides, base + i, tip) for i in range(sides))
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def dragon(parameters=None):
    """Metaprompt-driven, slender horned dragon with scales, claws and wings."""
    parameters = parameters or {}
    wing_span = float(parameters.get('wing_span', 2.32))
    scale_rows = parameters.get('scale_rows', 11)
    scale_courses = parameters.get('scale_courses', 9)
    slenderness = float(parameters.get('slenderness', 1.0))
    claw_scale = float(parameters.get('claw_scale', 1.0))
    for label,value,low,high in (('wing_span',wing_span,1.7,3.2),('slenderness',slenderness,.8,1.3),('claw_scale',claw_scale,.7,1.5)):
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError('{} debe estar entre {} y {}'.format(label,low,high))
    if isinstance(scale_rows,bool) or not isinstance(scale_rows,int) or not 6 <= scale_rows <= 20:
        raise ValueError('scale_rows debe ser entero entre 6 y 20')
    if isinstance(scale_courses,bool) or not isinstance(scale_courses,int) or not 6 <= scale_courses <= 16:
        raise ValueError('scale_courses debe ser entero entre 6 y 16')
    hide = _mat('Dragon deep jade hide', (0.045, 0.23, 0.15), .18, .38)
    scale_set = [_mat('Dragon scale {}'.format(label), color, .12, .46)
                 for label, color in (('dark',(0.035,.19,.12)),('mid',(.055,.255,.16)),('light',(.08,.31,.19)))]
    belly = _mat('Dragon pale ochre belly', (0.63, 0.40, 0.18), .04, .56)
    wing = _mat('Dragon burnt orange wing membrane', (0.39, 0.075, 0.035), .06, .52)
    gold = _mat('Dragon horn and talon ivory', (0.86, 0.66, 0.32), .22, .34)
    claw_mat = _mat('Dragon dark horn claws',(.27,.17,.075),.12,.38)
    root = bpy.data.objects.new('dragon_root', None); bpy.context.collection.objects.link(root)
    graph=EntityGraph('dragon',root)
    body_center, body_radii = (0, .05, 1.20), (.69/slenderness, 1.36, .43/slenderness)
    body = _ellipsoid('dragon_body', body_center, body_radii, hide)
    underside = _ellipsoid('dragon_belly', (0, -.12, .99), (.48, .98, .205), belly)
    neck = _ellipsoid('dragon_neck', (0, -.96, 1.48), (.32, .73, .30), hide)
    head = _ellipsoid('dragon_head', (0, -1.48, 1.67), (.45, .56, .39), hide)
    muzzle = _ellipsoid('dragon_muzzle', (0, -1.91, 1.43), (.30, .45, .18), belly)
    scale_mosaic = _dragon_scale_mosaic('dragon_individual_scales',body_center,body_radii,scale_set,scale_rows,scale_courses)
    neck_scales = _dragon_scale_mosaic('dragon_neck_scales',(0,-.96,1.48),(.32,.73,.30),scale_set,8,7)
    for component_id,obj,role,strategy in (
        ('torso',body,'primary organic volume','organic-surface'),
        ('belly',underside,'underside color region','surface-detail'),
        ('neck',neck,'neck volume','organic-surface'),
        ('head',head,'head volume','organic-surface'),
        ('muzzle',muzzle,'muzzle volume','organic-surface')):
        graph.add(component_id,obj,role,strategy)
    graph.add('body-scales',scale_mosaic,'overlapping armored scale plates','procedural-surface-mesh')
    graph.add('neck-scales',neck_scales,'small overlapping neck plates','procedural-surface-mesh')
    for side in (-1, 1):
        horn=_tapered_tube('dragon_horn_'+str(side),
            [(side*.23,-1.40,1.94),(side*.28,-1.42,2.12),(side*.34,-1.34,2.34),(side*.32,-1.14,2.53)],
            [.135,.115,.065,.004],gold)
        graph.add('horn_'+str(side),horn,'back-swept tapered cranial horn','organic-curve-mesh')
        socket=_ellipsoid('dragon_eye_socket_'+str(side),(side*.255,-1.975,1.79),(.098,.047,.084),_mat('Dragon eye socket rim',(.025,.065,.045),.05,.62))
        parent_keep_world(socket,root)
        eye = sphere('dragon_eye_' + str(side), .058, 16, 10, (side*.255,-2.012,1.79)); eye.data.materials.append(_mat('Dragon eye light ' + str(side), (1,.3,.04), emission=1.0)); mark_roblox_neon(eye,'#FF7A19'); graph.add('eye_'+str(side),eye,'recessed emissive eye','emissive-sphere')
        pupil=sphere('dragon_eye_slit_'+str(side),.034,12,8,(side*.255,-2.066,1.79)); pupil.scale=(.32,.22,1.0); pupil.data.materials.append(_mat('Dragon vertical pupil',(.008,.012,.008),roughness=.24))
        parent_keep_world(pupil,root)
        add_roblox_light(eye,'dragon_eye_glow_'+str(side),color='#FF7212',brightness=1.5,range_studs=8)
        nostril=sphere('dragon_nostril_'+str(side),.038,10,8,(side*.14,-2.30,1.48)); nostril.scale=(1,.4,.62); nostril.data.materials.append(_mat('Dragon nostril shadow',(.012,.035,.022),roughness=.8))
        parent_keep_world(nostril,root)
        # Broad, swept bat wing: enlarge the span well beyond the torso and
        # keep its membrane in a readable X/Z plane from the declared front.
        span_factor=wing_span/2.32
        pts=[(side*.42,.28,1.5),(side*1.18*span_factor,.18,2.28),(side*wing_span,.52,1.96),
             (side*1.95*span_factor,.60,1.57),(side*1.73*span_factor,.62,1.90),
             (side*1.36*span_factor,.54,1.35),(side*1.15*span_factor,.50,1.70),
             (side*.48,.44,1.37),(side*1.20*span_factor,.43,1.70)]
        wing_joint = bpy.data.objects.new('dragon_wing_joint_'+str(side), None)
        bpy.context.collection.objects.link(wing_joint)
        wing_joint.location = pts[0]
        wing_component = 'wing-pivot_'+str(side)
        graph.add(wing_component, wing_joint, 'shoulder flap pivot', 'rigid-joint')
        mesh=bpy.data.meshes.new('dragon_wing_'+str(side)+'_membrane_mesh')
        faces=[(8,i,(i+1)%8) for i in range(8)]
        if side < 0:
            faces=[tuple(reversed(face)) for face in faces]
        mesh.from_pydata(pts,[],faces); mesh.update()
        membrane=bpy.data.objects.new('dragon_wing_'+str(side),mesh); bpy.context.collection.objects.link(membrane)
        membrane.data.materials.append(wing); graph.add('wing_'+str(side),membrane,'wing membrane','surface-mesh',parent_id=wing_component)
        ribs=[]
        for rib_i,path in enumerate(((0,1,2),(0,1,4),(0,1,6),(0,1,7))):
            ribs.append(_tube('dragon_wing_rib_{}_{}'.format(side,rib_i),
                              [pts[index] for index in path], .028, gold, True))
        bpy.ops.object.select_all(action='DESELECT')
        for rib in ribs:
            rib.select_set(True)
        bpy.context.view_layer.objects.active=ribs[0]
        bpy.ops.object.join()
        ribs[0].name='dragon_wing_ribs_'+('L' if side < 0 else 'R')
        graph.add('wing-ribs_'+('L' if side < 0 else 'R'),ribs[0],
                  'batched wing fingers and support ribs','curve-tubes',parent_id=wing_component)
        for frame in (1, 7, 13, 19, 25):
            phase = 2 * math.pi * (frame - 1) / 24
            wing_joint.rotation_euler.y = side * 0.22 * math.sin(phase)
            wing_joint.keyframe_insert(data_path='rotation_euler', index=1, frame=frame)
        wing_joint.animation_data.action.name = 'dragon_wing_idle_' + ('L' if side < 0 else 'R')
    tail_pts=[(0,1.0,1.26),(0,1.75,1.08),(0,2.45,.91),(0,3.05,.80),(0,3.5,.72)]
    tail,joints,segs=rigid_chain('dragon_tail',tail_pts,.135,10)
    for seg in segs: seg.data.materials.append(hide)
    graph.add('tail',tail,'articulated tail','rigid-chain')
    tip=cone('dragon_tail_spade',.25,.48,6,location=(0,3.58,.72)); tip.rotation_euler[0]=-math.pi/2; tip.data.materials.append(gold); graph.add('tail_tip',tip,'spaded tail tip','hard-surface-detail')
    bpy.context.view_layer.update()
    parent_keep_world(tip, joints[-1])
    dorsal=[]
    for index in range(7):
        t=index/6
        y=-.92+2.18*t
        z=1.20+.43*math.sqrt(max(.05,1-(y-.05)**2/(1.36**2)))
        dorsal.append((0,y,z-.015,.09*(1-.3*t),.22*(1-.38*t)))
    tail_dorsal = [[] for _ in joints]
    for index in range(8):
        t=index/7
        y=1.18+2.12*t
        z=1.19-.46*t
        segment = min(range(len(joints)), key=lambda i: abs(y - (tail_pts[i][1] + tail_pts[i+1][1]) / 2))
        tail_dorsal[segment].append((0,y,z-.025,.074*(1-.58*t),.17*(1-.62*t)))
    dorsal_obj=_dragon_spike_mesh('dragon_dorsal_spines',dorsal,gold)
    graph.add('dorsal-spines',dorsal_obj,'tapered dorsal spines','batched-cones')
    for index, spines in enumerate(tail_dorsal):
        if spines:
            tail_spines = _dragon_spike_mesh('dragon_tail_spines_{}'.format(index), spines, gold)
            graph.add('tail-spines-{}'.format(index), tail_spines, 'tail segment spines', 'batched-cones')
            bpy.context.view_layer.update()
            parent_keep_world(tail_spines, joints[index])
    mouth=_tube('dragon_mouth_line',[(-.24,-2.31,1.29),(-.12,-2.34,1.27),(0,-2.35,1.265),(.12,-2.34,1.27),(.24,-2.31,1.29)],.014,_mat('Dragon mouth crease',(.045,.035,.025),roughness=.84))
    graph.add('mouth',mouth,'visible mouth crease','curve-detail')
    jaw=_ellipsoid('dragon_lower_jaw',(0,-2.01,1.285),(.235,.20,.075),belly)
    graph.add('lower-jaw',jaw,'lower jaw volume','organic-detail')
    for side in (-1,1):
        fang=cone('dragon_fang_'+str(side),.035,.14,6,location=(side*.19,-2.29,1.31)); fang.rotation_euler[0]=math.pi/2; fang.data.materials.append(gold)
        graph.add('fang_'+str(side),fang,'small visible fang','hard-surface-detail')
    oscillate_joints(joints,[.12]*len(joints),period=24,axis='Z')
    for joint in joints:
        joint.animation_data.action.name = 'dragon_tail_idle_' + joint.name
    claw_roots=[]
    for side in (-1,1):
        for label,points in (
            ('front',[(side*.43,-.40,1.12),(side*.58,-.49,.72),(side*.62,-.68,.22)]),
            ('hind',[(side*.44,.73,1.08),(side*.62,.95,.66),(side*.65,.72,.20)])):
            limb,joints,segments=rigid_chain('dragon_{}_leg_{}'.format(label,side),points,.092,8)
            for segment in segments: segment.data.materials.append(hide)
            graph.add('{}_leg_{}'.format(label,side),limb,'articulated limb','rigid-chain')
            foot_y=points[-1][1]
            paw=_ellipsoid('dragon_{}_paw_{}'.format(label,side),(side*.62,foot_y-.025,.17),(.145,.19,.085),hide)
            graph.add('{}_paw_{}'.format(label,side),paw,'three-toed paw','organic-detail')
            claw_roots.append((side*.62,foot_y-.08,.17,-1.0))
    claws=_dragon_claw_mesh('dragon_twelve_claws',claw_roots,claw_mat,scale=claw_scale)
    graph.add('claws',claws,'curved toe talons','batched-cones')
    bpy.context.scene.frame_start=1; bpy.context.scene.frame_end=25


def spectral_orb():
    energy=_mat('Orb cyan energy',(0.025,.5,1),.1,.2,2.5)
    dark=_mat('Orb dark shell',(.035,.09,.24),.65,.24)
    core=sphere('orb_core',.66,32,20,(0,0,1.5)); core.data.materials.append(energy)
    ring=torus('orb_ring',.94,.055,48,10,(0,0,1.5)); ring.rotation_euler=(.55,.25,0); ring.data.materials.append(energy); mark_roblox_neon(ring,'#21CEFF')
    ring2=torus('orb_ring_secondary',1.13,.035,48,8,(0,0,1.5)); ring2.rotation_euler=(1.0,-.45,.25); ring2.data.materials.append(dark)
    shell=sphere('orb_shell',.82,32,16,(0,0,1.5)); shell.scale.z=.83; shell.data.materials.append(dark)
    add_roblox_light(core,'orb_glow',color='#20BFFF',brightness=2.5,range_studs=18,
                     profile='breathing',period=2.4)
    add_roblox_particles(core,'orb_sparks','sparkle',color='#7CEBFF',rate=12)
    root=bpy.data.objects.new('orb_root',None); bpy.context.collection.objects.link(root)
    for obj in (core,ring,ring2,shell): obj.parent=root
    float_cycle(root,.18,period=24)
    bpy.context.scene.frame_start=1; bpy.context.scene.frame_end=25


def stone_golem():
    stone=_mat('Golem basalt',(.19,.23,.27),.45,.7)
    edge=_mat('Golem glowing runes',(.05,.8,.7),.15,.3,1.8)
    root=bpy.data.objects.new('golem_root',None); bpy.context.collection.objects.link(root)
    pelvis=box('golem_pelvis',(1.0,.68,.7),(0,0,.95),.12); pelvis.data.materials.append(stone); pelvis.parent=root
    torso=box('golem_torso',(1.3,.78,1.18),(0,0,1.85),.16); torso.data.materials.append(stone); torso.parent=root
    head=box('golem_head',(.82,.72,.72),(0,-.02,2.82),.11); head.data.materials.append(stone); head.parent=root
    for side in (-1,1):
        eye=sphere('golem_eye_'+str(side),.09,12,8,(side*.22,-.39,2.88)); eye.data.materials.append(edge); mark_roblox_neon(eye,'#54FFD2'); eye.parent=root
        add_roblox_light(eye,'golem_eye_glow_'+str(side),color='#54FFD2',brightness=1.3,range_studs=8)
        arm,joints,segs=rigid_chain('golem_arm_'+str(side),[(side*.65,0,2.22),(side*1.05,0,1.85),(side*1.35,-.04,1.18)],.24,8)
        for seg in segs: seg.data.materials.append(stone)
        arm.parent=root
        legs,joints2,segs2=rigid_chain('golem_leg_'+str(side),[(side*.34,0,.78),(side*.42,0,.28),(side*.44,-.05,.12)],.27,8)
        for seg in segs2: seg.data.materials.append(stone)
        legs.parent=root
        crystal=cone('golem_float_crystal_'+str(side),.17,.55,6,location=(side*1.6,.12,2.12)); crystal.data.materials.append(edge); crystal.parent=root
    float_cycle(bpy.data.objects['golem_float_crystal_-1'],.08,period=24)
    bpy.context.scene.frame_start=1; bpy.context.scene.frame_end=25


def skeleton():
    bone=_mat('Skeleton ivory',(.83,.79,.65),.05,.62)
    shadow=_mat('Skeleton sockets',(.035,.025,.03),.0,.55)
    root=bpy.data.objects.new('skeleton_root',None); bpy.context.collection.objects.link(root)
    # Rib arches lie in the front X/Z plane instead of horizontal torus planes.
    # This gives the silhouette unmistakable paired ribs and a real sternum.
    pelvis=_tube('skeleton_pelvis',[(0,-.01,.95),(-.23,-.01,.88),(-.38,-.01,.72),(-.25,-.01,.58),(0,-.01,.56),(.25,-.01,.58),(.38,-.01,.72),(.23,-.01,.88),(0,-.01,.95)],.085,bone)
    pelvis.parent=root
    for i,z in enumerate((1.22,1.47,1.72,1.97)):
        width=.40-i*.025
        pts=[(0,-.015,z+.1),(width*.55,-.04,z+.12),(width,-.07,z+.02),(width*.92,-.08,z-.09),(width*.58,-.07,z-.17),(0,-.04,z-.18)]
        rib=_tube('skeleton_rib_'+str(i),pts,.062,bone)
        mirrored=_tube('skeleton_rib_mirror_'+str(i),[(-x,y,h) for x,y,h in pts],.062,bone)
        rib.parent=root; mirrored.parent=root
    sternum=_tube('skeleton_sternum',[(0,-.13,1.15),(0,-.16,1.48),(0,-.16,1.78),(0,-.13,2.05)],.095,bone); sternum.parent=root
    for side in (-1,1):
        clavicle=_tube('skeleton_clavicle_'+str(side),[(0,-.1,2.05),(side*.23,-.12,2.12),(side*.48,-.09,2.04)],.07,bone); clavicle.parent=root
    spine=_tube('skeleton_spine',[(0,0,.95),(0,0,1.25),(0,0,1.6),(0,0,1.95),(0,0,2.2)],.12,bone)
    skull=sphere('skeleton_skull',.43,20,12,(0,0,2.5)); skull.scale=(.82,.72,1.05); skull.data.materials.append(bone); skull.parent=root
    jaw=_tube('skeleton_jaw',[( -.24,-.31,2.29),(-.2,-.34,2.2),(-.1,-.35,2.16),(0,-.35,2.15),(.1,-.35,2.16),(.2,-.34,2.2),(.24,-.31,2.29)],.065,bone); jaw.parent=root
    for side in (-1,1):
        eye=_ellipsoid('skeleton_socket_'+str(side),(side*.17,-.304,2.55),(.125,.045,.15),shadow); eye.parent=root
    nose=cone('skeleton_nasal_cavity',.072,.16,3,location=(0,-.315,2.38)); nose.rotation_euler[0]=math.pi; nose.data.materials.append(shadow); nose.parent=root
    tooth_mat=_mat('Skeleton teeth',(.94,.89,.74),.02,.45)
    for i,x in enumerate((-.17,-.105,-.035,.035,.105,.17)):
        tooth=cone('skeleton_tooth_'+str(i),.035,.105,6,location=(x,-.33,2.205)); tooth.rotation_euler[0]=math.pi; tooth.data.materials.append(tooth_mat); tooth.parent=root
    for side in (-1,1):
        arm,joints,segs=rigid_chain('skeleton_arm_'+str(side),[(side*.42,0,2.0),(side*.72,0,1.7),(side*.82,0,1.2),(side*.78,0,.94)],.075,8)
        for seg in segs: seg.data.materials.append(bone)
        arm.parent=root
        leg,joints,segs=rigid_chain('skeleton_leg_'+str(side),[(side*.19,0,.93),(side*.23,0,.48),(side*.24,0,.08)],.095,8)
        for seg in segs: seg.data.materials.append(bone)
        leg.parent=root
    spine.parent=root
    bpy.context.scene.frame_start=1; bpy.context.scene.frame_end=24


def stylized_humanoid():
    from generators import humanoid_rig
    humanoid_rig('stylized_humanoid',height=6.0)


def street_lamp():
    iron=_mat('Street lamp iron',(.12,.15,.18),.8)
    warm=_mat('Street lamp diffuser',(1,.64,.22),.05,.3,1.6)
    base=cylinder('street_lamp_base',.42,.18,24,(0,0,.09),bevel=.035); base.data.materials.append(iron)
    pole=cylinder('street_lamp_post',.13,4.1,16,(0,0,2.22),bevel=.025); pole.data.materials.append(iron)
    arm=_tube('street_lamp_arm',[(0,0,4.2),(0,-.5,4.35),(0,-1.0,4.25)],.11,iron)
    shade=cylinder('street_lamp_shade',.52,.16,24,(0,-1,4.08),bevel=.035); shade.data.materials.append(iron)
    bulb=sphere('street_lamp_bulb',.27,20,12,(0,-1,3.92)); bulb.scale.z=.35; bulb.data.materials.append(warm); mark_roblox_neon(bulb,'#FFB949')
    add_roblox_light(bulb,'street_lamp_spot',kind='spot',location=(0,0,-.08),color='#FFD28A',brightness=3,range_studs=28,angle=95,direction=(0,0,-1),shadows=True)
    add_roblox_light(shade,'street_lamp_surface',kind='surface',location=(0,0,-.08),face='Bottom',color='#FFD28A',brightness=1.2,range_studs=20,angle=120)


def industrial_spotlight():
    iron=_mat('Spotlight graphite',(.11,.13,.16),.78,.3)
    glow=_mat('Spotlight lens',(.62,.85,1),.15,.22,1.8)
    mount=box('spotlight_mount',(.7,.42,.22),(0,0,2.3),.08); mount.data.materials.append(iron)
    body=cylinder('spotlight_housing',.58,.85,24,(0,0,1.75),rotation=(math.pi/2,0,0),bevel=.06); body.data.materials.append(iron)
    lens=cylinder('spotlight_lens',.43,.06,24,(0,-.44,1.75),rotation=(math.pi/2,0,0)); lens.data.materials.append(glow); mark_roblox_neon(lens,'#B9E4FF')
    add_roblox_light(lens,'industrial_spot',kind='spot',location=(0,-.08,0),color='#C4E6FF',brightness=4,range_studs=36,angle=52,direction=(0,-1,0),shadows=True)


def neon_sign():
    frame=_mat('Neon sign casing',(.055,.065,.085),.55,.38)
    back=box('neon_backplate',(3.8,.24,1.65),(0,.18,1.25),.06); back.data.materials.append(frame)
    # Angular tube lettering, intentionally modeled as continuous paths.
    # Four angular glyphs built as separate open strokes. Splitting at turns
    # avoids bevel self-overlaps and exports cleanly as distinct neon strips.
    paths=[
        [(-1.55,0,.75),(-1.55,0,1.7)], [(-1.55,0,1.7),(-.98,0,.75)], [(-.98,0,.75),(-.98,0,1.7)],
        [(-.62,0,.75),(-.62,0,1.7)], [(-.62,0,1.7),(-.02,0,1.7)], [(-.62,0,1.23),(-.10,0,1.23)], [(-.62,0,.75),(-.02,0,.75)],
        [(.33,0,.75),(.33,0,1.7)], [(.33,0,1.7),(.91,0,1.7)], [(.91,0,1.7),(.91,0,.75)], [(.91,0,.75),(.33,0,.75)],
        [(1.24,0,.75),(1.24,0,1.7)], [(1.24,0,1.7),(1.84,0,.75)], [(1.84,0,.75),(1.84,0,1.7)]
    ]
    for i,path in enumerate(paths):
        obj,_=neon_curve('neon_letter_tube_'+str(i),path,radius=.045,
            color=(1,.12,.42,1),roblox_color='#FF2878',emission_strength=2.0,
            smooth=False,light_samples=0)
    add_roblox_light(back,'neon_ambient_left',location=(-1.1,-.24,1.25),color='#FF2D82',brightness=1.2,range_studs=10)
    add_roblox_light(back,'neon_ambient_right',location=(1.1,-.24,1.25),color='#FF2D82',brightness=1.2,range_studs=10)


def magic_crystal():
    crystal=_mat('Crystal amethyst',(.3,.12,.78),.28,.19,2.0)
    base_mat=_mat('Crystal pedestal',(.12,.11,.19),.72,.3)
    base=cylinder('crystal_pedestal',.72,.22,8,(0,0,.11),bevel=.035); base.data.materials.append(base_mat)
    profile=[[(.48,0,0),(-.48,0,0),(0,.48,0),(0,-.48,0)],
             [(.31,0,.72),(-.31,0,.72),(0,.31,.72),(0,-.31,.72)],
             [(0,0,1.7)] ]
    verts=[p for ring in profile for p in ring]
    faces=[]
    faces.extend([(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)])
    faces.extend([(4+i,4+(i+1)%4,8) for i in range(4)])
    mesh=bpy.data.meshes.new('CrystalMesh'); mesh.from_pydata(verts,[],faces); mesh.update()
    obj=bpy.data.objects.new('magic_crystal',mesh); bpy.context.collection.objects.link(obj); obj.location.z=.22; obj.data.materials.append(crystal); mark_roblox_neon(obj,'#9D6BFF')
    add_roblox_light(obj,'crystal_light',color='#8C55FF',brightness=2.4,range_studs=16)
    add_roblox_particles(obj,'crystal_motes','sparkle',color='#CBB4FF',rate=5)
    float_cycle(obj,.06,period=24)
    bpy.context.scene.frame_start=1; bpy.context.scene.frame_end=25


def portal():
    stone=_mat('Portal stone',(.13,.15,.2),.62,.5)
    energy=_mat('Portal energy field',(.025,.075,.32),.05,.3,.28)
    cyan=_mat('Portal cyan current',(.12,.68,1),.05,.25,1.3)
    violet=_mat('Portal violet current',(.48,.12,1),.05,.25,1.0)
    left=box('portal_left_pillar',(.36,.48,3.0),(-1.25,0,1.5),.08); left.data.materials.append(stone)
    right=box('portal_right_pillar',(.36,.48,3.0),(1.25,0,1.5),.08); right.data.materials.append(stone)
    lintel=box('portal_lintel',(2.85,.5,.38),(0,0,3.0),.08); lintel.data.materials.append(stone)
    # The torus default lies in XY. Rotate it upright so its hole faces the
    # portal viewer at -Y. Keep a visible gap under the lintel.
    ring=torus('portal_ring',.98,.085,48,10,(0,-.24,1.53)); ring.rotation_euler[0]=math.pi/2; ring.scale.z=1.34; ring.data.materials.append(cyan); mark_roblox_neon(ring,'#2CCBFF')
    disk=sphere('portal_surface',1,32,16,(0,.015,1.53)); disk.scale=(.86,.035,1.12); disk.data.materials.append(energy)
    # A pair of swept spiral strokes makes the field read as a gateway rather
    # than a featureless glowing oval. They stay clear of the masonry frame.
    for index,(offset,mat) in enumerate(((0.0,cyan),(math.pi,violet))):
        pts=[]
        for step in range(49):
            t=step/48
            angle=offset+t*math.pi*2.35
            radius=.08+.76*t
            pts.append((radius*math.cos(angle),-.055,1.53+radius*1.18*math.sin(angle)))
        swirl=_tube('portal_energy_swirl_'+str(index),pts,.027,mat)
    ring.scale.z=1.18
    add_roblox_light(disk,'portal_light',color='#2CBFFF',brightness=1.5,range_studs=18)
    add_roblox_particles(disk,'portal_particles','sparkle',location=(0,-.1,0),color='#79E5FF',rate=8)
    float_cycle(ring,.04,period=24,axis='Z')
    bpy.context.scene.frame_start=1; bpy.context.scene.frame_end=25
