# Beta 1.19 — Fim de Semana · Natal de Ofertas (22/12/2026)

- Campanha nova do padrão SR (`fim-de-semana-natal`), tirada do PPTX "OFERTAS FIM DE SEMANA NOVA". Fundos comparados com os JPG originais.
- São dois Papais Noéis: na capa ele aponta, no canto de baixo (`figure`, `place: corner`); na página de produto único ele espia pela direita (`figure-single`). Cada tipo de página tem o seu fundo.
- A capa original tem 3 ofertas. Com mais de 8 produtos, a capa fica com a menor quantidade, a partir de 3, que não aumente o número de páginas. `CORNER_LAYOUTS` vai de 2 a 10.
- Nesta capa não há barra no rodapé, porque ela passaria na frente do personagem. A regra vale para trocar layout: contando a barra, no máximo 16% do personagem pode ficar atrás (`STRIP_LIMIT`).
- Grade tem composição própria para o personagem no canto (`page_cells`).
- Trocar para este tema uma página com mais de 8 produtos divide a primeira em duas.
- Montagem por setor: só o primeiro setor com mais de um produto abre com a capa.
- Planilha com "natal" e "fim de semana" (ou "natal de ofertas") no nome já sugere este tema.
