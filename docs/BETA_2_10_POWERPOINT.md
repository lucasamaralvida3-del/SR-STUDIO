# Beta 2.10 — o cartaz sai mesmo sem o PowerPoint

Relatado em 31/12/2026: todos os cartazes em ERRO com "Não foi possível alterar o texto do campo 'SR_PRODUTO'". O PowerPoint abria o modelo e achava o campo, mas recusava a escrita.

- `posters/drawn.py` desenha o cartaz com o mesmo modelo e o mesmo pedido que iria para o PowerPoint. Sem preço, nunca sai cartaz.
- `PosterStagingService` usa o desenho quando o lote e o modo compatível falham, e não abre o PowerPoint de novo para cada produto. O arquivo ganha a marca `.desenhado`.
- O desenho vale até o programa fechar; na próxima abertura o PowerPoint é tentado de novo.
- Os pedidos do celular usam o mesmo desenho, em vez do modelo simples de antes.
- Os motores agora dizem o motivo que o PowerPoint deu.
- `tests/test_powerpoint_recusou_210.py` cobre a recusa nos dois tipos de cartaz.
