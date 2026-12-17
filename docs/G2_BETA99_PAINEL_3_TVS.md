# G2 Beta 99: painel de 3 TVs

O painel da loja são três TVs de 1920 x 1080 lado a lado mostrando uma imagem só, de **5760 x 1080**.

| Opção (Exportar > TV) | Arquivo |
| --- | --- |
| Painel normal | PNG de 5760 x 1080, uma imagem por tela |
| Painel animado | MP4 H.264, 3840 x 2160, 30 quadros, sem som, "espremido" na largura |
| Uma TV | as telas de 1920 x 1080 e a apresentação do Beta 97 |

O vídeo segue os que já passavam no painel (`005-video-2-2-2.mp4` e `003-video-carnes-videowall.mp4`): o arquivo é 16:9 e o
aparelho estica para as três TVs. No computador ele parece achatado de lado; é assim mesmo.

* `wall_export.py`: até 11 produtos por tela. A primeira TV leva a arte e o destaque (864 px) e uma coluna de cartões; as
  outras, quatro cartões cada. Medidas tiradas das artes da loja; nenhum cartão cai na emenda (`SHARE`, `cells`).
* Campanhas vindas dos PPTX usam o fundo feito para poucos produtos (`_learned_art`), que deixa o título livre.
* `wall_video.py`: estilos `completa`, `gigante` e `esteira`. O fim de cada vídeo encaixa no começo.
