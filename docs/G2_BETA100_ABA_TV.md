# G2 Beta 100: aba TV

Aba nova na lateral do estúdio de encartes, só para montar o painel das 3 TVs.

| Parte da tela | O que faz |
| --- | --- |
| Prévia | Toca o vídeo com as ofertas do encarte aberto. É o mesmo desenho que vai para o arquivo, em tamanho menor |
| Linha do tempo | Mostra os trechos (entrada, vez das ofertas, destaque) e pula para qualquer ponto |
| Estilo da animação | 21 estilos, com miniatura das ofertas do próprio encarte; passa o mouse e ela se mexe |
| Telas e destaques | Cada oferta no lugar em que aparece. Clique escolhe, arrastar troca, dois cliques faz tomar as 3 TVs |
| Ajustes | Ofertas por tela, ritmo, quem tem a vez, abertura, frase do destaque e troca das peças da animação |

As escolhas ficam no encarte (`metadata["tv"]`) e valem para o painel normal e o animado. Tudo pode ser desfeito.

* `tv_plan.py`: escolhas e comandos (`tv_set`, `tv_lead`, `tv_giant`, `tv_hide`, `tv_show`, `tv_swap`, `tv_move`, `tv_reset`).
* `tv_motion.py`: peças de movimento: 15 passagens, 10 entradas, 8 vezes, 8 destaques e 5 efeitos. Cada uma desenha qualquer instante.
* `tv_styles.py`: os estilos e o `Program`, a linha do tempo. `frame(n)` serve para a prévia, que pula quadros, e para a gravação.
* `wall_video.py`: o `Cast` desenha e guarda as peças de cada tela; a gravação em 3840 x 2160 continua aqui.
* `tv_player.py`: prévia em uma linha de trabalho própria, sem Qt. `tv_desk.py`: o que a aba mostra.
* Nenhum estilo pisca a tela inteira mais de três vezes por segundo (há teste para isso).
