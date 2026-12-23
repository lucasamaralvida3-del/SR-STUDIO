# Beta 1.26: planilhas guardadas e custo do CISS

## Planilhas guardadas (`importers/shelf.py`, `app/shelf_view.py`)

- Toda planilha importada em Promoções, Atacado, Encartes ou no próprio Estúdio fica em `~/.srstudio5/planilhas`, como veio, com enunciado,
  validade e quantidade de produtos. A mesma planilha importada de novo não se repete.
- Biblioteca → Planilhas: busca por enunciado, arquivo, data ou mês ("natal 2025"), faz os cartazes, usa no encarte, abre ou salva uma cópia.
- Ficam até 600; passando disso, sai a que não é usada há mais tempo. Entra na cópia de segurança.

## Custo do CISSPoder (`products/costs.py`)

- Biblioteca → Planilhas → Importar custos (CISS 208): lê o PDF "208 - Listagem de Preço Varejo/Atacado com Custo".
- Liga pelo código do CISS. Produto sem código só é ligado pelo nome igual, quando um único produto tem esse nome. Relatório mais velho é recusado.
- A Central mostra custo, varejo e quanto sobra na oferta, e avisa as ofertas abaixo do custo. A importação da planilha também avisa.
- **O custo fica só neste computador**, em `products.sqlite3`: não entra no projeto salvo, no encarte, no cartaz, no aplicativo nem no servidor.
  Vai na cópia de segurança, que é da loja. Só aparece para quem pode mudar preços.
