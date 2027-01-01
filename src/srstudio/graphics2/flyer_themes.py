"""Encartes separados por tipo (Terça Verde, Limpeza, Economia...), para escolher pela miniatura."""
from __future__ import annotations

from typing import Any

OWN_STYLES = "Meus estilos"
OTHERS = "Outros"

# Tipo -> encartes na ordem da tela: os novos, os de data festiva e os antigos. (campanha, nome curto, etiqueta)
THEMES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "Fim de Semana": (
        ("ofertas-fim-de-semana", "Ofertas Fim de Semana", "Novo"),
        ("ofertas-fim-de-semana-ano-novo", "Ofertas Fim de Semana", "Ano Novo"),
        ("fim-de-semana-natal", "Natal de Ofertas", "Natal"),
        ("fds-ofertao", "Ofertão do Fim de Semana", "Antigo"),
        ("fds-santa-juliana", "Ofertas do Fim de Semana", "Antigo")),
    "Limpeza": (
        ("ofertas-limpeza", "Ofertas da Limpeza", "Novo"),
        ("ofertas-limpeza-ano-novo", "Ofertas da Limpeza", "Ano Novo"),
        ("limpeza-natal", "Semana da Limpeza", "Natal"),
        ("limpeza", "Semana da Limpeza", "Antigo")),
    "Terça Verde": (
        ("terca-verde", "Terça Verde", "Novo"),
        ("ofertas-hortifruti", "Ofertas do Hortifruti", "Novo"),
        ("terca-verde-ano-novo", "Terça Verde", "Ano Novo"),
        ("ofertas-hortifruti-ano-novo", "Ofertas do Hortifruti", "Ano Novo"),
        ("hortifruti-natal", "Ofertas do Hortifruti", "Natal"),
        ("terca-verde-hortifruti", "Terça Verde Hortifruti", "Antigo")),
    "Quarta Café com Pão": (
        ("quarta-cafe", "Quarta Café com Pão", "Novo"),
        ("quarta-cafe-ano-novo", "Quarta Café com Pão", "Ano Novo"),
        ("quarta-cafe-natal", "Quarta Café com Pão", "Natal"),
        ("cafe-natal", "Café com Pão", "Natal"),
        ("cafe-quentinho", "Café com Pão Quentinho", "Antigo"),
        ("cafe-quentinho-chef", "Café com Pão · Chef", "Antigo")),
    "Quinta Filé": (
        ("quinta-file", "Quinta Filé", "Novo"),
        ("quinta-file-ano-novo", "Quinta Filé", "Ano Novo"),
        ("quinta-file-natal", "Quinta Filé", "Natal"),
        ("quinta-do-file", "Quinta do Filé Imperdível", "Antigo")),
    "Economia": (
        ("ofertas-economia", "Ofertas da Economia", "Novo"),
        ("ofertas-economia-ano-novo", "Ofertas da Economia", "Ano Novo"),
        ("natal-economia", "Natal da Economia", "Natal"),
        ("folia-economia", "Folia da Economia", "Carnaval"),
        ("muito-economia", "Muito + Economia", "Antigo")),
    "Açougue": (
        ("ofertas-acougue", "Ofertas do Açougue", "Novo"),
        ("ofertas-churrasco", "Ofertas de Churrasco", "Novo"),
        ("ofertas-churrasco-ano-novo", "Ofertas de Churrasco", "Ano Novo"),
        ("ofertas-acougue-natal", "Ofertas do Açougue", "Natal"),
        ("acougue-premiado", "Açougue Premiado", "Antigo"),
        ("acougue-tabua", "Ofertas do Açougue · tábua", "Antigo"),
        ("acougue-cortes", "Cortes Especiais", "Antigo")),
    "Bebidas": (
        ("hora-gelada-nova", "Hora da Gelada · chope", "Novo"),
        ("ofertas-bebidas", "Oferta de Bebidas", "Novo"),
        ("hora-da-gelada-ano-novo", "Hora da Gelada", "Ano Novo"),
        ("hora-da-gelada-natal", "Hora da Gelada", "Natal"),
        ("hora-da-gelada", "Hora da Gelada", "Antigo")),
    "Relâmpago": (
        ("relampago-nova", "Oferta Relâmpago · raio", "Novo"),
        ("oferta-relampago", "Oferta Relâmpago", "Antigo")),
    "Datas e festas": (
        ("reveillon-ofertas", "Réveillon de Ofertas", "Ano Novo"),
        ("reveillon-ofertas-ano-novo", "Ano Novo de Ofertas", "Dourado"),
        ("ano-novo", "Ano Novo de Ofertas", "Ano Novo"),
        ("fim-de-ano", "Fim de Ano", "Ano Novo"),
        ("hohoho-ofertas", "Hohoho de Ofertas", "Natal"),
        ("volta-as-aulas", "Volta às Aulas", "Laranja"), ("volta-as-aulas-verde", "Volta às Aulas", "Verde"),
        ("dia-do-consumidor", "Dia do Consumidor", "Março"),
        ("pascoa", "Ofertas de Páscoa", "Páscoa"),
        ("dia-dos-pais", "Dia dos Pais", "Agosto"),
        ("black-friday", "Black Friday", "Novembro"),
        ("natal-de-ofertas", "Natal de Ofertas · claro", "Natal"),
        ("aniversario", "Ofertas de Aniversário", "Aniversário"),
        ("rodeio", "Rodeio de Ofertas", "Rodeio"),
        ("selecao-ofertas", "Seleção de Ofertas", "Copa")),
    OTHERS: (
        ("ofertas-especiais", "Ofertas Especiais", "Novo"),
        ("ofertas-especiais-natal", "Ofertas Especiais", "Natal"),
        ("oferta-especial", "Oferta Especial · madeira", "Antigo"),
        ("show-de-ofertas", "Show de Ofertas", "Antigo"),
        ("ofertas-baby", "Ofertas Baby", "Novo"),
        ("pescados", "Oferta de Pescados", "Antigo"),
        ("bateu-a-fome-novo", "Bateu a Fome Aí?", "Novo"),
        ("bateu-a-fome", "Bateu a Fome Aí?", "Antigo"),
        ("oferta-quente", "Oferta Quente de Verão", "Verão")),
}
_PLACE = {row[0]: (group, order, row[1], row[2])
          for group, rows in THEMES.items() for order, row in enumerate(rows)}


def flyer_themes() -> list[dict[str, Any]]:
    """Todos os encartes, já em ordem. O que ainda não tem tipo entra em Outros: nada some da lista."""
    from .campaign_change import campaign_gallery
    from .layout_memory import own_style_ids
    from .reference_flyers import CAMPAIGN_STYLE, _campaign_asset
    own = own_style_ids()
    order = [*THEMES, OWN_STYLES]
    found = []
    for item in campaign_gallery():
        key = item["id"]
        if key in own:
            group, place, name, tag = OWN_STYLES, 0, item["label"], "Seu"
        elif key in _PLACE:
            group, place, name, tag = _PLACE[key]
        else:
            group, place, name = OTHERS, 99, item["label"]
            tag = "Natal" if "natal" in key else "Novo" if key in CAMPAIGN_STYLE else "Antigo"
        # Tema com personagem aparece pela capa, que já traz o selo desenhado.
        cover = _campaign_asset(key, "background-figure") if key in CAMPAIGN_STYLE else None
        found.append((order.index(group), place, {
            "id": key, "group": group, "name": name, "tag": tag,
            "picture": cover["preview_url"] if cover else item["preview"],
            "seal": "" if cover else item["seal"], "box": item["box"]}))
    return [row for _group, _place, row in sorted(found, key=lambda item: item[:2])]
