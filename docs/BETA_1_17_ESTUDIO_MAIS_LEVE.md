# Beta 1.17 — Estúdio mais leve (22/12/2026)

Medido no Windows do GitHub com `tools/measure_speed.py` (80 produtos, 8 páginas, 600 fotos). O tempo varia de uma máquina para outra.

| | 1.15 | 1.16 | 1.17 |
|---|---|---|---|
| Mover um item | 242 a 310 ms | 140 a 171 ms | cerca de 100 ms |
| Trocar de página | 622 a 715 ms | 436 a 576 ms | cerca de 150 a 160 ms |

## A tela recebe só o que mudou
- `scene_update.py` compara a cena com a última enviada e manda só as diferenças. A cena inteira só vai na abertura ou quando o projeto é trocado.
- `GraphicsEditor.qml` junta a diferença, refaz só as peças alteradas e reaproveita as peças ao trocar de página.
- O medidor confere a tela peça por peça depois de uma sequência de comandos: precisa sair "certa" e "igual".

## Código dividido por assunto (sem mudar o comportamento)
- `command_router.py` (1.567 linhas) ficou com o essencial. Os 106 comandos estão em `commands_items`, `commands_pages`, `commands_offers` e `commands_slots`, cada um com a sua tabela `COMMANDS`.
- `qt_host.py` (1.800 linhas) ficou com a abertura da janela. A ponte com a tela está em camadas: `host_bridge` (sinais, propriedades, salvamento), `host_files`, `host_photos`, `host_export`, `host_tv` e `host_edit`. Apoio em `host_common`.
- Regra das camadas: sinais e toda `Property` com `notify` ficam em `host_bridge`; nas outras, só `Slot`. O `player` nasce depois da ponte, por isso é usado como `host.player`.
- O corte foi feito por programa, e cada comando e cada método foi comparado com o original pela árvore do código: iguais.
- Testes que conferem o texto do código leem o conjunto por `tests/graphics_sources.py`; as conferências são as mesmas.

## Código sem uso retirado
Treze módulos que nada no programa chamava (1.249 linhas): `assets/fonts`, `core/tasks`, `diagnostics/health`, `editor/bulk`, `editor/layers`, `editor/selection`, `export/profiles`, `extensions/registry`, `graphics2/editor_persistence`, `graphics2/smart_layout`, `intelligence/actions`, `projects/migrations`, `updater/transaction`. Saíram também os testes que só testavam esses módulos.

Ficaram, mesmo sem uso na janela: `graphics2/slot_corpus_*` (sustentam os testes de fidelidade), `graphics2/host_install` (instalador) e as ferramentas do banco de fotos em `images/`.
