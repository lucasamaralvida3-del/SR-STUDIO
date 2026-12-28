# Beta 1.48: cartazes de verduras ("Meio a meio")

- Modelo `poster_templates/half/MEIO_A_MEIO.pptx`: o arquivo da loja, com as caixas nomeadas `SR_CIMA_*` e `SR_BAIXO_*`. `MeioAMeio.ps1` monta o lote em uma sessão do PowerPoint; sem PowerPoint, `halves.py` desenha as mesmas medidas.
- Fica em pasta própria porque a pasta `legacy/models` tem o conjunto de modelos conferido por teste.

## Aba Verduras (menu CRIAR, Alt+4)

- Lê o relatório 208 do CISS, o mesmo da Biblioteca (`CostBook`). `ShelfBook` é a única porta das telas para ele e só entrega código, nome e preço de varejo: o custo não chega aqui.
- O 208 não traz o setor: `greens.is_green` decide pelo nome. "Não é verdura" e "Falta alguma?" corrigem, e a correção fica por código em `verduras.json`, junto com o nome, a unidade e o último preço que virou cartaz.
- "Mudou de preço": o preço é outro em relação ao último cartaz; sem cartaz, em relação ao relatório anterior. O que mudou já vem marcado, e sai da lista depois de impresso ou salvo.
- Dois produtos por folha, na ordem da lista. Sobrou um, ele sai em cima e embaixo. "Repetir embaixo" faz uma folha para cada produto.
- "Corrigir": nome e unidade ficam guardados; o preço vale só até o próximo relatório.

## Cartaz manual

- Modelo novo "Meio a meio": produto de cima, produto de baixo e "Repetir o mesmo embaixo". Não tem a faixa de validade.
- Com ele escolhido, a parte de baixo da tela mostra as verduras do 208 (`GreensPicker`): marcar imprime junto, e "Pôr em cima" / "Pôr embaixo" preenche o cartaz. Aqui nada vem marcado.
- `poster_output.py` tem o salvar e o imprimir que as duas telas usam.
