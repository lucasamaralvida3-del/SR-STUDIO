# Beta 1.23: informação certa, histórico de preço e a própria senha

## Datas (`srstudio/core/promo_dates.py`)

- Uma leitura só para cartazes, Estúdio, aplicativo e avisos: `find_period(texto)` devolve o texto inteiro, o primeiro e o último dia.
- Entende um dia, período, vários dias (`30, 31/12 E 01/01/2027`), mês por extenso, `31/12/26`, `28.12.2026` e data sem ano perto de
  palavras como DIA, ATÉ e VALIDADE. Data que não existe não é aceita.
- A data do nome do arquivo só acusa conflito quando fica fora do período do enunciado.

## Importação (`srstudio/importers/columns.py`)

- Cartazes e Estúdio usam os mesmos nomes de coluna. Os cartazes só recorrem aos nomes extras quando nenhuma aba está no formato de
  sempre, para uma aba de apoio não virar oferta.
- Cabeçalho desconhecido: a janela **Quais são as colunas?** (`app/columns_window.py`) guarda a escolha em `~/.srstudio5/colunas.json`.
- Produto sem preço, preço zerado, negativo ou com erro do Excel é avisado com a linha. A linha TOTAL não vira produto.

## TV

- Carrinho mostra Clube SR, preço da promoção e limite, com as peças do encarte.
- `_pill(limit=...)`: com preço acima de R$ 1.000 o conjunto encolhe em vez de cortar o segundo preço. No Vidro o nome sai de baixo do selo.
- Tabela: o nome sumia com dois preços; o selo passou para baixo dele.

## Histórico de preço (`srstudio/products/offers.py`)

- A Central mostra as ofertas anteriores do produto, acha produtos de planilhas antigas e lista o que ficou mais caro que da última vez.
- `price_history` ganhou Clube, validade e tipo; o histórico antigo continua valendo.

## Senha (`supabase/migrations/20261223010000_sr_relay_own_pin.sql`)

- `given_pin`: a senha ainda é a que outra pessoa deu. Quem entra assim no PC recebe a pergunta no meio da tela; também dá para trocar
  em **nome da pessoa → Trocar minha senha**. Exige a senha atual, conta erros e bloqueia como a entrada.
- Quem cuida das contas continua redefinindo a senha de qualquer um. Aí a pergunta volta para a pessoa.
- Trocar derruba as sessões do aplicativo daquela conta. O registro anota a troca, nunca a senha.

## Saiu

- SR IA do menu, Validação, Exportação e Modo Prova antigos, com o editor antigo e os testes que só olhavam para ele. O início mostra
  a fila de cartazes no lugar das páginas daquele editor.
- Falhas que não deixavam rastro agora vão para o registro de erros (`note_error`), também no Estúdio.

Conferir: `tests/test_informacao_certa_123.py`, `tests/test_casos_dificeis_123.py`, `tools/render_beta123.py` e `tools/test_sr_relay_e2e.ts`.
