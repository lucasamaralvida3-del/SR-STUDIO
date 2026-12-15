# Progresso do ecossistema móvel

## Ciclo de 15/12/2026

O inventário das distribuições está em `docs/MOBILE_COMPATIBILITY.md`. O código Android permanente está na branch `release/android-mobile-2-premium`. A branch Windows G2 conserva uma pasta Android experimental mais antiga. Consulte a branch permanente e o manifesto público para verificar o versionCode 7 e o pacote definitivo.

Neste ciclo, o receptor local informa capacidades do protocolo 1 sem alterar as rotas de pedidos e catálogo. A importação da fila HTTPS converte produtos malformados em erros de validação, impedindo a gravação e a confirmação de entrega de um pedido inválido. Testes cobrem autenticação do endpoint e rejeição do item inválido.

Pendências: instalação em aparelho físico, identidade e permissões por dispositivo, atualização de estados do Windows no Android, falhas por pedido, tarefas e notificações.

## Ciclo de 15/12/2026 — diagnóstico da fila

O Windows identifica pedidos que a fila HTTPS entrega com dados incompatíveis e exibe seus protocolos e motivos no painel de conexões. Esses pedidos continuam na hospedagem para análise. Os pedidos válidos do mesmo lote são gravados e confirmados normalmente. Um teste cobre a mistura de pedido válido e inválido. A identidade individual dos aparelhos continua pendente porque a conexão HTTPS atual usa um código compartilhado. A migração de autenticação deve preservar os aparelhos pareados e será tratada em um ciclo próprio.

## Ciclo de 15/12/2026 — contas móveis

Publicados G2 Beta 75 no Launcher e Mobile 2.0 Beta 6 (`versionCode 9`) no canal Android Beta. A função `sr-relay` versão 2 e a migração `sr_relay_users` estão ativas no Supabase SR Studio Pedidos. O PC cria, redefine e desativa contas por loja; o Android exige login HTTPS, recebe sessão temporária e usa o nome da conta nas solicitações. O app conserva pacote e assinatura permanentes. CI Windows, Android e PostgreSQL aprovados. Um teste na hospedagem confirmou criação, login, acesso ao catálogo, revogação da sessão e acesso do cliente legado; a loja temporária foi removida.

Limitações: falta validar a instalação e a experiência em aparelho físico; o login exige HTTPS e novo acesso após reiniciar o processo; aparelhos antigos ainda usam o código compartilhado durante a transição. Próximo ciclo: identidade por dispositivo, permissões por operação e sincronização de estados do pedido.

## Ciclo de 15/12/2026 — PIN Mobile

Publicada G2 Beta 76 no Launcher Beta. A criação e redefinição de conta no PC aceita PIN numérico de 4 a 72 dígitos. Senhas anteriores continuam válidas até a redefinição. A migração `sr_relay_pin_4` e a função `sr-relay` versão 3 estão ativas no Supabase SR Studio Pedidos. O Mobile 2.0 Beta 6 continua compatível sem novo APK. O teste de produção confirmou rejeição de três dígitos, criação e login com `1234`, rejeição de PIN incorreto e revogação após desativação; a loja temporária foi removida. CI PostgreSQL, Windows, teste visual, empacotamento e publicação passaram. Permanece o bloqueio de 15 minutos após cinco tentativas incorretas.
