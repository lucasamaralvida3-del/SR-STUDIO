# Beta 2.06 — achar pelo código

Pedido em 30/12/2026: o código 86 (asa de frango) não era achado, e o Cartaz manual ganha um campo para o código.

- **Número é código.** `CissLink.exact` usa `/api/buscar`, que procura o código exato (de barras, de balança ou interno). A busca por pedaço
  (`/ceasa/buscar`) exige três caracteres e devolve só 20 produtos: servia para nome, não para código. `search` escolhe sozinha.
- Um código curto pode ser de dois produtos. Aí a pessoa escolhe; o programa não adivinha.
- **Cartaz manual:** `manual.with_system` preenche nome, unidade e preço. Promoção que vale hoje vem com a data dela; sem promoção, o preço de venda.
  No Clube Exclusivo o preço fica em branco, porque o do sistema não é o do Clube. O que era do produto anterior (Clube, quantidade, limite) sai.
- O nome perde a letra do setor ("A ASA FRANGO KG", "V BANANA PRATA").
