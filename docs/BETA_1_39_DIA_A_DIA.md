# Beta 1.39: planilha no encarte certo, validade legível e preço digitado errado

Três melhorias aprovadas pelo usuário em 24/12/2026.

- **Nome da planilha** (`reference_flyers._FILE_HINTS`): Fim de Semana, FDS, Sextou, Sábado e Domingo abrem em Ofertas Fim de Semana (antes, Ofertas Especiais);
  Churrasco e Açougue/Carnes abrem no próprio encarte (antes, Quinta Filé); Limpeza abre no modelo novo; Limpeza + Natal abre na Limpeza de Natal;
  Quartou, Quintou e Cerveja também são entendidos. "Ofertas da Semana" continua em Ofertas Especiais. A escolha que a pessoa já fez para um enunciado continua valendo.
  Dois testes antigos descreviam a regra anterior e foram atualizados com a nova, a pedido do usuário.
- **Frase da validade** (`tools/build_date_labels.py`, `GLOW`): nas artes claras a letra branca ganhou sombra na cor escura do tema, para um dia só e para período. As artes não mudaram.
  Os testes que diziam "a arte já tem a frase, sem recorte" passaram a esperar o recorte com sombra nessas artes.
- **Preço digitado errado** (`PosterCommercialValidator.typing_issues`, vale para encartes e cartazes): Clube menor que a metade da promoção; preço sem centavos a partir de
  R$ 100 que não seja redondo (R$ 598,00 pode ser R$ 5,98); preço a partir de R$ 1.000. Com o preço de venda na planilha, a comparação com ele já faz esse papel. São só avisos.
