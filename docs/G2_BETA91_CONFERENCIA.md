# G2 Beta 91 — conferência, preços novos e visual

- **Conferência** (`flyer_check.py`, `check_flyer`): compara o que está escrito na página com a planilha (preço, plaquinha
  da promoção, data e cidade) e lista produto sem preço, sem foto, repetido, fora do encarte ou fora da planilha. Exportar
  mostra a lista antes quando há algo a conferir. "Usar o da planilha" corrige um item; "Corrigir os N", todos.
  O valor original da planilha fica em `metadata.sheet_values`: preço editado à mão também aparece.
- **Atualizar preços** (`apply_price_update`): lê a planilha corrigida, mostra o antes e depois e troca só preço, unidade
  e limite. Layout, fotos, nomes e posições ajustados à mão continuam. Um único desfazer. Favoritos continuam.
- Reimportar planilha com período ("14 A 15/12") não apaga mais a data impressa nas páginas.
- Leitura da planilha em cache: arquivos com milhares de estilos não são relidos várias vezes.
- **Visual:** mesma organização, com ícones próprios e uma cor por área, botões de destaque, estado do produto em cores e
  animações curtas. Mensagens técnicas não aparecem mais como aviso.
