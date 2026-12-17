# G2 Beta 98: copiar o estilo de uma foto

Em Layouts, **Copiar estilo de uma foto** (ou **Criar estilo a partir de uma foto**, na montagem automática) recebe a
foto ou o print de um encarte e cria uma campanha nova com as cores, o lugar das ofertas e o formato do preço.

* `style_reader.py` mede: procura o número grande com os centavos menores no alto, cresce a partir dele até achar a
  etiqueta e deduz as áreas das ofertas (cartões chapados, ou a distância entre os preços).
* `StyleCopyDialog.qml` mostra as áreas em cima da foto para corrigir, com a prévia ao lado.
* `style_copy.py` desenha o fundo nas cores da foto com o logo e os selos do SR e grava em
  `%APPDATA%/SRStudio/estilos/<id>`. O desenho, os personagens e as marcas da foto não são copiados.
* `layout_memory._memory()` junta esses estilos às campanhas aprendidas: montagem automática, biblioteca de layouts,
  troca de campanha e "Pedir" funcionam sem tratamento especial.
* A quantidade de ofertas da foto é a página preferida (`weight` 0); páginas de 1 a 12 completam a conta.
* Apagar tira o estilo das listas e mantém a arte, para os encartes já feitos continuarem abrindo.

Limites: funciona melhor com print ou foto reta e preços com centavos menores que os reais. Encarte sem grade
definida pode precisar de ajuste nas áreas.
