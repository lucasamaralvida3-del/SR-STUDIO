# Beta 1.47: "CADA" no lugar de "UN"

- Pedido da loja: "UN" confundia o cliente em alguns produtos. `unit_word.py` é o único lugar que decide a palavra: `unit_word` (o que a arte escreve) e `unit_code` (o que o produto guarda, que continua `UN`).
- Vale para os encartes padrão e aprendidos, a plaquinha NA PROMOÇÃO, os slots, os modelos do Canva e a TV. KG, QUILO, À LATA e as outras não mudam.
- `LIMITE 3 UN POR CPF` continua com UN: ali é quantidade.
- "CADA" é mais larga: `_roomy_unit` usa o vão entre o número e a borda da plaqueta, sem encostar; na faixa de baixo ela começa depois do número.
- Encarte salvo com "UN" abre com "CADA" (`upgrade_unit`), sem mexer no que foi arrumado à mão.
