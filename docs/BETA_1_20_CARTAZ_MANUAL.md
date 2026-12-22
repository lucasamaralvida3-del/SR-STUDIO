# Beta 1.20: Cartaz manual, Central do dia e perfil

## O que mudou

- **Cartaz manual** (Criar, `Alt+3`, e no Início). Os cinco modelos da antiga "Geração Manual": Promoção de 1 e de
  2 preços, Clube Exclusivo, Atacado e Cartaz Venda. Com limite preenchido, o modelo "com limite" entra sozinho.
  - `posters/manual.py`: o que foi digitado vira um `Product` e segue pelo mesmo motor do PowerPoint
    (`PosterStagingService`) e pela mesma impressão das Promoções e do Atacado.
  - `posters/live_preview.py`: a prévia lê o próprio `.pptx` (fotos, faixas e WordArt) e acompanha a digitação sem abrir
    o PowerPoint. "Ver pelo PowerPoint" mostra a arte exata. Em um PC sem PowerPoint, o PDF sai deste desenho, com aviso.
  - Digitar o nome procura na planilha aberta e já preenche preço, validade e limite. A lista junta vários cartazes no
    mesmo PDF. "Fazer de novo" guarda os últimos 24 (`cartaz-manual.json`).
- **Central 5.0** (`app/central_view.py`, regras em `diagnostics/day_panel.py`): o que resolver hoje (ofertas vencidas ou que
  terminam hoje, pedidos do celular, relatório do Atacado, fotos, preços, impressora, falhas), consulta de preço por nome,
  código ou código de barras, últimos cartazes (abrir e imprimir de novo) e a situação do computador.
- **Perfil** (`app/profile_view.py`): no canto de cima, só o nome. O menu traz modo noturno, som, Configurações, registro,
  trocar de usuário e, só com permissão, Gerenciar usuários.
- **Pedidos do celular**: botão "Limpar pedidos". Os resolvidos saem da tela; os que ainda esperam só saem se a pessoa
  confirmar, e ficam como recusados. Um pedido que está indo para a impressora nunca é limpo. As linhas continuam no banco
  (`cleared_requests`), para o mesmo pedido não entrar de novo pela internet.
- **Som** (`app/sounds.py`): três toques curtos feitos pelo programa, com volume. Pedido novo do celular avisa com som.
- **Configurações** (`app/settings_view.py`): som, tempo do aviso, tela ao entrar, animação de abertura, pasta dos PDFs,
  enunciado do Cartaz manual, salvamento automático, abrir a pasta de dados, limpar cartazes prontos e abrir o registro.
- **Janela**: o SR Studio e o Estúdio de Encartes abrem sempre maximizados.

## Corrigido no caminho

- Aprovar, recusar ou imprimir um pedido do celular dava erro na hora de anotar no registro (`sqlite3.Row` não tem `.get`).
- O SR Studio e o Estúdio gravam o mesmo `settings.json`; trocar o tema em um apagava o que o outro tinha acabado de mudar.
- A borda dos cartões ficava preta ao digitar em um campo dentro deles.

## Como conferir

`tests/test_cartaz_manual_120.py` e `tools/render_beta120.py`, que abre as telas no Windows, usa cada função e fotografa.
