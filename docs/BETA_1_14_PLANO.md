# Beta 1.14 — lista de ajustes

Levantada em 21/12/2026, analisando o projeto parte por parte. O envio para o próprio número no WhatsApp ficou fora desta lista.

## Preços e conferência
1. **Conferência de preços no Estúdio de Encartes.** Os Cartazes já avisam preço abaixo do custo, promoção acima do preço de venda e Clube maior que a promoção (`posters/commercial.py`). O Estúdio de Encartes só confere a estrutura da página (`graphics2/preflight.py`). Levar a mesma conferência para lá, antes de exportar.
2. **Validade vencida.** Hoje o cartaz só avisa quando a validade está vazia. Passar a avisar quando ela já venceu ou termina hoje (`mobile/catalog.validity_bounds` já sabe ler o período).
3. **Mais regras de unidade.** Hoje: "A GRANEL" sem KG e KG com ML/L no nome. Somar: "KG" no nome com unidade UN, e peso fechado (500G, 1KG) marcado como KG.

## Textos para quem usa
4. **Trocar mensagens técnicas por frases simples.** Ex.: "Studio de Encartes G2 aberto · gate aprovado · processo isolado · log: …" (`graphics2/full_studio_bridge.py`, `studio_bridge.py`), que agora também fica no sininho. Em Configurações, mostrar só "Beta 1.14" e deixar o número interno (5.0.0-beta7.post57) escondido.

## Estabilidade
5. **Abertura do Estúdio de Encartes.** Ela já sai sozinha em 20 s ou com um clique. Reduzir a espera e, se o estúdio demorar, avisar e oferecer "Tentar de novo".
6. **Preparar para versões novas do Pillow e do PySide6.** `Image.getdata` (4 lugares) deixa de existir no Pillow 14 (out/2027) e `QImage.mirrored` está marcado para sair. Trocar pelas funções novas e pôr um limite máximo de versão no Pillow, para um build futuro não quebrar sozinho.

## Publicação
7. **Desligar os instaladores antigos que falham a cada envio** (upgrade-installer 1.2, Launcher base 2.8/2.9, Installer 3 e 5). Desligar, não apagar: dá para religar depois.

## Esperando o Lucas
8. **Canal Estável** parado em 5.0.0-hybrid.stable3 desde 10/11/2026. Promover só depois do teste nos PCs da loja e com autorização explícita.
9. **Servidor da loja (Supabase): conferido.** As tabelas estão fechadas e só a função do SR Studio acessa. Nada a fazer.

## Pedidos do Lucas na mesma atualização
10. **Plaquinhas sem o .json ao lado.** A conferência (`.sr-audit.json`) agora vai para `~/.srstudio5/auditoria-cartazes/`; na pasta escolhida fica só o PDF.
11. **Imprimir direto em Promoções e Atacado.** "Imprimir" manda para a impressora da última vez (ou a padrão); "Impressora..." abre a janela de impressão do Windows (impressora, cópias e Preferências) e guarda a escolha. Sem Acrobat: as páginas são desenhadas na impressora pelo próprio SR Studio (`posters/printing.py`). No Atacado continua a confirmação que registra o que foi impresso.

## Como ficou
- Itens 1, 2, 3, 4, 5, 6, 10 e 11: feitos na Beta 1.14.
- Os avisos de preço e validade do Estúdio aparecem junto da conferência antes de exportar, em `notes` (a comparação com a planilha em `rows` não mudou).
- Item 7: feito em 21/12/2026 com autorização do Lucas. 28 workflows antigos desligados (não apagados), lista em `docs/workflows_desligados_beta114.txt`. Para religar um: `gh workflow enable <arquivo>`. São 26 que rodam e falham a cada versão Beta (lista em `gh run list --branch g2-beta-113`), entre eles publicadores antigos do Estável (Stable 2, 3 e 4).
