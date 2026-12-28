# Beta 1.47: "CADA" no lugar de "UN"

- Pedido da loja: "UN" confundia o cliente em alguns produtos. `unit_word.py` é o único lugar que decide a palavra: `unit_word` (o que a arte escreve) e `unit_code` (o que o produto guarda, que continua `UN`).
- Vale para os encartes padrão e aprendidos, a plaquinha NA PROMOÇÃO, os slots, os modelos do Canva e a TV. KG, QUILO, À LATA e as outras não mudam.
- `LIMITE 3 UN POR CPF` continua com UN: ali é quantidade.
- "CADA" é mais larga: `_roomy_unit` usa o vão entre o número e a borda da plaqueta, sem encostar; na faixa de baixo ela começa depois do número.
- Encarte salvo com "UN" abre com "CADA" (`upgrade_unit`), sem mexer no que foi arrumado à mão.

## Cartaz manual

- Caixinha "Avisar no cartaz: PRODUTO PRÓXIMO À VALIDADE", nos cinco modelos. `expiry_band.py` põe a faixa em cima do PDF pronto: o modelo e o motor do PowerPoint não mudam, e as letras continuam em vetor.
- Sem vão entre o nome e o que vem embaixo, o nome é achatado um pouco para abrir espaço. A prévia usa as mesmas medidas. O próximo cartaz começa sem a faixa.
- `validity_label`: uma data só depois de hoje sai "VÁLIDO ATÉ"; a de hoje, "VÁLIDO SOMENTE"; período, "VÁLIDO DE". Só no Cartaz manual; Promoções não muda. A frase entra na assinatura do cartaz guardado.
