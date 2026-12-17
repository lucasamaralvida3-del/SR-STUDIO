# G2 Beta 97 — planilha nova, vídeo, TV, destaque, pedidos e agenda

- **Planilha mudou** (`sheet_update.py`): preço, limite e nome mudam no lugar. Produto novo entra no espaço de quem saiu ou na
  página do mesmo enunciado. Reimportar no SR Studio não troca mais o encarte pronto por um projeto vazio: se metade ou mais dos
  produtos for a mesma, o encarte continua e a lista nova espera a decisão (`pending_products`). Outra promoção começa do zero.
- **Continuar de onde parou** (`studio_bridge._with_latest_work`): reabrir usa a gravação automática, se for mais nova.
- **Destaque** (`page_lead.py`): a pessoa escolhe; o maior desconto é só sugestão. "Sugerir em todas" não mexe onde já houve escolha.
- **TV** (`tv_export.py`): JPG de 1920 x 1080, até 5 produtos por tela, e `Abrir na TV.html` em tela cheia.
- **Vídeo** (`video_export.py`): MP4 H.264, 30 qps, 1080 x 1920 ou 1080 x 1350, sem som. Usa PyAV (extra `video`), que traz FFmpeg
  com libx264 (licença GPL).
- **Pedir** (`talk.py`, `campaign_change.py`): pedidos diretos, sem internet. Dúvida entre produtos vira pergunta. A voz é o ditado
  do Windows (Windows + H).
- **Agenda** (`week_plan.py`, `flyer_log.py`): PDF, JPG/PNG de todas as páginas, TV, vídeo e envio ao app marcam o encarte como pronto.
