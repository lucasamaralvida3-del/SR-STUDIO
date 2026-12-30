# SR Studio Mobile — distribuição permanente

O APK experimental Beta 2 foi assinado com chave debug efêmera (certificado SHA256 7a2624702828749df911ff2838e6ffaaa8426aff3e52adacf3aa6ce8a1b924aa). A chave privada não foi preservada no artefato. O Android não permite substituir esse APK por um APK assinado com outra chave.

Para evitar desinstalação e perda de dados, a distribuição permanente usa applicationId br.com.srstudio.mobile, enquanto o aplicativo experimental mantém br.com.srstudio.solicitacoes. O APK debug de desenvolvimento usa br.com.srstudio.mobile.debug. Na primeira instalação permanente, mantenha o antigo aplicativo, confira e resolva pedidos pendentes nele e configure novamente a conexão no novo. O histórico local antigo não é migrado automaticamente; os pedidos já recebidos pelo PC continuam no PC.

## Preparação única

No computador Windows, instale JDK 17 e GitHub CLI, execute android/setup-signing.ps1, autentique-se com uma conta com permissão de administrar secrets do repositório e defina uma senha forte. O script cria ou reutiliza uma chave PKCS12 local, configura os quatro secrets criptografados do GitHub e aciona a publicação. Guarde a chave e a senha em backup seguro; não publique a chave nem envie a senha no chat. Não substitua a chave após a primeira publicação.

## Atualizações futuras

A central de atualizações da instalação permanente lê os manifestos HTTPS:
- https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main/android-updates/mobile/beta.json
- https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main/android-updates/mobile/stable.json

Formato SR_MOBILE_UPDATE_1: format, package, channel, versionCode inteiro crescente, versionName, url do APK em release oficial, size, sha256 e notes. A assinatura deve corresponder ao certificado do último APK publicado neste canal. O aplicativo também valida o pacote e assinatura do APK antes de solicitar instalação ao Android. O canal experimental antigo não é alterado. Não se realiza downgrade automático. O canal Stable é independente e não é publicado automaticamente pelo workflow Beta.

O workflow de publicação só roda com [publish-mobile-beta] na mensagem do commit. Verifica a chave e compila, testa, assina, valida, publica a release imutável, confirma o arquivo servido e então grava o manifesto. Não divulga a chave. Se os secrets estiverem ausentes, não publica. Os downloads interrompidos reiniciam; APKs completos verificados podem ser reaproveitados. O usuário pode precisar confirmar instalação no Android.

## Mobile 2.0 Beta 5

Em Ajustes → Diagnóstico de conexão, o aplicativo consulta o catálogo e, quando disponível, a capacidade do protocolo 1 do PC. Servidores antigos que respondem 404 ou 501 à consulta de capacidades continuam aceitos se o catálogo responder normalmente. Esta atualização conserva o pacote permanente, os dados locais e a assinatura publicada.

## Mobile 2.0 Beta 6

A tela de login usa uma fotografia original do depósito e a identidade Midnight Gold do SR Studio. O PC cria as contas por loja. O aplicativo solicita usuário e senha por HTTPS, guarda o token da sessão apenas na memória e pede novo login após reiniciar. A migração do serviço hospedado foi aplicada e validada antes da publicação desta versão. Aplicativos antigos continuam com o código compartilhado durante a transição.

## Mobile 2.0 Beta 8

A tela Encartes lista os encartes que o PC (G2 Beta 95 ou mais nova) compartilhou nos últimos 15 dias. O usuário escolhe as páginas, compartilha com outro aplicativo ou salva no álbum SR Studio da galeria (Android 10 ou mais novo). Exige a sessão da conta da loja. As imagens vêm por endereços assinados do mesmo servidor e ficam no cache do aplicativo, apagadas quando o encarte sai da lista. A migração `sr_relay_flyers` e a função `sr-relay` versão 5 foram aplicadas antes da publicação. Pacote, certificado e dados locais são mantidos.

## Mobile 2.0 Beta 12

Meus pedidos mostra a situação de cada cartaz pedido (na fila, no PC, aprovado, imprimindo, impresso ou recusado com o motivo) e atualiza sozinho com a tela aberta. Usa `GET /v1/poster-requests`, que depende da migração `sr_relay_order_status` e da função `sr-relay` nova. Com o servidor antigo, a tela avisa e mostra o que o aparelho guardou, como antes. Pacote, certificado e dados locais são mantidos.

## Mobile 2.0 Beta 13

O preço do pedido manual aceita vírgula (12,90 virava 1290). O botão Mostrar do login mostra a senha, o leitor abre o produto lido e o teclado não cobre mais os campos. Mensagens de falta de internet em português. Nada muda no servidor. Pacote, certificado e dados locais são mantidos.

## Mobile 2.0 Beta 14

Tela Montar promoção: bipar os produtos, fotografar o caderno, colocar os preços, aprovar e conferir a gôndola. Usa a mesma fila de pedidos dos encartes (nada muda no servidor) e precisa do SR Studio Beta 2.0 no PC principal. O custo não vem para o celular. Avisos opcionais, a cada 15 minutos. Inclui as correções da Beta 13, que não chegou a ser publicada. Pacote, certificado e dados locais são mantidos.

## Mobile 2.0 Beta 15

Montar promoção escolhe a promoção antes de bipar ou fotografar. Nas que têm mais de uma parte (Segunda, Carnes e Verduras, Quinta Filé e Fim de Semana), cada produto entra na parte marcada e pode mudar depois. Em Cervejas, Usar as da última traz as da promoção mais recente, com o preço que quem tem permissão de preço pode mudar. Precisa do SR Studio Beta 2.01 no PC; com a 2.0, a tela continua como na Beta 14. Nada muda no servidor. O custo não vem para o celular. Pacote, certificado e dados locais são mantidos.
