# Beta 1.21: a capa com personagem não muda mais de quantidade

No Fim de Semana · Natal de Ofertas, a capa original tem 3 ofertas ao lado do Papai Noel. Desde a 1.19, o gerador enchia a
capa (de 4 a 8 cartões) quando isso economizava uma página. Como os produtos individuais mudam quantos sobram, marcar de 6 a
10 individuais em uma planilha de 69 trocava a capa.

- `COVER_ORIGINAL` em `product_categories.py`: a capa tem sempre a quantidade do original (3 no canto, 8 do lado, na Quarta
  Café com Pão de Natal). O encarte pode ganhar uma página por isso.
- Um encarte que cabe inteiro na capa continua em uma página só. Com individuais ou outros setores, vale a quantidade original.
- Montagem por setor segue a mesma regra. O modelo Grade não mudou.

Conferir: `tests/test_capa_121.py`.
