# Beta 1.05: editor completo

| Parte | Arquivo |
| --- | --- |
| Desenho da sombra, contorno, brilho, volume e relevo | `node_effects.py` (só Pillow) |
| Alcance: item, iguais da página, encarte inteiro | `effects_desk.py`, comando `set_effects` |
| Curva, degradê, efeitos na exportação | `qt_renderer.py` |
| Mesma figura na tela | `qt_image_provider.py` (`fx~`), `qml/EffectImage.qml` |
| Formas prontas e caneta | `vector_shapes.py`, `qml/PenLayer.qml` |
| PSD | `psd_file.py` (formato), `psd_pages.py` (página) |

* O item ganha `style["effects"]`, `style["curve"]` e `style["gradient"]`, em medidas da página. Quem não usa nada disso é desenhado como antes.
* Efeito é proporcional ao tamanho: os centavos recebem um contorno menor que os reais.
* "Encarte todo" fica em `metadata["effects_by_role"]` e é reaplicado ao fim de cada transação nas páginas refeitas. Escolha de um item só tem `fx_own` e vence a regra.
* Um controle arrastado é um passo só do Ctrl+Z (`TransactionHistory.join`).

## PSD

Abre PSD e PSB em RGB, CMYK ou cinza, 8 ou 16 bits: cada camada vira um item, com máscara, corte e pasta resolvidos. Modos de mistura, efeitos e
camadas de ajuste do Photoshop não são refeitos; quando o resultado difere da imagem pronta do arquivo, ela entra escondida na página e o aviso diz o que faltou.
Salvar em PSD grava a página com um item por camada, os produtos em pastas e os efeitos já aplicados.
Conferido com arquivos gerados nos testes e lidos também pelo Pillow; falta conferir com um arquivo salvo pelo Photoshop do usuário.
