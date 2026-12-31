"""O cartaz desenhado pelo SR Studio quando o PowerPoint não consegue montar.

Usa o mesmo modelo e os mesmos dados que iriam para o PowerPoint. Um Office sem licença, por exemplo, abre o modelo mas não deixa
escrever nele, e nenhum cartaz ficava pronto.
"""
from __future__ import annotations

from pathlib import Path

from srstudio.core.models import Product
from srstudio.posters import live_preview
from srstudio.posters.auto_model import PosterAutoModelResolver as Auto
from srstudio.posters.core import PosterKind, image_page
from srstudio.posters.legacy_bridge import LegacyPosterBridge, legacy_models_root, wholesale_model_path

_FILES = {Auto.TYPE_ONE_PRICE: ("SEGUNDA_DA_LIMPEZA_1_PRECO.pptx", "SEGUNDA_DA_LIMPEZA_1_PRECO_COM_LIMITE.pptx"),
          Auto.TYPE_TWO_PRICES: ("SEGUNDA_DA_LIMPEZA_2_PRECOS.pptx", "SEGUNDA_DA_LIMPEZA_2_PRECOS_COM_LIMITE.pptx"),
          Auto.TYPE_CLUB_ONLY: ("CLUBE_EXCLUSIVO.pptx", "CLUBE_EXCLUSIVO_COM_LIMITE.pptx"),
          Auto.TYPE_SALE: ("CARTAZ_VENDA.pptx", "CARTAZ_VENDA.pptx")}


def _limit(text: str) -> str:
    text = text.strip().upper()
    return text if not text or text.startswith("LIMITE") else f"LIMITE DE {text} POR CPF"


def sheet(product: Product, kind: PosterKind, campaign: str = "") -> tuple[Path, dict[str, tuple[str, ...]]]:
    """O modelo e as linhas de cada caixa, tirados do mesmo pedido que o PowerPoint recebe."""
    bridge = LegacyPosterBridge()
    if kind == PosterKind.WHOLESALE:
        job, model = bridge._wholesale_jobs([product])[0], wholesale_model_path()
        needed = job["varejo"], job["atacado"], job["total"]
        texts = {"SR_ATACADO_NOME": (job["nome"],), "SR_ATACADO_VAREJO": (job["varejo"],), "SR_ATACADO_PRECO": (job["atacado"],), "SR_ATACADO_TOTAL": (f"R$ {job['total']}",),
                 "SR_ATACADO_QUANTIDADE": (str(job["quantidade_texto"]).upper(),), "SR_ATACADO_QUANTIDADE_2": (str(job["quantidade_2_texto"]).upper(),)}
        named = "SR_ATACADO_NOME"
    else:
        job = bridge._promotion_jobs([product], campaign)[0]
        type_, limit, unit = job["tipo"], str(job["limite"] or "").strip(), job["unidade_exibicao"]
        model = legacy_models_root() / _FILES.get(type_, _FILES[Auto.TYPE_SALE])[bool(limit)]
        validity = tuple(row for row in (job["validade_rotulo"], job["validade"]) if str(row or "").strip())
        needed = (job["clube"],) if type_ == Auto.TYPE_CLUB_ONLY else (job["promocao"], job["clube"]) if type_ == Auto.TYPE_TWO_PRICES else (job["promocao"],)
        if type_ == Auto.TYPE_CLUB_ONLY:
            named = "SR_CLUBE_PRODUTO"
            texts = {"SR_CLUBE_PRECO": (job["clube"],), "SR_CLUBE_VALIDADE": validity, "SR_CLUBE_LIMITE": (_limit(limit),)}
        elif type_ in (Auto.TYPE_ONE_PRICE, Auto.TYPE_TWO_PRICES):
            named = "SR_PRODUTO"
            texts = {"SR_CAMPANHA": (str(job["campanha"]).upper(),), "SR_PRECO_PROMO": (job["promocao"],), "SR_VALIDADE": validity, "SR_LIMITE": (_limit(limit),),
                     **({"SR_PRECO_CLUBE": (job["clube"],), "SR_UNIDADE_PROMO": (unit,), "SR_UNIDADE_CLUBE": (unit,)} if type_ == Auto.TYPE_TWO_PRICES else {"SR_UNIDADE": (unit,)})}
        else:
            named = "SR_VENDA_PRODUTO"
            texts = {"SR_VENDA_PRECO": (job["promocao"],), "SR_VENDA_UNIDADE": (unit,)}
        texts[named] = (job["produto"],)
    if not all(str(value or "").strip() for value in needed):  # sem preço nunca sai cartaz
        raise ValueError(f"{product.name}: falta o preço.")
    boxes = {piece.name: piece for piece in live_preview.read_slide(model).pieces}
    if missing := [name for name, rows in texts.items() if name not in boxes and any(str(row).strip() for row in rows)]:
        raise ValueError(f"O modelo {model.name} não tem o campo {missing[0]}.")
    texts[named] = live_preview.name_lines(texts[named][0], boxes[named])
    return model, {name: tuple(str(row) for row in rows) for name, rows in texts.items()}


def draw_pdf(product: Product, kind: PosterKind, campaign: str, target: Path) -> Path:
    """Uma folha, no tamanho do modelo e a 300 pontos por polegada."""
    model, texts = sheet(product, kind, campaign)
    image = live_preview.render(model, texts, round(live_preview.read_slide(model).width / 914400 * 300))
    target.write_bytes(image_page(image, 300).getvalue())
    return target


__all__ = ["draw_pdf", "sheet"]
