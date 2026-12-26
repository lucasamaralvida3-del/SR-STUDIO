# Beta 1.43: tutorial do primeiro acesso

Vai junto com a Beta 1.42 (Volta às Aulas), que não teve publicação separada: a atualização parte da 1.41.

Na primeira vez que a pessoa entra num PC, o SR Studio explica cada aba do menu, uma por vez. `app/tutorial_view.py`.

- **Quando:** depois do login e, se a senha foi criada por outra pessoa, depois da pergunta "Quer trocar por uma só sua?".
- **Uma vez por pessoa em cada PC:** fica em `tutorial.json`, ao lado do `acesso.json`. Quem já usava o PC antes desta versão não recebe o tutorial sozinho.
- **Só o que a conta abre:** quem não faz encarte não vê o passo do Estúdio.
- **Passos:** boas-vindas, Promoções, Atacado, Cartaz manual, Início, Estúdio de Encartes, Biblioteca, Central 5.0, Configurações, Solicitações Android e o nome da pessoa.
- **Como anda:** botões Próximo, Voltar e Pular, ou setas, Enter e Esc. Os atalhos do programa ficam parados enquanto ele está aberto.
- **Ver de novo:** clicar no nome, no canto de cima, e em "Ver o tutorial".
- As figuras são feitas por `tools/build_tutorial_art.py`, com cartazes, encartes e fotos do próprio programa.
- `tools/render_beta143.py` percorre o tutorial no programa de verdade, no Windows e no Linux.
