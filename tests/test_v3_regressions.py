"""Blender regression fixtures for V3 lighting identities and dragon claws."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BLENDER = os.environ.get('BLENDER') or shutil.which('blender') or '/Volumes/david/Blender.app/Contents/MacOS/Blender'


@unittest.skipUnless(Path(BLENDER).is_file(), 'Blender is not available')
class V3BlenderRegressions(unittest.TestCase):
    def test_disabled_preview_duplicate_hosts_and_claw_shells(self):
        script = r'''
import bpy, bmesh, runpy, sys, tempfile
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--') + 1])
sys.path.insert(0, str(root / 'library/blender'))
sys.path.insert(0, str(root / 'projects/geometry-v2-demo'))
from roblox_effects import add_roblox_light, mark_roblox_neon, export_roblox_effects
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add(); host = bpy.context.object; host.name = 'LampHost'
add_roblox_light(host, 'off_light', enabled=False, profile='on_off')
assert bpy.data.objects['Preview_off_light'].data.energy == 0
mark_roblox_neon(host, enabled=False)
assert host.active_material.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value == 0
with tempfile.TemporaryDirectory() as tmp:
    export_roblox_effects(list(bpy.context.scene.objects), tmp)
    sidecar = (Path(tmp) / 'roblox-effects.luau').read_text()
    assert 'AssetGeneratorIntendedEnabled' in sidecar
    assert 'AssetGeneratorMasterEnabled' in sidecar
    assert 'AssetGeneratorProfileActive' in sidecar
    assert "item:GetAttribute('AssetGeneratorProfileActive') ~= false" in sidecar
    assert "elapsedSeconds == elapsedSeconds and math.abs(elapsedSeconds) < math.huge" in sidecar
    clone = host.copy(); clone.data = host.data.copy(); clone.name = 'DuplicateHost'; bpy.context.collection.objects.link(clone)
    export_roblox_effects(list(bpy.context.scene.objects), tmp)
    assert host['assetgenerator_id'] != clone['assetgenerator_id']
    bpy.data.objects.remove(clone, do_unlink=True)
    host['roblox_neon_enabled'] = 'false'
    try:
        export_roblox_effects(list(bpy.context.scene.objects), tmp)
    except ValueError as error:
        assert 'debe ser booleano' in str(error)
    else:
        raise AssertionError('invalid neon enabled type coerced to true')
    host['roblox_neon_enabled'] = False
showcase = runpy.run_path(str(root / 'projects/geometry-v2-demo/showcase.py'))
claws = showcase['_dragon_claw_mesh']('test_claws', [(0,0,.2,-1)], bpy.data.materials.new('claw'))
bm = bmesh.new(); bm.from_mesh(claws.data)
assert all(edge.is_manifold for edge in bm.edges)
remaining = set(bm.faces)
while remaining:
    stack = [remaining.pop()]; shell = set(stack)
    while stack:
        for edge in stack.pop().edges:
            for face in edge.link_faces:
                if face in remaining:
                    remaining.remove(face); shell.add(face); stack.append(face)
    volume = sum(face.calc_area() * face.normal.dot(face.calc_center_median()) / 3 for face in shell)
    assert volume > 0, 'claw shell has inverted winding'
bm.free()
'''
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'check.py'
            path.write_text(script)
            run = subprocess.run([BLENDER, '--background', '--factory-startup',
                                  '--python-exit-code', '1', '--python', str(path),
                                  '--', str(ROOT)], capture_output=True, text=True, timeout=90)
        self.assertEqual(run.returncode, 0, run.stdout + '\n' + run.stderr)


if __name__ == '__main__':
    unittest.main()
