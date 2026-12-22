# Beta 1.16 — mais rápido (análise de 22/12/2026)

Medido no Windows do GitHub com `tools/measure_speed.py` (encarte de 80 produtos em 8 páginas, 600 fotos guardadas, lista de 500 produtos). O tempo varia de uma máquina para outra; o que importa é a comparação.

| | 1.15 | 1.16 |
|---|---|---|
| Estúdio: selecionar um item | 208 a 274 ms | 1 a 2 ms |
| Estúdio: mover um item | 242 a 310 ms | 140 a 171 ms |
| Estúdio: trocar de página | 622 a 715 ms | 436 a 576 ms |
| Abrir Promoções no modo noturno | 1.269 ms | 417 ms |
| Carregar o código do programa | 2.500 ms | 1.400 ms |

## O que era
- **Seleção:** cada clique refazia e relia o encarte inteiro (1,2 MB). Agora `selectionOnly` manda só a seleção.
- **Fotos:** a cada mudança o Estúdio perguntava ao disco, uma por uma, se cada foto do banco existia. `ProductPhotoSync` só confere quando os produtos, as fotos escolhidas ou o banco mudam (e a cada 30 s).
- **Modo noturno:** cada tela aberta repintava o programa inteiro e refazia todos os estilos, o que redesenha tudo no Tk. Agora pinta só as peças novas, e um estilo igual ao atual não é reenviado.
- **Abertura:** `openpyxl` e `pypdf` só carregam na hora de importar ou montar PDF (`core/office.py`).

## Erros corrigidos
- O andamento da impressão (1.14) mexia na janela a partir de outra thread.
- A recuperação de projeto falhava calada quando o último salvamento estava estragado: agora tenta os anteriores e avisa.
- Os cartazes prontos (`cache/poster-staging` e `poster-previews`) nunca saíam do disco: os parados há mais de 45 dias são apagados.
- Projetos recentes e opções podiam se perder se faltasse luz durante a gravação.

## Ficou para depois
- `launch_qt_quick_editor` (qt_host.py) e `dispatch` (command_router.py) são funções enormes; dividir em partes, com os testes como rede.
- Mover e trocar de página ainda refazem a cena inteira. O próximo ganho é mandar só a página que mudou.
- 18 módulos (cerca de 2.400 linhas) não são usados pelo programa, só por testes ou por ninguém.
