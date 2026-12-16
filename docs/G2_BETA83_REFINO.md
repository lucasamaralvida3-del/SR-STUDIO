# G2 Beta 83 — refino e velocidade

- **Editor:** a cena é montada uma vez por mudança e reaproveitada por todos os painéis (`sceneJson`). O histórico de
  desfazer guarda só o que mudou (`history.py`). Mover um item com 120 produtos caiu de 83 ms para cerca de 20 ms.
- **Preços:** leitura única em `core/money.py`. Aceita "1,299.90", "2,99 UN" e "7.49/kg". Um valor inválido vira
  "sem preço" e não derruba mais a montagem.
- **Nomes:** vagas com letra abaixo de 12 px caíram de 126 para 41 em 636. O espaço livre (`room`, `safe_h`) é medido
  na arte e gravado em `memory.json`; só é usado quando a letra ficaria pequena.
- **Correção importante:** `fds-ofertao-4` tinha um nome antigo preso na arte e nomes deslocados para o produto errado
  desde o Beta 80. Outros cinco layouts tinham sobras de "UN", "CADA", "R$" ou nome repetido.
- **Refazer** devolve também o modelo escolhido na montagem.
