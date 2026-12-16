# G2 Beta 89 — trocar o layout da página

- **Trocar layout** (`layout_swap.py`, comando `swap_page_layout`): botão na miniatura da página (ou clique direito).
  Abre a aba Layouts com as composições para a quantidade exata de produtos, desenhadas sobre o fundo da própria
  página. Muda só a posição: fundo, logo, data, produtos, preços e fotos editadas continuam. Um único desfazer.
  Desmarcando "Manter fundo, logo e produtos", a aba volta a mostrar a biblioteca dos PPTX.
- **Enunciados vindos da tela de Cartazes:** aquele leitor grava o título em `source_campaign_title`; a montagem só
  lia `section`. Agora lê os dois. Cidade, nome da planilha e favoritos também passam a valer por esse caminho.
- Aviso com os itens que a tela de Cartazes não traz (PROMOÇÃO em branco).
- Com enunciados, a separação por categoria começa desligada e age dentro de cada enunciado.
