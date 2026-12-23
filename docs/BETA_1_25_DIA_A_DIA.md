# Beta 1.25: pedidos do celular, cópia de segurança e Estúdio mais rápido

## Meus pedidos no celular (`supabase/migrations/20261223020000_sr_relay_order_status.sql`)

- O PC conta à loja a situação de cada pedido (aprovado, recusado com o motivo, imprimindo, impresso) depois de cada sincronização:
  `POST desktop/orders`. O celular lê com `GET poster-requests`; cada pessoa vê só os dela, dos últimos 30 dias.
- Recusar pede o motivo (pode ficar em branco). O recado interno de falha de impressão não vai para o celular.
- **Depende do servidor.** Sem a migração `sr_relay_order_status` e a função `sr-relay` nova, o PC tenta de novo a cada meia hora e o
  aplicativo mostra o que guardou no aparelho, como antes.

## Cópia de segurança (`diagnostics/backup.py`)

- Configurações → Cópia de segurança. Uma por dia, na pasta escolhida: `dados/AAAA-MM-DD.zip` (ficam as 15 últimas) e `fotos/`, só com o que é novo.
- Não leva a conexão da loja (`cloud.json`) nem o acesso das contas (`acesso.json`): são chaves.
- Voltar uma cópia acontece na próxima abertura, antes de qualquer banco ser aberto. Antes de trocar, guarda como estava em
  `antes-de-voltar.zip`. Se um arquivo não puder ser trocado, tudo volta ao que era.

## Estúdio (`command_router.py`, `scene_update.py`, `operations.py`)

- Mover, girar, redimensionar, alinhar e trocar de camada copiam só a página aberta (`transaction(here=True)`), e a tela aproveita essa cópia.
- Trocar de página não lê nem manda peça nenhuma: `SceneUpdates.turn_page`.
- `item_slots` (111 KB a cada movimento) não vai mais para a janela, que não usa.

## Arquivos de fora (`core/safe_xml.py`)

- Os 39 pontos que leem XML de PowerPoint e Excel recusam DOCTYPE, entidades e partes gigantes.
