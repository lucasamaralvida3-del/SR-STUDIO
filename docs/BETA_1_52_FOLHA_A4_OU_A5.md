# Beta 1.52: escolher a folha A4 ou A5 em Promoções e no Cartaz manual

- Pedido da loja: em Promoções e no Cartaz manual, o Imprimir abre uma janela com as duas folhas desenhadas (A4 e A5, na proporção real). Clicar em uma leva à confirmação; só o botão azul imprime. Atacado e Verduras continuam iguais (`PosterOutput.ask_sheet`).
- A4 sai da bandeja normal e A5 da multi. A bandeja é reconhecida pelo nome que o driver informa (`printing.guess_tray`); a impressora usada é a principal.
- Quando o nome não deixa claro, o programa não chuta: abre "Bandejas...", a pessoa escolhe uma vez e a escolha fica em `impressao/impressora-a4.json` e `impressora-a5.json`. "Mais ajustes..." abre os ajustes do próprio driver.
- Se o driver recusar o papel, nada é impresso.
- Conferido no Windows com "Microsoft Print to PDF" (tamanho da página). Bandeja de verdade só na impressora da loja (Samsung M332x/382x/402x).
- Vídeo: o registro da loja mostrou "Caminho rápido do vídeo". O Pillow 13 mudou uma função interna usada como atalho; o vídeo saía certo pelo caminho comum. O atalho saiu (ganhava cerca de 1 ms por quadro).
- Cartaz manual: com a janela por volta de 1270 de largura, os quadros dos modelos se reajustavam sem parar (a quebra do texto mudava a coluna, que mudava a quebra). Gastava processador e travava ao abrir outra janela por cima. `fitting.wrap` agora só muda a quebra quando faz diferença.
