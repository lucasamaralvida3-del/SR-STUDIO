# Beta 2.15 — KG ou UN no nome do Clube

Pedido em 31/12/2026. `with_unit`, em `products/club_shelf.py`, põe KG ou UN no fim do nome de carne, verdura, padaria e de tudo o que o CISS vende por quilo. A unidade errada sai do nome.
"1 KG" e "C/ 10 UN" são tamanho, não unidade de venda. A trava de verdade está em `club_send.problems`: nenhum envio, da aba ou do Cartaz manual, passa sem isso.
