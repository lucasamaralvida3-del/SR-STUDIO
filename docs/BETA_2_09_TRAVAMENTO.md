# Beta 2.09 — fim do travamento de vez

Achado na madrugada de 30/12/2026, com os cliques ao acaso rodando no Windows por muito mais tempo.

## Travamento de vez
- `tkinter` desfaz campos, imagens e letras chamando a janela (`Variable.__del__`, `Image.__del__`, `Font.__del__`, `ImageTk`). O coletor de memória roda na linha que
  estiver trabalhando. Se era uma tarefa em segundo plano começando, ela esperava a janela, e a janela esperava por ela em `Thread.start()`: parava para sempre, sem erro.
- `tk_safe` agora anota o que o coletor achou fora da linha da janela, e a janela desfaz no próximo temporizador.
- O defeito é antigo, mas a 2.08 o deixou mais provável: ela passou a soltar da memória as telas fechadas, que antes ficavam presas.
- `tests/test_menu_aberto_209.py` reproduz o travamento sem a proteção e prova que com ela não acontece.

## Menu aberto
- No Windows, desmontar a tela dona de um menu aberto travava ou derrubava o programa. `menu_guard` fecha o menu e troca a tela logo depois.
  `tools/check_menu_guard.py --sem` mostra como era.

## Conferência
- `tools/stress_app.py --gc N` recolhe a memória muito mais vezes e em qualquer linha, para achar travamento raro.
- `.github/workflows/dev-quebrar-windows.yml` roda as sessões longas no Windows em um ramo `dev/quebrar-...`. Uma sessão curta agora faz parte da publicação e impede de publicar se travar.
