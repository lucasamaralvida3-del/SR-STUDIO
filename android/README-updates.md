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

## Candidata Mobile 2.0 Beta 6

A tela de login usa uma fotografia original do depósito e a identidade Midnight Gold do SR Studio. O PC cria as contas por loja. O aplicativo solicita usuário e senha por HTTPS, guarda o token da sessão apenas na memória e pede novo login após reiniciar. A migração do serviço hospedado deve ser aplicada e validada antes da publicação desta versão. Aplicativos antigos continuam com o código compartilhado durante a transição.
