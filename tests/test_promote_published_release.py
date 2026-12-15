import importlib.util
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

_path = Path(__file__).resolve().parents[1] / "tools" / "promote_g2_beta68_launcher.py"
_spec = importlib.util.spec_from_file_location("promote_release", _path)
promote = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(promote)


def _zip(path, files):
    with ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr("files/" + name, content)
    return path


def _release(tmp_path, delta_files):
    old = _zip(tmp_path / "old.zip", {"a.txt": "1", "b.txt": "x" * 4000, "gone.txt": "z"})
    identity = json.dumps({"version": "5.0.0-hybrid.g2beta.80", "source_commit": "abc"})
    new = _zip(tmp_path / "new.zip", {"a.txt": "2", "b.txt": "x" * 4000, "version.json": identity})
    delta = _zip(tmp_path / "delta.zip", {"version.json": identity, **delta_files})
    manifest = tmp_path / "old.json"
    manifest.write_text(json.dumps({"channel": "beta", "version": "5.0.0-hybrid.g2beta.79", "bundle": {
        "size": old.stat().st_size, "sha256": sha256(old.read_bytes()).hexdigest()}}), encoding="utf-8")
    return old, new, delta, manifest


def test_manifest_is_rebuilt_from_published_files(tmp_path):
    old, new, delta, manifest = _release(tmp_path, {"a.txt": "2"})
    result = promote.manifest_from_published(old, new, delta, manifest, tmp_path / "out.json", beta=80, max_ratio=1)
    assert result["source_commit"] == "abc" and result["previous_version"].endswith(".79")
    assert result["bundle"]["sha256"] == sha256(new.read_bytes()).hexdigest()
    assert [item["path"] for item in result["delta"]["files"]] == ["a.txt", "version.json"]
    assert result["delta"]["delete"] == ["gone.txt"]
    assert result["delta"]["sha256"] == sha256(delta.read_bytes()).hexdigest()


def test_published_delta_with_wrong_content_is_refused(tmp_path):
    old, new, delta, manifest = _release(tmp_path, {"a.txt": "ERRADO"})
    with pytest.raises(ValueError, match="delta differs"):
        promote.manifest_from_published(old, new, delta, manifest, tmp_path / "out.json", beta=80, max_ratio=1)
