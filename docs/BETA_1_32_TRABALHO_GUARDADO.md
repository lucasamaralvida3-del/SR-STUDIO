# Beta 1.32 - Seu trabalho guardado

Uma noite de procura e conserto. O que mudou para quem usa, por assunto.

## Cartazes

- Preço editado enquanto o lote é preparado não vira mais cartaz com o preço antigo: cada lote trabalha com a própria cópia.
- O PDF sai página a página, sem encher a memória; nome com acento não derruba mais o lote do PowerPoint.
- A tabela anda como uma planilha: F2 abre o preço, Tab vai para a célula ao lado, as setas mudam de produto, Esc desiste.
- Planilha importada de novo pergunta se troca ou junta a lista. O cartaz manual guarda o que estava sendo preenchido.

## Encarte

- Oferta com preço normal e preço Clube: mudar o preço ou o limite no Estúdio e depois tirar outro produto ou trocar a campanha podia
  deixar só o preço Clube no cartão, como se valesse para todo cliente. Agora a página se rearruma com os dados atuais
  (`reference_flyers.slot_product`). A TV lia os mesmos dados antigos e foi corrigida junto.
- Mudar o preço não desfaz mais a foto trocada na página, nem o texto movido, nem o preço digitado em cima do cartão.
- Foto colada ou escolhida para um produto que já está na página entra na oferta dele (`graphics2/offer_photos.py`).
- Importar cartazes ou mudar um ajuste no SR Studio não apaga mais o encarte montado. Preço mudado lá aparece em "Planilha mudou".
- Projeto: "Abrir encarte salvo" e "Voltar ao encarte anterior". No Início, "Continuar o trabalho" abre o que ficou sem salvar.
- Cor, negrito, transparência e efeito escolhidos em uma oferta ficam nela quando a página se rearruma ou o preço muda
  (`graphics2/hand_changes.py`). A unidade, a cidade e a validade digitadas na página também.
- Nome maior escrito na página se ajusta ao espaço do cartão. Texto solto cresce com a frase e nasce legível na arte escura.
- Produto arrastado da lista: um Ctrl+Z desfaz. Foto que teve o fundo devolvido não é recortada de novo.
- Pedir entende mais jeitos de falar o preço, e dois produtos no mesmo pedido. Conferir aponta o mesmo produto com dois preços.

## Telas

- Todas as telas cabem em notebook (1366×768 e 1280×720): o que não cabe rola, os botões de baixo ficam sempre à vista e a prévia
  do cartaz aparece inteira. Antes a altura mínima da janela era maior que a tela.
- "Montar automaticamente" com muitos enunciados passava da altura da tela; agora os botões ficam fixos embaixo, em português.
- Campos, listas e botões do Estúdio têm o mesmo desenho no claro e no escuro. Esc fecha a Conferência.

## Espaço e segurança

- Cópias automáticas de encartes parados e cópias de fotos de sessões antigas saem sozinhas. Salvar ficou perto de dez vezes mais rápido.
- A cópia de segurança leva os encartes. Todo arquivo é gravado inteiro antes de trocar o antigo.
- Um temporizador de tela fechada podia chamar o botão de outra tela; agora cada chamada tem nome próprio (`app/tk_safe.py`).
- Erros aparecem em palavras simples, e o detalhe vai para o registro.

## Como foi conferido

`tools/render_beta132_maos.py` usa o Estúdio com mouse e teclado de verdade; `render_beta132_estudio.py` abre cada seção e cada janela no
claro e no escuro; `render_beta132_medidas.py` mede cada tela do programa em três tamanhos de janela. A lista completa de testes continua inteira.
