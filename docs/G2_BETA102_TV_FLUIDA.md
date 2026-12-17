# G2 Beta 102: aba TV sem travar

Medição com 90 produtos, 12 páginas e 60 ações seguidas (`tools/stress_tv_tab.py`, roda em `g2-beta102-esforco.yml`).

* **Tela.** O encarte, escondido atrás da aba, era redesenhado a cada escolha. Agora `_publish_scene` só avisa a aba (`tvChanged`) e
  ele é atualizado uma vez, quando a pessoa sai (`tvOpen` / `tvHide`). As telas e as ofertas da lista ficam no lugar e só trocam o conteúdo.
* **Autosave.** Conferir, gravar e reler os pontos salvos, com as fotos dentro, saiu da linha da tela. Vale para o estúdio inteiro.
* **Prévia.** Cada oferta é guardada pelo próprio conteúdo e lugar (`Cast._spot`): trocar duas redesenha só as duas. Uma segunda linha
  (`Player._prepare`, `Program.jobs`) adianta as próximas telas. Trecho parado não é redesenhado. Depois de um atraso, continua de onde
  estava. Em computador lento, passa a desenhar menor (`LIGHT`). Minimizada ou durante uma gravação, não gasta processador.
* **Gravação.** Pode ser cancelada, sem deixar arquivo pela metade.

Defeitos corrigidos:

* Delete, Ctrl+V, Ctrl+D, Ctrl+G e Ctrl+K mexiam no encarte escondido.
* Uma atualização no meio de um arrasto soltava a oferta; no meio da digitação, apagava a frase.
* A prévia voltava ao começo do trecho a cada autosave.
* Uma foto que não abre derrubava a prévia inteira. Agora a oferta aparece sem ela, com um aviso; a gravação continua recusando.
* Os layouts e as miniaturas mexiam na mesma tela guardada.
