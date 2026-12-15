# Compatibilidade SR Studio Windows e Mobile

Atualizado em 15/12/2026. Esta matriz descreve o código e os manifestos públicos. As rotas de versão 1 permanecem disponíveis para os aplicativos instalados.

| Produto | Versão publicada | Pacote | Contrato |
|---|---|---|---|
| Windows G2 | Beta 72 | Launcher Beta | Receptor local e fila HTTPS versão 1 |
| Android permanente | Mobile 2.0 Beta 4, versionCode 7 | `br.com.srstudio.mobile` | Pedidos manuais e seleção de catálogo versão 1 |
| Android experimental | APK 1.2 | `br.com.srstudio.solicitacoes` | Pedidos manuais e seleção de catálogo versão 1 |

O receptor local oferece `GET /v1/capabilities` com autenticação pelo código da conexão. A resposta inclui `protocol`, `features` e `request_statuses`. Clientes antigos podem ignorar esse recurso e continuar usando as rotas existentes. A fila HTTPS mantém as rotas atuais. O endpoint de capacidades não indica presença em tempo real.

Cada pedido possui UUID. A repetição do protocolo com o mesmo conteúdo retorna o estado gravado. Conteúdo divergente gera conflito. O Windows grava os pedidos recebidos da fila HTTPS antes de confirmar a entrega ao serviço.

Os estados atualmente disponíveis são `pending`, `approved`, `rejected`, `printing` e `sent`. `sent` indica envio à impressão no Windows. O Android permanente registra o último estado confirmado localmente e ainda não consulta alterações posteriores. Identidade individual de dispositivo, revogação, permissões e notificações exigem contratos adicionais e migração da fila hospedada.

O relatório 782 é exigido no PC para aprovar, preparar, abrir ou imprimir pedidos de Atacado. Sua validade de duas horas começa na importação bem-sucedida. O catálogo recebido pelo Android não informa a validade atual do relatório no PC.

## Próximo ciclo

Definir identidade e autorização por dispositivo no serviço hospedado com migração para aparelhos pareados. Depois, oferecer consulta de estados por protocolo e sincronização incremental. Validar o Android versionCode 7 e o APK experimental 1.2 antes de mudar rotas.

## Candidata de contas móveis

A branch `feature/mobile-users-auth` contém uma migração para contas por loja, hash de senha bcrypt no Postgres e sessões temporárias com token aleatório. O PC administra as contas usando seu código de receptor. O novo Android exige login HTTPS ao abrir o app e mantém o token apenas na memória do processo. Desativar ou redefinir um usuário invalida suas sessões no servidor. Aplicativos antigos seguem usando o código compartilhado durante a transição e não oferecem revogação individual. A migração e a função hospedada precisam ser testadas e aprovadas antes de publicar o Android que exige login.
