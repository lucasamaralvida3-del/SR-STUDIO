# Beta 2.07 — colar a lista das verduras, e publicar mais rápido

Pedido em 30/12/2026: a lista das plaquinhas que faltam chega pelo celular; colar, escolher a quantidade de cada e imprimir com o preço do CISS.

## Colar lista (aba Verduras)
- `products/greens_list.py` lê a mensagem: tira hora e nome do WhatsApp, saudação e preço escrito, separa vários produtos na mesma linha e entende a
  quantidade ("2x mamão", "banana 2", "duas melancias"). Uma lista numerada (1, 2, 3...) não vira quantidade.
- `match` só escolhe sozinho quando há um produto certo. "Tomate" serve para vários: a pessoa escolhe e a escolha fica em `verduras-lista.json`, só neste PC.
- O preço é sempre o de agora no CISS. Sem o CISS, a lista sai com os últimos preços e um aviso em vermelho.
- Folhas: quantidade par vira folhas com o mesmo produto nas duas metades; as que sobram saem duas a duas.
- O que saiu no papel fica com zero e "Saiu"; o + imprime de novo.

## Publicação
- **Nenhum teste saiu.** A bateria é dividida em quatro máquinas por `tools/run_test_part.py`, pelos tempos de `tools/test_times.json`
  (atualizar com `--measure junit.xml`). `tests/test_publicacao_rapida_207.py` prova que todo arquivo roda em uma parte, e só em uma.
- O motor de foto só é compilado quando a fonte muda. `tools/find_photo_engine.py` procura o já compilado e testado com a mesma impressão digital, só em
  execuções deste repositório vindas de um ramo `release/`. Não serve o cache do Actions: ele não passa de um ramo de publicação para o outro.
- O pacote é montado junto com os testes, mas `publish` espera tudo passar.
