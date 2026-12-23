# Beta 1.28: Hora da Gelada · Natal

Campanha nova da memória de layouts (`hora-da-gelada-natal`), tirada do PPTX `natal_principal` e conferida com os três JPG que vieram junto.

## Páginas
- As três do original (5, 4 e 1 produto) têm as medidas do PPTX: tampinha, brasão, etiqueta de promoção, sombra, textos.
- As outras quantidades (2, 3, 6, 7, 8, 9 e 10) usam as mesmas peças. Sozinho, o programa monta até 8 por página, para as latas continuarem grandes; as de 9 e 10 (`weight`) só entram quando a pessoa junta os produtos em uma página.
- Nas páginas com nomes embaixo (3, 8, 9 e 10), o reflexo dourado da mesa é mais discreto no fundo: o nome branco fica legível.
- `ground` diz que os fundos das páginas são equivalentes. Trocar o layout ou mover um produto usa a página da nova quantidade, e a janela de layouts não oferece as que deixariam vaga vazia.
- As fontes comerciais do PPTX não vão no pacote: o título faz parte do fundo e os textos usam as fontes do programa.

## O que o motor ganhou
Só vale para layouts que pedem, com chaves novas no `memory.json`:

- `integer.box` (`price_group.py`): reais, centavos e unidade formam um bloco no centro da tampinha. R$ 12,99 tem o tamanho de R$ 2,99, e R$ 1.299,90 cabe. Antes só os reais encolhiam.
- `photo_area`, `lean` e `behind`: espaço da foto medido na arte, lado em que o produto se apoia e quanto dele a tampinha pode cobrir.
- `name.safe_w`: largura do nome dentro da moldura do brasão.
- `limit.beside` e `stands` (`photo_parts.py`): o limite em pé e a sombra acompanham a borda e a base do produto, estreito ou largo.

Vale também para a Hora da Gelada antiga, em páginas novas: a etiqueta PROMOÇÃO sai de trás do produto, como no original, mas passa para a frente quando a foto é larga e chegaria às letras. Encartes salvos não mudam.

## Nome da planilha
"gelada" com "natal" no nome do arquivo sugere este tema. "Hora da gelada" sozinho continua sugerindo o antigo.
