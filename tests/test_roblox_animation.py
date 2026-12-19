"""Contracts for generated Roblox animation playback harnesses."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / 'library' / 'blender' / 'roblox_animation.py'
SPEC = importlib.util.spec_from_file_location('roblox_animation', MODULE_PATH)
roblox_animation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(roblox_animation)


class RobloxAnimationHarnessTest(unittest.TestCase):
    def test_generated_module_uses_real_id_slots_and_current_animator_api(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'animation-player.luau'
            roblox_animation.generate_animation_player([
                {'logical_id': 'animation:spider:fbx:walk:0123456789abcdef',
                 'looped': True, 'priority': 'Movement'}],
                path)
            source = path.read_text()
        self.assertIn('animator:LoadAnimation(animation)', source)
        self.assertIn('function Player.setId', source)
        self.assertIn('IDS[logicalId] = ""', source)
        self.assertIn('track.Looped', source)
        self.assertIn('track.Priority', source)
        self.assertIn('priority = "Movement"', source)
        self.assertIn('cleanupEntry = function(entry, stopTrack)', source)
        self.assertIn('pcall(function() entry.track:Stop(0.1) end)', source)
        self.assertIn('if not ok then return false, tostring(err) end', source)
        self.assertNotIn('rbxassetid://123', source)
        self.assertIn('cached.track.Parent ~= nil', source)
        self.assertIn('track.Ended:Connect', source)
        self.assertIn('entry.endedConnection:Disconnect()', source)
        self.assertIn('speed must be positive', source)
        self.assertIn('Model must be parented under Workspace before loading', source)
        self.assertIn('function Player.setId', source)
        self.assertIn('local function watchEntry(model, logicalId, entry)', source)
        self.assertIn('local modelTracks = tracks[model]', source)

    def test_rejects_duplicate_logical_ids_and_non_boolean_loop_settings(self):
        duplicate = [{'logical_id': 'same'}, {'logical_id': 'same'}]
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                roblox_animation.generate_animation_player(duplicate, Path(temp) / 'player.luau')
            with self.assertRaises(ValueError):
                roblox_animation.generate_animation_player(
                    [{'logical_id': 'walk', 'looped': 'yes'}], Path(temp) / 'player.luau')
            with self.assertRaisesRegex(ValueError, 'AnimationPriority'):
                roblox_animation.generate_animation_player(
                    [{'logical_id': 'walk', 'priority': 'SuperAction'}],
                    Path(temp) / 'player.luau')


if __name__ == '__main__':
    unittest.main()
