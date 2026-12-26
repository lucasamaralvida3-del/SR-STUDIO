# Beta 1.44: tutorial do Estúdio de Encartes

`qml/StudioTutorial.qml` escurece a janela, acende uma parte por vez e explica no cartão ao lado. São 16 passos.

- **O caminho do encarte:** planilha, gerar, separar por categoria, ajustar, páginas, conferir e exportar.
- **As ferramentas:** Planilha mudou, Pedir, Layouts, Fundos, Texto, Projeto, TV e Ajuda. Nas abas, o painel abre de verdade enquanto é explicado.
- **Quando:** na primeira vez da pessoa neste PC, com a janela parada e sem nenhum aviso aberto. A regra é a mesma da 1.43: quem já usava o PC antes não recebe sozinho.
- **Ver de novo:** Ajuda, "Ver o tutorial".
- `tutorial.json` guarda as duas listas (`seen` e `studio`); `srstudio/tutorial_seen.py` junta o que o programa e o Estúdio gravam.
- As figuras são feitas por `tools/build_studio_tutorial_art.py`.
- `tools/render_beta144.py` percorre o tutorial na janela de verdade.
