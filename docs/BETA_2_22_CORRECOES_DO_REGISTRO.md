# Beta 2.22 — correções do registro de erros de 01/01/2027

- `updater/beta_access.py`: a busca do SR_Studio_Beta.exe era um PowerShell escondido com `-ExecutionPolicy Bypass` 15 s depois de cada abertura. Agora é feita pelo próprio programa: lê os atalhos (`shortcut_target`) e a versão (`file_version`).
- `graphics2/picked_photos.py`: cópia da foto ou logo escolhida fora das pastas do programa; a exportação usa a cópia quando o arquivo sumiu.
- `core/plain_error.py`: já fica carregado e explica quando o programa foi tirado do lugar enquanto estava aberto.
- Celular (Mobile Beta 17): `e=3tmm0f` na nota é o encarte de um enunciado, achado pela linha de um produto dele, com o encarte em quatro letras (`style_mark`). `f` pede a lista dos sem foto, que volta no fim do recado como ` |f=3t,15h`.
