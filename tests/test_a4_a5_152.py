"""Beta 1.52: em Promoções, Imprimir pergunta a folha (A4 ou A5), confirma e manda para a bandeja certa."""
from __future__ import annotations

import struct
import sys
import time
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from srstudio.app import cartazes_pro, print_window, trays_view
from srstudio.app.greens_view import GreensView
from srstudio.app.manual_poster_view import ManualPosterView
from srstudio.app.poster_output import PosterOutput
from srstudio.posters import printing
from srstudio.posters.manual import ManualPoster

SAMSUNG = "Samsung M332x 382x 402x Series"
TRAYS = [(15, "Seleção automática"), (1, "Bandeja 1"), (5, "Alimentação manual"), (4, "Bandeja multi-uso")]
FORM_AND_SIZE = printing.DM_PAPERLENGTH | printing.DM_PAPERWIDTH | printing.DM_FORMNAME


def _devmode(fields: int = FORM_AND_SIZE) -> bytes:
    raw = bytearray(228)
    struct.pack_into("<HH", raw, 68, 220, 8)
    struct.pack_into("<I", raw, 72, fields)
    raw[220:] = b"DRIVER!!"
    return bytes(raw)


@pytest.fixture
def driver(monkeypatch):
    """Uma impressora de mentira que responde como a da loja."""
    state = SimpleNamespace(printers=[SAMSUNG, "Outra"], trays=list(TRAYS), papers={"A4", "A5"}, refuses=False)

    def answer(_printer, saved=b""):
        return _devmode() if state.refuses or not saved else saved
    monkeypatch.setattr(printing, "available", lambda: True)
    monkeypatch.setattr(printing, "printers", lambda: list(state.printers))
    monkeypatch.setattr(printing, "default_printer", lambda: SAMSUNG)
    monkeypatch.setattr(printing, "_printer_devmode", answer)
    monkeypatch.setattr(printing, "trays", lambda _printer: list(state.trays))
    monkeypatch.setattr(printing, "offers", lambda _printer, paper: paper in state.papers)
    return state


def test_paper_and_tray_go_into_the_printer_settings():
    raw = printing.with_paper(_devmode(), "A5", 4)
    assert printing.paper_of(raw) == 11 and printing.tray_of(raw) == 4
    assert not struct.unpack_from("<I", raw, 72)[0] & FORM_AND_SIZE  # a medida antiga venceria o papel novo
    assert raw[220:] == b"DRIVER!!" and printing.valid_devmode(raw)  # o que é do driver não muda
    kept = printing.with_paper(raw, "A4", None)
    assert printing.paper_of(kept) == 9 and printing.tray_of(kept) == 4
    assert printing.with_paper(b"curto", "A4", 1) == b"curto"


def test_trays_are_recognized_by_the_name_the_driver_gives():
    assert printing.guess_tray("A4", TRAYS) == 1
    assert printing.guess_tray("A5", TRAYS) == 4  # a multi vem antes da alimentação manual, que pede folha por folha
    for name in ("Bandeja MF", "Bandeja MP", "Multi-Purpose Tray", "Bandeja multifuncional", "Bypass", "Bandeja Multi"):
        assert printing.guess_tray("A5", [(1, "Bandeja 1"), (9, name)]) == 9, name
    for name in ("Tray 1", "Gaveta 1", "Cassette 1", "Bandeja padrão"):
        assert printing.guess_tray("A4", [(9, "Bandeja multi"), (2, name), (3, "Bandeja 2")]) == 2, name
    assert printing.guess_tray("A5", [(1, "Bandeja 1"), (5, "Alimentador manual")]) == 5
    assert printing.guess_tray("A5", [(1, "Bandeja 1"), (2, "Bandeja 2")]) is None
    assert printing.guess_tray("A4", [(1, "Cassete A"), (2, "Cassete B")]) is None
    assert printing.guess_tray("A5", [(15, "Automática (multi)")]) is None


def test_each_sheet_goes_to_its_own_tray(tmp_path, driver):
    big, small = (printing.for_paper(tmp_path, paper) for paper in ("A4", "A5"))
    assert (printing.paper_of(big.devmode), printing.tray_of(big.devmode)) == (9, 1)
    assert (printing.paper_of(small.devmode), printing.tray_of(small.devmode)) == (11, 4)
    assert small.where == f"{SAMSUNG} · A5 · Bandeja multi-uso"
    assert printing.load_choice(tmp_path).printer == ""  # escolher a folha não muda a impressora principal


def test_the_saved_tray_wins_and_a_missing_printer_is_explained(tmp_path, driver):
    printing.save_paper(tmp_path, "A5", printing.PrinterChoice("Outra", printing.with_paper(_devmode(), "A5", 1)))
    saved = printing.for_paper(tmp_path, "A5")
    assert (saved.printer, saved.tray) == ("Outra", "Bandeja 1")
    assert printing.for_paper(tmp_path, "A4").printer == SAMSUNG
    driver.printers = [SAMSUNG]
    with pytest.raises(printing.PaperSetupNeeded, match="Outra"):
        printing.for_paper(tmp_path, "A5")


def test_it_asks_instead_of_guessing(tmp_path, driver):
    driver.trays = [(257, "Cassete A"), (258, "Cassete B")]
    for paper in ("A4", "A5"):
        with pytest.raises(printing.PaperSetupNeeded, match=paper):
            printing.for_paper(tmp_path, paper)
    driver.trays = [(15, "Automática"), (1, "Entrada de papel")]  # uma bandeja só: não há o que escolher
    assert printing.paper_of(printing.for_paper(tmp_path, "A5").devmode) == 11
    driver.papers = {"A4"}
    with pytest.raises(printing.PaperSetupNeeded, match="não tem o papel A5"):
        printing.for_paper(tmp_path, "A5")
    driver.papers, driver.refuses = {"A4", "A5"}, True  # o driver devolve outro papel: não imprime no tamanho errado
    with pytest.raises(printing.PaperSetupNeeded, match="não aceitou"):
        printing.for_paper(tmp_path, "A5")


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Sem tela: {error}")
    window.errors = []
    window.report_callback_exception = lambda kind, error, _trace: window.errors.append(f"{kind.__name__}: {error}")
    window.geometry("1000x700+0+0")
    window.update()
    yield window
    errors = window.errors
    window.destroy()
    assert not errors


def _until(root, ready) -> None:
    limit = time.monotonic() + 10
    while not ready() and time.monotonic() < limit:
        root.update()
        time.sleep(.01)
    assert ready()


def test_nothing_prints_before_the_confirmation(tmp_path, driver, root):
    sent = []
    window = print_window.PrintWindow(root, tmp_path, "12 plaquinhas", sent.append)
    window.choose("A5")  # antes de a impressora responder: espera
    assert window.go.instate(["disabled"])
    window._send()
    assert not sent
    _until(root, lambda: window.found)
    assert window.go.instate(["!disabled"]) and window.go.cget("text") == "Imprimir em A5"
    assert window.question.cget("text") == "Imprimir em A5?" and window.count.cget("text") == "12 plaquinhas"
    assert "Bandeja multi-uso" in window.where.cget("text")
    window.show("sheets")
    window._send()
    assert not sent and window.captions["A4"].cget("text") == "Bandeja 1"
    window.choose("A4")
    window.go.invoke()
    assert [printing.paper_of(choice.devmode) for choice in sent] == [9]
    assert not window.winfo_exists()


def test_unknown_tray_opens_the_choice_and_remembers_it(tmp_path, driver, root):
    driver.trays = [(257, "Cassete A"), (258, "Cassete B")]
    sent = []
    window = print_window.PrintWindow(root, tmp_path, "1 cartaz", sent.append, area="Cartaz manual")
    _until(root, lambda: window.found)
    assert window.captions["A5"].cget("text") == "Escolher a bandeja"
    window.choose("A5")
    trays = next(child for child in window.winfo_children() if isinstance(child, trays_view.TraysWindow))
    _until(root, lambda: not trays.busy)
    line = trays.papers["A5"]
    assert not line.ready
    line.tray.set("Cassete B")
    line._other_tray()
    trays.save()
    assert not trays.winfo_exists()
    _until(root, lambda: window.found)
    assert window.captions["A5"].cget("text") == "Cassete B" and window.captions["A4"].cget("text") == "Escolher a bandeja"
    window.choose("A5")
    window.go.invoke()
    assert printing.tray_of(sent[0].devmode) == 258


def test_opening_never_stops_the_program_waiting_for_the_screen(tmp_path, driver, root, monkeypatch):
    def never(*_args):
        raise AssertionError("a janela não pode esperar parada")
    for wait in ("wait_visibility", "wait_window", "wait_variable"):
        monkeypatch.setattr(tk.Misc, wait, never)
    window = print_window.PrintWindow(root, tmp_path, "1 cartaz", lambda _choice: None)
    _until(root, lambda: window.grab_current() is window)  # e mesmo assim a tela de trás espera
    window.open_trays()
    trays = next(child for child in window.winfo_children() if isinstance(child, trays_view.TraysWindow))
    _until(root, lambda: window.grab_current() is trays)
    trays.destroy()
    _until(root, lambda: window.grab_current() is window)


def test_the_sheets_keep_the_real_proportion():
    for paper, (wide, tall) in print_window.SHEETS.items():
        image = print_window.sheet_image(paper, 1, False)
        assert image.size == (wide + 28, tall + 28)
    assert print_window.sheet_image("A5", 1, True).tobytes() != print_window.sheet_image("A5", 1, False).tobytes()


def test_promotions_ask_for_the_sheet_and_wholesale_does_not(tmp_path, driver, monkeypatch):
    opened, printed = [], []
    monkeypatch.setattr(print_window, "PrintWindow", lambda _parent, _folder, amount, _send: opened.append(amount))
    monkeypatch.setattr(cartazes_pro.messagebox, "showinfo", lambda *args, **_kw: opened.append(args[1]))
    view = SimpleNamespace(is_wholesale=False, _data_dir=lambda: tmp_path, _batch_products_for_preflight=lambda: ["a", "b"], _print_with=printed.append)
    mixin = cartazes_pro._CartazesProViewMixin
    view._open_print_window = lambda: mixin._open_print_window(view)
    mixin._print_now(view)
    assert opened == ["2 plaquinhas"] and not printed
    view._batch_products_for_preflight = list
    mixin._print_now(view)
    assert opened[1].startswith("Selecione")
    view.is_wholesale = True  # o Atacado continua imprimindo direto
    mixin._print_now(view)
    assert len(opened) == 2 and printed[0].printer == SAMSUNG


def test_manual_poster_asks_for_the_sheet_and_greens_do_not(tmp_path, driver, monkeypatch):
    opened, printed = [], []
    monkeypatch.setattr(print_window, "PrintWindow", lambda _parent, _folder, many, send, area: opened.append((many, send, area)))
    batch = [ManualPoster("half", "JILÓ", copies=3)]
    for kind in (ManualPosterView, GreensView):
        view = SimpleNamespace(data_dir=tmp_path, ask_sheet=kind.ask_sheet, output_title=kind.output_title, _amount=lambda _batch: "3 cartazes",
                               _print_with=lambda made, choice: printed.append((made, choice)))
        PosterOutput.print_batch(view, batch)
    assert [(many, area) for many, _send, area in opened] == [("3 cartazes", "Cartaz manual")]
    assert [choice.printer for _made, choice in printed] == [SAMSUNG]  # as Verduras, direto
    chosen = printing.for_paper(tmp_path, "A5")
    opened[0][1](chosen)
    assert printed[1] == (batch, chosen)


def test_wrapped_text_settles_instead_of_moving_the_column_forever(root):
    """Com a janela em 1270, a coluna ia de 85 a 86 pontos sem parar, e abrir a janela Imprimir travava o programa."""
    from srstudio.app import fitting
    box = tk.Frame(root)
    label = tk.Label(box, text="Preço normal e preço do Clube SR")
    fitting.wrap(label, box)
    changes = []
    real = label.configure
    label.configure = lambda **options: (changes.append(options["wraplength"]), real(**options))

    def width(value: int) -> None:
        box.event_generate("<Configure>", width=value, height=80)
    box.place(x=0, y=0, width=200, height=80)
    root.update()
    changes.clear()
    for value in (86, 85, 86, 84, 85, 86):
        width(value)
    assert changes == [82]
    width(150)
    width(90)
    assert changes == [82, 146, 86]  # mudança de verdade continua valendo, para mais e para menos


def test_the_video_frame_leaves_nothing_in_the_error_log(monkeypatch):
    """O Pillow 13 mudou uma peça interna que o vídeo usava: o registro da loja ganhou "Caminho rápido do vídeo"."""
    av = pytest.importorskip("av")
    from srstudio.graphics2 import video_export
    noted = []
    monkeypatch.setattr(video_export, "note_error", lambda where, *_args: noted.append(where))
    writer = SimpleNamespace(_av=av, _size=(64, 48), pixels="yuv420p")
    picture = Image.new("RGB", (64, 24), (255, 0, 0))
    picture.paste((0, 0, 255), (0, 12, 64, 24))
    frame = video_export.Mp4Writer.prepare(writer, picture)
    assert (frame.width, frame.height) == (64, 48) and not noted
    back = frame.to_image()
    assert back.getpixel((30, 5))[0] > 200 and back.getpixel((30, 42))[2] > 200
    assert "_getencoder" not in Path(video_export.__file__).read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="impressão de verdade só no Windows")
@pytest.mark.parametrize("paper", ["A4", "A5"])
def test_windows_really_uses_the_chosen_paper(tmp_path, paper):
    target = next((name for name in printing.printers() if "Print to PDF" in name), "")
    if not target:
        pytest.skip("Sem 'Microsoft Print to PDF' neste Windows")
    assert printing.trays(target) is not None
    assert printing.offers(target, paper)
    source, output = tmp_path / "cartaz.pdf", tmp_path / "saiu.pdf"
    Image.new("RGB", (595, 842), (229, 50, 45)).save(source, resolution=72)
    printing.print_pdf(source, printing.PrinterChoice(target, printing.paper_settings(target, paper)), output=str(output))
    import pypdfium2 as pdfium
    document, limit = None, time.monotonic() + 30
    while document is None:  # o Windows grava aos poucos: o arquivo já existe antes de estar inteiro
        try:
            document = pdfium.PdfDocument(output.read_bytes())
        except (OSError, pdfium.PdfiumError):
            if time.monotonic() > limit:
                raise
            time.sleep(0.25)
    try:
        size = sorted(round(side / 72 * 25.4) for side in document[0].get_size())
    finally:
        document.close()
    assert all(abs(real - wanted) <= 2 for real, wanted in zip(size, print_window.SHEETS[paper], strict=True)), size
