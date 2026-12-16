# G2 Beta 85 — foto sem cobrir preço nem nome

- **Regra** (`photo_clearance.py`): a foto ocupa o maior tamanho possível medido pelos pixels visíveis do produto. No
  máximo 5% dele encosta atrás da plaqueta e nunca na região dos números ou do nome.
- **Cartões, destaque e Grade:** a foto desvia da plaqueta, da etiqueta e do selo de clube/limite.
- **Faixa de vários itens:** a foto fica entre o nome e a faixa de preços, e a camada dela passou para trás da faixa.
- **Nome em duas linhas** cabe inteiro no cabeçalho do cartão.
- **Modelos aprendidos:** a posição original vale, exceto quando o texto esconderia o produto.
- **Encartes salvos até a Beta 84** são corrigidos uma vez ao abrir. Foto movida à mão é mantida; "Autoajustar imagem"
  devolve a posição automática.
- **Editor:** `SceneImage` só recorta quando a foto passa da caixa. O defeito de camadas visto na loja não foi
  reproduzido em OpenGL nem Direct3D 11 por software; por isso a correção não depende da ordem de desenho.
