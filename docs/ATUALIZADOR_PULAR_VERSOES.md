# Atualizador base2.6.1: pacote pequeno para quem pulou versões (22/12/2026)

- Antes, o pacote pequeno só servia para quem estava exatamente na versão anterior. Pulando uma, o PC baixava uns 620 MB.
- Agora o pacote da versão nova leva tudo o que mudou nas últimas 10 versões (`delta.from_versions`). Um pacote só serve para todas elas. Versão antiga muito pesada sai da lista sozinha (`DELTA_LIGHT_BYTES`).
- `delta.steps` guarda no manifesto Beta o que cada versão mudou. `tools/beta_delta_steps.json` tem as etapas da 1.10 à 1.19, usadas na primeira publicação com o formato novo.
- O inicializador (`SRStudioBootstrap.ps1`) tinha um erro de escrita (`-replace '\','/'`) que impedia qualquer atualizador novo de chegar aos PCs. Corrigido, só para o canal Beta: na Estável o atualizador instalado continua o mesmo.
- Atualizadores antigos ignoram os campos novos e continuam funcionando sem pular versão.
- Os arquivos publicados no `main` são os de `launcher/published/`; os de `launcher/files/` deste ramo são de uma linha antiga e não estão em uso.
- `tools/check_launcher_windows.py` prova tudo no Windows PowerShell 5.1, com pacotes pequenos (`casos`) e com os publicados (`real`).
- `SR_Studio_Beta.exe` 1.5 mostra o tamanho certo do download ao pular versões; vai junto com a próxima Beta.
