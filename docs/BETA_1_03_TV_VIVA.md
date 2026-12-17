# Beta 1.03: TV viva

O nome mostrado passou a ser **Beta 1.03** (`srstudio.__version_name__`). Por dentro a versão continua `g2beta.103`, para o atualizador.

## Efeitos (aba TV > Efeitos)

Todos começam desligados e ficam em `metadata["tv"]["options"]`. Desligados, o painel é idêntico ao do Beta 102.

| Opção | Arquivo | O que faz |
| --- | --- | --- |
| `scene` | `tv_scenery.Scenery` | 10 cenários entre o fundo e as ofertas; `auto` escolhe pela campanha (`scene_for`) |
| `alive` | `tv_scenery.enliven` | brilho, gotas ou vapor na foto, conforme o nome do produto (`living`) |
| `leap` | `tv_shows.g_leap` | destaque em 3D, saindo da moldura |
| `duel` | `tv_shows.duel` | duas ofertas, escolhidas (`tv_duel`) ou automáticas (`duel_pair`) |
| `cart` | `tv_shows.cart` | até 9 ofertas (`cart_picks`) |
| `brand` | `tv_shows.brand` | logo da loja no começo e no fim |

O cenário nunca passa na frente de nome, foto ou preço: `LiveAct` monta o fundo do instante e cola por cima `Cast.cover`, com todas as ofertas.

## Gravação

Painel de 15,7 s no computador de teste (4 núcleos, Windows): de 38 a 44 s para cerca de 16 s.

* Vários quadros são desenhados ao mesmo tempo (`drawn_together`). Por isso `Effect.clock` e `Scenery.clock` são por linha.
* As TVs têm 1080 linhas e o vídeo 2160: desenha 1080 e repete cada uma. "Detalhe para TV 4K" desenha todas.
* `video_gpu.best_codec` usa a placa de vídeo só depois de um teste em processo separado, comparando a imagem. Falha no meio da gravação
  recomeça pelo processador. A placa não pôde ser testada no CI, que não tem uma.
