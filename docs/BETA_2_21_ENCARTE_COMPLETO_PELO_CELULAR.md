# Beta 2.21 — encarte completo pelo celular

O aplicativo (Mobile Beta 16) manda a planilha com as escolhas no campo `note`: `v1;c1;i=12t,15h;d=20z` (categoria, individuais, destaques). Cada produto é a linha da planilha e uma letra que confere o nome.

- `graphics2/phone_choices.py` lê as escolhas; `mobile_job.build_flyer` aplica. Sem `v1`, vale o jeito antigo.
- Produto com PROMOÇÃO em branco e sem preço do Clube fica de fora e é avisado; planilha toda em branco é recusada.
- `options()` diz ao celular que este PC entende as escolhas (`flyer_choices`) e manda os encartes por grupo.
- `tools/build_phone_themes.py` gera as figuras dos encartes que vão dentro do aplicativo.
