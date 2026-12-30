# Beta 2.03 — mandar para o Clube SR

Pedido em 30/12/2026: mandar o produto direto do SR Studio para o aplicativo do Clube, começando pelos próximos à validade.

| Parte | Código |
| --- | --- |
| Ler, criar, atualizar e conferir o cadastro | `products/club_send.py` |
| Janela de conferência | `app/club_send_view.py` |
| Botão, no Cartaz manual | `ManualPosterView.to_club` |

## Travas

- O botão só existe com **PRODUTO PRÓXIMO À VALIDADE** marcado, em modelo com validade, para quem tem a permissão **Mudar preço**.
- **Só Santa Juliana** (`STORE`). O formulário do site vem com as duas lojas marcadas; o SR Studio manda só a 200594.
- A oferta termina às 23:59 do último dia escrito no cartaz.
- **Cadastro novo só na primeira vez.** `clube-enviados.json` guarda o número do cadastro que o SR Studio criou; depois ele atualiza sempre o mesmo. A lista é deste PC e entra na cópia de segurança.
- **Dos cadastros antigos só se lê:** foto, códigos da família e se há oferta valendo agora (para avisar). Nenhum é alterado.
- Nada sai sem o botão. Antes de mandar o número fica anotado como pendente: se a internet cair, a próxima tentativa procura o cadastro em vez de criar outro.
- Depois de gravar, o cadastro é aberto e conferido. Preço ou loja diferente: a oferta é encerrada na hora. Outra diferença: aviso na tela.

## Como o formulário é preenchido

Desde a 2.04 cada campo é achado pelo `id` e conferido pelo rótulo (`_FIELDS`), a partir do código das páginas de cadastrar e de editar. Na 2.03 era só pelo
rótulo da tela, e o envio parava: o site troca "Preço" por "Preço Unitário" só depois que a tela abre. Se faltar um campo, nada é mandado.
Recusa do site: motivo na tela e a página em `logs/clube-resposta.html`, sem as chaves de acesso.
"Preço por loja" não é usado: ele vale por cima do preço do cadastro. Se alguém criar um no site, o SR Studio para e avisa.

## Também nesta versão

- Scanntech: clicar na promoção de caixa ("C/ 18") ou na "leve 6 pague 5" dava erro ao mostrar os detalhes (`_describe`).
- Testes: um erro dentro de um clique agora reprova o teste. Antes o Tk só escrevia no terminal.
- Testes no Windows: o COM fica ligado do início ao fim, como no Estúdio de verdade. Sem isso o Qt caía em `QSystemLocale` ao abrir mais uma janela.
