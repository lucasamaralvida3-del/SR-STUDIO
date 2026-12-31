"""Estúdio de Encartes: trabalho repetido que prendia a tela."""
from __future__ import annotations

import random
import threading
import time

from PIL import Image

from srstudio.graphics2 import autosave, image_suggestions
from srstudio.graphics2.flyer_figures import _EDGE, free_areas
from srstudio.graphics2.model import GraphicsDocument, Rect


def _counted(monkeypatch, module, name):
    real, seen = getattr(module, name), []

    def counted(*args, **more):
        seen.append(args[0])
        return real(*args, **more)
    monkeypatch.setattr(module, name, counted)
    return seen


def test_gravacao_automatica_nao_rele_os_pontos_antigos(tmp_path, monkeypatch):
    manager, document = autosave.AutosaveManager(tmp_path), GraphicsDocument(name="Encarte")
    for _ in range(9):
        manager.save(document)
    read = _counted(monkeypatch, autosave, "load_package")
    path = manager.save(document)
    assert manager.latest(document.id).path == path == manager.latest_any().path
    assert read == [path]  # só a que acabou de gravar; antes eram 26
    assert len(manager.list_recovery_points(document.id)) == 8


def test_procurar_o_ponto_salvo_abre_so_o_mais_novo(tmp_path, monkeypatch):
    manager, document = autosave.AutosaveManager(tmp_path), GraphicsDocument(name="Encarte")
    paths = [manager.save(document) for _ in range(5)]
    getattr(autosave, "_READ", {}).clear()  # como no Estúdio recém-aberto
    read = _counted(monkeypatch, autosave, "load_package")
    assert manager.latest(document.id).path == paths[-1]
    assert read == [paths[-1]]


def test_ponto_que_estraga_depois_de_conferido_deixa_de_valer(tmp_path):
    manager, document = autosave.AutosaveManager(tmp_path), GraphicsDocument(name="Encarte")
    first, second = manager.save(document), manager.save(document)
    assert manager.latest(document.id).path == second
    second.write_bytes(b"estragado")
    assert manager.latest(document.id).path == first
    assert [point.path for point in manager.list_recovery_points(document.id)] == [first]
    assert second.is_file()  # fica guardado para investigar


def test_fotos_medidas_antes_de_montar(tmp_path, monkeypatch):
    from srstudio.graphics2 import image_autofit, photo_clearance
    sources = []
    for number in range(4):
        picture = Image.new("RGBA", (300, 400), (0, 0, 0, 0))
        picture.paste((200, 30, 30, 255), (40 + number, 30, 250, 380))
        picture.save(tmp_path / f"{number}.png")
        sources.append(str(tmp_path / f"{number}.png"))
    where = []
    real = Image.open
    monkeypatch.setattr(Image, "open", lambda *args, **more: (where.append(threading.current_thread().name), real(*args, **more))[1])
    ahead = photo_clearance.PhotosAhead()
    ahead.ask([*sources, "", str(tmp_path / "nao_existe.png")])
    limit = time.monotonic() + 20
    while ahead._running and time.monotonic() < limit:
        time.sleep(.01)
    assert set(where) == {"sr-medir-fotos"}
    where.clear()
    early = [(image_autofit.product_content_crop(source), photo_clearance._measured(image_autofit.source_path(source), image_autofit.product_content_crop(source))) for source in sources]
    assert not where  # na hora de montar nenhuma foto é aberta para medir
    image_autofit._content_crop.cache_clear()
    photo_clearance._silhouette.cache_clear()
    assert early == [(image_autofit.product_content_crop(source), photo_clearance._measured(image_autofit.source_path(source), image_autofit.product_content_crop(source))) for source in sources]


def _areas_before(area, figure):
    """A conta como era até a 2.15."""
    zones = [Rect(z.x + z.width * _EDGE, z.y, z.width * (1 - 2 * _EDGE), z.height) for z in figure]
    zones = [z for z in zones if z.x < area.right and z.right > area.x and z.y < area.bottom and z.bottom > area.y]
    if not zones:
        return [area]
    across = sorted({area.x, area.right, *(v for z in zones for v in (z.x, z.right) if area.x < v < area.right)})
    down = sorted({area.y, area.bottom, *(v for z in zones for v in (z.y, z.bottom) if area.y < v < area.bottom)})
    found = [Rect(x0, y0, x1 - x0, y1 - y0) for i, x0 in enumerate(across) for x1 in across[i + 1:]
             for j, y0 in enumerate(down) for y1 in down[j + 1:]
             if not any(z.x < x1 and z.right > x0 and z.y < y1 and z.bottom > y0 for z in zones)]
    largest = [a for a in found if not any(b is not a and b.x <= a.x and b.y <= a.y and b.right >= a.right and b.bottom >= a.bottom for b in found)]
    return sorted(largest, key=lambda r: -r.width * r.height)


def test_espaco_em_volta_do_personagem_continua_igual():
    dice = random.Random(7)
    for _ in range(60):
        figure = [Rect(dice.uniform(-50, 900), dice.uniform(-50, 1100), dice.uniform(5, 400), dice.uniform(5, 400)) for _ in range(dice.randrange(0, 9))]
        assert free_areas(Rect(30, 200, 1000, 1000), figure) == _areas_before(Rect(30, 200, 1000, 1000), figure)


def test_texto_sem_acento_nao_e_conferido_letra_por_letra(monkeypatch):
    seen = _counted(monkeypatch, image_suggestions.unicodedata, "normalize")
    assert image_suggestions._plain("arroz 5kg") == "ARROZ 5KG" and image_suggestions._plain(None) == ""
    assert not seen
    assert image_suggestions._plain("pão de açúcar ½") == "PAO DE ACUCAR 1⁄2"
