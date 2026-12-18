"""Contract tests for the procedural Roblox rocket launcher asset."""
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "projects/geometry-v2-demo"
ASSET = PROJECT / "assets/rocket-launcher"
DESIGN = PROJECT / "designs/rocket-launcher.json"
SERVER = ASSET / "roblox/ServerScript.server.luau"
CLIENT = ASSET / "roblox/ClientScript.client.luau"
TEMPLATE = ASSET / "roblox/install_template.luau"


class RocketLauncherAssetTest(unittest.TestCase):
    def test_manifest_design_and_dependencies_are_consistent(self):
        manifest = json.loads((ASSET / "asset.json").read_text(encoding="utf-8"))
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        self.assertEqual(manifest["id"], "rocket-launcher")
        self.assertEqual(manifest["design_id"], design["id"])
        self.assertEqual(manifest["dimensions_m"], design["dimensions_m"])
        self.assertEqual(manifest["category"], "prop")
        self.assertGreaterEqual(len(manifest["parts"]), 6)
        for dependency in manifest["dependencies"]:
            self.assertTrue((PROJECT / dependency).is_file(), dependency)
        self.assertIn("server_authoritative_projectile", design["constraints"])

    def test_png_previews_are_present_and_decodable(self):
        expected = (
            "rocket-launcher-hero.png",
            "rocket-launcher-profile.png",
            "rocket-launcher-muzzle-detail.png",
        )
        for name in expected:
            with self.subTest(name=name):
                path = ASSET / "renders" / name
                header = path.read_bytes()[:24]
                self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(header[12:16], b"IHDR")
                width, height = struct.unpack(">II", header[16:24])
                self.assertEqual((width, height), (1400, 1050))

    def test_server_owns_aim_validation_projectile_collision_and_blast_damage(self):
        source = SERVER.read_text(encoding="utf-8")
        for contract in (
            'remote.OnServerEvent:Connect',
            'action ~= "Fire" or not finiteVector(target)',
            "tool.Parent ~= character",
            "delta.Magnitude > RANGE",
            "now - lastShot[player] < SHOT_COOLDOWN",
            "ammo -= 1",
            "local direction = offset.Unit",
            "workspace:Raycast(previous, nextPosition - previous, params)",
            "explode(hit.Position, player, character, hit.Normal)",
            "workspace:GetPartBoundsInRadius(position, BLAST_RADIUS, overlap)",
            "local alpha = 1 - offset.Magnitude / BLAST_RADIUS",
            "local losOrigin = surfaceNormal and (position + surfaceNormal * 0.08) or position",
            "local obstruction = workspace:Raycast(losOrigin, root.Position - losOrigin, losParams)",
            "humanoid:TakeDamage(MIN_DAMAGE + (MAX_DAMAGE - MIN_DAMAGE) * alpha)",
            "Players:GetPlayerFromCharacter(model)",
            "task.delay(RELOAD_SECONDS",
        ):
            self.assertIn(contract, source)
        self.assertNotIn('Instance.new("Explosion")', source)
        self.assertNotIn("BreakJoints", source)

    def test_client_sends_the_same_cursor_or_touch_sight_point(self):
        source = CLIENT.read_text(encoding="utf-8")
        for contract in (
            "camera:ViewportPointToRay(screenPoint.X, screenPoint.Y)",
            "GuiService:GetGuiInset()",
            "p.X - inset.X, p.Y - inset.Y",
            'remote:FireServer("Fire", point)',
            'remote:FireServer("Reload")',
            'reticle.Name = "AimReticle"',
            "tool.Activated:Connect",
            "Enum.PreferredInput.Touch",
        ):
            self.assertIn(contract, source)

    def test_installer_build_embeds_scripts_and_is_safe_to_rerun(self):
        module_path = ASSET / "roblox/build_installer.py"
        spec = importlib.util.spec_from_file_location("rocket_launcher_installer", module_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            output = module.build(Path(temp) / "InstallBazuca.luau")
            generated = output.read_text(encoding="utf-8")
        self.assertNotIn("__SOURCE_DECLARATIONS__", generated)
        self.assertIn(SERVER.read_text(encoding="utf-8").strip(), generated)
        self.assertIn(CLIENT.read_text(encoding="utf-8").strip(), generated)
        self.assertIn('existing:GetAttribute("AssetGeneratorLauncher")', generated)
        self.assertIn('error("StarterPack already contains an unrelated Bazuca', generated)
        self.assertIn('tool.Parent = StarterPack', generated)
        self.assertIn('muzzle.Position = Vector3.new(0, 0.08, -3.52)', generated)
        self.assertIn('SetWaypoint("Instalar Bazuca Roblox Tool")', generated)


if __name__ == "__main__":
    unittest.main()
