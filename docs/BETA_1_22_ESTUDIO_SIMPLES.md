# Beta 1.22: excluir páginas, Estúdio simples e TV com cara de comercial

## Páginas

- `×` em cada miniatura, `Excluir todas` ao lado de `Adicionar página` (com confirmação), menu do botão direito e botões em Projeto.
- `delete_page` com `blank` troca a última página por uma em branco; sem `blank`, a regra antiga continua. `delete_all_pages` recomeça o encarte.
- Tudo é uma ação só: o aviso traz `Desfazer` e Ctrl+Z também volta. Os produtos continuam na lista.
- Montar automaticamente ganhou `Apagar as páginas que já existem` (`replace_pages`), desmarcado por padrão.
- A faixa de páginas rola quando o encarte é grande. No Pedir: "apagar todas as páginas".

## Estúdio simples

- À vista: Produtos, Layouts, Fundos, Texto (com as Formas), Projeto e TV. Slots, Camadas, réguas, grade e ajuste de vagas ficam em
  `Avançado`, no pé dos ícones. A escolha fica salva neste computador (`advancedTools`).
- `Ajuda` mostra o caminho em cinco passos, com um botão em cada um. A lista vazia já oferece escolher a planilha.
- Fundos troca a campanha inteira por miniatura (as 41 e as criadas pela pessoa) e muda a validade de todas as páginas.
- Texto traz oito frases prontas, já com letra, cor e efeito (`ready_texts.py`).
- Nos produtos, `+`, `−` e `★` viraram `Pôr`, `Não usar` e `Só dele`. A barra do item mostra o do dia a dia; o resto fica em `Mais…`.

## TV

- **Validade** (`tv_seal.py`): placa própria de duas cores, com o contraste dentro dela. Aparece na arte, na abertura, no destaque das 3 TVs,
  no duelo e no carrinho. Sem data no encarte, nada é escrito e o destaque não muda de lugar.
- Nome e preço: a cor da campanha é escurecida só o necessário (contraste 3 no nome, 6 no preço sobre o amarelo). A Esteira ganhou fundo escuro.
- **Carrinho** (`tv_commercial.py`): imagens calculadas por traçado de luz, em `assets/tv_commercial` (cerca de 0,5 MB). Camadas: corredor, balcão na
  cor da campanha, ofertas, fundo do carrinho, produtos, frente do carrinho.
- Layouts novos: Balcão do mercado, Pódio e Vidro. Estilos novos: Comercial de mercado, Cinema, Impacto e Câmera rápida (`tv_film.py`).

O código que calcula as imagens está em `tools/tv_commercial/` (C, sem dependências; `montar.sh` refaz tudo).

## OpenReel Video

Estudado em 22/12/2026 (github.com/Augani/openreel-video, licença MIT, © 2024-2026 Augustus Otu e colaboradores). É um editor em
TypeScript/WebGPU para navegador; o painel é Python com PIL. Nenhum código foi copiado. Vieram de lá as ideias de vazamento de luz, cubo,
zoom cruzado e desfoque de movimento por amostras. Ficaram de fora correção de cor, trilha e legendas: o painel da loja toca sem som e a
cor precisa ser a da embalagem.

Conferir: `tests/test_estudio_simples_122.py` e `tools/render_beta122.py`.
