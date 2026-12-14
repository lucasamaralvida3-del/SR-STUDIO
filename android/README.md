# SR Studio Solicitações

O aplicativo Android envia pedidos de cartaz de promoção, Clube Exclusivo ou atacado. O SR Studio no Windows recebe o pedido, guarda os dados e deixa o operador revisar, aprovar, gerar o PDF e disparar a impressão.

## Usar pela internet

Nesta modalidade, o PC e o Android usam a mesma fila hospedada por HTTPS. No PC, abra **Solicitações Android**, configure o código da hospedagem e ative a sincronização. Copie a conexão Android do painel HTTPS para o aplicativo. As listas importadas e os pedidos ficam disponíveis mesmo que o PC desligue. Ao voltar, ele busca os pedidos para conferir, aprovar e imprimir.

Use o APK 1.2 ou mais recente. O serviço de fila precisa estar hospedado com armazenamento persistente. Veja [como hospedar e configurar](../supabase/README.md).

## Usar na rede local

1. Abra o SR Studio desta branch no PC. Na barra superior, clique em **Solicitações Android**. Selecione o IPv4 da placa de rede da loja e clique em **Ativar recebimento**.
2. Instale o APK de teste em um aparelho Android 6 ou mais recente. Com o celular na mesma rede, abra **Configurar conexão** e cole a conexão exibida no PC.
3. No PC, importe a planilha pelo módulo **Promoções** ou **Atacado**. O catálogo do celular acompanha o projeto aberto no SR Studio.
4. No Android, abra **Cartaz Promoção** e escolha uma campanha ativa, ou abra **Cartaz Atacado** para ver a lista de cartazes importada. Marque os produtos e informe, ao lado da marcação, quantas cópias de cada cartaz deseja. Toque em **Solicitar cartazes**. Você recebe um protocolo para o lote inteiro. **Reenviar solicitação** usa o mesmo protocolo. A opção **Pedido manual** também está disponível.
5. Na fila do PC, selecione o pedido e confira os produtos, os preços e as quantidades solicitadas. Clique em **Aprovar** ou **Recusar**. Para imprimir um pedido aprovado, clique em **Preparar PDF**, confira o arquivo e clique em **Imprimir**. O Windows usa o aplicativo de PDF associado à ação de impressão.

As campanhas aparecem do primeiro ao último dia da validade, conforme a data do PC. Por exemplo, **14 a 15/12/2026** inclui os dias 14 e 15. Campanhas sem validade reconhecida ficam fora da lista de promoções ativas. No atacado, a quantidade solicitada se refere às cópias do cartaz. A quantidade mínima da oferta é mantida a partir da planilha.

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
