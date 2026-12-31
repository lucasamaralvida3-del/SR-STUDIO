# Beta 2.08 — mais firme e sem travar

Pedido em 30/12/2026: passar a noite otimizando, tentar quebrar o SR Studio de várias maneiras, corrigir o que quebrar e os travamentos. O visual novo das abas ficou para depois, a pedido.

## Travamentos
- Atacado: `_fit_wholesale_columns` media todos os textos da tabela a cada ajuste. Agora lê cada linha uma vez e mede só os cinco textos mais largos de cada coluna.
- Seleção de muitas linhas: `<<TreeviewSelect>>` e os ajustes de coluna são juntados por `tk_safe.idle_once`; quinhentos avisos viram um.
- Memória: um campo vigiado (`trace_add`) segurava a tela inteira depois de fechada. `tk_safe` solta o aviso quando a tela dona dele fecha. Em 40 voltas por todas
  as abas, a memória ia de 157 a 388 MB; agora fica em 158 MB.

## Arquivos estragados
- `diagnostics/database_care.py`: banco ilegível na abertura é guardado ao lado (`.estragado-data`) e volta a cópia do dia (`.copia`), feita em segundo plano só de banco inteiro.
  Banco preso por outro programa não conta como estragado.
- `studio_bridge` / `autosave.rescue`: o encarte do projeto que não abre volta da gravação automática mais nova que abre, ou da cópia ao lado; a barra do Estúdio avisa.
  Antes, um encarte vazio tomava o lugar sem aviso. Arquivo preso por outro programa nunca é trocado.
- `core/saved.fields_of`: listas do Montador e consulta da Scanntech são lidas campo a campo, no tipo certo.
- `core/steady_files.py`: antes de trocar um arquivo de dados, o conteúdo vai para o disco; e a troca insiste quando o antivírus ou o Excel está com o arquivo.

## Outros
- Medida infinita, "nan" ou acima de 100 mil é recusada na entrada dos comandos do Estúdio, e a cena enviada à tela nunca leva número sem valor.
- Cartaz manual aceita texto colado com quebra de linha. Preço acima de 10^15 não é preço.
- O recebimento de pedidos do celular atende cada aparelho em uma linha própria.
- Erros que ficavam calados agora são ditos: exportar o Controle Atacado e salvar uma cópia da planilha.

## Como foi testado
- `tools/stress_app.py`: clica, digita e troca de tela ao acaso no programa inteiro, com CISS, Clube e Scanntech de mentira (com erro, queda e demora) e, com `--chaos`, gravações que falham.
- `tools/stress_studio.py`: o mesmo no Estúdio de Encartes, com cliques, teclas, comandos e valores esquisitos.
- `tests/test_robustez_208.py`: um teste para cada correção.
