from pathlib import Path
import zipfile
from lxml import etree

from srstudio.core.models import Product, StudioProject
from srstudio.posters import wholesale_management as wm
from srstudio.posters.wholesale_layout import transform_model, NS, FIELDS


def p(code="1", name="SABONETE PROTEX LAVANDA 85G", price="3,69"):
    return Product(code=code, original_name=name, retail_price="5,83",
                   wholesale_price=price, quantity="12", unit="UN")


def test_print_state_survives_identical_import_but_not_price_change():
    project = StudioProject()
    a = p()
    wm.restore(project, a)
    wm.record_print(project, [a], "test.pdf")
    wm.remember(project, a)
    b = p()
    wm.restore(project, b)
    assert wm.printed(b)
    assert not wm.checked(b)
    c = p(price="4,00")
    wm.restore(project, c)
    assert not wm.printed(c)
    assert wm.checked(c)
    assert c.metadata["atacado_status"] == "ALTERADO"


def test_deselected_and_copies_persist():
    project = StudioProject()
    a = p()
    a.metadata.update(atacado_print_selected=False, atacado_copies=3, atacado_sector="Limpeza")
    wm.remember(project, a)
    b = p()
    wm.restore(project, b)
    assert not wm.checked(b)
    assert wm.copies(b) == 3
    assert wm.sector(b) == "Limpeza"


def test_removed_group_member_flags_original_cartaz():
    from types import SimpleNamespace
    project = StudioProject()
    a, b = p(), p("2", "SABONETE PROTEX CAMOMILA 85G")
    groups = wm.prepare_import(project, [a, b], None)
    assert len(groups) == 1
    project.products = groups
    project.settings["poster_queues"] = {"wholesale": [groups[0].id]}
    result = wm.prepare_import(project, [p()], SimpleNamespace(removed_codes=("2",)))
    assert len(result) == 1
    assert wm.state(project)["removed"][0]["codes"] == ["1", "2"]


def test_original_pptx_named_fields_and_blank_header(tmp_path):
    original = Path("src/srstudio/assets/poster_templates/legacy/models/ATACADO.pptx")
    target = tmp_path / "ATACADO.pptx"
    transform_model(original, target)
    with zipfile.ZipFile(original) as before, zipfile.ZipFile(target) as after:
        assert after.testzip() is None
        old = etree.fromstring(before.read("ppt/slides/slide1.xml"))
        new = etree.fromstring(after.read("ppt/slides/slide1.xml"))
        pres = etree.fromstring(after.read("ppt/presentation.xml"))
        height = int(pres.find("p:sldSz", NS).get("cy"))
        names = {x.get("name") for x in new.xpath("//p:cNvPr", namespaces=NS)}
        assert FIELDS <= names
        for shape in new.xpath("//p:spTree/*", namespaces=NS):
            text = " ".join(shape.xpath(".//a:t/text()", namespaces=NS)).upper()
            assert not ("OFERTAS" in text and "QUANTIDADE" in text and "ATACADO" in text)
            off = shape.find("p:spPr/a:xfrm/a:off", NS)
            if off is not None:
                assert int(off.get("y")) >= round(height * .25)
        old_fonts = set(old.xpath("//a:latin/@typeface", namespaces=NS))
        new_fonts = set(new.xpath("//a:latin/@typeface", namespaces=NS))
        assert new_fonts <= old_fonts
        assert "Algerian" in new_fonts
