"""Pure Python coverage for Luau sidecar string escaping."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


class LuauStringTest(unittest.TestCase):
    def test_unicode_and_control_characters_use_valid_luau_escapes(self):
        path = Path(__file__).resolve().parents[1] / 'library/blender/roblox_effects.py'
        spec = importlib.util.spec_from_file_location('fx_serializer_test', path)
        module = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {'bpy': types.ModuleType('bpy')}):
            spec.loader.exec_module(module)
        actual = module._luau_literal({'sí': 'a\x00"\\\n9'})
        self.assertEqual(actual, '{["sí"] = "a\\000\\"\\\\\\0109"}')
        self.assertNotIn('\\u0000', actual)
