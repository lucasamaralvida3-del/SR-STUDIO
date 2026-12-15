# G2 Beta 80 — memória de layouts, banco de fotos e galeria

Origem: 11 PPTX oficiais (261 páginas).

## Memória de layouts (`graphics2/layout_memory.py`)
82 layouts em 12 campanhas. Cada um guarda fundo, peças, área da foto, nome, preço, unidade, clube, promoção, data e cidade.

| Campanha | Produtos por página |
|---|---|
| Café com Pão Quentinho | 1, 1, 1, 1, 1, 2, 5, 7, 9, 9, 11, 11 |
| Ofertão do Fim de Semana | 1, 1, 1, 2, 2, 3, 11, 14, 16 |
| Ofertas do Fim de Semana | 1, 1, 1, 1, 1, 2, 9, 10, 11, 12 |
| Semana da Limpeza | 3, 7, 10 |
| Semana da Limpeza · Natal | 3, 7 |
| Açougue Premiado | 1, 1, 1, 1, 1, 1, 3, 4, 8, 9 |
| Quinta do Filé Imperdível | 1, 1, 1, 1, 3, 3, 8, 10, 11, 12 |
| Oferta Relâmpago | 1 |
| Terça Verde Hortifruti | 1, 1, 1, 1, 1, 1, 4, 6, 7, 8, 13 |
| Natal da Economia | 1, 1, 1, 1, 1, 1, 4, 9, 13 |
| Hora da Gelada | 4, 5, 7 |
| Café com Pão · Natal | 3, 6 |

A distribuição usa o menor número de páginas, com layouts completos primeiro; quando não há encaixe, até três vagas ficam ocultas.
Os slots usam `reference_style = "learned"` e seguem o mesmo contrato do Beta 79.

## Banco de fotos (`graphics2/product_bank.py`)
Pares nome/foto conferidos visualmente. Só liga quando palavras, marca e peso são iguais. Ordem: foto do produto,
vínculo manual, banco aprovado do usuário, banco dos encartes. A foto é copiada para a pasta do usuário.

## Galeria (`graphics2/flyer_gallery.py`)
Fundos, logos e personagens soltos, no painel Fundos.

## Limites conhecidos
- Fontes comerciais dos PPTX (High Cruiser, Zing Rust, Proxima Nova) não são distribuídas: data e preço inclinado usam fontes livres parecidas.
- Textos fixos da arte nessas fontes viraram imagem.
