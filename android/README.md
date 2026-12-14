# SR Studio Solicitações

O aplicativo Android envia pedidos de cartaz de promoção, Clube Exclusivo ou atacado. O SR Studio no Windows recebe o pedido, guarda os dados e deixa o operador revisar, aprovar, gerar o PDF e disparar a impressão.

## Usar na loja

1. Abra o SR Studio desta branch no PC. Na barra superior, clique em **Solicitações Android**. Selecione o IPv4 da placa de rede da loja e clique em **Ativar recebimento**.
2. Instale o APK de teste em um aparelho Android 6 ou mais recente. Com o celular na mesma rede, abra **Configurar conexão** e cole a conexão exibida no PC.
3. Preencha o cartaz e toque em **Enviar solicitação**. O app apresenta um protocolo quando o PC confirma o recebimento. Se a resposta se perder, **Reenviar solicitação** usa o mesmo protocolo.
4. Na fila do PC, selecione o pedido e confira o produto, os preços e os demais dados. Clique em **Aprovar** ou **Recusar**. Para imprimir um pedido aprovado, clique em **Preparar PDF**, abra o PDF para conferir o cartaz e clique em **Imprimir**. O Windows usa o aplicativo de PDF associado à ação de impressão.

O recebimento continua enquanto o SR Studio estiver aberto e a opção estiver ativa. Cada ativação gera uma nova conexão. A fila e os PDFs ficam na pasta local de dados do SR Studio, em `android-requests`. Use uma rede privada da loja. A comunicação usa HTTP local sem criptografia na porta TCP 8765. Se o Firewall do Windows solicitar acesso, habilite a rede privada.

## Executar e compilar

No Windows, com Python 3.11 ou superior e um ambiente virtual ativo, execute na raiz do repositório:

```powershell
python -m pip install -e .
sr-studio-5
```

Para compilar um APK de teste, abra a pasta `android` no Android Studio ou instale JDK 17, SDK Android 35 e Gradle 8.9 e execute nesta pasta:

```text
gradle :app:assembleDebug
```

O APK é gerado em `android/app/build/outputs/apk/debug/app-debug.apk`.
