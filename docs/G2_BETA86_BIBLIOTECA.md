# G2 Beta 86 — layouts e slots dos PPTX, edição direta da foto

- **Abas Layouts e Slots refeitas** (`layout_library.py`): saíram as opções antigas da tela e entraram os modelos dos
  PPTX, todos com miniatura. Os comandos antigos continuam para abrir projetos salvos.
  - `apply_library_layout`: troca a página inteira num único desfazer. Produtos da página são mantidos; o que não couber
    continua em novas páginas. "Completar com a planilha" preenche as vagas com produtos ainda não usados.
  - `add_library_slot`: insere a oferta solta no ponto solto (ou no meio), acima das artes da página.
  - Índice em `assets/slot_library/index.json`; as medidas vêm de `layout_memory/memory.json`.
- **Foto em escala** (`photo_clearance.py`, `product_content_crop`): mede o produto sem sombra nem borda branca e usa a
  área livre ao redor da caixa original. Produto deitado em caixa em pé não fica mais minúsculo.
- **Edição direta:** arraste e redimensionamento são desenhados na hora; só o resultado vira comando. O scroll muda o
  tamanho da foto inteira (`scale_product_photo`). Foto ajustada à mão é mantida ao atualizar o preço.
- **Editor:** itens da tela são reaproveitados entre atualizações (o salvamento automático interrompia o arraste).
  Recorte e zoom da foto deixaram de ser aplicados duas vezes na tela.
- **Página** abre inteira e centralizada e acompanha o tamanho da janela, até o usuário escolher outro zoom.
- **Miniaturas das páginas** mostram o encarte real. Painel de propriedades sem campos sobrepostos.
- **Modelo original:** páginas de 5 e 6 produtos usam destaque com faixa.
