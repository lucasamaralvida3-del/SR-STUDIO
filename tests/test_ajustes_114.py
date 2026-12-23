"""Beta 1.14: conferência de preços no Estúdio, validade vencida, unidade, textos e abertura."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from PIL import Image

from srstudio.core.models import Product
from srstudio.graphics2.flyer_check import commercial_notes
from srstudio.images.pixels import pixel_list
from srstudio.posters.commercial import PosterCommercialValidator
from srstudio.posters.preflight import PosterBatchPreflight
from srstudio.posters.core import PosterKind
from srstudio.posters.validity import is_over, validity_end, validity_note

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"


def test_studio_flyer_gets_the_same_price_check_as_posters():
    # Cenoura: promoção acima do preço normal; Maracujá: abaixo do custo (casos da lista de 18 a 20/12)
    cenoura = {"id": "1", "original_name": "CENOURA KG", "unit": "KG", "price": "4.99", "retail_price": "4.87",
               "metadata": {}}
    notes = commercial_notes(cenoura)
    assert notes and notes[0][0] == "warning" and "acima do preço de venda" in notes[0][1]
    maracuja = {"id": "2", "original_name": "MARACUJA KG", "unit": "KG", "price": "3.99", "retail_price": "6.99",
                "metadata": {"cost": "4.50"}}
    level, text = commercial_notes(maracuja)[0]
    assert level == "error" and "abaixo do custo" in text
    assert commercial_notes({"id": "3", "original_name": "ALHO KG", "unit": "KG", "price": "19.90", "retail_price": "24.90",
                             "metadata": {"cost": "15"}}) == []
    assert commercial_notes({"id": "4", "nonsense": object(), "price": "abc"}) == []


def test_flyer_check_lists_price_and_validity_rows():
    source = (SRC / "graphics2" / "flyer_check.py").read_text(encoding="utf-8")
    assert 'note("commercial", level' in source and 'note("validity", "warning"' in source
    qml = (SRC / "graphics2" / "qml" / "GraphicsEditor.qml").read_text(encoding="utf-8")
    assert "concat(flyerCheck.notes || [])" in qml


def test_validity_that_is_over_or_ends_today_is_flagged():
    today = date(2026, 12, 21)
    assert validity_end("18/12 A 20/12/2026") == date(2026, 12, 20)
    assert validity_note("18/12 A 20/12/2026", today) == "A validade terminou em 20/12/2026."
    assert validity_note("18/12 a 21/12/2026", today) == "A validade termina hoje (21/12)."
    assert validity_note("22/12 A 24/12/2026", today) == ""
    assert validity_note("", today) == "" and validity_note("qualquer coisa", today) == ""
    assert is_over("01/12 A 05/12/2026", today) and not is_over("", today)


def test_poster_preflight_warns_about_expired_validity():
    product = Product(original_name="CAFE PILAO 500G", unit="UN", price=Decimal("19.90"), validity="01/12 A 05/12/2026",
                      metadata={"promotion_type": 1})
    report = PosterBatchPreflight().evaluate([product], PosterKind.PROMOTION)
    codes = {issue.code for issue in report.issues}
    assert "VALIDADE_VENCIDA" in codes


def test_more_unit_rules():
    check = PosterCommercialValidator.unit_warning
    assert "UN" in check(Product(original_name="PICANHA BOVINA KG", unit="UN"))
    assert "1KG" in check(Product(original_name="LINGUICA TOSCANA 1KG", unit="KG"))
    assert "90G" in check(Product(original_name="BISCOITO 90G", unit="KG"))
    # pacote fechado vendido por unidade e carne por quilo continuam sem aviso
    assert check(Product(original_name="ARROZ TIO JOAO 5KG", unit="UN")) == ""
    assert check(Product(original_name="ARROZ 5 KG", unit="UN")) == ""
    assert check(Product(original_name="CARNE MOIDA", unit="KG")) == ""
    assert check(Product(original_name="BANANA KG", unit="KG")) == ""


def test_plain_words_for_people():
    turbo = (SRC / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    launch = turbo.split("def _show_graphics2_launch_result", 1)[1].split("def ", 1)[0]
    assert 'self.toast.show("Estúdio de Encartes aberto.", "success"' in launch
    assert "result.message" not in launch
    workspace = (SRC / "app" / "workspace.py").read_text(encoding="utf-8")
    assert "Instalada neste computador · {__version__}" not in workspace
    assert '"Professional / Development"' not in workspace


def test_studio_opening_waits_less_and_warns_when_slow():
    from srstudio.app import shell_look
    assert shell_look.STUDIO_LONGEST_MS == 12000
    turbo = (SRC / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    assert "está demorando para abrir" in turbo


def test_pixels_work_on_old_and_new_pillow():
    image = Image.new("L", (3, 2), 7)
    assert pixel_list(image) == [7] * 6
    rgb = Image.new("RGB", (2, 1), (1, 2, 3))
    assert pixel_list(rgb) == [(1, 2, 3), (1, 2, 3)]
    for path in ("images/corpus_inventory.py", "images/library.py", "graphics2/mobile_job.py"):
        assert ".getdata()" not in (SRC / path).read_text(encoding="utf-8")
    assert "image.mirrored(" not in (SRC / "graphics2" / "qt_renderer.py").read_text(encoding="utf-8").split("def _flipped")[0]


def test_price_notes_show_up_beside_the_sheet_comparison(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("beta91", Path(__file__).with_name("test_flyer_check_beta91.py"))
    beta91 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(beta91)
    from srstudio.graphics2.flyer_check import check_flyer

    router = beta91._built(beta91._sheet(tmp_path / "a.xlsx"))
    report = check_flyer(router.session.document)
    assert report["prices_ok"] == report["prices_total"] == 20  # a comparação com a planilha não mudou
    flagged = {row["title"] for row in report["notes"] if row["kind"] == "commercial"}
    # a planilha de teste tem promoções acima do preço de VENDA: agora elas aparecem para conferir
    assert "DETERGENTE MARCA4 500ML" in flagged and "CERVEJA MARCA2 350ML" in flagged
    assert "DETERGENTE MARCA0 500ML" not in flagged
    assert report["note_errors"] == 0
