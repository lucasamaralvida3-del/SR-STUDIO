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
