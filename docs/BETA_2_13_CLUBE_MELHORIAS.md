# Beta 2.13 — categoria, foto e limite no Clube

Pedido em 31/12/2026, depois de usar a 2.12 no Clube de verdade.

- **Categoria** (`products/club_shelf.py`): a que a pessoa escolheu para o produto (`clube-categorias.json`), a do cadastro no Clube quando ela diz o que o produto é ("Promoções" não diz), e por fim a do nome.
- **Foto** (`products/club_photos.py`): sem foto no Clube, a mesma busca do Estúdio de Encartes. Só entra sozinha a do mesmo produto, marca e peso. As parecidas aparecem e a pessoa clica.
- **Limite**: "10 CX" entrava como 10 unidades. Agora fica guardado em caixas e vira unidades pelo tamanho no nome ("12X1", "C/18"). Sem o tamanho, vale o último limite do Clube, com aviso.
  Sem nenhum dos dois, o produto não vai até a pessoa escrever. O "6CX" solto na linha da cerveja, na planilha da Segunda, também é lido.
- O Cartaz manual usa a mesma categoria, foto e limite.
