# Beta 1.35: Válidas somente dia

- A frase em cima da data segue a promoção: um dia só, "VÁLIDAS SOMENTE DIA"; de um dia a outro, "VÁLIDAS DE" (nos temas que traziam "somente dia" ou
  "até dia" na arte). Dias soltos ("30 E 31/12") deixam a arte como está.
- A frase é desenhada na arte. `tools/build_date_labels.py` apaga a antiga e desenha a nova, e só o recorte entra no projeto (154 fundos, 0,6 MB).
  Rodar de novo quando entrar arte nova, depois de `build_date_plates.py`.
- `graphics2/date_label.py` põe, troca e tira o recorte quando a data muda: montagem, data escrita na página, Pedir, planilha nova e troca de campanha.
  Encarte salvo antes recebe a frase ao abrir. Fundo trocado pela pessoa não recebe.
- "Bateu a fome" não tem frase na arte; ali quem diz é o rodapé.
