# Beta 2.17 — cores do encarte e Ano Novo de Ofertas

**Cores e logo** (Estúdio, Fundos; `graphics2/flyer_colors.py`, `qml/FlyerLook.qml`): comandos `set_flyer_colors` (`parts`: slots, city, date; cor vazia volta à original) e `set_flyer_logo` (`logo_id` ou `path`).
A escolha fica em `page.metadata["flyer_colors"]` e é refeita ao trocar layout, data ou cidade; trocar o encarte começa de novo. A arte não muda: a barra da cidade recebe duas formas por cima, e a cor de antes
de cada peça fica em `flyer_own_colors`. Nos encartes antigos dos PPTX a logo faz parte do fundo e as ofertas de madeira são desenho: o programa avisa.

**Ano Novo de Ofertas** (`reveillon-ofertas-ano-novo`): fundo, data e layouts do Réveillon com outra logo, desenho próprio da loja (`tools/logo_ano_novo_3d.py`, Blender; `tools/build_reveillon_ano_novo.py`).
A imagem de referência enviada era prévia com marca d'água de um banco de imagens e não foi usada.

**Lista do celular:** a última promoção de cada produto é a de antes do início da lista, como no Montador. Usava o dia de hoje, e no segundo dia da promoção mostrava ela mesma.
