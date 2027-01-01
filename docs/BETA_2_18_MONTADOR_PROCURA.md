# Beta 2.18 — o Montador procura os produtos sozinho

Lista do celular recebida com o PC fora do CISS entrava só com o texto ou o código de barras (`PhoneLists._add`), e nada procurava depois: 45 de 50 produtos com "?" para escolher um por um.

- `BuilderView._look_again`: ao abrir a lista, ao chegar do celular e ao liberar a tela, procura o que ainda não foi procurado, sem prender a janela. Sem acesso ao CISS, só avisa.
- `BuilderView.refresh` ("Atualizar do CISS"): procura também o que falta, depois do login.
- `_found` preenche as linhas que existem: preço, limite e parte ficam; o que a pessoa escolheu ou tirou no meio, também; código repetido sem preço sai.
- Cada linha é procurada uma vez por sessão (`desk["tried"]`).
