# SR Studio — estado do ecossistema

Atualizado em 15/12/2026. Este registro acompanha o Windows G2, o Mobile e a fila HTTPS. Os canais Stable permanecem separados.

## Versões e compatibilidade

| Componente | Canal Beta anterior | Próximo ciclo | Compatibilidade |
| --- | --- | --- | --- |
| Windows G2 | Beta 76 | Beta 77 publicada no Launcher Beta; delta de 33.613.195 bytes para quem já tem a Beta 76 | Protocolo de pedidos existente preservado |
| Android | Mobile 2.0 Beta 6, versionCode 9 | Beta 7 publicada, versionCode 10 | Package ID e certificado permanente preservados |
| Relay Supabase | Função `sr-relay` v3 | v4 ativa e migração `sr_relay_persistent_sessions` aplicada | Login legado continua com sessão de 12 horas |

## Decisões deste ciclo

- O Android solicita `persistent: true` ao entrar. O servidor guarda apenas o hash do token e deixa a sessão ativa até saída manual, desativação ou redefinição da conta no PC. O PIN nunca é salvo no aparelho.
- O token local é criptografado com AES-GCM por chave do Android Keystore. A saída manual limpa a sessão local imediatamente e envia a revogação ao relay. Se estiver offline, o token pendente de revogação é guardado protegido para nova tentativa na próxima abertura.
- A retomada do catálogo guarda campanha, texto da busca, IDs selecionados e quantidade. O escopo inclui loja, usuário e tipo de cartaz. Preços não entram no rascunho; o envio exige catálogo atualizado.
- O Launcher em `main` já suporta `delta` no manifesto Beta. A Beta 77 passa a gerar e verificar esse pacote, com ZIP completo como recuperação. A comparação real entre Betas 75 e 76 gerou delta de 33.613.350 bytes contra bundle completo de aproximadamente 515 MB.

## Verificações e pendências

- CI do relay: PostgreSQL com testes de sessão persistente, sessão legada, revogação e saída; checagem Deno e regressão desktop.
- CI Android: build, testes unitários e lint. O teste de rascunho cobre campanha, busca, seleção e quantidades após serialização.
- A checagem candidata Android no primeiro disparo recebeu HTTP 429 do Maven durante a resolução de dependências; a repetição isolada passou. O pipeline de publicação assinado passou integralmente, incluindo comparação do certificado anterior.
- CI Windows: testes, regressão Qt e empacotamento completo antes da publicação. O pacote incremental é validado por tamanho e SHA-256.
- Testes em aparelho Android e PC Windows físico não foram executados nesta sessão.
- O Launcher consulta o manifesto a cada abertura. Uma verificação durante a execução do programa e a retomada de downloads interrompidos continuam como melhorias futuras.
- Próximos ciclos: fila offline de pedidos, acompanhamento de status, notificações, leitura rápida por código de barras, bloqueio opcional por biometria e indicador claro de data do catálogo.

## Publicações oficiais Beta

- Windows G2 Beta77: `g2-beta-77`, manifesto `beta/manifest.json` em `main`.
- Android Mobile Beta7: `mobile-permanent-beta-10`, APK SHA-256 `372d1b08472a57fa70151b4575b93ed0522a784880327ddd567c7dcaea39ef26`, manifesto `android-updates/mobile/beta.json` em `main`.
- Stable não recebeu versão nova neste ciclo.
