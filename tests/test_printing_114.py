"""Beta 1.14: plaquinhas sem o .json ao lado e impressão direta em Promoções e Atacado."""
from __future__ import annotations

import struct
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

from srstudio.posters import printing

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"


def _devmode(copies: int = 3, with_copies: bool = True, extra: int = 8) -> bytes:
    size = 220
    raw = bytearray(size + extra)
    struct.pack_into("<HH", raw, 68, size, extra)
    struct.pack_into("<I", raw, 72, printing.DM_COPIES if with_copies else 0)
    struct.pack_into("<h", raw, 86, copies)
    return bytes(raw)


def test_printer_always_gets_one_copy_because_the_studio_repeats_pages():
    assert struct.unpack_from("<h", printing.one_copy(_devmode(4)), 86)[0] == 1
    untouched = _devmode(4, with_copies=False)
    assert printing.one_copy(untouched) == untouched
    assert printing.valid_devmode(_devmode())
    assert not printing.valid_devmode(b"curto")
    assert not printing.valid_devmode(_devmode()[:-1])


def test_page_is_centered_and_turned_to_fill_the_paper():
    # A4 em pé numa folha em pé: só centraliza
    rotate, x, y, w, h = printing.fit(595, 842, 4800, 6800)
    assert not rotate and w <= 4800 and h <= 6800 and x >= 0 and y >= 0
    assert abs(w / h - 595 / 842) < 0.01
    # plaquinha deitada numa folha em pé: gira para aproveitar o papel
    rotate, x, y, w, h = printing.fit(842, 595, 4800, 6800)
    assert rotate and h > w
    with pytest.raises(printing.PrintingError):
        printing.fit(0, 10, 100, 100)


def test_pixels_go_bottom_up_with_rows_padded_to_four_bytes():
    image = Image.new("RGB", (5, 2), (255, 0, 0))
    image.putpixel((0, 1), (0, 0, 255))
    data, stride = printing.dib_rows(image)
    assert stride == 16 and len(data) == 32
    assert data[0:3] == bytes((255, 0, 0))  # primeira linha do arquivo = última da imagem, em BGR (azul)
    assert data[16:19] == bytes((0, 0, 255))  # vermelho em BGR


def test_devnames_points_to_the_printer_name():
    raw = printing.devnames("EPSON L3250 Series")
    offset = struct.unpack_from("<H", raw, 2)[0] * 2
    assert raw[offset:].decode("utf-16-le").split("\0")[0] == "EPSON L3250 Series"


def test_chosen_printer_is_remembered(tmp_path):
    printing.save_choice(tmp_path, printing.PrinterChoice("EPSON L3250", _devmode(), copies=2))
    again = printing.load_choice(tmp_path)
    assert again.printer == "EPSON L3250" and again.devmode == _devmode()
    assert again.copies == 1  # cópias valem só para aquela impressão
    (tmp_path / "impressao" / "impressora.json").write_text("{quebrado", encoding="utf-8")
    assert printing.load_choice(tmp_path).printer == ""


def test_only_the_poster_file_stays_in_the_chosen_folder():
    pro = (SRC / "app" / "cartazes_pro.py").read_text(encoding="utf-8")
    assert 'output.with_suffix(".sr-audit.json")' not in pro
    assert '"auditoria-cartazes"' in pro
    assert "def _print_now" in pro and "printing.print_pdf" in pro
    view = (SRC / "app" / "posters_view.py").read_text(encoding="utf-8")
    assert 'text="Imprimir"' in view and 'text="Impressora..."' in view
    assert "Imprimir último PDF" not in view
    wholesale = (SRC / "app" / "professional_posters.py").read_text(encoding="utf-8")
    assert "def _confirm_wholesale_print" in wholesale


@pytest.mark.skipif(sys.platform != "win32", reason="impressão de verdade só no Windows")
def test_really_prints_every_page_on_windows(tmp_path):
    installed = printing.printers()
    target = next((name for name in installed if "Print to PDF" in name), "")
    if not target:
        pytest.skip(f"Sem 'Microsoft Print to PDF' neste Windows: {installed}")
    pages = [Image.new("RGB", (842, 595), color) for color in ((229, 50, 45), (22, 163, 74), (44, 75, 250))]
    source = tmp_path / "plaquinhas.pdf"
    pages[0].save(source, save_all=True, append_images=pages[1:], resolution=72)
    output = tmp_path / "saiu-da-impressora.pdf"
    seen = []
    sent = printing.print_pdf(source, printing.PrinterChoice(target, copies=2), output=str(output),
                              on_page=lambda done, total: seen.append((done, total)))
    assert sent == 6 and seen[-1] == (6, 6)
    for _ in range(40):  # o spooler termina de gravar o arquivo logo depois
        if output.is_file() and output.stat().st_size > 0:
            break
        time.sleep(0.25)
    import pypdfium2 as pdfium
    document = pdfium.PdfDocument(str(output))
    try:
        assert len(document) == 6
    finally:
        document.close()


def test_main_printer_falls_back_to_the_windows_default(monkeypatch):
    monkeypatch.setattr(printing, "printers", lambda: ["EPSON L3250", "Microsoft Print to PDF"])
    monkeypatch.setattr(printing, "default_printer", lambda: "Microsoft Print to PDF")
    chosen = printing.PrinterChoice("EPSON L3250", _devmode())
    assert printing.resolve(chosen) is chosen  # a escolhida em Configurações
    standard = printing.resolve(printing.PrinterChoice("", _devmode()))
    assert standard.printer == "Microsoft Print to PDF" and standard.devmode == _devmode()  # padrão do Windows, configurada
    gone = printing.resolve(printing.PrinterChoice("HP QUE SAIU", _devmode()))
    assert gone.printer == "Microsoft Print to PDF" and gone.devmode == b""
    monkeypatch.setattr(printing, "printers", lambda: [])
    monkeypatch.setattr(printing, "default_printer", lambda: "")
    with pytest.raises(printing.PrintingError):
        printing.resolve(printing.PrinterChoice())


def test_settings_page_has_the_main_printer():
    workspace = (SRC / "app" / "workspace.py").read_text(encoding="utf-8")
    assert '"Impressora principal"' in workspace and "self._printer_setting(body)" in workspace
    assert "printing.printer_preferences(" in workspace and "printing.save_choice(self.data_dir" in workspace
