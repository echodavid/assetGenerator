"""Tests for GLB container inspection without Blender."""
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


def make_glb(document):
    raw = json.dumps(document).encode('utf-8')
    raw += b' ' * (-len(raw) % 4)
    body = struct.pack('<I4s', len(raw), b'JSON') + raw
    return struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body


class GlbInspectorTest(unittest.TestCase):
    def inspect(self, data):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.glb'
            path.write_bytes(data)
            return module.inspect_glb(path)

    def test_mesh_skin_and_animation_metadata(self):
        document = {'asset': {'version': '2.0'},
                    'nodes': [{'name': 'body', 'mesh': 0, 'skin': 0}, {'name': 'joint'}],
                    'meshes': [{'name': 'mesh', 'primitives': [
                        {'attributes': {'POSITION': 0, 'JOINTS_0': 1, 'WEIGHTS_0': 2}, 'indices': 3}]}],
                    'accessors': [{'count': 4, 'type':'VEC3', 'componentType':5126},
                                  {'count': 4, 'type':'VEC4', 'componentType':5121},
                                  {'count': 4, 'type':'VEC4', 'componentType':5126},
                                  {'count': 6, 'type':'SCALAR', 'componentType':5123},
                                  {'count': 1}, {'count': 3, 'min': [0.0], 'max': [1.0]}, {'count': 3}],
                    'skins': [{'name': 'rig', 'joints': [1], 'skeleton': 1, 'inverseBindMatrices': 4}],
                    'animations': [{'name': 'move', 'samplers': [{'input': 5, 'output': 6}],
                                    'channels': [{'sampler': 0, 'target': {'node': 1, 'path': 'rotation'}}]}]}
        result = self.inspect(make_glb(document))
        mesh = result['meshes'][0]
        self.assertEqual((mesh['triangles'], mesh['vertices_per_primitive'], mesh['primitive_count']), (2, 4, 1))
        self.assertEqual(result['skins'][0]['joints'], ['joint'])
        self.assertEqual(result['animations'][0]['channels'][0]['time_max'], [1.0])
        self.assertEqual(result['animations'][0]['channels'][0]['node'], 'joint')
        module.require_skinned_mesh(result, 'body')
        with self.assertRaisesRegex(ValueError, 'malla skinned única'):
            module.require_skinned_mesh(result, 'missing')

    def test_invalid_chunks_and_references_fail(self):
        valid = make_glb({'asset': {'version': '2.0'}})
        with self.assertRaises(ValueError):
            self.inspect(valid[:-1])
        malformed = bytearray(valid)
        struct.pack_into('<I', malformed, 12, len(valid))
        with self.assertRaises(ValueError):
            self.inspect(malformed)
        invalid_index = {'asset': {'version': '2.0'}, 'nodes': [{'mesh': 2}], 'meshes': []}
        with self.assertRaisesRegex(ValueError, 'mesh index'):
            self.inspect(make_glb(invalid_index))
        invalid_triangles = {'asset': {'version': '2.0'}, 'nodes': [{'mesh': 0}],
                             'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}],
                             'accessors': [{'count': 4}]}
        with self.assertRaisesRegex(ValueError, 'divisible'):
            self.inspect(make_glb(invalid_triangles))

    def test_identical_images_share_content_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 8 + struct.pack('>II', 4, 4)
            (root / 'first.png').write_bytes(png)
            (root / 'copy.png').write_bytes(png)
            path = root / 'images.glb'
            path.write_bytes(make_glb({'asset': {'version': '2.0'},
                                       'images': [{'uri': 'first.png'},
                                                  {'uri': 'copy.png'}],
                                       'textures': [{'source': 0}, {'source': 1}],
                                       'materials': [
                                           {'pbrMetallicRoughness':
                                            {'baseColorTexture': {'index': 0}}},
                                           {'pbrMetallicRoughness':
                                            {'baseColorTexture': {'index': 1}}}]}))
            result = module.inspect_glb(path)
        images = result['image_resources']
        self.assertEqual(images[0]['sha256'], images[1]['sha256'])
        self.assertTrue(images[0]['content_unique'])
        self.assertFalse(images[1]['content_unique'])
        self.assertIsNone(images[0]['duplicate_of_index'])
        self.assertEqual(images[1]['duplicate_of_index'], 0)
        self.assertEqual(images[0]['content_id'], images[1]['content_id'])
        self.assertEqual(result['image_content_groups'][0]['image_indices'], [0, 1])
        self.assertEqual([material['maps']['base_color']['image_index']
                          for material in result['material_details']],
                         [0, 1])

    def test_unresolved_images_keep_distinct_content_ids(self):
        result = self.inspect(make_glb({'asset': {'version': '2.0'},
                                        'images': [{'uri': 'missing-a.png'},
                                                   {'uri': 'missing-b.png'}]}))
        images = result['image_resources']
        self.assertEqual(images[0]['content_id'], 'unresolved-image-index:0')
        self.assertEqual(images[1]['content_id'], 'unresolved-image-index:1')
        self.assertTrue(all(image['content_unique'] for image in images))
        self.assertEqual([image['duplicate_of_index'] for image in images], [None, None])


if __name__ == '__main__':
    unittest.main()
