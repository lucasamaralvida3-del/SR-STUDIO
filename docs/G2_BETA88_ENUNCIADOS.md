# G2 Beta 88 — um fundo por enunciado

- **Enunciados da planilha** (`sheet_sections.py`): cada bloco com título próprio vira um grupo de páginas com a sua
  campanha e a sua data. Ordem da escolha: a que o usuário fez antes para o mesmo enunciado, as palavras do título,
  os produtos do bloco. Tudo em um só desfazer.
- **Leitura da planilha:** aba de gráfico não impede a importação; cada bloco usa o próprio cabeçalho; limite escrito
  fora da coluna ("6CX") é lido; PROMOÇÃO em branco usa VENDA e avisa.
- **Trocar de slot** (`move_product`): o produto arrastado sai do slot anterior, inclusive em outra página do mesmo
  encarte; o que estava no slot fica "Fora do encarte" na lista, com filtro próprio.
- **Favoritos** valem só para a planilha em que foram marcados; reimportar o mesmo arquivo mantém.
- **Barra lateral direita** fechada. Os ajustes finos abrem em "Mais…"; "Produto e preço" (ou duplo clique no preço)
  edita o produto; os avisos aparecem no rodapé da página.
- Aviso da cidade centralizado na faixa da Semana da Limpeza.
