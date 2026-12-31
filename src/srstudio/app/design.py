from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Colors:
    sidebar: str = "#FCFDFF"
    sidebar_dark: str = "#F1F4FF"
    sidebar_hover: str = "#EEF2FF"
    sidebar_active: str = "#2C4BFA"
    sidebar_text: str = "#425072"
    sidebar_muted: str = "#8492AE"

    primary: str = "#2C4BFA"
    primary_hover: str = "#1F3CE0"
    primary_pressed: str = "#1A31BD"
    primary_soft: str = "#EAEEFF"
    primary_soft_hover: str = "#D9E0FF"

    promotion: str = "#2C4BFA"
    promotion_hover: str = "#1F3CE0"
    promotion_soft: str = "#EAEEFF"
    wholesale: str = "#7C3AED"
    wholesale_hover: str = "#6527CF"
    wholesale_soft: str = "#F2ECFF"

    success: str = "#0F9D63"
    success_soft: str = "#E9F8F1"
    warning: str = "#C2790A"
    warning_soft: str = "#FFF5DB"
    danger: str = "#DC2626"
    danger_soft: str = "#FDECEF"
    info: str = "#0284C7"
    info_soft: str = "#E6F4FC"
    purple: str = "#7C3AED"
    purple_soft: str = "#F2ECFF"

    bg: str = "#EEF2FE"
    surface: str = "#FFFFFF"
    surface_alt: str = "#F7F9FF"
    surface_hover: str = "#F1F4FF"
    surface_pressed: str = "#E6EBFA"
    border: str = "#DCE3F4"
    border_strong: str = "#C3CEE8"
    shadow: str = "#D8E0F3"

    text: str = "#152033"
    text_muted: str = "#657186"
    text_subtle: str = "#8C98AA"
    text_on_primary: str = "#FFFFFF"
    scroll: str = "#BFCBE8"
    selection: str = "#D9E0FF"


COLORS = Colors()

SPACING = {
    "2xs": 2,
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 24,
    "2xl": 32,
    "3xl": 40,
}

RADIUS = {
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 20,
}

FONT = {
    "family": "Segoe UI",
    "display": 28,
    "page_title": 22,
    "title": 20,
    "section": 14,
    "body": 10,
    "small": 9,
    "micro": 8,
}

LAYOUT = {
    "sidebar_width": 244,
    "topbar_height": 72,
    "page_pad_x": 28,
    "page_pad_y": 24,
    "content_max": 1500,
}

NAVIGATION = (
    ("Início", "⌂"),
    ("Central 5.0", "◈"),
    ("Encartes Studio", "▣"),
    ("Biblioteca", "▧"),
    ("Configurações", "⚙"),
    ("Promoções", "⚡"),
    ("Atacado", "▦"),
    ("Montador", "☰"),
    ("Cartaz manual", "✎"),
    ("Verduras", "♣"),
    ("Scanntech", "▥"),
    ("Clube SR", "▤"),
)

# Menu lateral: "CRIAR" (Promoções e Atacado) vem antes, montado pelo Professional, que põe o Cartaz manual e as Verduras junto.
NAV_SECTIONS = (
    ("ESTÚDIO", ("Início", "Encartes Studio", "Biblioteca", "Central 5.0", "Configurações")),
    ("CRIAR", ("Montador", "Cartaz manual", "Verduras", "Scanntech", "Clube SR")),
)

NAV_ICONS = dict(NAVIGATION)

PAGE_META = {
    "Promoções": (
        "Gerador de Cartazes de Promoção",
        "Cartazes unitários para impressão · 1 preço, 2 preços e Clube Exclusivo",
    ),
    "Atacado": (
        "Gerador de Cartazes de Atacado",
        "Cartazes Atacarejo para impressão · varejo, atacado, quantidade e histórico",
    ),
    "Montador": ("Montador de promoção", "Da foto do caderno à planilha pronta, com custo e última promoção do CISS"),
    "Cartaz manual": ("Cartaz manual", "Escolha o modelo, preencha e imprima, sem planilha"),
    "Verduras": ("Verduras e preços da loja", "O que mudou de preço no CISS, dois produtos por folha"),
    "Scanntech": ("Promoções da Scanntech", "As que a loja aceitou, com preço, validade e limite, prontas para o cartaz"),
    "Clube SR": ("Mandar para o Clube", "Uma lista inteira de produtos para o aplicativo, com data e hora marcadas"),
    "Início": ("Início", "Visão geral do projeto e atalhos rápidos"),
    "Central 5.0": ("Central 5.0", "O que resolver hoje, consulta de preço e últimos cartazes"),
    "Encartes Studio": ("Encartes Studio", "Editor visual de encartes e artes livres"),
    "Biblioteca": ("Biblioteca", "Produtos, imagens, planilhas e modelos em um só lugar"),
    "Banco de Produtos": ("Banco de Produtos", "Catálogo e memória local de produtos"),
    "Banco de Imagens": ("Banco de Imagens", "Imagens de produtos aprendidas, revisadas e reutilizáveis"),
    "Planilhas": ("Planilhas", "Importação e treinamento de dados e projetos Canva"),
    "Modelos": ("Modelos", "Templates SR e layouts aprendidos"),
    "Configurações": ("Configurações", "Aparência, som, impressão e arquivos"),
}
