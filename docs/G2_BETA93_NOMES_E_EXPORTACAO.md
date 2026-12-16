# G2 Beta 93 — nomes da planilha e exportação leve

- **Corretor de nomes** (`posters/orthography.py`): só corrige acento e erro de digitação evidente (uma letra, no meio de
  palavra com 7 letras ou mais). Antes trocava palavras certas: SABOROSA virava SABORES, BIANCO virava BRANCO,
  REFRESCO FRISCO virava FRESCO FRESCO. Conferido com os 1061 nomes do acervo.
- **Conferência** (`flyer_check`): aponta, como erro com correção em um clique, o nome que o corretor antigo trocou em
  encarte já salvo. Nome escrito pelo usuário não é apontado.
- **PNG** (`export_output`, `qt_renderer`): gravado com compressão e sem canal alpha. Mesmos pixels; antes 57 MB por página.
- **Rodapé:** a exportação não corta mais a curva dos parênteses.
- **Unidade:** "À LATA" e "CADA" ficam dentro da plaqueta e longe do preço.
