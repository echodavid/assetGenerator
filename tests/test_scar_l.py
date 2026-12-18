"""Contract checks for the procedural SCAR-L prop and Roblox Tool installer."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "projects/geometry-v2-demo/assets/scar-l"
DESIGN = ROOT / "projects/geometry-v2-demo/designs/scar-l.json"


class ScarLAssetContractTest(unittest.TestCase):
    def test_asset_manifest_matches_design_and_declares_every_component(self):
        manifest = json.loads((ASSET / "asset.json").read_text())
        design = json.loads(DESIGN.read_text())
        source = (ASSET / "source.py").read_text()
        self.assertEqual(manifest["design_id"], design["id"])
        self.assertEqual(manifest["dimensions_m"], design["dimensions_m"])
        self.assertEqual(manifest["category"], "prop")
        self.assertLessEqual(manifest["max_objects"], 32)
        self.assertEqual(len(manifest["parts"]), 14)
        for part in manifest["parts"]:
            self.assertIn(part["id"], source)
        for dependency in manifest["dependencies"]:
            self.assertTrue((ROOT / "projects/geometry-v2-demo" / dependency).is_file(), dependency)
        self.assertIn("valid_styles", manifest["parameters"])

    def test_server_authoritatively_checks_fire_and_ammo(self):
        source = (ASSET / "roblox/ServerScript.server.luau").read_text()
        for contract in (
            "remote.OnServerEvent", "tool.Parent ~= character", "isFiniteVector(aimPosition)",
            "now - previous < FIRE_INTERVAL", "MAX_RANGE", "ammo -= 1",
            "workspace:Raycast", "params.ExcludeInstances", "humanoid:TakeDamage",
            "local muzzlePart = tool:WaitForChild(\"FlashHider\")", "local muzzle = muzzlePart:WaitForChild(\"Muzzle\")",
            "ReserveAmmo", "task.delay(RELOAD_SECONDS", "Players:GetPlayerFromCharacter",
        ):
            self.assertIn(contract, source)
        self.assertNotIn("FilterDescendantsInstances", source)
        self.assertNotIn('WaitForChild("Muzzle", true)', source)

    def test_client_supports_hold_fire_touch_aim_hud_and_reload(self):
        source = (ASSET / "roblox/ClientScript.client.luau").read_text()
        for contract in (
            "tool.Activated", "tool.Deactivated", "PreferredInput", "ViewportPointToRay",
            'remote:FireServer("Fire", aimPosition)', 'remote:FireServer("Reload")',
            'screenGui.Name = "SCARL_HUD"', 'Enum.Material.Neon',
        ):
            self.assertIn(contract, source)

    def test_installer_embedding_is_complete_and_safe_to_rerun(self):
        module_path = ASSET / "roblox/build_installer.py"
        spec = importlib.util.spec_from_file_location("scar_l_installer", module_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            output = module.build(Path(temp) / "InstallScarTool.luau")
            generated = output.read_text()
        self.assertNotIn("__SOURCE_DECLARATIONS__", generated)
        self.assertIn((ASSET / "roblox/ServerScript.server.luau").read_text().strip(), generated)
        self.assertIn((ASSET / "roblox/ClientScript.client.luau").read_text().strip(), generated)
        self.assertIn('existing:GetAttribute("AssetGeneratorSCAR")', generated)
        self.assertIn('tool.Parent = StarterPack', generated)
        self.assertIn('tool.Handle.CFrame * CFrame.lookAt((a + b) * 0.5, b)', generated)
        self.assertIn('SetWaypoint("Instalar SCAR-L Roblox Tool")', generated)


if __name__ == "__main__":
    unittest.main()
