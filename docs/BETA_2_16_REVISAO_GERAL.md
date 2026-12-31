# Beta 2.16 — revisão geral

Pedido em 31/12/2026: funções que não levavam a nada, partes que não se falavam e travamentos. Dez áreas revistas em separado; cada correção tem teste em `tests/test_melhoria_216_*.py`.

- 01 Central, atalhos, avisos e Ctrl+K · 02 Cartazes, Atacado e RENDER · 03 Montador, planilhas e envio ao Clube · 04 Verduras, Loja toda e CISS · 05 Clube
- 06 Estúdio, botões e avisos · 07 Estúdio, desempenho · 08 Fotos, planilhas e janelas do Estúdio · 09 Celular, TVs, Scanntech e banco de fotos · 10 desempenho da janela principal

Na junção, em `test_melhoria_216_final.py`: conferência de unidade e limite depois de salvar no Clube, parada quando o site grava errado três vezes seguidas, data confirmada com ano e lista do Cartaz manual limpa só depois de sair.

O cache do `SentBook` é o da área 05 (com índice por código).
