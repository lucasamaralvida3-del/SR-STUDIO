# Beta 1.18 — personagem na capa (22/12/2026)

## Quarta Café com Pão · Natal
- Campanha nova do padrão SR (`quarta-cafe-natal`), tirada do PPTX "OFERTAS QUARTA CAFÉ COM PÃO NOVO". Fundo, selo e Papai Noel são peças separadas; o fundo foi comparado com os JPG originais.
- A capa de 8 ofertas é a original (destaque, 2 cartões e barra de 5). As outras quantidades, de 2 a 11, seguem a mesma composição (`FIGURE_LAYOUTS`).
- O Papai Noel aparece na capa e nas páginas de um único produto, como no original.
- Diferença do PPTX: os nomes da barra são brancos (no original, marrom sobre vermelho).
- Planilha com "quarta" ou "café" e "natal" no nome já sugere esta campanha.

## Regra: página com personagem abre o encarte
- Vale para toda campanha que tenha uma página de vários produtos com personagem (17 aprendidas e a nova). Página de um só produto não conta.
- `plan_learned_pages` reserva a capa primeiro e distribui o resto. Entre duas capas, vem antes a que tem o título da campanha. Produto com estrela vem depois da capa.
- Vale também para montagem por setor, por enunciado, pelo celular e ao trocar a campanha de um encarte pronto.
- Capa com mais de 3 vagas sobrando ganha um layout do tamanho certo (`settle_cover`).

## Regra: o layout respeita o personagem
- `flyer_figures.py` sabe onde está o personagem: por layout em `layout_memory/figures.json`; no padrão SR, pela própria peça (mover ou apagar o Papai Noel muda o espaço livre).
- Trocar layout, Grade e levar produto de uma página para outra usam só a parte livre. Os cartões podem encostar em até 6% do personagem; a barra do rodapé fica no lugar dela.
- Layout que cobriria o personagem não aparece mais na lista. Só quando nenhum outro serve, entram os que menos encostam.

## Correções
- Ano Novo e Folia da Economia: o personagem estava guardado dentro de um produto e sumia ao trocar o layout.
- Pescados: os respingos contavam como parte da oferta e as composições iam parar em cima do logo.
- Folia da Economia: resto de preço preso na arte. O arquivo antigo (`8ad8a7af…webp`) continua no pacote para projetos já salvos.
