# G2 Beta 96 — mais estável e fotos na Biblioteca

**Fotos do estúdio no SR Studio** (`graphics2/studio_gallery.py`, `app/studio_gallery_view.py`): Biblioteca → Imagens mostra as
mesmas fotos que o estúdio usa. Busca, troca, adicionar, usar em outro produto, salvar e "Sem foto" (produtos do projeto que
sairiam sem imagem). A troca grava no mesmo registro do estúdio. As fotos são lidas de `Graphics2Host`, sem segunda cópia.
A revisão e a sincronização do Banco SR continuam em "Revisar e sincronizar".

**Travamentos corrigidos**
- Resultado de tarefa em segundo plano volta pela fila da janela (`app/background.py`), não mais por `after` de outra thread.
- Abrir o estúdio, importar campanha e gerar PNG não congelam a janela. Clique duplo não abre dois estúdios no mesmo projeto.
- Sincronização com erro no meio não deixa a tela em "verificando". Foto que falhou é baixada na próxima vez.

**Dados protegidos**
- `index.json` e `products.json` danificados são recuperados da cópia. Antes, o banco era regravado vazio.
- Duas telas usando o banco ao mesmo tempo não perdem mais fotos.

**Correções**
- Atacado: o PDF sai com a quantidade de cópias da fila e "Imprimir último PDF" reconhece o arquivo novo.
- Banco de Produtos mostra todos os produtos (antes, só os que cabiam na tela) e a foto que o encarte usaria.
- Erros ficam em Configurações → Registro de erros.
