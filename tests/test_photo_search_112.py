"""Beta 1.12: pesquisar a foto do produto no Google Imagens, colar a foto copiada e manter a tela de atualização nova."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from PIL import Image

from srstudio.images import web_search
from srstudio.updater import beta_access

ROOT = Path(__file__).resolve().parents[1]


def test_search_opens_google_images_with_the_product_name():
    url = web_search.image_search_url("  7891234567890  LINGUIÇA  CASEIRA  BIQUINHO kg ")
    parts = urlparse(url)
    assert parts.netloc == "www.google.com" and parse_qs(parts.query)["tbm"] == ["isch"]
    assert parse_qs(parts.query)["q"] == ["LINGUIÇA CASEIRA BIQUINHO kg"]
    opened = []
    assert web_search.open_image_search("Abacaxi", opener=opened.append) == opened[0]
    with pytest.raises(ValueError):
        web_search.image_search_url("   ")


def test_copied_picture_becomes_a_file(tmp_path):
    with pytest.raises(ValueError, match="Copiar imagem"):
        web_search.save_clipboard_image(None, tmp_path)
    with pytest.raises(ValueError, match="pequena"):
        web_search.save_clipboard_image(Image.new("RGB", (20, 20)), tmp_path)
    saved = web_search.save_clipboard_image(Image.new("RGB", (300, 200), "red"), tmp_path)
    assert saved.suffix == ".png" and Image.open(saved).size == (300, 200)
    photo = tmp_path / "foto.jpg"
    Image.new("RGB", (120, 90), "blue").save(photo)
    assert web_search.clipboard_picture(lambda: [str(tmp_path / "nota.txt"), str(photo)]).size == (120, 90)
    assert web_search.clipboard_picture(lambda: None) is None


def test_studio_and_gallery_offer_search_and_paste():
    qml = (ROOT / "src/srstudio/graphics2/qml/GraphicsEditor.qml").read_text(encoding="utf-8")
    assert qml.count("sceneBridge.searchProductImage(") == 2 and qml.count("sceneBridge.pasteProductImage(") == 2
    assert "Pesquisar no Google" in qml and "Colar imagem copiada" in qml
    assert 'visible: productImageState(modelData) !== "linked"' in qml, "aparece só para produto sem foto"
    host = (ROOT / "src/srstudio/graphics2/qt_host.py").read_text(encoding="utf-8")
    assert "def searchProductImage(self, name: str)" in host and "def pasteProductImage(self, product_id: str, name: str)" in host
    assert "self.attachProductImage(product_id, name, source)" in host, "a foto colada usa o mesmo caminho da foto escolhida"
    gallery = (ROOT / "src/srstudio/app/studio_gallery_view.py").read_text(encoding="utf-8")
    assert 'action("Pesquisar no Google Imagens"' in gallery and 'action("Colar imagem copiada"' in gallery


def _home(tmp_path: Path, *, channel="beta", access=None) -> Path:
    home = tmp_path / "SRStudio"
    (home / "Config").mkdir(parents=True)
    (home / "Cache").mkdir()
    (home / "Config" / "launcher.json").write_text(json.dumps({"channel": channel}), encoding="utf-8")
    manifest = {"channel": channel, "version": "5.0.0-hybrid.g2beta.112"}
    if access is not None:
        manifest["beta_access"] = access
    (home / "Cache" / "last_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return home


NEW = b"MZ" + b"nova tela" * 500
ACCESS = {"url": beta_access.ALLOWED_PREFIX + "g2-beta-112/SR_Studio_Beta.exe", "sha256": hashlib.sha256(NEW).hexdigest(),
          "size": len(NEW), "version": "1.4.0.0"}


def test_old_beta_access_program_is_replaced_by_the_new_screen(tmp_path):
    home = _home(tmp_path, access=ACCESS)
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    old = desktop / "SR_Studio_Beta.exe"
    old.write_bytes(b"MZ velho")
    current = tmp_path / "Downloads" / "SR_Studio_Beta (1).exe"
    current.parent.mkdir()
    current.write_bytes(NEW)
    other = desktop / "Outro.exe"
    other.write_bytes(b"MZ")
    answer = json.dumps([{"path": str(old), "version": "1.2.0.0"}, {"path": str(current), "version": "1.4.0.0"},
                         {"path": str(other), "version": "0.1"}])
    fetched = []

    def download(url, size):
        fetched.append(url)
        return NEW
    replaced = beta_access.keep_current(home, search=lambda: answer, download=download)
    assert replaced == [old] and old.read_bytes() == NEW and fetched == [ACCESS["url"]]
    assert (desktop / "SR_Studio_Beta.exe.old").read_bytes() == b"MZ velho"
    assert other.read_bytes() == b"MZ", "só mexe no SR_Studio_Beta.exe"
    # Na vez seguinte não baixa nada e limpa a sobra.
    assert beta_access.keep_current(home, search=lambda: json.dumps([{"path": str(old), "version": "1.4.0.0"}]), download=download) == []
    assert not (desktop / "SR_Studio_Beta.exe.old").exists() and len(fetched) == 1


def test_the_program_notes_where_it_lives(tmp_path):
    home = _home(tmp_path, access=ACCESS)
    exe = tmp_path / "Pasta" / "SR_Studio_Beta.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ velho")
    (home / "Config" / "beta_access.json").write_text(json.dumps({"path": str(exe), "version": "1.3.0.0"}), encoding="utf-8")
    assert beta_access.keep_current(home, search=lambda: "[]", download=lambda u, s: NEW) == [exe]
    source = (ROOT / "installer/beta/SRStudioBetaResilient.cs").read_text(encoding="utf-8-sig")
    assert "BetaBootstrap.RememberWhereIAm();" in source and '"beta_access.json"' in source
    assert 'AssemblyFileVersion("1.4.0.0")' in source


def test_nothing_changes_when_the_download_does_not_match_or_it_is_not_beta(tmp_path):
    home = _home(tmp_path, access=ACCESS)
    exe = tmp_path / "SR_Studio_Beta.exe"
    exe.write_bytes(b"MZ velho")
    answer = json.dumps([{"path": str(exe), "version": "1.2.0.0"}])
    with pytest.raises(ValueError, match="não confere"):
        beta_access.keep_current(home, search=lambda: answer, download=lambda u, s: b"MZ outra coisa")
    assert exe.read_bytes() == b"MZ velho"
    stable = _home(tmp_path / "stable", channel="stable", access=ACCESS)
    assert beta_access.keep_current(stable, search=lambda: answer, download=lambda u, s: NEW) == []
    strange = _home(tmp_path / "estranho", access={**ACCESS, "url": "https://example.com/SR_Studio_Beta.exe"})
    assert beta_access.keep_current(strange, search=lambda: answer, download=lambda u, s: NEW) == []
    assert exe.read_bytes() == b"MZ velho"


def test_release_writes_the_beta_access_into_the_beta_manifest():
    flow = (ROOT / ".github/workflows/beta-112-release.yml").read_text(encoding="utf-8")
    assert 'manifest["beta_access"]' in flow and "g2-beta-112/SR_Studio_Beta.exe" in flow


def test_login_screen_only_shows_when_ready():
    login = (ROOT / "src/srstudio/app/login_view.py").read_text(encoding="utf-8")
    assert login.index("self.withdraw()") < login.index("self._build_panel(") < login.index("self.deiconify()")
