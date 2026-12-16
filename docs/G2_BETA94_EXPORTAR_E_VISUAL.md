# G2 Beta 94 — exportar tudo de uma vez e visual do SR Studio

- **Exportar** (`graphics2/export_center.py`, `exportDialog`): JPG, PNG ou PDF; todas as páginas ou só a aberta;
  qualidade Redes sociais (2160 px), Alta (3375 px, 300 dpi) ou Máxima (6750 px, 600 dpi). A escolha fica guardada.
- Todas as páginas vão para uma **pasta nova** com campanha, data e cidade no nome, arquivos numerados na ordem. Nunca grava
  por cima nem mistura com exportação antiga; se falhar no meio, não deixa pasta pela metade.
- Aviso de conclusão com o botão **Abrir pasta**. A Conferência continua aparecendo antes quando há erro.
- **Visual do SR Studio** (`app/look.py`, `design.py`): barra lateral clara, ícones coloridos por área, cartões e botões de
  cantos redondos, barras e campos no mesmo desenho, modo noturno incluído. Telas, atalhos e funções iguais.
- `tools/render_studio_shell.py` fotografa as telas do SR Studio no CI.
