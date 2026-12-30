# Beta 2.02 — promoções da Scanntech

Pedido em 30/12/2026: ver no SR Studio as promoções aceitas no Clube de Promoções (Scanntech), pôr as escolhidas na parte SCAN da planilha e imprimir o cartaz com data e limite.

| Parte | Onde | Código |
| --- | --- | --- |
| Consulta das aceitas | — | `products/scanntech.py` |
| Aba Scanntech e cartaz | menu, Alt+6 | `app/scanntech_view.py` |
| Parte SCAN da planilha | Montador, Segunda e Fim de Semana | `SCAN`, `scan_line` e `scan_short` em `posters/promo_list.py` |

## Regras

- **Só leitura.** O módulo conhece dois pedidos GET: a lista e o detalhe. Aceitar, rejeitar e sugerir mudança não existem no programa, e um teste confere.
- **A senha não é gravada.** O site não tem acesso separado: cada consulta leva usuário e senha. Eles ficam só na memória, até o programa fechar ou outra pessoa entrar no SR Studio.
  Em `scanntech.json` ficam usuário, loja e a última consulta; o arquivo não entra na cópia de segurança.
- **Preço por unidade:** o total da promoção dividido pelas latas da caixa ("18X350ML", "C/ 18") e pela quantidade ("leve 6 pague 5"). A condição vai no nome do cartaz.
- **Loja:** cada loja tem o seu preço e a sua situação. A primeira escolha é a de Santa Juliana; dá para trocar na tela.
- **Avisos, sem esconder a promoção:** repetida em outra mais barata, só com certo cartão, preço não menor que o normal da loja, ainda não começou, termina antes da promoção da loja.
- As linhas da Scanntech não são consultadas no CISS nem repetidas em lista nova: mudam no site e são escolhidas de novo. No celular elas só aparecem, não são escolhidas.
