# SR Studio Mobile — atualizações próprias

A tela Ajustes > Central de atualizações lê manifestos HTTPS independentes:
- https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main/android-updates/beta.json
- https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/main/android-updates/stable.json

Formato SR_MOBILE_UPDATE_1: format, package, channel, versionCode (inteiro crescente global), versionName, url (asset APK da release oficial), size (bytes), sha256, notes.
A ausência do manifesto significa canal sem publicação. O aplicativo nunca instala versões mais antigas, mesmo ao trocar de canal. O APK precisa ter o mesmo applicationId e certificado de assinatura que o aplicativo instalado; o Android exige autorização para instalar APKs e pode mostrar confirmação.

O candidato debug da CI não é uma distribuição atualizável: a chave debug de cada máquina pode mudar. Para publicar, configurar uma chave permanente protegida nos secrets do GitHub Actions: SR_ANDROID_KEYSTORE_BASE64, SR_ANDROID_STORE_PASSWORD, SR_ANDROID_KEY_ALIAS, SR_ANDROID_KEY_PASSWORD. Não guardar chaves privadas no repositório. Recuperar a chave da versão 1.2 se existir; se for impossível, a primeira migração para uma chave definitiva exigirá procedimento explícito para preservar configurações e pedidos. Não desinstalar automaticamente.

A publicação deve validar APK assinado, package, versionCode, certificado e SHA256, disponibilizar o asset imutável de release e somente então atualizar o manifesto do canal em main. Stable nunca é alterado pela publicação Beta. A troca de canal não realiza downgrade. Downloads interrompidos são reiniciados, sem reaproveitar arquivos parciais; APKs completos já verificados podem ser reaproveitados. O aplicativo não instala silenciosamente nem concede permissões por conta própria.
