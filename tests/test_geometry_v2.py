"""Pruebas de geometría expresiva ejecutadas en Blender real."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BLENDER = os.environ.get('BLENDER') or shutil.which('blender') or '/Volumes/david/Blender.app/Contents/MacOS/Blender'


@unittest.skipUnless(Path(BLENDER).is_file() and os.access(BLENDER, os.X_OK), 'Blender no disponible')
class GeometryV2Test(unittest.TestCase):
    def test_arbitrary_armature_distance_skinning_normalization_and_validation(self):
        script = '''
import sys
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--') + 1])
sys.path.insert(0, str(root / 'library' / 'blender'))
import bpy
from rigging import (create_armature, bind_weights_by_distance,
                     bind_weights_by_regions, normalize_weights, validate_skinning)

bones = [
    {'name':'root', 'head':(0,0,0), 'tail':(0,0,0.1), 'deform':False},
    {'name':'body', 'head':(0,0,0), 'tail':(0,0,1), 'parent':'root'},
    {'name':'neck', 'head':(0,0,1), 'tail':(0,0,2), 'parent':'body'},
    {'name':'left_leg', 'head':(1,0,0), 'tail':(1,0,1), 'parent':'root'},
]
rig = create_armature('test_creature_rig', bones)
assert rig.type == 'ARMATURE'
assert rig.data.bones['neck'].parent == rig.data.bones['body']
assert rig.data.bones['left_leg'].parent == rig.data.bones['root']
mesh_data = bpy.data.meshes.new('test_creature_mesh_data')
mesh_data.from_pydata([(0,0,.25), (0,0,1.7), (1,0,.5), (.5,0,.5)], [], [])
mesh = bpy.data.objects.new('test_creature_mesh', mesh_data)
bpy.context.collection.objects.link(mesh)
result = bind_weights_by_distance(mesh, rig, max_influences=2)
assert result['weight_method'] == 'inverse_segment_distance'
assert result['vertices'] == 4 and result['bones'] == 3
groups_before = sorted(group.name for group in mesh.vertex_groups)
modifiers_before = len(mesh.modifiers)
try:
    bind_weights_by_distance(mesh, rig, modifier_name=None)
    raise AssertionError('invalid distance binder modifier name accepted')
except ValueError as exc:
    assert 'modifier_name' in str(exc)
assert sorted(group.name for group in mesh.vertex_groups) == groups_before
assert len(mesh.modifiers) == modifiers_before
bad_weight_data = bpy.data.meshes.new('bad_weight_data')
bad_weight_data.from_pydata([(float('nan'),0,0)], [], [])
bad_weight_mesh = bpy.data.objects.new('bad_weight_mesh', bad_weight_data)
bpy.context.collection.objects.link(bad_weight_mesh)
try:
    bind_weights_by_distance(bad_weight_mesh, rig)
    raise AssertionError('non-finite vertex coordinate accepted by weight binder')
except ValueError as exc:
    assert 'coordenada no finita' in str(exc)
assert len(bad_weight_mesh.vertex_groups) == 0
assert len(bad_weight_mesh.modifiers) == 0
report = validate_skinning(mesh, rig, max_influences=2)
assert report['status'] == 'pass', report
assert report['armature_modifier']
assert not report['unweighted_vertices'] and not report['non_normalized_vertices']
assert all(len(vertex.groups) <= 2 for vertex in mesh.data.vertices)

body_group = mesh.vertex_groups['body']
body_group.add([0], .2, 'REPLACE')
report = validate_skinning(mesh, rig, max_influences=2)
assert report['status'] == 'fail' and report['non_normalized_vertices'], report
normalized = normalize_weights(mesh, rig)
assert not normalized['unweighted_vertices']
assert validate_skinning(mesh, rig, max_influences=2)['status'] == 'pass'

# Regional labels persist on the mesh and reject a nearby cross-limb influence.
regional_rig = create_armature('regional_test_rig', [
    {'name':'regional_root', 'head':(0,0,0), 'tail':(0,0,.1), 'deform':False},
    {'name':'left_region_bone', 'head':(-1,0,0), 'tail':(-1,0,1),
     'parent':'regional_root', 'region':'left'},
    {'name':'right_region_bone', 'head':(1,0,0), 'tail':(1,0,1),
     'parent':'regional_root', 'region':'right'},
])
regional_data = bpy.data.meshes.new('regional_data')
regional_data.from_pydata([(-1,0,.5), (1,0,.5)], [], [])
regional_mesh = bpy.data.objects.new('regional_mesh', regional_data)
bpy.context.collection.objects.link(regional_mesh)
regional_report = bind_weights_by_regions(
    regional_mesh, regional_rig, ['left', 'right'], max_influences=1)
assert regional_report['region_attribute']
assert validate_skinning(regional_mesh, regional_rig)['status'] == 'pass'
regional_mesh.vertex_groups['right_region_bone'].add([0], .25, 'REPLACE')
regional_validation = validate_skinning(regional_mesh, regional_rig)
assert regional_validation['status'] == 'fail', regional_validation
assert regional_validation['region_validation']['status'] == 'fail'
assert regional_validation['region_validation']['leaked_assignments'][0]['bones'] == ['right_region_bone']
region_names_key = regional_report['region_attribute'] + '_names'
weights_before_corrupt_normalize = [
    [(assignment.group, assignment.weight) for assignment in vertex.groups]
    for vertex in regional_mesh.data.vertices]
regional_mesh.data[region_names_key] = '{"1":"phantom_region","2":"right"}'
corrupt_region_report = validate_skinning(regional_mesh, regional_rig)
assert corrupt_region_report['status'] == 'fail', corrupt_region_report
assert corrupt_region_report['region_validation']['status'] == 'fail'
assert corrupt_region_report['region_validation']['metadata_error']
try:
    normalize_weights(regional_mesh, regional_rig)
    raise AssertionError('normalizer accepted stale semantic region metadata')
except ValueError as exc:
    assert 'metadatos regionales inválidos' in str(exc)
weights_after_corrupt_normalize = [
    [(assignment.group, assignment.weight) for assignment in vertex.groups]
    for vertex in regional_mesh.data.vertices]
assert weights_after_corrupt_normalize == weights_before_corrupt_normalize

extra = mesh.vertex_groups.new(name='orphan_bone')
extra.add([0], .1, 'REPLACE')
report = validate_skinning(mesh, rig, max_influences=3)
assert report['status'] == 'fail' and report['extra_groups'] == ['orphan_bone'], report
mesh.vertex_groups.remove(extra)

for invalid in (
    [{'name':'a','head':(0,0,0),'tail':(0,0,1),'parent':'missing'}],
    [{'name':'a','head':(0,0,0),'tail':(0,0,1),'parent':'b'},
     {'name':'b','head':(0,0,1),'tail':(0,0,2),'parent':'a'}],
    [{'name':'a','head':(0,0,0),'tail':(0,0,0)}],
):
    try:
        create_armature('invalid_rig', invalid)
        raise AssertionError('invalid armature accepted')
    except ValueError:
        assert bpy.data.objects.get('invalid_rig') is None
'''
        with tempfile.TemporaryDirectory(prefix='assetgen-rigging-test-') as temporary:
            script_path = Path(temporary) / 'rigging_check.py'
            script_path.write_text(script)
            env = os.environ.copy()
            env['BLENDER_USER_CONFIG'] = str(Path(temporary) / 'config')
            result = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(script_path),
                                     '--', str(ROOT)], capture_output=True, text=True,
                                    timeout=90, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    def test_motion_action_compiler_builds_complete_editable_rig_clips(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / 'schemas' / 'motion-actions.schema.json').read_text())
        Draft202012Validator.check_schema(schema)
        schema_validator = Draft202012Validator(schema)
        contract = {
            'version': 1, 'mode': 'hybrid', 'root': 'root',
            'bones': [
                {'name': 'root', 'head': [0,0,0], 'tail': [0,0,0.1], 'deform': False},
                {'name': 'head', 'head': [0,0,0], 'tail': [0,1,0], 'parent': 'root', 'deform': True},
            ],
            'clips': [{'name': 'turn', 'start': 1, 'end': 2, 'fps': 24, 'loop': False,
                       'root_motion': 'in_place', 'sample_count': 2,
                       'actions': [{'type': 'look_at', 'bones': ['head'], 'target': [1,0,0]}]}],
        }
        self.assertEqual(list(schema_validator.iter_errors(contract)), [])
        contract['clips'][0]['loop'] = True
        self.assertTrue(list(schema_validator.iter_errors(contract)))
        script = '''
import sys
from pathlib import Path
root=Path(sys.argv[sys.argv.index('--')+1])
sys.path.insert(0,str(root/'library'/'blender'))
import bpy
from rigging import compile_motion_actions, build_rig_motion
bones=[
 {'name':'root','head':(0,0,0),'tail':(0,0,.1),'deform':False},
 {'name':'body','head':(0,0,0),'tail':(0,0,1),'parent':'root','deform':True},
 {'name':'tail_1','head':(0,0,1),'tail':(0,0,2),'parent':'body','deform':True},
 {'name':'tail_2','head':(0,0,2),'tail':(0,0,3),'parent':'tail_1','deform':True},
 {'name':'wing','head':(0,0,1),'tail':(1,0,1),'parent':'body','deform':False,'roll':.3},
 {'name':'jaw','head':(0,0,1),'tail':(0,1,1),'parent':'body','deform':False},
]
spec={'version':1,'mode':'hybrid','root':'root','bones':bones,'clips':[
 {'name':'walk','start':1,'end':25,'fps':24,'loop':True,'root_motion':'in_place','sample_count':9,
  'actions':[{'type':'bend','bones':['tail_1','tail_2'],'axis':'y','amplitude':.3,'cycles':1,'phase_step_radians':.7},
             {'type':'flutter','bones':['wing'],'axis':'x','amplitude':.4,'cycles':2}]},
 {'name':'open-jaw','start':30,'end':38,'fps':24,'loop':False,'root_motion':'in_place','sample_count':9,
  'actions':[{'type':'open_close','bones':['jaw'],'axis':'x','amplitude':.6}]},
 {'name':'hover','start':40,'end':48,'fps':24,'loop':True,'root_motion':'preserve','sample_count':9,
  'actions':[{'type':'hover','bones':['root'],'axis':'z','amplitude':.2}]},
 {'name':'look','start':50,'end':58,'fps':24,'loop':False,'root_motion':'in_place','sample_count':5,
  'actions':[{'type':'look_at','bones':['jaw'],'target':[1,0,1]},
             {'type':'look_at','bones':['wing'],'target':[0,1,1]}]},
]}
compiled=compile_motion_actions(spec)
assert [clip['name'] for clip in compiled['clips']]==['walk','open-jaw','hover','look']
assert all(len(clip['tracks'])==len(bones) for clip in compiled['clips'])
assert all(track['keys'][0]['frame']==clip['start'] and track['keys'][-1]['frame']==clip['end']
           for clip in compiled['clips'] for track in clip['tracks'])
walk={track['bone']:track for track in compiled['clips'][0]['tracks']}
assert abs(walk['tail_1']['keys'][2]['rotation'][1]-.3)<1e-6
assert abs(walk['tail_2']['keys'][2]['rotation'][1]-.3*__import__('math').sin(__import__('math').pi/2+.7))<1e-6
assert abs(walk['wing']['keys'][1]['rotation'][0]-.4)<1e-6
assert compiled['clips'][1]['tracks'][-1]['keys'][4]['rotation'][0]>.59
assert abs(compiled['clips'][2]['tracks'][0]['keys'][2]['translation'][2]-.2)<1e-6
before=set(bpy.data.objects.keys())
for bad in (
 dict(spec, clips=[dict(spec['clips'][0], actions=[{'type':'teleport','bones':['root'],'axis':'x','amplitude':1}])]),
 dict(spec, clips=[dict(spec['clips'][0], actions=[{'type':'bend','bones':['missing'],'axis':'x','amplitude':1}])]),
 dict(spec, clips=[dict(spec['clips'][0], actions=[{'type':'hover','bones':['root'],'axis':'z','amplitude':1}])]),
 dict(spec, clips=[dict(spec['clips'][0], loop=True, actions=[{'type':'look_at','bones':['jaw'],'target':[1,0,1]}])]),
 dict(spec, clips=[dict(spec['clips'][0], loop=False, actions=[{'type':'look_at','bones':['jaw'],'target':[0,0,1]}])]),
):
 try: compile_motion_actions(bad); raise AssertionError('invalid action spec accepted')
 except ValueError: pass
assert set(bpy.data.objects.keys())==before
built=build_rig_motion(compiled, armature_name='compiled_motion_rig')
rig=built['armature']
scene=bpy.context.scene
scene.frame_set(7)
assert abs(rig.pose.bones['tail_1'].rotation_euler.y)>.29
scene.frame_set(4)
assert abs(rig.pose.bones['wing'].rotation_euler.x)>.39
rig.animation_data.action=built['clips'][1]['action']
scene.frame_set(34)
assert rig.pose.bones['jaw'].rotation_euler.x>.59
rig.animation_data.action=built['clips'][2]['action']
scene.frame_set(42)
assert rig.pose.bones['root'].location.z>.19
rig.animation_data.action=built['clips'][3]['action']
scene.frame_set(58)
jaw_direction=(rig.pose.bones['jaw'].tail-rig.pose.bones['jaw'].head).normalized()
wing_direction=(rig.pose.bones['wing'].tail-rig.pose.bones['wing'].head).normalized()
assert jaw_direction.x>.99, jaw_direction
assert wing_direction.y>.99, wing_direction
assert len(built['clips'])==4 and all(item['tracks']==len(bones) for item in built['clips'])
'''
        with tempfile.TemporaryDirectory(prefix='assetgen-motion-actions-') as temporary:
            script_path=Path(temporary)/'motion_actions_check.py'
            script_path.write_text(script)
            env=os.environ.copy()
            env['BLENDER_USER_CONFIG']=str(Path(temporary)/'config')
            result=subprocess.run([BLENDER,'--background','--factory-startup','--python-exit-code','1',
                                   '--python',str(script_path),'--',str(ROOT)],capture_output=True,text=True,
                                  timeout=120,env=env)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_rigged_pose_validator_samples_stretch_collapse_and_restores_frame(self):
        script = '''
import sys
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--') + 1])
sys.path.insert(0, str(root / 'library' / 'blender'))
import bpy
from geometry import box
from rigging import create_armature, bind_weights_by_distance
from animation_validation import inspect_rigged_deformation

rig = create_armature('pose_test_rig', [
    {'name':'root', 'head':(0,0,0), 'tail':(0,0,0.1), 'deform':False},
    {'name':'body', 'head':(0,0,0), 'tail':(0,0,1), 'parent':'root'},
    {'name':'neck', 'head':(0,0,1), 'tail':(0,0,2), 'parent':'body'},
])
mesh = box('pose_test_mesh', (1,1,2), location=(0,0,1))
bind_weights_by_distance(mesh, rig, max_influences=2)
neck = rig.pose.bones['neck']
neck.rotation_mode = 'XYZ'
for frame, angle in ((1,0.0), (7,1.2), (13,0.0)):
    neck.rotation_euler.y = angle
    neck.keyframe_insert(data_path='rotation_euler', frame=frame)
bpy.context.scene.frame_set(3)
report = inspect_rigged_deformation(mesh, rig, [1,7,13], min_edge_ratio=.01,
                                     max_edge_ratio=5.0, max_displacement_ratio=2.0)
assert report['status'] == 'pass', report
assert report['poses'][1]['max_displacement'] > .1, report
assert report['poses'][1]['max_edge_ratio'] > 1.01, report
assert bpy.context.scene.frame_current == 3
collapsed = inspect_rigged_deformation(mesh, rig, [1,7,13], min_edge_ratio=.99,
                                       max_edge_ratio=5.0, max_displacement_ratio=2.0)
assert collapsed['status'] == 'fail', collapsed
assert any('Colapso' in error for error in collapsed['errors']), collapsed
assert bpy.context.scene.frame_current == 3
try:
    inspect_rigged_deformation(mesh, rig, [1,1])
    raise AssertionError('duplicated frames accepted')
except ValueError:
    pass
'''
        with tempfile.TemporaryDirectory(prefix='assetgen-pose-test-') as temporary:
            script_path = Path(temporary) / 'pose_check.py'
            script_path.write_text(script)
            env = os.environ.copy()
            env['BLENDER_USER_CONFIG'] = str(Path(temporary) / 'config')
            result = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(script_path),
                                     '--', str(ROOT)], capture_output=True, text=True,
                                    timeout=90, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dragon_metaprompt_generator_produces_parametric_detail(self):
        with tempfile.TemporaryDirectory(prefix='assetgen-dragon-test-') as temporary:
            temp = Path(temporary)
            project = ROOT / 'projects' / 'geometry-v2-demo'
            asset = project / 'assets' / 'dragon'
            metadata = __import__('json').loads((asset / 'asset.json').read_text())
            self.assertIn('metaprompt.md', ' '.join(metadata['dependencies']))
            self.assertIn('escamas', (asset / 'metaprompt.md').read_text().lower())
            script = temp / 'dragon_check.py'
            script.write_text('''
import sys, bpy
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--') + 1])
sys.path.insert(0, str(root / 'library' / 'blender'))
sys.path.insert(0, str(root / 'projects' / 'geometry-v2-demo'))
from showcase import dragon
dragon({'wing_span': 2.7, 'scale_rows': 13, 'scale_courses': 10,
        'slenderness': 1.15, 'claw_scale': 1.1})
assert len(bpy.data.objects['dragon_individual_scales'].data.polygons) > 500
assert len(bpy.data.objects['dragon_neck_scales'].data.polygons) > 250
assert sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type == 'MESH' and (o.name == 'dragon_dorsal_spines' or o.name.startswith('dragon_tail_spines_'))) >= 100
assert len(bpy.data.objects['dragon_twelve_claws'].data.polygons) >= 72
dragon_root = bpy.data.objects['dragon_root']
for mesh in (obj for obj in bpy.context.scene.objects
             if obj.type == 'MESH' and obj.name.startswith('dragon_')):
    ancestor = mesh
    while ancestor.parent is not None:
        ancestor = ancestor.parent
    assert ancestor == dragon_root, mesh.name
assert len(bpy.data.objects['dragon_wing_1'].data.polygons) == 8
assert len(bpy.data.objects['dragon_wing_-1'].data.polygons) == 8
for side, label in ((-1, 'L'), (1, 'R')):
    ribs = bpy.data.objects['dragon_wing_ribs_' + label]
    assert ribs.parent == bpy.data.objects['dragon_wing_joint_' + str(side)]
    assert len(ribs.data.polygons) > 100
    assert not any(bpy.data.objects.get('dragon_wing_rib_{}_{}'.format(side, index))
                   for index in range(4))
tip = bpy.data.objects['dragon_tail_spade']
tail_spines = [o for o in bpy.context.scene.objects if o.name.startswith('dragon_tail_spines_')]
assert tip.parent == bpy.data.objects['dragon_tail_joint_3'] and len(tail_spines) >= 3
bpy.context.scene.frame_set(1)
rest = tip.matrix_world.translation.copy()
local = tip.parent.matrix_world.inverted() @ rest
bpy.context.scene.frame_set(7)
assert (tip.matrix_world.translation - rest).length > .05
assert (tip.parent.matrix_world.inverted() @ tip.matrix_world.translation - local).length < 1e-5
for spine in tail_spines:
    assert spine.parent.name.startswith('dragon_tail_joint_')
assert len([o for o in bpy.context.scene.objects
            if o.type == 'MESH' and o.name.startswith('dragon_')]) <= 48
''')
            env = os.environ.copy()
            env['BLENDER_USER_CONFIG'] = str(temp / 'config')
            result = subprocess.run([BLENDER, '--background', '--factory-startup',
                                     '--python-exit-code', '1', '--python', str(script),
                                     '--', str(ROOT)], capture_output=True, text=True,
                                    timeout=90, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_curves_and_loft_in_blender(self):
        script = '''
import sys
sys.path.insert(0, sys.argv[sys.argv.index('--')+1])
import bpy
import math
from curves import tube, tube_mesh
from surfaces import loft, membrane, resample_sweep, revolve, sweep
from materials import _png_dimensions
from rigging import create_armature, bind_weights_by_sections
from assembly import anchor, connect_at_offset
from articulated import (rigid_chain, oscillate_joints, float_cycle,
                         animate_rigid_gait_ik, solve_fabrik)
from animation_validation import inspect_loop, inspect_deformation
from organic import mesh_geometry_sha256, voxel_union
from implicit_geometry import (sphere as sdf_sphere, torus as sdf_torus,
                               offset as sdf_offset, transformed as sdf_transformed,
                               smooth_union, mesh_from_sdf,
                               vertex_regions_from_fields)
from deformation import hem_wave
from geometry import sphere
from morphology import EntityGraph
from lighting import neon_curve
one = sphere('fusion_one', radius=0.6, location=(0,0,0))
two = sphere('fusion_two', radius=0.6, location=(0.7,0,0))
fused = voxel_union('fusion', [one,two], voxel_size=0.12)
assert fused.type == 'MESH' and len(fused.data.polygons) > 0
import json
union_report = json.loads(fused['voxel_union_report'])
assert union_report['status'] == 'pass'
assert [record['object'] for record in union_report['source_objects']] == ['fusion_one', 'fusion_two']
assert union_report['estimated_grid_cells'] > 0
assert union_report['output']['boundary_edges'] == 0
assert union_report['output']['nonmanifold_edges'] == 0
assert union_report['output']['connected_shells'] == 1
assert union_report['output']['degenerate_faces'] == 0
assert union_report['output']['nonfinite_vertices'] == 0
assert union_report['output']['signed_volume'] > union_report['output']['volume_tolerance']
assert union_report['output']['geometry_sha256'] == mesh_geometry_sha256(fused.data)
assert union_report['output']['object_world_matrix'] == [
    float(value) for row in fused.matrix_world for value in row]
original_hash = mesh_geometry_sha256(fused.data)
original_coordinate = fused.data.vertices[0].co.copy()
fused.data.vertices[0].co.x += 0.001
assert mesh_geometry_sha256(fused.data) != original_hash
fused.data.vertices[0].co = original_coordinate
import bmesh
bm = bmesh.new(); bm.from_mesh(fused.data)
assert all(edge.is_manifold for edge in bm.edges)
unseen = set(bm.verts); components = 0
while unseen:
    components += 1
    stack = [unseen.pop()]
    while stack:
        for edge in stack.pop().link_edges:
            for vertex in edge.verts:
                if vertex in unseen:
                    unseen.remove(vertex); stack.append(vertex)
assert components == 1, components
bm.free()
assert bpy.data.objects.get('fusion_one') is one and bpy.data.objects.get('fusion_two') is two
try:
    voxel_union('too_dense', [one,two], voxel_size=0.001, max_cells=1000)
    raise AssertionError('unbounded grid accepted')
except ValueError: pass
assert bpy.data.objects.get('too_dense') is None
entity_root = bpy.data.objects.new('unusual_entity_root', None)
bpy.context.scene.collection.objects.link(entity_root)
entity_graph = EntityGraph('unusual_entity', entity_root)
core = sphere('entity_core', radius=0.4)
entity_graph.add('core', core, 'asymmetric primary mass', 'organic-surface')
eye = sphere('entity_eye', radius=0.08, location=(0,-0.4,0.2))
entity_graph.add('eye', eye, 'single emissive sensor', 'emissive-component', parent_id='core')
assert eye.parent == core and core['entity_component_id'] == 'core'
assert entity_graph.manifest()[1]['parent'] == 'core'
neon, sampled_lights = neon_curve('energy_path', [(0,0,0),(0,1,0),(1,1,0)],
                                  radius=0.05, light_samples=2)
assert neon.type == 'MESH' and neon.get('roblox_neon') == '#35E7FF'
assert len(sampled_lights) == 2
try:
    neon_curve('over_budget_neon', [(0,0,0),(1,0,0)], light_samples=9)
    raise AssertionError('neon light budget was not enforced')
except ValueError: pass
assert bpy.data.objects.get('over_budget_neon') is None
root, joints, segments = rigid_chain('leg', [(0,0,0),(0,0,1),(1,0,1)], radius=0.1)
assert len(joints) == len(segments) == 2
assert joints[1].parent == joints[0] and segments[1].parent == joints[1]
assert (joints[1].matrix_world.translation - __import__('mathutils').Vector((0,0,1))).length < 1e-5
try:
    animate_rigid_gait_ik(root, [], create_tip_anchors='false')
    raise AssertionError('non-boolean create_tip_anchors accepted')
except ValueError as exc:
    assert 'debe ser booleano' in str(exc)
fabrik = solve_fabrik([(0,0,0), (1,0,0), (2,1,0)], (1.5,1,0),
                      segment_lengths=[1.0, 2**0.5])
assert fabrik['converged'] and fabrik['reachable']
assert max(fabrik['segment_errors']) < 1e-4
try:
    solve_fabrik([(0,0,0), (0,0,0), (1,0,0)], (1,1,0),
                 segment_lengths=[1.0, 1.0])
    raise AssertionError('FABRIK accepted a zero-direction initial segment')
except ValueError as exc:
    assert 'dirección no nula' in str(exc)
oscillate_joints([joints[0]], [0.2], period=24, axis='Y')
bpy.context.scene.frame_set(3, subframe=0.25)
report = inspect_loop([joints[0]], 1, 25, samples=9)
assert report['loop_closed'] and report['objects'][0]['max_rotation_radians'] > 0.1
assert bpy.context.scene.frame_current == 3 and abs(bpy.context.scene.frame_subframe - 0.25) < 1e-5
assert not inspect_loop([joints[0]], 1, 7, samples=3)['loop_closed']
float_obj = bpy.data.objects.new('float_test', None)
bpy.context.collection.objects.link(float_obj)
float_cycle(float_obj, amplitude=0.3, period=24)
float_report = inspect_loop([float_obj], 1, 25)
assert float_report['loop_closed'] and float_report['objects'][0]['max_translation'] > 0.29
scale_obj = bpy.data.objects.new('scale_test', None)
bpy.context.collection.objects.link(scale_obj)
scale_obj.scale = (1, 1, 1)
scale_obj.keyframe_insert(data_path='scale', frame=1)
scale_obj.scale = (2, 1, 1)
scale_obj.keyframe_insert(data_path='scale', frame=25)
scale_report = inspect_loop([scale_obj], 1, 25)
assert not scale_report['loop_closed'] and scale_report['objects'][0]['scale_gap'] > 0.9
bpy.context.scene.frame_set(1)
start_rot = joints[0].rotation_euler.y
bpy.context.scene.frame_set(7)
assert abs(joints[0].rotation_euler.y - start_rot) > 0.1
bpy.context.scene.frame_set(25)
assert abs(joints[0].rotation_euler.y - start_rot) < 1e-5
joints[0].animation_data_clear()
joints[0].rotation_euler.y = 1.5707963267948966
bpy.context.view_layer.update()
assert (joints[1].matrix_world.translation - __import__('mathutils').Vector((1,0,0))).length < 1e-5
try:
    rigid_chain('bad_chain', [(0,0,0),(0,0,0)])
    raise AssertionError('zero length accepted')
except ValueError: pass
assert bpy.data.objects.get('bad_chain') is None
parent = bpy.data.objects.new('anchor_parent', None)
bpy.context.collection.objects.link(parent)
parent.rotation_euler.z = 1.5707963267948966
target = anchor(parent, 'target', (0,0,0))
child = bpy.data.objects.new('anchor_child', None)
bpy.context.collection.objects.link(child)
source = anchor(child, 'source', (1,0,0))
connect_at_offset(child, source, target, (2,0,0))
assert (source.matrix_world.translation - target.matrix_world @ __import__('mathutils').Vector((2,0,0))).length < 1e-5
assert abs(source.matrix_world.translation.y - 2) < 1e-5
before = child.matrix_world.copy()
try:
    connect_at_offset(child, source, target, (float('nan'), 0, 0))
    raise AssertionError('invalid offset accepted')
except ValueError: pass
assert child.matrix_world == before
try:
    connect_at_offset(child, source, source, (0,0,0))
    raise AssertionError('cyclic target accepted')
except ValueError: pass
assert child.matrix_world == before
wave = loft('wave', [[(1,0,0),(0,1,0),(-1,0,0)],[(1,0,1),(0,1,1),(-1,0,1)]])
hem_wave(wave, amplitude=0.2, frequency=1, height=1, period=24)
def evaluated_positions(frame):
    bpy.context.scene.frame_set(frame)
    evaluated = wave.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    positions = [v.co.copy() for v in mesh.vertices]
    evaluated.to_mesh_clear()
    return positions
w0,w1,w2 = (evaluated_positions(f) for f in (1,7,25))
assert max((a-b).length for a,b in zip(w0,w1)) > 0.19
assert max((a-b).length for a,b in zip(w0,w2)) < 1e-5
deform_report = inspect_deformation(wave, 1, 25)
assert deform_report['loop_closed'] and deform_report['max_displacement'] > 0.19
assert not inspect_deformation(wave, 1, 7)['loop_closed']
c = tube('curve', [(0,0,0),(0,0,1),(1,0,2)], [0.4,0.2,0.1])
assert c.type == 'CURVE' and len(c.data.splines[0].bezier_points) == 3
assert abs(c.data.splines[0].bezier_points[0].radius-0.4) < 1e-5
m = tube_mesh('mesh', [(0,0,0),(0,0,2)], [0.4,0.1], smooth=False)
assert m.type == 'MESH' and len(m.data.polygons) > 0
bm = bmesh.new(); bm.from_mesh(m.data)
assert all(edge.is_manifold for edge in bm.edges), 'tube caps must connect to side'
bm.free()
z = [v.co.z for v in m.data.vertices]
assert min(z) < 0.01 and max(z) > 1.99
for scale in (1e-5, 1.0, 1e4):
    for smooth in (False, True):
        for caps in (False, True):
            obj = tube_mesh('scaled_tube_%s_%s_%s' % (scale, smooth, caps),
                            [(0,0,0), (0,0,2*scale)], [0.04*scale, 0.01*scale],
                            smooth=smooth, caps=caps)
            bm = bmesh.new(); bm.from_mesh(obj.data)
            boundary = [edge for edge in bm.edges if edge.is_boundary]
            assert all(edge.is_manifold or edge.is_boundary for edge in bm.edges)
            assert (not boundary) if caps else (len(boundary) > 0)
            assert all(face.calc_area() > 1e-20 * scale * scale for face in bm.faces)
            if caps:
                assert bm.calc_volume(signed=True) > 0
            bm.free()
s = loft('membrane', [[(0,0,0),(0,1,0),(0,2,0)],[(1,0,0),(1,1,1),(1,2,0)]])
assert len(s.data.vertices) == 6 and len(s.data.polygons) == 2
wing = membrane('wing_membrane', [(0,0,0),(0,2,0)], [(2,0,0),(1.5,2,0)],
                chord_segments=4, span_subdivisions=2, camber=0.2)
assert len(wing.data.vertices) == 15 and len(wing.data.polygons) == 8
assert max(vertex.co.z for vertex in wing.data.vertices) > 0.19
def forbidden_membrane_point():
    raise AssertionError('membrane consumed an over-budget station point')
    yield 0
try:
    membrane('early_budget_membrane', [(0,0,0),(0,1,0),(0,2,0),(0,3,0),
                                       forbidden_membrane_point()],
             [(1,0,0),(1,1,0),(1,2,0),(1,3,0)],
             chord_segments=4, max_vertices=20)
    raise AssertionError('over-budget membrane accepted')
except ValueError: pass
assert bpy.data.objects.get('early_budget_membrane') is None
try:
    membrane('overflow_camber_membrane', [(0,0,1),(0,1,1)],
             [(1,0,1),(1,1,1)], chord_segments=2,
             camber=3.4028234663852886e38 * 2)
    raise AssertionError('membrane camber outside Blender mesh range accepted')
except ValueError: pass
assert bpy.data.objects.get('overflow_camber_membrane') is None
vase = revolve('vase', [(0.5,0), (1,1), (0.7,2)], segments=12, cap_start=True, cap_end=True)
assert len(vase.data.vertices) == 36 and len(vase.data.polygons) == 26
assert sum(1 for p in vase.data.polygons if len(p.vertices) == 12) == 2
vase_bm = bmesh.new(); vase_bm.from_mesh(vase.data)
assert all(edge.is_manifold for edge in vase_bm.edges)
assert vase_bm.calc_volume(signed=True) > 0
vase_bm.free()
try:
    revolve('invalid_cap_flag', [(0.5,0), (1,1)], segments=8, cap_start=1)
    raise AssertionError('non-boolean revolve cap accepted')
except ValueError: pass
def forbidden_revolve_profile_point():
    raise AssertionError('revolve consumed an over-budget profile point')
    yield 1
try:
    revolve('early_budget_revolve', [(1,0), (1,1),
                                    forbidden_revolve_profile_point()],
            segments=3, max_vertices=6)
    raise AssertionError('over-budget revolve accepted')
except ValueError: pass
concave_capped = sweep(
    'concave_capped_sweep', [(0,0,0), (0,0,2)],
    [(-1,-1),(1,-1),(1,0),(0,0),(0,1),(-1,1)],
    closed_profile=True, cap_start=True, cap_end=True)
concave_bm = bmesh.new(); concave_bm.from_mesh(concave_capped.data)
assert all(edge.is_manifold for edge in concave_bm.edges)
assert concave_bm.calc_volume(signed=True) > 0
concave_bm.free()
try:
    revolve('over_budget_revolve', [(0.5,0), (1,1), (0.7,2)],
            segments=12, max_vertices=35)
    raise AssertionError('over-budget revolve accepted')
except ValueError: pass
bar = sweep('bar', [(0,0,0), (0,0,1), (1,0,2)], [(-1,-1),(1,-1),(1,1),(-1,1)], scales=[0.5,0.25,0.1])
assert len(bar.data.vertices) == 12 and len(bar.data.polygons) == 8
smooth_bar = sweep('smooth_bar', [(0,0,0), (0,0,1), (1,0,2)], [(-1,-1),(1,-1),(1,1),(-1,1)], scales=[0.5,0.25,0.1], subdivisions=4)
assert len(smooth_bar.data.vertices) == 36 and len(smooth_bar.data.polygons) == 32
assert abs((smooth_bar.data.vertices[0].co - smooth_bar.data.vertices[1].co).length - 1) < 1e-5
assert abs((smooth_bar.data.vertices[32].co - smooth_bar.data.vertices[33].co).length - 0.2) < 1e-5
retopo_material = bpy.data.materials.new('retopo_uniform_material')
smooth_bar.data.materials.append(retopo_material)
retopo_bar = resample_sweep('retopo_bar', smooth_bar, longitudinal_segments=4)
assert len(retopo_bar.data.vertices) == 20 and len(retopo_bar.data.polygons) == 16
retopo_parameters = [item.value for item in retopo_bar.data.attributes['asset_sweep_parameter'].data]
assert retopo_parameters == sorted(retopo_parameters)
assert retopo_bar['sweep_retopology_report']['source_sections'] == 9
assert retopo_bar['sweep_retopology_report']['target_sections'] == 5
assert retopo_bar['sweep_retopology_report']['geometry_sha256'] == mesh_geometry_sha256(retopo_bar.data)
assert retopo_bar['sweep_retopology_report']['mesh_quality']['triangle_count'] == len(retopo_bar.data.loop_triangles)
assert 0 <= retopo_bar['sweep_retopology_report']['mesh_quality']['minimum_quality'] <= 1
assert len(smooth_bar.data.materials) == len(retopo_bar.data.materials) == 1
assert retopo_bar.data.materials[0] == retopo_material
assert len(retopo_bar.data.uv_layers) == 1
retopo_uv = retopo_bar.data.uv_layers['UVMap']
assert all(math.isfinite(value) and 0 <= value <= 1
           for loop in retopo_uv.data for value in loop.uv)
assert len(smooth_bar.data.vertices) == 36
try:
    resample_sweep('bad_uv_margin', smooth_bar, 4, uv_margin=0.6)
    raise AssertionError('invalid UV margin accepted')
except ValueError: pass
assert bpy.data.objects.get('bad_uv_margin') is None
try:
    resample_sweep('over_budget_faces', smooth_bar, 4, max_faces=15)
    raise AssertionError('over-budget resampled faces accepted')
except ValueError: pass
assert bpy.data.objects.get('over_budget_faces') is None
try:
    resample_sweep('over_budget_loops', smooth_bar, 4, max_loops=63)
    raise AssertionError('over-budget resampled loops accepted')
except ValueError: pass
assert bpy.data.objects.get('over_budget_loops') is None
adaptive_bar = sweep('adaptive_bar', [(0,0,0), (0,0,1), (1,0,2)],
                     [(-1,-1),(1,-1),(1,1),(-1,1)], subdivisions='adaptive',
                     adaptive_error=0.0001, max_adaptive_subdivisions=8)
assert 12 < len(adaptive_bar.data.vertices) <= 68
parameter_attribute = adaptive_bar.data.attributes['asset_sweep_parameter']
parameters = [item.value for item in parameter_attribute.data]
assert parameters[0] == 0 and parameters[-1] == 1
assert parameters == sorted(parameters)
sweep_rig = create_armature('sweep_parameter_rig', [
    {'name':'sweep_root', 'head':(0,0,0), 'tail':(0,0,0.1), 'deform':False},
    {'name':'sweep_bone_0', 'head':(0,0,0), 'tail':(0,0,1), 'parent':'sweep_root'},
    {'name':'sweep_bone_1', 'head':(0,0,1), 'tail':(1,0,2), 'parent':'sweep_bone_0'},
])
binding = bind_weights_by_sections(adaptive_bar, sweep_rig, [
    {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
    {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
], max_influences=2, transition=0.05)
assert binding['coordinate_source'] == 'mesh_attribute'
region_span_rig = create_armature('region_span_rig', [
    {'name':'region_span_root', 'head':(0,0,0), 'tail':(0,0,0.1), 'deform':False},
    {'name':'region_a_start', 'head':(0,0,0.1), 'tail':(0,0,0.3),
     'parent':'region_span_root', 'region':'region_a'},
    {'name':'region_b_neighbor', 'head':(0,0,0.3), 'tail':(0,0,0.5),
     'parent':'region_span_root', 'region':'region_b'},
    {'name':'region_c_middle', 'head':(0,0,0.5), 'tail':(0,0,0.7),
     'parent':'region_span_root', 'region':'region_c'},
    {'name':'region_d_neighbor', 'head':(0,0,0.7), 'tail':(0,0,0.9),
     'parent':'region_span_root', 'region':'region_d'},
    {'name':'region_a_end', 'head':(0,0,0.9), 'tail':(0,0,1.1),
     'parent':'region_span_root', 'region':'region_a'},
])
region_span_mesh = adaptive_bar.copy()
region_span_mesh.data = adaptive_bar.data.copy()
bpy.context.collection.objects.link(region_span_mesh)
region_span_binding = bind_weights_by_sections(region_span_mesh, region_span_rig, [
    {'start':0, 'end':0.2, 'bone':'region_a_start'},
    {'start':0.2, 'end':0.4, 'bone':'region_b_neighbor'},
    {'start':0.4, 'end':0.6, 'bone':'region_c_middle'},
    {'start':0.6, 'end':0.8, 'bone':'region_d_neighbor'},
    {'start':0.8, 'end':1, 'bone':'region_a_end'},
], transition=0.02)
region_span_attribute = region_span_binding['region_attribute']
region_span_names = json.loads(region_span_mesh.data[region_span_attribute + '_names'])
region_span_allowed = json.loads(
    region_span_mesh.data[region_span_attribute + '_allowed_bones'])
assert region_span_names['1'] == 'region_a'
assert 'region_c_middle' not in region_span_allowed['region_a']
sparse_span_rig = create_armature('sparse_span_rig', [
    {'name':'sparse_root', 'head':(0,0,0), 'tail':(0,0,0.1), 'deform':False},
    {'name':'used_span_bone', 'head':(0,0,0.1), 'tail':(0,0,1), 'parent':'sparse_root'},
    {'name':'unused_span_bone', 'head':(1,0,0.1), 'tail':(1,0,1), 'parent':'sparse_root'},
])
sparse_span_mesh = s.copy()
sparse_span_mesh.data = s.data.copy()
bpy.context.collection.objects.link(sparse_span_mesh)
bind_weights_by_sections(sparse_span_mesh, sparse_span_rig, [
    {'start':0, 'end':1, 'bone':'used_span_bone'},
], section_coordinates=[0,0.2,0.4,0.6,0.8,1])
assert sparse_span_mesh.vertex_groups.get('used_span_bone') is not None
assert sparse_span_mesh.vertex_groups.get('unused_span_bone') is None
section_groups_before = sorted(group.name for group in adaptive_bar.vertex_groups)
section_modifiers_before = len(adaptive_bar.modifiers)
stored_parameters = [item.value for item in parameter_attribute.data]
profile_vertices = adaptive_bar['sweep_profile_vertices']
for index in range(profile_vertices):
    parameter_attribute.data[profile_vertices + index].value = stored_parameters[index]
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ])
    raise AssertionError('repeated sweep ring parameters accepted')
except ValueError: pass
for item, value in zip(parameter_attribute.data, stored_parameters):
    item.value = value
parameter_attribute.data[1].value = 0.25
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ])
    raise AssertionError('non-uniform sweep ring parameters accepted')
except ValueError: pass
for item, value in zip(parameter_attribute.data, stored_parameters):
    item.value = value
assert sorted(group.name for group in adaptive_bar.vertex_groups) == section_groups_before
assert len(adaptive_bar.modifiers) == section_modifiers_before
oversized_coordinate_count = []
def oversized_coordinates():
    for index in range(len(adaptive_bar.data.vertices) + 50):
        oversized_coordinate_count.append(index)
        yield 0.5
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ], section_coordinates=oversized_coordinates())
    raise AssertionError('oversized section coordinates accepted')
except ValueError: pass
assert len(oversized_coordinate_count) == len(adaptive_bar.data.vertices) + 1
assert sorted(group.name for group in adaptive_bar.vertex_groups) == section_groups_before
assert len(adaptive_bar.modifiers) == section_modifiers_before
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_0'},
    ])
    raise AssertionError('repeated bone across longitudinal spans accepted')
except ValueError: pass
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ], section_coordinates=[10**1000] * len(adaptive_bar.data.vertices))
    raise AssertionError('unrepresentable section coordinate accepted')
except ValueError: pass
assert sorted(group.name for group in adaptive_bar.vertex_groups) == section_groups_before
assert len(adaptive_bar.modifiers) == section_modifiers_before
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ], modifier_name=[])
    raise AssertionError('invalid section binder modifier name accepted')
except ValueError as exc:
    assert 'modifier_name' in str(exc)
assert sorted(group.name for group in adaptive_bar.vertex_groups) == section_groups_before
assert len(adaptive_bar.modifiers) == section_modifiers_before
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.4, 'bone':'sweep_bone_0'},
        {'start':0.6, 'end':1, 'bone':'sweep_bone_1'},
    ])
    raise AssertionError('gapped section spans accepted')
except ValueError as exc:
    assert 'sin huecos' in str(exc)
try:
    bind_weights_by_sections(adaptive_bar, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ], transition=0.26)
    raise AssertionError('transition overlapping multiple section boundaries accepted')
except ValueError as exc:
    assert 'span más corto' in str(exc)
try:
    bind_weights_by_sections(s, sweep_rig, [
        {'start':0, 'end':0.5, 'bone':'sweep_bone_0'},
        {'start':0.5, 'end':1, 'bone':'sweep_bone_1'},
    ])
    raise AssertionError('mesh without sweep parameter accepted')
except ValueError: pass
assert abs((bar.data.vertices[0].co - bar.data.vertices[1].co).length - 1) < 1e-5
assert abs((bar.data.vertices[8].co - bar.data.vertices[9].co).length - 0.2) < 1e-5
implicit_shape = smooth_union(sdf_sphere((-0.25,0,0), 0.55),
                              sdf_sphere((0.25,0,0), 0.55), 0.2)
ring_sdf = sdf_torus((0,0,0), 0.7, 0.2)
assert abs(ring_sdf((0.7,0,0)) + 0.2) < 1e-9
assert abs(ring_sdf((0.9,0,0))) < 1e-9
expanded_sdf = sdf_offset(sdf_sphere((0,0,0), 1.0), 0.25)
eroded_sdf = sdf_offset(sdf_sphere((0,0,0), 1.0), -0.25)
assert abs(expanded_sdf((1.25,0,0))) < 1e-9
assert abs(eroded_sdf((0.75,0,0))) < 1e-9
rotated_scaled_sdf = sdf_transformed(
    sdf_sphere((0,0,0), 1.0), translation=(1,2,3),
    rotation_euler=(0,0,math.pi / 2), scale=(2,1,1))
assert abs(rotated_scaled_sdf((1,2,3)) + 1.0) < 1e-9
assert abs(rotated_scaled_sdf((1,4,3))) < 1e-9
sdf_mesh = mesh_from_sdf('small_sdf_union', implicit_shape,
                         ((-1,-1,-1),(1,1,1)), voxel_size=0.2)
sdf_mesh.data.calc_loop_triangles()
assert sdf_mesh['implicit_vertex_count'] == len(sdf_mesh.data.vertices)
assert sdf_mesh['implicit_triangle_count'] == len(sdf_mesh.data.loop_triangles)
assert sdf_mesh['implicit_cell_count'] <= 150000
referenced_sdf_vertices = {index for polygon in sdf_mesh.data.polygons
                           for index in polygon.vertices}
assert len(referenced_sdf_vertices) == len(sdf_mesh.data.vertices)
assert sdf_mesh['implicit_unused_extraction_vertices_removed'] >= 0
assert math.isfinite(sdf_mesh['implicit_min_triangle_area_cell_ratio'])
assert math.isfinite(sdf_mesh['implicit_p10_triangle_area_cell_ratio'])
assert sdf_mesh['implicit_tiny_triangle_count_1e-6_cell_area'] <= sdf_mesh['implicit_triangle_count']
assert math.isfinite(sdf_mesh['implicit_max_edge_aspect_ratio'])
assert sdf_mesh['implicit_geometry_sha256'] == mesh_geometry_sha256(sdf_mesh.data)
sdf_bad_data = bpy.data.meshes.new('sdf_bad_coordinate_data')
sdf_bad_data.from_pydata([(float('nan'),0,0)], [], [])
sdf_bad_obj = bpy.data.objects.new('sdf_bad_coordinate', sdf_bad_data)
bpy.context.collection.objects.link(sdf_bad_obj)
try:
    vertex_regions_from_fields(sdf_bad_obj, {'body': sdf_sphere((0,0,0), 1)})
    raise AssertionError('non-finite SDF region coordinate accepted')
except ValueError as exc:
    assert 'Coordenada no finita' in str(exc)
try:
    mesh_from_sdf('sdf_bounds_cut', sdf_sphere((0,0,0), 1),
                  ((-0.5,-0.5,-0.5),(0.5,0.5,0.5)), voxel_size=0.25)
    raise AssertionError('SDF bounds cutting the interior accepted')
except ValueError as exc:
    assert 'bounds corta' in str(exc)
assert bpy.data.objects.get('sdf_bounds_cut') is None
import struct, zlib
def png_chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
png_data = (b'\\x89PNG\\r\\n\\x1a\\n' +
            png_chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 6, 0, 0, 0)) +
            png_chunk(b'IDAT', zlib.compress(bytes(18))) + png_chunk(b'IEND', b''))
assert _png_dimensions(png_data) == (2, 2)
for damaged_png in (png_data[:-3], png_data[:-5] + bytes([png_data[-5] ^ 1]) + png_data[-4:]):
    try:
        _png_dimensions(damaged_png)
        raise AssertionError('truncated or corrupt PNG accepted')
    except ValueError: pass
bad_idat_png = (b'\\x89PNG\\r\\n\\x1a\\n' +
                png_chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 6, 0, 0, 0)) +
                png_chunk(b'IDAT', b'not-a-zlib-stream') + png_chunk(b'IEND', b''))
try:
    _png_dimensions(bad_idat_png)
    raise AssertionError('invalid IDAT stream with valid CRC accepted')
except ValueError: pass
try:
    sweep('uturn', [(0,0,0),(1,0,0),(0,0,0)], [(0,0),(1,0),(0,1)])
    raise AssertionError('u-turn accepted')
except ValueError: pass
try:
    sweep('uturn_smooth', [(0,0,0),(1,0,0),(0,0,0)], [(0,0),(1,0),(0,1)], subdivisions=4)
    raise AssertionError('smoothed u-turn accepted')
except ValueError: pass
try:
    sweep('bad_adaptive', [(0,0,0),(0,0,1)], [(0,0),(1,0),(0,1)],
          subdivisions='adaptive', max_adaptive_subdivisions=3)
    raise AssertionError('non-dyadic adaptive cap accepted')
except ValueError: pass
try:
    sweep('overflow_scale_sweep', [(0,0,0),(0,0,1)],
          [(-1,-1),(1,-1),(1,1),(-1,1)], scales=[1e308,1e308])
    raise AssertionError('sweep scale outside Blender mesh range accepted')
except ValueError: pass
assert bpy.data.objects.get('overflow_scale_sweep') is None
try:
    sweep('overflow_dimensionless_scale_sweep', [(0,0,0),(0,0,1)],
          [(0,0),(0,1e-40)], scales=[1e308,1e308], closed_profile=False)
    raise AssertionError('sweep scale outside float32 range accepted for tiny profile')
except ValueError: pass
assert bpy.data.objects.get('overflow_dimensionless_scale_sweep') is None
try:
    revolve('invalid', [(0,0),(1,1)])
    raise AssertionError('zero radius accepted')
except ValueError: pass
try:
    tube('bad', [(0,0,0),(0,0,0)], [1,1])
    raise AssertionError('duplicate points accepted')
except ValueError: pass
try:
    loft('collapsed', [[(0,0,0),(1,0,0)],[(0,0,0),(1,0,0)]])
    raise AssertionError('degenerate face accepted')
except ValueError: pass
try:
    loft('over_budget_loft', [[(0,0,0),(1,0,0),(1,1,0)],
                              [(0,0,1),(1,0,1),(1,1,1)]], max_vertices=5)
    raise AssertionError('over-budget loft accepted')
except ValueError: pass
def forbidden_extra_section():
    raise AssertionError('loft consumed an over-budget section')
    yield []
try:
    loft('early_budget_loft', [[(0,0,0),(1,0,0)], [(0,0,1),(1,0,1)],
                               forbidden_extra_section()], max_vertices=4)
    raise AssertionError('over-budget loft accepted')
except ValueError: pass
try:
    sweep('over_budget_sweep', [(0,0,0),(0,0,1)],
          [(0,0),(1,0),(0,1)], max_vertices=5)
    raise AssertionError('over-budget sweep accepted')
except ValueError: pass
def forbidden_sweep_point():
    raise AssertionError('sweep consumed an over-budget path point')
    yield 0
try:
    sweep('early_budget_sweep', [(0,0,0), (0,0,1), forbidden_sweep_point()],
          [(0,0),(1,0),(0,1)], max_vertices=8)
    raise AssertionError('over-budget sweep accepted')
except ValueError: pass
try:
    sweep('over_budget_adaptive_sweep', [(0,0,0),(0,0,1)],
          [(0,0),(1,0),(0,1)], subdivisions='adaptive', max_vertices=5)
    raise AssertionError('over-budget adaptive sweep accepted')
except ValueError: pass
try:
    membrane('bad_membrane', [(0,0,0)], [(1,0,0)])
    raise AssertionError('single-station membrane accepted')
except ValueError: pass
try:
    resample_sweep('bad_retopology', s, longitudinal_segments=4)
    raise AssertionError('non-sweep mesh accepted for longitudinal retopology')
except ValueError: pass
smooth_bar.data.uv_layers.new(name='requires_reunwrap')
try:
    resample_sweep('uv_loss_retopology', smooth_bar, longitudinal_segments=4)
    raise AssertionError('UV-bearing mesh silently retopologized')
except ValueError: pass
try:
    loft('bad2', [[(0,0,0),(1,0,0)],[(0,1,0)]])
    raise AssertionError('mismatched profiles accepted')
except ValueError: pass
'''
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'check.py'
            path.write_text(script)
            result = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(path), '--', str(ROOT / 'library/blender')], capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
