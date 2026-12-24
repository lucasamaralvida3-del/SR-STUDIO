# Beta 1.37: escolher o encarte por tipo

Conceito aprovado pelo usuário em 24/12/2026 (opção com os tipos ao lado e miniaturas grandes).

- **Montar encarte** (`AutoAssembly.qml`): um cartão por enunciado com a miniatura, a cidade, a data e o modelo numa linha, "Organizar por categoria" à vista e as
  páginas em fileira. Planilha sem enunciados tem um cartão só. "Um encarte para cada enunciado", "Página própria para as melhores ofertas" e
  "Criar estilo a partir de uma foto" ficam em Mais opções. Avisos e "Apagar as páginas que já existem" continuam aparecendo quando for o caso.
- **Trocar encarte** (`ThemePicker.qml`): tipos ao lado, miniaturas do tipo escolhido e busca em todos. Esc volta para a janela, sem fechar.
- `graphics2/flyer_themes.py` diz o tipo, o nome curto e a etiqueta de cada encarte. **Encarte novo: acrescentar uma linha em `THEMES`**; o teste cobra.
  Sem a linha ele não some, aparece em Outros. Estilos criados pela pessoa ficam em "Meus estilos".
- Encartes de Natal ficam dentro de cada tema. "Novo" é o padrão SR de fundo limpo; "Antigo" é o aprendido dos PPTX.
- A prévia das páginas agora mostra o selo do tema também nos encartes sem personagem.
