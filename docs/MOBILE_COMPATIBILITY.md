# Compatibilidade SR Studio Windows e Mobile

Atualizado em 15/12/2026. Esta matriz descreve o código e os manifestos públicos. As rotas de versão 1 permanecem disponíveis para os aplicativos instalados.

| Produto | Versão publicada | Pacote | Contrato |
|---|---|---|---|
| Windows G2 | Beta 78 | Launcher Beta | Receptor local e fila HTTPS versão 1, usuários Mobile com PIN de 4+ dígitos |
| Android permanente | Mobile 2.0 Beta 7, versionCode 10 | `br.com.srstudio.mobile` | Pedidos e catálogo versão 1, sessão persistente protegida no Android Keystore |
| Android experimental | APK 1.2 | `br.com.srstudio.solicitacoes` | Pedidos manuais e seleção de catálogo versão 1 |

O receptor local oferece `GET /v1/capabilities` com autenticação pelo código da conexão. A resposta inclui `protocol`, `features` e `request_statuses`. Clientes antigos podem ignorar esse recurso e continuar usando as rotas existentes. A fila HTTPS mantém as rotas atuais. O endpoint de capacidades não indica presença em tempo real.

Cada pedido possui UUID. A repetição do protocolo com o mesmo conteúdo retorna o estado gravado. Conteúdo divergente gera conflito. O Windows grava os pedidos recebidos da fila HTTPS antes de confirmar a entrega ao serviço.

Os estados atualmente disponíveis são `pending`, `approved`, `rejected`, `printing` e `sent`. `sent` indica envio à impressão no Windows. O Android permanente registra o último estado confirmado localmente e ainda não consulta alterações posteriores. Identidade individual de dispositivo, permissões por operação e notificações exigem contratos adicionais.

O relatório 782 é exigido no PC para aprovar, preparar, abrir ou imprimir pedidos de Atacado. Sua validade de duas horas começa na importação bem-sucedida. O catálogo recebido pelo Android não informa a validade atual do relatório no PC.

## Próximo ciclo

Oferecer consulta de estados por protocolo, sincronização incremental e permissões por operação. Validar instalação no aparelho físico.

## Contas móveis

O PC administra contas por loja; o Postgres guarda hash bcrypt do PIN e SHA-256 do token de sessão. O Android Beta 7 exige login HTTPS uma vez e protege a sessão local com Android Keystore. A sessão permanece ativa até saída manual, desativação ou redefinição da conta pelo PC. Clientes antigos mantêm sessões de 12 horas. Aplicativos antigos que usam o código compartilhado continuam compatíveis durante a transição e ainda não oferecem revogação individual por aparelho.

A Beta 78 do Windows muda apenas a navegação visual de produtos, imagens, planilhas e modelos. Não altera o contrato de pedidos versão 1, portanto o Android Beta 7 continua compatível.
