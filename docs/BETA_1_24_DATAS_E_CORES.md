# Beta 1.24: datas grandes, cores que dão para ler e a TV com poucas ofertas

## Data (`graphics2/date_plate.py`)

- A data tinha de 6 a 15 px em uma página de 1080. Agora a etiqueta da própria arte cresce para o lado livre e a letra tem cerca de 24 px,
  na fonte dos preços. A palavra "Validade", os selos e as figuras continuam onde estavam.
- As medidas de cada arte (etiqueta, cor, filete e espaço livre) ficam em `assets/layout_memory/date_plates.json`, gerado por
  `python tools/build_date_plates.py`. **Rode de novo quando entrar um tema novo.** Tema sem medida usa o jeito antigo.
- Um encarte salvo só ganha a etiqueta nova quando a data dele é atualizada.

## Cores (`graphics2/contrast.py`, `graphics2/slot_inks.py`)

- Letra com contraste menor que 3 na plaqueta troca de cor: branco quando dá, senão um tom escuro da própria plaqueta. O resto não muda.
- A cor original fica anotada no texto: trocar o tema devolve o branco quando ele volta a aparecer.
- Bebidas, Hora da Gelada, Baby e Relâmpago: nomes da faixa e rodapé também escurecidos.

## Encartes

- Natal da Economia: a segunda página com dez ofertas ocupa a página inteira. A regra só vale onde o espaço vazio é fundo liso.
- Fim de semana (Ofertão e Santa Juliana): nenhuma oferta passa por cima do logo do SR.
- Nome comprido em espaço pequeno (`graphics2/short_names.py`): abrevia palavras comuns (TRADICIONAL vira TRAD.) só até a letra chegar a
  12 px. Marca, peso e sabor nunca são cortados, e o produto continua com o nome inteiro na lista.

## TV

- Uma oferta: campanha, produto e preço, um em cada TV. Duas ofertas: campanha e uma oferta em cada TV. Antes a mesma arte se repetia.
