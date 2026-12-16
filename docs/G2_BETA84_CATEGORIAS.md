# G2 Beta 84 — encarte por categoria

- **Opção "Separar por categoria"** ao lado do Montar automaticamente e na prévia. Desligada por padrão; a última
  escolha fica lembrada. Comando: `by_category` em `apply_reference_promotion`.
- **Ordem:** cesta básica (arroz, feijão, açúcar e óleo primeiro) e continuação, higiene, limpeza, bebidas, frios,
  açougue, hortifruti, padaria, casa e utilidades. Setores com 1 ou 2 produtos dividem a última página, "Outras ofertas".
- **Classificação** (`product_categories.py`): a seção da planilha vale quando indica um único setor; senão, o nome.
  Regras revisadas contra os 1.061 nomes do banco. Nome desconhecido vai para a cesta básica.
- **Modelos:** original, Grade e layouts aprendidos usam o mesmo plano da prévia. Produto com estrela ganha página
  própria dentro do seu setor.
