# Beta 1.49: mais de um PC na loja

- Defeito: a loja aceitava um PC só. A trava foi feita para os pedidos do celular chegarem em um lugar, e com o login obrigatório passou a impedir qualquer outro computador de entrar.
- Segundo defeito: a tela de entrada mandava copiar o código em Solicitações Android, que só mostra o do celular. Com ele, o servidor respondia "PC não autorizado", e não havia como colar outro.

## Como fica

- `sr_relay_pcs` guarda os PCs da loja. O principal continua em `sr_relay_stores.instance` e é o único que recebe pedidos, publica o catálogo e faz os encartes pedidos pelo celular.
- PC novo: precisa do código da loja e da senha de um **Dono**, uma vez. Depois as outras contas entram. Tentativa de outra conta recebe a explicação (403), e as cinco senhas erradas continuam bloqueando por 15 minutos.
- PC autorizado entra com as contas, cuida delas conforme a permissão da pessoa e manda encartes para o aplicativo.
- Contas e acesso, **PCs da loja**: copiar o código, tornar principal e remover. As duas últimas pedem a senha de um Dono, conferida no servidor. O principal não pode ser removido.
- Trocar o principal não desliga os celulares: `keep_android` guarda o código deles até alguém usar "Trocar código Android" no novo principal.
- Código errado: o servidor diz se é o do celular (`reason: store_code`) e a entrada mostra "Colar o código certo".
- A cópia de segurança passa a levar `verduras.json`, para a troca de computador. O código da loja continua fora dela.

## Ordem no servidor

Primeiro a migração `20261228191500_sr_relay_more_pcs.sql`, depois a função `sr-relay`. A migração só acrescenta e aceita as versões antigas do programa. `tools/test_sr_relay_pcs.sql` e `tools/test_sr_relay_e2e.ts` conferem as regras em um banco de teste.
