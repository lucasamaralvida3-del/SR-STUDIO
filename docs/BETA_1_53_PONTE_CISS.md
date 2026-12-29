# Beta 1.53: preços e custos direto do CISS

O SR Studio lê preço e custo pelas Ferramentas SR, o site interno da loja, com o login de quem está usando. Aprovado em 29/12/2026.
O relatório 208 em PDF continua como reserva. O Atacado não muda: PDF 782 e regra das duas horas.

## Regras

- **Só leitura.** `products/ciss.py` é a única porta e só conhece três pedidos: entrar, procurar produto e ver preço/custo. O site também manda preço e
  cria promoção no CISS; o programa não tem como chamar isso. Um teste confere a lista.
- **Só Santa Juliana** (loja 2).
- **Senha nunca é guardada.** `~/.srstudio5/ciss.json` tem endereço, usuário e o acesso do dia, que vence às 4h. Fica fora da cópia de segurança.
- **O endereço não está no código.** A pessoa digita na primeira vez; só é aceito endereço de rede interna, para a senha não sair da loja.
- **Tudo ou nada.** Resposta com erro, incompleta ou diferente do esperado não troca nenhum preço.
- **O custo** fica no banco deste PC (`CostBook`) e as Verduras continuam sem enxergá-lo (`LiveShelf` só entrega `Shelf`).
- Preço com três casas é arredondado para centavos (2,999 vira 3,00).

## Telas

- **Verduras** (e a lista do Cartaz manual "Meio a meio"): "Atualizar do CISS" busca as verduras da loja. "Falta alguma?" procura direto no CISS.
  Mudança de preço continua avisada até virar cartaz, mesmo que se atualize várias vezes no dia.
- **Biblioteca > Planilhas**: "Atualizar do CISS" busca o custo gerencial dos produtos das ofertas abertas. A planilha traz código de barras: a
  ligação com o código interno fica em `cost_links`. Código curto pode ser de outro produto, então o nome precisa combinar.

## Datas no banco

`cost_updates` guarda a data de cada origem (`208`, `verduras`, `ofertas`). PDF mais velho que o último PDF é recusado, como antes; PDF mais velho que uma
consulta entra sem passar por cima do que a consulta trouxe.
