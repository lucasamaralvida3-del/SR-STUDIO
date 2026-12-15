"""Minimal release-promotion contract tests; no network and no dependencies."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from promote_g2_beta68_launcher import prepare, prepare_delta, safe_member


class LauncherPromotionTests(unittest.TestCase):
    def test_safe_archive_paths(self):
        for name in ("../evil.exe", "/absolute", "C:/windows", "a//b", "x/../../bad"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_member(name)
        self.assertEqual(safe_member("Graphics2Host\\runtime.exe"), "Graphics2Host/runtime.exe")

    def test_repack_and_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.zip"
            with ZipFile(source, "w") as zipf:
                for item in (
                    "SR Studio 5.exe",
                    "Graphics2Host/SRGraphicsEngine2Host.exe",
                    "Graphics2Host/_internal/srstudio/graphics2/qml/GraphicsEditor.qml",
                    "Graphics2Host/_internal/srstudio/graphics2/qml/SceneImage.qml",
                    "Graphics2Host/_internal/test.dll",
                ):
                    zipf.writestr(item, item.encode())
                source_assets = Path(__file__).resolve().parents[1] / "src/srstudio/assets/campaigns"
                for image_path in source_assets.rglob("*"):
                    if image_path.is_file():
                        zipf.write(image_path,
                            "Graphics2Host/_internal/srstudio/assets/campaigns/"
                            + image_path.relative_to(source_assets).as_posix())
            old = root / "manifest.json"
            old.write_text('{"channel":"beta","version":"5.0.0-hybrid.g2beta.67","min_launcher":"4.0.1-hybrid.base2.6"}')
            target = root / "launcher.zip"
            manifest_file = root / "beta68.json"
            data = prepare(source, target, old, manifest_file)
            self.assertEqual(data["version"], "5.0.0-hybrid.g2beta.68")
            self.assertEqual(data["bundle"]["member_prefix"], "files/")
            self.assertIn("Beta 68", data["release_label"])
            self.assertEqual(data["bundle"]["size"], target.stat().st_size)
            self.assertEqual(data["entrypoint"], "SRStudio5/SR Studio 5.exe")
            with ZipFile(target) as z:
                self.assertIn("files/SRStudio5/SR Studio 5.exe", z.namelist())
                self.assertIn("files/SRStudio5/Graphics2Host/SRGraphicsEngine2Host.exe", z.namelist())
                self.assertIn("files/version.json", z.namelist())
                self.assertIn(
                    "files/SRStudio5/Graphics2Host/_internal/srstudio/assets/campaigns/catalog.json",
                    z.namelist())

            candidate = root / "beta69-launcher.zip"
            next_manifest = root / "beta69.json"
            with self.assertRaisesRegex(ValueError, "Beta68"):
                prepare(source, candidate, old, next_manifest, beta=69)
            beta69 = prepare(source, candidate, manifest_file, next_manifest, beta=69)
            self.assertEqual(beta69["previous_version"], data["version"])
            self.assertEqual(beta69["version"], "5.0.0-hybrid.g2beta.69")
            self.assertEqual(beta69["tag"], "g2-beta-69")
            self.assertTrue(beta69["bundle"]["url"].endswith("/g2-beta-69/" + beta69["asset"]))
            with ZipFile(candidate) as z:
                self.assertEqual(z.read("files/VERSAO.txt"), b"G2 BETA 69\n")
                self.assertEqual(json.loads(z.read("files/version.json"))["release"], "g2-beta-69")
            with self.assertRaisesRegex(ValueError, "Beta68"):
                prepare(source, candidate, next_manifest, next_manifest, beta=69)

            catalog_bundle = root / "beta70-launcher.zip"
            catalog_manifest = root / "beta70.json"
            with self.assertRaisesRegex(ValueError, "Beta69"):
                prepare(source, catalog_bundle, manifest_file, catalog_manifest, beta=70)
            beta70 = prepare(source, catalog_bundle, next_manifest, catalog_manifest, beta=70)
            self.assertEqual(beta70["previous_version"], beta69["version"])
            self.assertEqual(beta70["version"], "5.0.0-hybrid.g2beta.70")
            self.assertEqual(beta70["tag"], "g2-beta-70")
            self.assertIn("Catálogo", beta70["release_label"])
            self.assertTrue(beta70["bundle"]["url"].endswith("/g2-beta-70/" + beta70["asset"]))
            with ZipFile(catalog_bundle) as z:
                self.assertEqual(z.read("files/VERSAO.txt"), b"G2 BETA 70\n")
            with self.assertRaisesRegex(ValueError, "Beta69"):
                prepare(source, catalog_bundle, catalog_manifest, catalog_manifest, beta=70)

            https_bundle = root / "beta71-launcher.zip"
            https_manifest = root / "beta71.json"
            with self.assertRaisesRegex(ValueError, "Beta70"):
                prepare(source, https_bundle, next_manifest, https_manifest, beta=71)
            beta71 = prepare(source, https_bundle, catalog_manifest, https_manifest, beta=71)
            self.assertEqual(beta71["previous_version"], beta70["version"])
            self.assertEqual(beta71["version"], "5.0.0-hybrid.g2beta.71")
            self.assertEqual(beta71["tag"], "g2-beta-71")
            self.assertIn("HTTPS", beta71["release_label"])
            self.assertTrue(beta71["bundle"]["url"].endswith("/g2-beta-71/" + beta71["asset"]))
            with ZipFile(https_bundle) as z:
                self.assertEqual(z.read("files/VERSAO.txt"), b"G2 BETA 71\n")

            panel_bundle = root / "beta72-launcher.zip"
            panel_manifest = root / "beta72.json"
            with self.assertRaisesRegex(ValueError, "Beta71"):
                prepare(source, panel_bundle, catalog_manifest, panel_manifest, beta=72)
            beta72 = prepare(source, panel_bundle, https_manifest, panel_manifest, beta=72)
            self.assertEqual(beta72["previous_version"], beta71["version"])
            self.assertEqual(beta72["version"], "5.0.0-hybrid.g2beta.72")
            self.assertIn("relatório 782", beta72["release_label"])
            self.assertTrue(beta72["bundle"]["url"].endswith("/g2-beta-72/" + beta72["asset"]))
            with ZipFile(panel_bundle) as z:
                self.assertEqual(z.read("files/VERSAO.txt"), b"G2 BETA 72\n")

            compat_bundle = root / "beta73-launcher.zip"
            compat_manifest = root / "beta73.json"
            beta73 = prepare(source, compat_bundle, panel_manifest, compat_manifest, beta=73)
            self.assertEqual(beta73["previous_version"], beta72["version"])
            self.assertEqual(beta73["tag"], "g2-beta-73")
            self.assertIn("Mobile", beta73["release_label"])

            diagnostics_bundle = root / "beta74-launcher.zip"
            diagnostics_manifest = root / "beta74.json"
            beta74 = prepare(source, diagnostics_bundle, compat_manifest, diagnostics_manifest, beta=74)
            self.assertEqual(beta74["previous_version"], beta73["version"])
            self.assertEqual(beta74["tag"], "g2-beta-74")
            self.assertIn("Diagnóstico", beta74["release_label"])

            users_bundle = root / "beta75-launcher.zip"
            users_manifest = root / "beta75.json"
            beta75 = prepare(source, users_bundle, diagnostics_manifest, users_manifest, beta=75)
            self.assertEqual(beta75["previous_version"], beta74["version"])
            self.assertEqual(beta75["tag"], "g2-beta-75")
            self.assertIn("usuários", beta75["release_label"])

            pin_bundle = root / "beta76-launcher.zip"
            pin_manifest = root / "beta76.json"
            beta76 = prepare(source, pin_bundle, users_manifest, pin_manifest, beta=76)
            self.assertEqual(beta76["previous_version"], beta75["version"])
            self.assertEqual(beta76["tag"], "g2-beta-76")
            self.assertIn("PIN", beta76["release_label"])

            delta = root / "SR_STUDIO_G2_BETA_76_DELTA_FROM_75.zip"
            incremental = prepare_delta(users_bundle, pin_bundle, users_manifest, pin_manifest, delta)
            self.assertEqual(incremental["delta"]["from_version"], beta75["version"])
            self.assertEqual(incremental["delta"]["target_version"], beta76["version"])
            self.assertLess(delta.stat().st_size, pin_bundle.stat().st_size)
            with ZipFile(delta) as archive:
                self.assertIn("files/version.json", archive.namelist())
                self.assertNotIn("files/SRStudio5/SR Studio 5.exe", archive.namelist())

            corrupted = root / "corrupted.zip"
            corrupted.write_bytes(users_bundle.read_bytes() + b"corrupt")
            with self.assertRaisesRegex(ValueError, "Bundle hash or size"):
                prepare_delta(corrupted, pin_bundle, users_manifest, pin_manifest, root / "bad-delta.zip")

    def test_missing_embedded_promotion_images_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "incomplete.zip"
            with ZipFile(source, "w") as zipf:
                for name in (
                    "SR Studio 5.exe",
                    "Graphics2Host/SRGraphicsEngine2Host.exe",
                    "Graphics2Host/_internal/srstudio/graphics2/qml/GraphicsEditor.qml",
                    "Graphics2Host/_internal/srstudio/assets/campaigns/catalog.json",
                ):
                    zipf.writestr(name, "{}" if name.endswith(".json") else "stub")
            manifest = root / "old.json"
            manifest.write_text('{"channel":"beta","version":"5.0.0-hybrid.g2beta.67"}')
            with self.assertRaises(ValueError):
                prepare(source, root / "out.zip", manifest, root / "new.json")

    def test_requires_complete_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.zip"
            with ZipFile(source, "w") as zipf:
                zipf.writestr("SR Studio 5.exe", b"stub")
            manifest = root / "manifest.json"
            manifest.write_text('{"channel":"beta","version":"5.0.0-hybrid.g2beta.67"}')
            with self.assertRaises(ValueError):
                prepare(source, root / "launcher.zip", manifest, root / "beta68.json")


if __name__ == "__main__":
    unittest.main()
