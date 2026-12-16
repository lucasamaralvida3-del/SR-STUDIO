# G2 Beta 92 — páginas que se ajustam

- **Setores pequenos juntos** (`product_categories.py`): com menos de 6 produtos, o setor se une ao mais parecido
  (`_AFFINITY`: higiene e limpeza, frios e açougue, frios e padaria...). A página leva o nome do que mostra
  ("Açougue e frios"). Antes, até 3 produtos já formavam uma página.
- **Produto entre páginas** (`layout_swap.send_to_page`): leva foto trocada, nome e preço editados; o destino ganha um
  espaço e a origem fecha o dela, no mesmo estilo de layout (`adapted_layout`). Página que fica vazia sai do encarte.
  Vaga vazia é usada antes de refazer o layout. Página montada slot a slot não é rearrumada. Limite de 17 por página.
- **Na tela:** soltar o produto no fundo da página ou em uma miniatura; arrastar a oferta da página até a miniatura;
  "Mudar de página" e "Tirar da página" na barra do item; "+" da lista adiciona à página aberta. Um único desfazer.
- A lista mostra em que página o produto está e ganhou o filtro "Em outra página".
