# G2 Beta 95 — encartes no celular

- **PC** (`mobile/flyer_share.py`, `shareWithApp`): exporta em JPG de 300 dpi e envia pela conexão HTTPS que os pedidos já usam.
  Sem conexão configurada, avisa onde ativar. Falha curta de rede é repetida; envio incompleto não aparece no celular.
- **Servidor** (Supabase SR Studio Pedidos): migração `sr_relay_flyers`, área privada `encartes` e `sr-relay` versão 5. Guarda
  os 20 últimos encartes por até 15 dias. O celular recebe endereços assinados que valem uma hora e só com a conta da loja.
- **Android** Mobile 2.0 Beta 8 (`versionCode` 11): tela Encartes, escolha de páginas, compartilhar e salvar na galeria
  (Android 10 ou mais novo).
- Requer a Beta 95 no PC e a Beta 8 no celular. Versões anteriores dos dois continuam funcionando.
- Conferido em 16/12/2026 em aparelho físico: login, lista e páginas no celular, com encartes colocados direto no servidor.
- Pendente: primeiro envio pelo botão do PC.
