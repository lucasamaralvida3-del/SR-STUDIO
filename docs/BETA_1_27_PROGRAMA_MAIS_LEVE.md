# Beta 1.27: programa mais leve

## Tamanho (item 19)
Medido no pacote publicado da 1.23 e no pacote montado desta versão:

| | 1.23 | 1.27 |
|---|---|---|
| Download completo | 650 MB | 320 MB |
| Instalado | 1.460 MB | 670 MB |

- O programa principal levava uma segunda cópia do Qt (com o navegador dele), do vídeo e do recorte de fotos. Ele não usa nada disso: essas partes rodam no Estúdio, que é outro processo. `build/build_shell.py` monta o programa sem elas e recusa o pacote se voltarem.
- O Estúdio perdeu as famílias do Qt que nenhuma tela importa (3D, gráficos, mapas, PDF, teclado virtual) e o leitor de vídeo do OpenCV. A lista está em `build/build_graphics2_host.py`.
- A montagem abre os dois programas já empacotados: `--self-check` importa todas as partes do programa principal e `--release-smoke` abre o editor, compila todas as telas QML e testa o recorte de foto.
- Quem já tem o programa recebe só a diferença (28 MB vindo da 1.26), e 4.000 arquivos que sobraram são apagados. No Windows do GitHub, da 1.26 para a 1.27, levou 37 segundos, os arquivos ficaram iguais aos do pacote completo e o programa atualizado passou na própria conferência (`tools/check_launcher_windows.py real`).

## Código sem uso (item 21)
Saíram cinco ferramentas antigas do banco de fotos, com os testes que só cobriam elas: `barcode_seed`, `benchmark`, `evaluation`, `raster_correlation` e `raster_inventory`. Conferido em `src`, `tools`, `build`, `scripts` e nos fluxos do GitHub.

Ficaram, mesmo sem ser chamadas pelo programa:
- `departments`, `department_coverage` e `standalone_*`: são a base do quadro de fotos por setor (item 30), deixado para depois.
- `library_audit`, `product_priority`, `review_contact_sheet`, `batch_training` e `corpus_inventory`: são chamadas pelos programas de `scripts/ci`.
- `corpus_training`, `precision_training`, `safe_library`, `lookup` e vizinhas: montam o banco de fotos que vai no pacote.
- `fidelity_*`, `golden_master`, `reference_suite` e `slot_corpus_*`: conferem se o desenho continua igual às artes originais.
- `host_install` e `updater.manifest`: usadas pelos programas de montagem.

## Tela do Estúdio (item 22)
`GraphicsEditor.qml` caiu de 6.572 para 5.789 linhas. Janelas (Exportar, Atualizar preços, Pedir, fotos do banco), painéis (Conferir, Textos) e botões ficaram em arquivos próprios, e cada um recebe a janela em `host`.

`tools/compare_editor_screens.py` fotografa 26 situações do Estúdio nas duas versões do código e compara ponto a ponto, no claro e no escuro. É o que garante que a divisão não mudou a tela.

Os painéis grandes (Produtos, Modelos, Fundo, Avançado, Páginas) continuam no arquivo principal: testes já aprovados procuram o texto deles ali, e mudar esses testes só por organização não compensa.

## Também corrigido
- Estúdio no escuro: botões e listas sem desenho próprio saíam brancos com letra branca (Propriedades, filtro de produtos, janelas). Quem deixou o tema escuro passa a ver esses itens nas cores certas. Se o tema for trocado com o Estúdio aberto, vale na próxima vez que ele abrir. No claro nada mudou.
- Celular na rede da loja: quando o PC recusa um pedido, o motivo sempre chega. Às vezes o Windows cortava a conexão antes e aparecia só erro de rede.
