# Beta 1.07: encarte e foto pedidos pelo celular

**No celular (Mobile Beta 11):** "Criar encarte ou mandar foto". A planilha vem do gerenciador de arquivos ou direto do WhatsApp
(Compartilhar → SR Studio). Escolhe campanha, cidade, validade e modelo, ou deixa a planilha decidir.

**No PC:** com o SR Studio aberto e a fila HTTPS ligada, `mobile/jobs.py` pergunta à loja a cada sincronização. Um pedido por vez,
em outro processo com prioridade baixa (`SRGraphicsEngine2Host.exe --mobile-job`), para o PC não travar.

* Encarte: importa a planilha, liga as fotos, monta com a campanha e guarda o projeto em
  `Documentos/SR Studio/Feitos pelo celular` para acertar no PC. Produto sem preço recusa o pedido com o nome dele.
* Foto: o motor separa o produto; o que tem a cor da mesa (a sombra e a própria mesa) sai, e furos no meio do produto voltam.
  Se não der para separar, a foto entra inteira com aviso. Vale para o produto nos próximos encartes.
* PC desligado: o pedido espera na fila. PC fechado no meio: volta para a fila ao abrir; na terceira vez, desiste e avisa.

**Aprovação:** encarte feito por quem não aprova chega como "Esperando aprovação". Gestor e Dono veem as páginas, ampliam,
aprovam ou devolvem com recado (o recado é obrigatório). Só o aprovado aparece para compartilhar. O app antigo vê só os aprovados.

Servidor: `supabase/migrations/20261218020000_sr_relay_jobs.sql` (só acrescenta; os encartes que já existem contam como aprovados).
