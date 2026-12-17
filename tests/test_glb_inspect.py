import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('glb_inspect', ROOT / 'tools/glb_inspect.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class GlbInspectionTest(unittest.TestCase):
    def test_reads_mesh_counts_and_animation_targets(self):
        data = {'asset':{'version':'2.0'}, 'nodes':[{'name':'body','mesh':0}],
                'meshes':[{'name':'m','primitives':[{'attributes':{'POSITION':0},'indices':1,'targets':[{}]}]}],
                'accessors':[{'count':4},{'count':6}],
                'animations':[{'name':'move','channels':[{'target':{'node':0,'path':'weights'}}]}]}
        raw = json.dumps(data).encode()
        raw += b' ' * (-len(raw) % 4)
        blob = struct.pack('<4sII',b'glTF',2,20+len(raw)) + struct.pack('<I4s',len(raw),b'JSON') + raw
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'test.glb'
            path.write_bytes(blob)
            report = module.inspect_glb(path)
            self.assertEqual(report['meshes'][0]['triangles'], 2)
            self.assertEqual(report['meshes'][0]['morph_targets'], 1)
            self.assertEqual(report['animations'][0]['channels'][0], {'node':'body','path':'weights'})
            path.write_bytes(blob[:-1])
            with self.assertRaises(ValueError): module.inspect_glb(path)
