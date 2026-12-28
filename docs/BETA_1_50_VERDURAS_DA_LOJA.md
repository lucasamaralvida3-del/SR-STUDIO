# Beta 1.50: a lista de verduras da loja

- Defeito da 1.48: a loja escreve "V" antes de todo produto do hortifruti ("V BANANA PRATA"). O programa olhava a primeira palavra, não reconhecia nenhum e mostrava produtos de outros setores.
- O relatório 208 traz Seção, Grupo e Subgrupo. `parse_pages` guarda "seção / grupo" em cada produto (`costs.section`); banco antigo ganha a coluna sozinho.
- `greens_catalog.py`: 185 produtos da loja, um por um, com o nome que sai no cartaz e a unidade. Vale mesmo para o relatório que já estava importado.
- Produto novo entra pela regra: "V" no nome e seção HORTIFRUTI em frutas, legumes ou verduras. Castanhas, temperos a granel e ovos ficam em "Falta alguma?", com os que têm "V" primeiro.
- Unidade: o 208 não informa. Veio dos encartes da loja e do nome. Onde não há prova (bandeja e picado sem peso), a lista mostra "?" e o programa pergunta uma vez antes do primeiro cartaz.
- Primeiro relatório: nada vem marcado e a lista abre em "Todas", porque ainda não há preço anterior para comparar. Do segundo em diante, só o que mudou ou apareceu.

## A letra do cartaz

- O arquivo da loja usa a Algerian, e o modelo também. `MeioAMeio.ps1` grava a fonte de novo depois de trocar o texto.
- A Algerian é do Office e não pode ir junto com o programa. `poster_font` procura no Windows, na pasta privada do Office e nas fontes baixadas da nuvem.
- Faltando, a tela diz que a prévia usa outra letra e o programa pergunta antes de gerar.
