"""Beta 2.22: o que o registro de erros de 01/01 mostrou: antivírus, foto que sumiu e erro dentro do aviso de erro."""
from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from srstudio.core import plain_error as words
from srstudio.graphics2 import picked_photos
from srstudio.graphics2.flyer_colors import set_logo  # noqa: F401 - usa o mesmo caminho de _asset_for_file
from srstudio.graphics2.image_replace import replace_image_source
from srstudio.graphics2.model import GraphicsDocument, GraphicsNode, NodeKind, Transform
from srstudio.graphics2.operations import GraphicsSession
from srstudio.updater import beta_access

ROOT = Path(__file__).resolve().parents[1]


def _shortcut(target: str, *, wide: bool, items: bool) -> bytes:
    head = b"\x4c\0\0\0" + bytes(16) + struct.pack("<I", 2 | (1 if items else 0))
    head = head.ljust(0x4C, b"\0")
    listed = struct.pack("<H", 6) + b"\x04\0ab\0\0" if items else b""
    size = 0x24 if wide else 0x1C
    narrow = target.encode("cp1252", "replace") + b"\0"
    info = struct.pack("<7I", 0, size, 1, 0, size, 0, 0) + (struct.pack("<2I", size + len(narrow), 0) if wide else b"") + narrow
    if wide:
        info += target.encode("utf-16-le") + b"\0\0"
    return head + listed + struct.pack("<I", len(info)) + info[4:]


@pytest.mark.parametrize("wide, items", [(False, False), (False, True), (True, True)])
def test_le_o_atalho_sem_powershell(tmp_path, wide, items):
    link = tmp_path / "SR Studio Beta.lnk"
    link.write_bytes(_shortcut("/loja/Área/SR_Studio_Beta.exe", wide=wide, items=items))
    assert beta_access.shortcut_target(link) == Path("/loja/Área/SR_Studio_Beta.exe")
    link.write_bytes(link.read_bytes()[:90])
    beta_access.shortcut_target(link)  # cortado não derruba
    link.write_bytes(b"nada")
    assert beta_access.shortcut_target(link) is None


def test_acha_o_programa_pelas_pastas_e_pelo_atalho(tmp_path, monkeypatch):
    desk, far = tmp_path / "Desktop", tmp_path / "longe"
    (desk / "a/b/c/d").mkdir(parents=True)
    far.mkdir()
    stamp = b"MZ" + bytes(40) + b"\xbd\x04\xef\xfe" + struct.pack("<I", 0x10000) + struct.pack("<II", 1 << 16 | 6, 0)
    for path in (desk / "SR_Studio_Beta (1).exe", far / "SR_Studio_Beta.exe", desk / "Outro.exe", desk / "a/b/c/d/SR_Studio_Beta.exe"):
        path.write_bytes(stamp)
    (desk / "SR.lnk").write_bytes(_shortcut(str(far / "SR_Studio_Beta.exe"), wide=True, items=True))
    monkeypatch.setattr(beta_access, "_usual_folders", lambda: [desk])
    assert beta_access.find_copies(tmp_path) == {desk / "SR_Studio_Beta (1).exe": "1.6.0.0", far / "SR_Studio_Beta.exe": "1.6.0.0"}


@pytest.mark.skipif(os.name != "nt", reason="atalho de verdade só no Windows")
def test_atalho_de_verdade_do_windows(tmp_path):
    target, link = tmp_path / "SR_Studio_Beta.exe", tmp_path / "Ofertas ção.lnk"
    target.write_bytes(Path(sys.executable).read_bytes())
    script = f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{tmp_path / 'x.lnk'}');$s.TargetPath='{target}';$s.Save()"
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, timeout=60)
    (tmp_path / "x.lnk").replace(link)
    assert beta_access.shortcut_target(link).samefile(target)
    assert beta_access.version_tuple(beta_access.file_version(target))[:2] == sys.version_info[:2]
    assert beta_access._usual_folders()


def test_nada_escondido_roda_ao_abrir():
    source = (ROOT / "src/srstudio/updater/beta_access.py").read_text(encoding="utf-8")
    assert "subprocess" not in source and "ExecutionPolicy" not in source


def _scene(photo: Path) -> GraphicsSession:
    session = GraphicsSession(GraphicsDocument())
    node = session.add_node(GraphicsNode(kind=NodeKind.IMAGE, name="Foto", transform=Transform(x=0, y=0, width=300, height=300)))
    replace_image_source(session, node.id, str(photo))
    return session


def test_foto_apagada_do_computador_volta_da_copia_e_exporta(tmp_path, monkeypatch):
    from srstudio.graphics2.export_output import export_png
    monkeypatch.setattr(picked_photos, "_home", lambda: tmp_path / "casa")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    photo = tmp_path / "Downloads" / "12480846.png"
    photo.parent.mkdir()
    Image.new("RGB", (400, 400), "red").save(photo)
    document = _scene(photo).document
    photo.unlink()
    with pytest.raises(Exception, match="12480846.png"):
        export_png(document, tmp_path / "antes.png", page_index=0, dpi=72)
    assert picked_photos.bring_back(document) >= 1
    export_png(document, tmp_path / "depois.png", page_index=0, dpi=72)
    assert (tmp_path / "depois.png").stat().st_size > 500 and picked_photos.bring_back(document) == 0


def test_copia_velha_sai_e_disco_cheio_nao_impede(tmp_path, monkeypatch):
    monkeypatch.setattr(picked_photos, "_home", lambda: tmp_path / "casa")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    photo = tmp_path / "a.png"
    Image.new("RGB", (9, 9)).save(photo)
    picked_photos.keep(photo)
    copy = picked_photos._kept(str(photo))
    assert copy.is_file()
    picked_photos.prune(copy.stat().st_mtime + 181 * 86400)
    assert not copy.exists()
    monkeypatch.setattr(picked_photos.shutil, "copyfile", lambda *_a: (_ for _ in ()).throw(OSError(28, "cheio")))
    picked_photos.keep(photo)


def test_a_exportacao_procura_a_copia():
    source = (ROOT / "src/srstudio/graphics2/host_bridge.py").read_text(encoding="utf-8")
    assert source.index("bring_back(snapshot)") < source.index("message = task(snapshot, target)")


def test_programa_tirado_do_lugar_explica(monkeypatch):
    error = OSError(22, "Invalid argument", r"C:\App\SR Studio 5.exe")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\App\SR Studio 5.exe")
    assert words.plain_error(error) == words.GONE
    monkeypatch.setattr(sys, "executable", r"C:\Outro.exe")
    assert words.plain_error(error) != words.GONE
    for name in ("diagnostics/error_log.py", "app/workspace.py"):  # carregado antes: no aviso de erro já não dá para ler o programa
        assert "\nfrom srstudio.core.plain_error import plain_error" in (ROOT / "src/srstudio" / name).read_text(encoding="utf-8")
