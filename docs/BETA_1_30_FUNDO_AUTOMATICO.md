# Beta 1.30 - Fundo automático

Toda foto de produto que entra perde o fundo sozinha. O programa reconhece o produto e separa o que está atrás dele: fundo
branco, cor lisa, mesa, prateleira ou cenário. Funciona sem internet.

## Por onde a foto entra

| Entrada | Onde é recortada |
| --- | --- |
| Adicionar imagem, Trocar, arrastar um arquivo para o encarte | `host_edit.dispatch` → `_cut_imported` |
| Escolher ou colar a foto de um produto na lista | `host_photos.attachProductImage` |
| Lote do banco de imagens | `host_photos.attachProductImagesBatch` |
| Planilha ou PPTX aberto no Estúdio (fotos dos produtos que ainda têm fundo) | `_cut_catalog` |
| Encarte novo aberto pelo SR Studio | `studio_bridge` marca, `qt_host` chama `_cut_catalog` |
| Foto que chega da biblioteca com o encarte aberto | `host_bridge._scene_payload` |
| Foto do celular e encarte pedido pelo celular | `mobile_job.cut_out` |
| Biblioteca e Banco de Imagens do SR Studio | `app/photo_cutout.py`, que chama o Estúdio sem janela |

No encarte a foto aparece na hora e o fundo sai logo depois, em segundo plano, uma foto por vez (`cutout_queue.py`).

## Como o produto é reconhecido

`product_cutout.py` junta dois modelos: um contorna bem, o outro entende a embalagem inteira. Em fundo claro há mais uma
olhada, com o claro escurecido, para bandeja e embalagem brancas. A cor do fundo antigo sai da borda.

Ficam como vieram: foto que já tem transparência, arte, cenário e qualquer imagem em que não haja um produto claro.

## Voltar atrás

- `Devolver fundo`, na barra da foto, põe a original de volta e essa foto não é mais recortada sozinha. Ctrl+Z também volta.
- `Tirar fundo` recorta uma foto na hora, mesmo com a opção desligada.
- Configurações → Fundo das fotos desliga o recorte automático nos dois programas.

As fotos recortadas e as originais ficam em `SRStudio/fotos-sem-fundo`, fora do cache.

## O que não muda

Encartes já salvos abrem iguais: o recorte só acontece quando uma foto é importada.

## Limite conhecido

Louça ou pote branco em fundo branco pode sair junto com o fundo. Nesse caso, use `Devolver fundo` ou `Editar foto`.
