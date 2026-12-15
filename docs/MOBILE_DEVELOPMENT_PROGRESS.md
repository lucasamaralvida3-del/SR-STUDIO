# Progresso do ecossistema móvel

## Ciclo de 15/12/2026

O inventário das distribuições está em `docs/MOBILE_COMPATIBILITY.md`. O código Android permanente está na branch `release/android-mobile-2-premium`. A branch Windows G2 conserva uma pasta Android experimental mais antiga. Consulte a branch permanente e o manifesto público para verificar o versionCode 7 e o pacote definitivo.

Neste ciclo, o receptor local informa capacidades do protocolo 1 sem alterar as rotas de pedidos e catálogo. A importação da fila HTTPS converte produtos malformados em erros de validação, impedindo a gravação e a confirmação de entrega de um pedido inválido. Testes cobrem autenticação do endpoint e rejeição do item inválido.

Pendências: instalação em aparelho físico, identidade e permissões por dispositivo, atualização de estados do Windows no Android, falhas por pedido, tarefas e notificações.

## Ciclo de 15/12/2026 — diagnóstico da fila

O Windows identifica pedidos que a fila HTTPS entrega com dados incompatíveis e exibe seus protocolos e motivos no painel de conexões. Esses pedidos continuam na hospedagem para análise. Os pedidos válidos do mesmo lote são gravados e confirmados normalmente. Um teste cobre a mistura de pedido válido e inválido. A identidade individual dos aparelhos continua pendente porque a conexão HTTPS atual usa um código compartilhado. A migração de autenticação deve preservar os aparelhos pareados e será tratada em um ciclo próprio.
