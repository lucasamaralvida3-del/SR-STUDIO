# Beta 2.20 — identificação do programa

O Defender pôs `SR Studio 5.exe` da 2.19 em quarentena como `Trojan:Win32/Bearfoos.B!ml` (palpite do modelo automático). O pacote publicado foi comparado peça por peça com o código e com os originais: nada estranho.

- `build/version_file.py`: nome, empresa e versão dentro dos dois programas; `build_shell.py` lê de volta e para se faltar.
- `tools/scan_with_defender.ps1`: o pacote passa pelo Defender atualizado antes de fechar. Um arquivo de teste (EICAR) prova que o exame está valendo.

Não há garantia de que o antivírus não desconfie de novo: o programa continua sem assinatura digital.
