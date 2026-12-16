# G2 Beta 87 — edição livre e foto na proporção certa

- **Correção da Beta 86:** o `sourceClipRect` do Qt é ignorado em image providers; a foto inteira era espremida na
  caixa já recortada. Agora o provider entrega a foto cortada (`_raw_signature` inclui o corte).
- **Tamanho da foto** medido nos originais da Quinta Filé: enche o cartão e passa por trás da plaqueta
  (`CARD_LIMIT` = 22% do produto; destaque 8%). Preço e nome sempre por cima. Substitui a regra da Beta 85, que
  parava antes da plaqueta e deixava a foto pequena. Encartes salvos são ajustados ao abrir; foto movida é mantida.
- **Edição direta** (`direct_edit.py`, um desfazer por ação): barra flutuante do item; guias de alinhamento ao vivo
  (Ctrl solta, Shift anda reto); duplo clique edita o texto na página; canto aumenta a letra junto; lateral da foto
  corta; girar ao vivo; laço de seleção; Alt + arrastar copia; setas (Shift = 10 px); Esc, Ctrl+A, Ctrl+X, Ctrl+[ e ];
  botão do meio arrasta a página; soltar arquivo de imagem na página adiciona ou troca a foto.
- **Tirar fundo branco** sem internet: só o claro ligado à borda; rótulo branco continua.
- Mudar preço ou nome não desfaz foto trocada, cortada ou sem fundo.
