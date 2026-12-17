"""Pruebas de geometría expresiva ejecutadas en Blender real."""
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
from rigging import create_armature, bind_weights_by_distance, normalize_weights, validate_skinning

bones = [
    {'name':'body', 'head':(0,0,0), 'tail':(0,0,1)},
    {'name':'neck', 'head':(0,0,1), 'tail':(0,0,2), 'parent':'body'},
    {'name':'left_leg', 'head':(1,0,0), 'tail':(1,0,1)},
]
rig = create_armature('test_creature_rig', bones)
assert rig.type == 'ARMATURE'
assert rig.data.bones['neck'].parent == rig.data.bones['body']
assert rig.data.bones['left_leg'].parent is None
mesh_data = bpy.data.meshes.new('test_creature_mesh_data')
mesh_data.from_pydata([(0,0,.25), (0,0,1.7), (1,0,.5), (.5,0,.5)], [], [])
mesh = bpy.data.objects.new('test_creature_mesh', mesh_data)
bpy.context.collection.objects.link(mesh)
result = bind_weights_by_distance(mesh, rig, max_influences=2)
assert result['weight_method'] == 'inverse_segment_distance'
assert result['vertices'] == 4 and result['bones'] == 3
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
    {'name':'body', 'head':(0,0,0), 'tail':(0,0,1)},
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
assert len(bpy.data.objects['dragon_dorsal_spines'].data.polygons) >= 100
assert len(bpy.data.objects['dragon_twelve_claws'].data.polygons) >= 72
assert len(bpy.data.objects['dragon_wing_1'].data.polygons) == 8
assert len(bpy.data.objects['dragon_wing_-1'].data.polygons) == 8
assert bpy.data.objects['dragon_tail_spade'].rotation_euler.x < -1.5
assert len([o for o in bpy.context.scene.objects if o.type == 'MESH']) <= 64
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
from curves import tube, tube_mesh
from surfaces import loft, revolve, sweep
from assembly import anchor, connect_at_offset
from articulated import rigid_chain, oscillate_joints, float_cycle
from animation_validation import inspect_loop, inspect_deformation
from organic import voxel_union
from deformation import hem_wave
from geometry import sphere
from morphology import EntityGraph
from lighting import neon_curve
one = sphere('fusion_one', radius=0.6, location=(0,0,0))
two = sphere('fusion_two', radius=0.6, location=(0.7,0,0))
fused = voxel_union('fusion', [one,two], voxel_size=0.12)
assert fused.type == 'MESH' and len(fused.data.polygons) > 0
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
s = loft('membrane', [[(0,0,0),(0,1,0),(0,2,0)],[(1,0,0),(1,1,1),(1,2,0)]])
assert len(s.data.vertices) == 6 and len(s.data.polygons) == 2
vase = revolve('vase', [(0.5,0), (1,1), (0.7,2)], segments=12, cap_start=True, cap_end=True)
assert len(vase.data.vertices) == 36 and len(vase.data.polygons) == 26
assert sum(1 for p in vase.data.polygons if len(p.vertices) == 12) == 2
bar = sweep('bar', [(0,0,0), (0,0,1), (1,0,2)], [(-1,-1),(1,-1),(1,1),(-1,1)], scales=[0.5,0.25,0.1])
assert len(bar.data.vertices) == 12 and len(bar.data.polygons) == 8
smooth_bar = sweep('smooth_bar', [(0,0,0), (0,0,1), (1,0,2)], [(-1,-1),(1,-1),(1,1),(-1,1)], scales=[0.5,0.25,0.1], subdivisions=4)
assert len(smooth_bar.data.vertices) == 36 and len(smooth_bar.data.polygons) == 32
assert abs((smooth_bar.data.vertices[0].co - smooth_bar.data.vertices[1].co).length - 1) < 1e-5
assert abs((smooth_bar.data.vertices[32].co - smooth_bar.data.vertices[33].co).length - 0.2) < 1e-5
assert abs((bar.data.vertices[0].co - bar.data.vertices[1].co).length - 1) < 1e-5
assert abs((bar.data.vertices[8].co - bar.data.vertices[9].co).length - 0.2) < 1e-5
try:
    sweep('uturn', [(0,0,0),(1,0,0),(0,0,0)], [(0,0),(1,0),(0,1)])
    raise AssertionError('u-turn accepted')
except ValueError: pass
try:
    sweep('uturn_smooth', [(0,0,0),(1,0,0),(0,0,0)], [(0,0),(1,0),(0,1)], subdivisions=4)
    raise AssertionError('smoothed u-turn accepted')
except ValueError: pass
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
    loft('bad2', [[(0,0,0),(1,0,0)],[(0,1,0)]])
    raise AssertionError('mismatched profiles accepted')
except ValueError: pass
'''
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'check.py'
            path.write_text(script)
            result = subprocess.run([BLENDER, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(path), '--', str(ROOT / 'library/blender')], capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
