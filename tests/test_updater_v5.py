from pathlib import Path

from srstudio.updater.manifest import UpdateManifest, build_manifest


def test_update_manifest_verifies_package(tmp_path: Path) -> None:
    package = tmp_path / "pkg.zip"
    package.write_bytes(b"sr-studio-update")
    manifest = build_manifest(package, "5.0.0-test", "development")
    path = manifest.save(tmp_path / "manifest.json")
    loaded = UpdateManifest.load(path)
    assert loaded.verify_package(package) is True
    package.write_bytes(b"changed")
    assert loaded.verify_package(package) is False
