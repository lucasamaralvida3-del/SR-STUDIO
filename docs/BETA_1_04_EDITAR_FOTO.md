# Beta 1.04: Editar foto

Duplo clique na foto, botão **Editar foto** na barra do item ou clique direito abre `qml/PhotoStudio.qml` por cima do editor.

| Parte | Arquivo |
| --- | --- |
| O que cada ferramenta faz, histórico, cor | `photo_desk.PhotoDesk` (sem Qt) |
| Fila em outra linha, ponte com a tela | `photo_host.PhotoWorker`, `photoBridge` |
| Seleção inteligente e completar o fundo | `photo_engine` + `native/foto` (Rust) |
| Pôr no encarte | comando `apply_photo_edit` |

* A foto original nunca é alterada: a editada vai para `%APPDATA%/SRStudio/fotos-editadas` e o item guarda `photo_original` para poder voltar.
* Enquanto a janela está aberta, Ctrl+Z, Delete e Esc valem para a foto (`photoOpen`).
* "Usar esta foto sempre que o produto aparecer" usa o mesmo vínculo da Galeria (`studio_gallery.choose_photo`).

## Motor de foto

`native/foto` é uma ponte pequena (C ABI) para os algoritmos do [PhotoCraft](https://github.com/storytold/photocraft) (MIT ou Apache 2.0), em revisão fixa.
`python tools/build_photo_engine.py` compila, testa e copia a biblioteca para `graphics2/native/`; ela não fica no repositório.
Sem a biblioteca, `photo_engine.available()` é falso e só as ferramentas inteligentes ficam desligadas.
As licenças vão no pacote: `native/LICENCAS.txt` e `native/COMPONENTES.txt`.
