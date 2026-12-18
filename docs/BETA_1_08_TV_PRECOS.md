# Beta 1.08: Clube, promoção e limite por CPF em todos os layouts da TV

Antes só o layout "Cartões" (que usa o motor do encarte) mostrava os dois preços e o limite. Os outros recebiam só nome e
um preço; com Clube, o preço grande era o do Clube sem dizer que era do Clube.

* `tv_type.slot_texts` agora leva `promo`, `promo_unit` e `limit`, lidos do mesmo lugar que o encarte (`reference_promo`,
  `reference_info`). As regras de unidade e de qual preço é o principal continuam as do encarte.
* `deal_block`: etiqueta com "NA PROMOÇÃO R$ 8,87 CADA", "LIMITE 2 UN POR CPF" e "NO CLUBE SR" (em amarelo, encostado no
  preço). Sem Clube nem limite, não aparece nada e o layout fica como era.
* Cada layout põe a etiqueta onde não cobre o preço nem o nome: em cima da etiqueta de preço (Solto, Blocos, TV cheia,
  destaque, Prateleira, Feirão), embaixo da estrela (Duplas), na base do disco (Discos), na foto (Tabela ao lado da arte), e
  Faixas/Xadrez encolhem a foto ou o nome para caber.
* Destaque gigante e verso do cartão (virar): etiqueta embaixo do preço.

Conferir: `tools/render_beta108.py` desenha todos os layouts com uma planilha que tem CLUBE e LIMITE.
