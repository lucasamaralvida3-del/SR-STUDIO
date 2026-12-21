"""Beta 1.13: notificações no visual do estúdio, sininho e modo noturno sem piscada branca."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from srstudio.app import notices
from srstudio.app import ui_theme

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"


def test_book_keeps_the_last_50_per_person_and_survives_restart(tmp_path):
    book = notices.NoticeBook(tmp_path)
    book.use("Lucas Amaral")
    for number in range(60):
        book.add("success", f"Aviso {number}")
    assert len(book.items) == notices.LIMIT
    assert book.items[0].text == "Aviso 59"  # a mais nova primeiro
    assert (tmp_path / "lucas-amaral.json").is_file()

    again = notices.NoticeBook(tmp_path)
    again.use("Lucas Amaral")
    assert [item.text for item in again.items] == [item.text for item in book.items]
    other = notices.NoticeBook(tmp_path)
    other.use("Maria")
    assert other.items == []  # cada usuário tem o seu sininho


def test_unseen_count_mark_seen_and_clear(tmp_path):
    changes = []
    book = notices.NoticeBook(tmp_path, on_change=lambda: changes.append(1))
    book.add("info", "Um")
    book.add("warning", "Dois")
    assert book.unseen == 2 and changes
    book.mark_seen()
    assert book.unseen == 0
    book.clear()
    assert book.items == []


def test_what_was_said_before_login_goes_to_the_person(tmp_path):
    book = notices.NoticeBook(tmp_path)
    book.add("success", "SR Studio pronto para trabalhar.")
    book.use("lucas")
    assert book.items[0].text == "SR Studio pronto para trabalhar."
    assert (tmp_path / "lucas.json").is_file()


def test_groups_by_day():
    today = datetime(2026, 12, 21, 14, 0)  # segunda-feira
    book = notices.NoticeBook()
    book.add("success", "Sábado", now=today - timedelta(days=2))
    book.add("success", "Ontem", now=today - timedelta(days=1))
    book.add("success", "Hoje", now=today)
    book.add("success", "Antigo", now=today - timedelta(days=30))
    book.items.sort(key=lambda item: item.at, reverse=True)
    labels = [label for label, _items in book.groups(today)]
    assert labels == ["Hoje", "Ontem", "Sábado", "21/11/2026"]


def test_titles_and_greeting():
    assert notices.tone_of("success").title == "PRONTO"
    assert notices.tone_of("danger").title == "NÃO DEU CERTO"
    assert notices.tone_of("qualquer").title == "AVISO"
    assert notices.welcome_title("Lucas Amaral", 14) == "BOA TARDE, LUCAS!"
    assert notices.welcome_title("Lucas", 8) == "BOM DIA, LUCAS!"
    assert notices.welcome_title("", 22) == "BOA NOITE!"


def test_drawings_have_the_studio_look():
    drawn = notices.toast_drawing("success", "12 cartazes salvos na pasta Ofertas da semana.", "#EEF2FE")
    image = drawn.image
    assert image.width == notices.TOAST_W
    assert image.getpixel((0, 0))[:3] == (0xEE, 0xF2, 0xFE)  # o canto fica na cor de trás (transparente no Windows)
    assert image.getpixel((image.width // 2, image.height // 2))[:3] == (0x0B, 0x1C, 0x3F)  # azul-marinho
    assert drawn.bar_colors == ("#16A34A",)
    welcome, tiles = notices.welcome_drawing("Lucas", "#101827", 14)
    assert len(tiles) == 3 and welcome.bar_colors == notices.SEVEN
    long = notices.toast_drawing("info", "palavra " * 60, "#EEF2FE")
    assert long.image.height < 200  # texto comprido vira reticências, não um cartão gigante
    row = notices.row_drawing(notices.Notice("warning", "Sem internet agora.", "2026-12-21T13:58:00"), 400, unread=True)
    assert row.mode == "RGBA" and row.getpixel((0, row.height - 1))[3] == 0
    bell = notices.bell_drawing(40, light=False, count=12)
    assert bell.size == (52, 52)


def test_old_name_still_works_and_app_uses_the_new_notifications():
    kit = (SRC / "app" / "ui_kit.py").read_text(encoding="utf-8")
    assert "ToastManager = _StudioToastManager" in kit
    professional = (SRC / "app" / "professional.py").read_text(encoding="utf-8")
    assert 'NoticeBook(self.data_dir / "notificacoes")' in professional and "Bell(" in professional
    turbo = (SRC / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    assert "self.toast.welcome(person.display_name)" in turbo
    assert 'Olá, {person.display_name}' not in turbo


class _Widget:
    def __init__(self, master=None, keep=False):
        self.master = master
        if keep:
            self._sr_theme_keep = True


def test_pieces_are_born_dark_at_night_and_remember_the_light_color():
    widget = _Widget()
    ui_theme.set_live_theme("dark")
    try:
        result = ui_theme.live_colors(widget, {"bg": "#FFFFFF", "fg": "#152033", "text": "Oi", "padx": 4})
        assert result["bg"] == "#111A28" and result["fg"] == "#E8EFFA"
        assert result["text"] == "Oi" and result["padx"] == 4
        assert widget._sr_theme_original == {"background": "#FFFFFF", "foreground": "#152033"}
        # uma troca depois (passar o mouse) também vem escura e fica guardada clara
        later = ui_theme.live_colors(widget, {"background": "#F3F6FA"})
        assert later["background"] == "#101827" and widget._sr_theme_original["background"] == "#F3F6FA"
        # o menu azul-marinho e as notificações não mudam
        kept = _Widget(_Widget(keep=True))
        assert ui_theme.live_colors(kept, {"bg": "#FFFFFF"})["bg"] == "#FFFFFF"
    finally:
        ui_theme.set_live_theme("light")
    day = _Widget()
    assert ui_theme.live_colors(day, {"bg": "#FFFFFF"})["bg"] == "#FFFFFF"
    assert day._sr_theme_original["background"] == "#FFFFFF"


def test_workspace_turns_the_live_theme_on():
    workspace = (SRC / "app" / "workspace.py").read_text(encoding="utf-8")
    assert "install_live_theme()" in workspace
    assert workspace.count("set_live_theme(") >= 3
