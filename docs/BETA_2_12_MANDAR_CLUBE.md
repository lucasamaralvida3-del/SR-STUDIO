# Beta 2.12 — lista inteira para o Clube SR

Pedido em 31/12/2026: uma aba para mandar uma lista de produtos para o Clube, com data e horário, e com todos os códigos da cadeia de preço no mesmo cadastro.

| Parte | Código |
| --- | --- |
| Ler a lista, juntar a cadeia, conferir e mandar | `products/club_list.py` |
| Aba | `app/club_list_view.py` |
| Cadeia de preço do CISS | `CissLink.chains`, em `products/ciss.py` |
| Gravar no site, com as travas da 2.03 | `products/club_send.py` |

## De onde vem cada coisa

- **Códigos de barras: do CISS.** `chains` manda uma planilha só com os códigos para a conferência das Ferramentas SR (`/api/promocao/ciss`), a mesma da tela Gestão de Promoção. Ela
  devolve a cadeia de cada produto e não grava nada. Quem cria promoção no CISS é outro endereço (`.../ciss/criar`), que o SR Studio não conhece; um teste confere.
- **Preço normal:** o de venda no CISS. Se a lista ou a planilha tiver o preço da promoção, vale ele.
- **Cadastros antigos do Clube:** só leitura. Dão nome, foto e carrossel, e servem para conferir se ficou código de fora. Outro código de barras de um produto da cadeia entra sozinho;
  código de produto que não é da cadeia aparece em "Só no Clube antigo", e a pessoa decide.

## Regras

- Dois sabores da mesma cadeia com o mesmo preço viram um cadastro. Com preços diferentes, os dois param até a pessoa acertar.
- Vários preços na mesma linha não são adivinhados: um deles pode ser o custo.
- Data e hora valem para a lista e podem mudar em um produto. Hora que já passou é "agora". Quem liga e desliga é o próprio site.
- Agendar por cima de uma oferta do SR Studio que está no ar tira a de agora (é o mesmo cadastro): a tela avisa antes.
- O envio é um por um, com a conferência de sempre. Para depois de três erros seguidos, e continua se a pessoa trocar de aba.
- Só para quem tem a permissão **Mudar preço**. Só Santa Juliana.
