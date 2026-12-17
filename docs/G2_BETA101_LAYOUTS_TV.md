# G2 Beta 101: layouts do painel da TV

A aba TV ganhou a lista **Layout**, ao lado de **Animação**. O layout diz onde fica cada oferta; a animação, como ela se mexe.
Todo layout funciona com todo estilo, e vale também para a imagem parada.

* `tv_layouts.py`: 12 layouts. Cada um tem um plano (`plan_of(layout, quantidade)`, lugares que nunca caem na emenda) e um desenho
  em três camadas (nome, foto e preço), que é o que a animação usa. `cartoes` é a grade original, feita pelo motor do encarte.
* A foto vem recortada (`Cast.cutout`), com os ajustes feitos no encarte. Foto com fundo branco perde o branco em volta.
* Cada layout tem um máximo de ofertas por tela. Trocar para um menor divide as telas na mesma ordem, sem perder as escolhas.
* Destaque nas 3 TVs: foto solta no tamanho da TV (padrão), enchendo a TV, ou no quadro branco (`photo`).
* O padrão agora é o layout **Solto**.
