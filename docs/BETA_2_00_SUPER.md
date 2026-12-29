# Beta 2.0: da lista do caderno até a TV

Aprovado em 29/12/2026. Continua a ponte da 1.53: o SR Studio lê o CISS pelas Ferramentas SR, com o login de quem usa.

## Regras que valem para tudo

- **O CISS e o Clube são só leitura.** `products/ciss.py` conhece cinco pedidos e `products/club.py` quatro; testes conferem as duas listas. No site do Clube,
  abrir certos links já muda um desconto: o módulo nunca segue link da página.
- **A única escrita fora do PC é nas TVs** (`products/tv_site.py`): mandar um vídeo e tirar vídeo que o próprio programa mandou. Só nas TVs do meio; se o site disser que
  o vídeo iria para as pontas, ele é tirado na hora. O nome tem um código próprio e é conferido antes de tirar.
- **Senha nunca é guardada.** `ciss.json`, `clube.json` (acesso) e `leitor.json` (chave do Gemini) ficam fora da cópia de segurança e não vão para o GitHub.
- **O custo não sai do PC.** Não vai para cartaz, WhatsApp, Clube, celular nem servidor. No celular o aviso diz "abaixo do custo", sem o valor.
- **O Atacado não mudou**: relatório 782 em PDF e regra das duas horas.

## Partes

| Parte | Onde | Código |
| --- | --- | --- |
| Montador de promoção | aba Montador (Alt+5) | `app/builder_view.py`, `posters/promo_list.py`, `products/match.py`, `products/promo_data.py`, `importers/photo_list.py` |
| Folha para pôr preço | Montador | `posters/price_form.py` |
| Resultado e sugestões | Montador, Resultados | `products/results.py`, `app/results_view.py` |
| Texto do WhatsApp | Montador, Divulgar | `posters/share_text.py` |
| Conferência antes de imprimir | Promoções, Conferir no CISS | `posters/verify.py`, mostrado por `posters/commercial.py` |
| Troca de preço da loja toda | Verduras, Loja toda | `products/store_prices.py`, `app/store_prices_view.py` |
| Resumo da manhã | Central | `app/morning.py` |
| Vídeo nas TVs do meio | Estúdio, aba TV, depois de gerar o vídeo | `products/tv_site.py`, `graphics2/host_tv.py` |
| Listas no celular | app Beta 14, Montar promoção | `mobile/lists.py` |

## Decisões

- **Fotos:** código de barras é lido no PC (zxing). Texto impresso usa o leitor do Windows. Letra de mão usa o Gemini gratuito, com a chave da própria pessoa; sem a chave,
  o resto funciona. O leitor local de letra de mão foi testado em quatro fotos reais e reprovado (nenhuma das 61 linhas saiu certa).
- **Nome do caderno → produto:** o que não tem certeza espera a pessoa escolher; a escolha fica em `lista-aprendida.json` e vale na próxima vez.
- **Preço no CISS diferente do cartaz é erro** e segura a impressão, como os erros que já existiam. Oferta ainda não cadastrada é só aviso. Mexer no cartaz apaga a conferência antiga.
- **Loja toda** compara com o preço que está na loja: o do primeiro dia de uso e, depois, o do último cartaz. "Já está certo" tira da lista sem imprimir. Os setores são os do 208.
- **TVs:** o site não guarda validade. O SR Studio tira o vídeo no primeiro acesso ao CISS depois da data e olha de novo a cada meia hora; fica 30 dias na lixeira do site.
- **Celular:** usa a fila de pedidos de encarte que já existe (`sr:lista`, `sr:gondola`, `sr:precos`, `sr:aprovar` e foto `SR:CADERNO`). Nada mudou no servidor. A lista vai junto das
  opções que o PC principal já manda. Quem aprova, aprova o que viu: se a lista mudar, a aprovação deixa de valer.

## Fora desta versão

Gerar arquivo para cadastrar no CISS ou no Clube, preço por margem, ler preço escrito à mão e escalas.
