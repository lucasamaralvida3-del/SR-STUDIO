# Beta 1.34: exportar corrigido

- Exportar todas as páginas (JPG, PNG e TV) não abria a janela de escolher a pasta desde a 1.32: a função `openFolder` tinha o mesmo nome do `id` do botão
  "Abrir pasta", e em QML o `id` esconde a função. Virou `pickFolder`. O teste `test_no_item_hides_a_function_with_the_same_name` vale para todas as telas.
- A janela de salvar abre na última pasta usada: o Windows ignorava a pasta que vinha só no nome do arquivo.
- A promoção que termina hoje vale o dia inteiro: a Conferência e os cartazes só avisam a partir do dia seguinte.
- Validade com horário ("24/12/2026 ATÉ 23H") e com o mesmo dia nas duas pontas é lida como um dia.
- `tools/render_beta134_exportar.py` exporta pela janela de verdade do Windows e falha com qualquer erro das telas.
