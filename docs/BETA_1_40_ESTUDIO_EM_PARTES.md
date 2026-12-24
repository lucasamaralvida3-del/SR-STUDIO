# Beta 1.40: a tela do Estúdio em peças

`GraphicsEditor.qml` tinha 5.610 linhas. Agora tem 2.424 e o resto mora em 13 peças, sem mudar uma linha do conteúdo:

| Peça | O que é |
|---|---|
| `StudioSidebar` | menu das abas e o painel de cada uma |
| `ProductsPanel`, `ProductPhotosPanel` | aba Produtos e a conferência das fotos |
| `LayoutsPanel`, `SlotsPanel`, `GroundPanel` | abas Layouts, Slots e Fundo |
| `StudioWorkspace` | réguas, folha, peças, seleção e escrita no lugar |
| `SceneNodeItem`, `SlotOverlay`, `SelectionOverlay`, `QuickBar` | uma peça da página, contorno do cartão, contorno da seleção e barra do item |
| `AdvancedPanel`, `PagesBar` | opções avançadas e a faixa das páginas |

- As peças usam o que a janela oferece (`window`, `scene`, `sceneBridge`). O que as funções da janela chamam pelo nome tem atalho (`property alias`) no alto do arquivo.
- `tests/studio_qml.py` remonta a tela inteira; os testes que procuram um trecho leem dali. Na divisão, o texto remontado era idêntico ao original.
- Conferido: janelas e painéis fotografados antes e depois, claro e escuro, sem diferença; mesmos tempos em `tools/measure_speed.py`.
- Um teste impede que um arquivo volte a juntar tudo (limite de 2.500 linhas na janela e 1.300 em cada peça).
