# G2 Beta 81 — planilha real e modelo Grade

Validado com a planilha "OFERTA TERÇA VERDE SANJU 15/12/2026" (24 produtos) e os 6 encartes de referência.

- **Planilha:** título acima do cabeçalho dá data, período e cidade (`catalog_identity.sheet_context`). `codigos` é coluna
  de código. Abas de apoio com código e nome ajudam a achar a foto.
- **Id estável:** o id aleatório do importador vira o código da loja, o EAN ou o nome. Fotos e vínculos sobrevivem à
  próxima planilha. Antes a foto escolhida era gravada com um id que nunca se repetia.
- **Foto por nome:** a foto escolhida pelo usuário vale para o mesmo produto, marca e peso com outro código.
- **Modelo Grade (`grid_flyers.py`):** páginas de até 8, sem página final com menos de 4. Destaques automáticos: preço
  abaixo de R$ 1 e maiores descontos (mínimo 20%), só com foto, em planilhas de 12 produtos ou mais.
  Padrão na Terça Verde; o modelo original continua disponível e as outras campanhas seguem no original.
