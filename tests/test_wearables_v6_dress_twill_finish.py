import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / 'projects/wearables-v6/assets/pleated-dress-preview'
BLENDER = (os.environ.get('BLENDER') or shutil.which('blender') or
           '/Volumes/david/Blender.app/Contents/MacOS/Blender')


class DressTwillFinishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = (
            "import bpy,json; o=next(x for x in bpy.data.objects if x.type=='MESH' "
            "and x.get('asset_export',True)); m=o.data.materials[0]; "
            "sh=m.node_tree.nodes.get('Principled BSDF'); "
            "print('DRESS_TWILL '+json.dumps({'uv':[u.name for u in o.data.uv_layers],"
            "'finish':m.get('surface_finish'),'seed':m.get('weave_seed'),"
            "'scale':m.get('weave_scale'),'relief':m.get('normal_strength'),"
            "'roughness_range':list(m.get('roughness_range',[])),"
            "'maps':{n.name:{'packed':bool(n.image.packed_file),"
            "'size':list(n.image.size),'colorspace':n.image.colorspace_settings.name} "
            "for n in m.node_tree.nodes if n.type=='TEX_IMAGE'},"
            "'links':{s.name:[l.from_node.type for l in sh.inputs[s.name].links] "
            "for s in sh.inputs if s.name in ('Base Color','Roughness','Normal')},"
            "'metallic':sh.inputs['Metallic'].default_value,"
            "'roughness':sh.inputs['Roughness'].default_value}))"
        )
        result = subprocess.run([BLENDER, '-b', str(ASSET / 'model.blend'),
                                 '--python-expr', script], capture_output=True,
                                text=True, timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        line = next((line for line in result.stdout.splitlines()
                     if line.startswith('DRESS_TWILL ')), None)
        if not line:
            raise AssertionError(result.stdout)
        cls.report = json.loads(line.removeprefix('DRESS_TWILL '))

    def test_authored_uv_drives_packed_low_relief_twill_pbr_maps(self):
        self.assertTrue(self.report['uv'])
        self.assertEqual(self.report['finish'], 'diagonal_twill_uv')
        self.assertEqual(self.report['scale'], 32)
        self.assertEqual(self.report['relief'], .16)
        self.assertEqual(self.report['metallic'], 0)
        self.assertAlmostEqual(self.report['roughness'], .62)
        self.assertEqual(self.report['links']['Base Color'], ['TEX_IMAGE'])
        self.assertEqual(self.report['links']['Roughness'], ['TEX_IMAGE'])
        self.assertEqual(self.report['links']['Normal'], ['NORMAL_MAP'])
        self.assertEqual(len(self.report['maps']), 3)
        for mapping in self.report['maps'].values():
            self.assertTrue(mapping['packed'])
            self.assertEqual(mapping['size'], [256, 256])
        self.assertEqual(self.report['maps']['Pleated dress · midnight twill_base_color']['colorspace'], 'sRGB')
        self.assertEqual(self.report['maps']['Pleated dress · midnight twill_roughness']['colorspace'], 'Non-Color')
        self.assertEqual(self.report['maps']['Pleated dress · midnight twill_normal']['colorspace'], 'Non-Color')

    def test_pipeline_outputs_are_current_and_reviewable(self):
        state = json.loads((ASSET / 'pipeline-state.json').read_text())
        validation = json.loads((ASSET / 'validation.json').read_text())
        self.assertEqual(state['build']['status'], 'success')
        self.assertEqual(validation['status'], 'pass')
        for name in ('front.png', 'back.png', 'side.png', 'contact-sheet.png'):
            self.assertTrue((ASSET / 'renders' / name).is_file(), name)
        self.assertTrue((ASSET / 'exports/model.glb').is_file())


if __name__ == '__main__':
    unittest.main()
