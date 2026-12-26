# Beta 1.45: encartes que faltavam do Canva

Tudo copiado das peças do PPTX da loja, conferido lado a lado com a página do Canva.

**Padrão SR** (`reference_campaigns`), com os mesmos cartões e modelos dos outros:
- `dia-do-consumidor`: Dia do Consumidor.
- `natal-de-ofertas`: Natal de Ofertas, fundo claro.
- `ofertas-especiais-natal`: Ofertas Especiais com o Papai Noel. O fundo de vários produtos é o de sempre, com os enfeites de Natal por cima.

**Aprendidos** (`layout_memory`), com as páginas do Canva e outras montadas com as mesmas peças:

| Encarte | Do Canva | Feitas com as peças |
| --- | --- | --- |
| `show-de-ofertas` | 12 e 1 | 8, 6, 4 e 2 |
| `black-friday` | 6, 8, 10 e 1 | 4 e 2 |
| `acougue-tabua` | 4, 6, 8, 9 e 1 | 2 |
| `oferta-especial` | 2 e 1 | 4 e 6 |
| `dia-dos-pais` | 8 | 4, 2 e 1 |
| `bateu-a-fome-novo` | 4, 5, 3 e 1 | 2 |

**Sabores** (`flavors.py`): só o layout de 1 produto do `bateu-a-fome-novo` tem o lugar (`flavors` na vaga). A janela Produto e preço ganha ali o campo
"Sabores (separe por vírgula)"; o texto fica no produto (`flavors`), então acompanha desfazer, salvar e troca de encarte. Vazio, o bloco some. Com muitos, a letra diminui
e a lista abre em duas colunas (até 12); o selo do Clube empurra o bloco para baixo.

Entraram 9 fotos de lanches no banco, tiradas do mesmo arquivo.

Diferenças de propósito:
- **Validade:** etiquetas e frase maiores que no original, onde quase não se liam. Rodapé sem data escrita na arte.
- **Preço:** branco em cima do laranja (açougue) ou do bege (madeira) e laranja em cima do cinza (pais) ficam em tom escuro, pela regra de leitura que já vale para todos.
- **Nomes do Show de Ofertas:** as etiquetas de baixo cresceram; no original a letra tinha 9 px.
- **Letras:** Zing Rust não é livre, então os preços do Show usam a SR Anton inclinada. A Chunk Five é livre e entrou como SR Bloco.
- **Cantos:** o PPTX exporta cantos quase com o dobro do raio; os das etiquetas foram medidos na página do Canva.

Ficaram fora: os sorteios de Dia das Mães e Dia dos Pais (não são encarte de ofertas) e o "Chegou queijo".

`tools/build_date_labels.py --only` agora joga fora os recortes de um fundo refeito.
