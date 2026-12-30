# Beta 2.01 — a planilha da loja no Montador

Pedido em 30/12/2026, com uma planilha de exemplo de cada promoção.

## O que muda

| Parte | Onde | Código |
| --- | --- | --- |
| Planilha igual à da loja (cores, colunas, larguras, ordem) | Montador, Salvar planilha | `posters/promo_sheet.py` |
| Uma caixa por parte e "Passar para" | Montador | `app/builder_view.py`, `Line.block` e `parts_of` em `posters/promo_list.py` |
| Usar as cervejas da última | Montador, caixa Cervejas | `posters/last_beers.py`, `PromoData.again` |
| Salvar com ou sem preço, sem impressão | Montador | `app/builder_view.py` |
| Aviso de lista do celular | Central 5.0 e Montador vazio | `app/morning.py`, `PromoList.phone` |
| Partes e cervejas no celular | app Beta 15 | `mobile/lists.py` |

## Decisões

- **ULTIMO SISTEMA e ULTIMO CLUBE** saem como "7,26 em 24/12": preço e o primeiro dia. A coluna não se chama só "CLUBE" porque o nome repetido esconderia o preço novo em Promoções.
- **KD, BZ, PAI, DIA** são preços de concorrentes, preenchidos à mão. Na Segunda, o limite "6CX" fica na coluna KD/BZ/SD e o título do bloco vira LIMITE.
- **CLUBE e LIMITE** só aparecem onde a planilha da loja tem, ou quando algum produto usa.
- **A parte escolhida pela pessoa vale mais que o nome.** Sem escolha (lista antiga ou celular antigo), o programa separa pelo nome, como antes. Mudar de parte não desfaz a aprovação.
- **Cervejas:** vêm da promoção mais nova que teve cerveja com preço, nas listas do Montador ou nas planilhas guardadas. Custo e venda são sempre buscados de novo. As da Scantech, sem código, ficam de fora
  até o site da Scantech ser ligado. Só nas cervejas o preço do Clube pode ser igual ao da promoção.
- **Salvar por cima:** se o arquivo mudou fora do Montador ou é de outra lista, o programa pergunta antes.
- **Foto do caderno:** a promoção e a parte vão em duas letras no fim do código do pedido (`SR:CADERNO:<lista>:02`), que tem limite de 30. A ordem de `CAMPAIGNS` e das partes não pode mudar.
- **Central:** textos na mesma coluna podiam se empurrar sem parar e travar a janela; `fitting.wrap` não tenta de novo, na mesma hora, a largura que não coube.
