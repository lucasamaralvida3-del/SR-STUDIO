# Beta 1.10 - Visual novo do SR Studio

Só o SR Studio mudou de aparência; o Estúdio de Encartes continua igual.

## Menu lateral

- Fundo azul-marinho (`#0B1C3F`), logo SR azul com os cantos levemente arredondados,
  "SR STUDIO" na letra Anton e "Supermercado Rodrigues" na cor do tema (`#6B86FF`).
- Seções **CRIAR** (Promoções, Atacado) e **ESTÚDIO** (Início, Estúdio de Encartes,
  Biblioteca, Central 5.0, SR IA, Configurações).
- Cada área tem a sua cor cheia com o ícone branco; a área aberta ganha o fundo `#16295A`.
- As áreas, os atalhos (Alt+1, Alt+2...) e o que cada item abre não mudaram.
- No tema escuro o menu continua igual.

## Abertura

`srstudio.app.shell_look.Opening`: os sete quadradinhos das áreas caem, se juntam no meio,
a logo SR aparece e vai para a esquerda enquanto o nome se revela e a barra das sete cores
enche. Dura 2,3 s; um clique pula. A pergunta "Quem está usando?" só aparece depois dela.

## Tela de atualização

`installer/beta/SRStudioBetaResilient.cs` (o `SR_Studio_Beta.exe`):

- **Baixando**: "Atualizando para Beta 1.xx", etapas (versão nova encontrada, baixando, instalando
  e abrindo), MB baixados, barra das sete cores, tempo que falta e "O que tem de novo" (as frases
  das notas do manifesto Beta).
- O andamento é o tamanho do arquivo que o Launcher está baixando em `Staging` comparado com o
  tamanho do manifesto (delta ou pacote completo). O download continua sendo do Launcher oficial.
- **Versão em dia**: mesma tela, "Abrindo o SR Studio".
- **Quando não termina**: explica o que houve, "Tentar de novo", "Abrir a Beta anterior",
  "Copiar o registro" e "Abrir a pasta" — sem caixinha do Windows.
- `SR_Studio_Beta.exe --render baixando|abrindo|erro arquivo.png` desenha cada tela para conferência.

O novo `SR_Studio_Beta.exe` vai junto na versão `g2-beta-110` (o Launcher não muda e o canal
Stable não é tocado).

# Beta 1.11 - Tela de login

- `srstudio.app.login_view.LoginScreen` aparece **toda vez** que o SR Studio abre, depois da abertura animada
  (`_opening_done`). O programa fica escondido até alguém entrar; fechar a tela fecha o programa.
- Lado azul-marinho com movimento (ícones em onda, palavra que troca, formas no fundo, brilho na barra);
  cumprimento pela hora (Bom dia, Boa tarde, Boa noite).
- Guarda só o nome do último usuário (`acesso.json`, campo `last`). O PIN nunca fica salvo: para entrar sem
  internet o PC guarda uma conferência embaralhada (scrypt com sal), da qual não dá para tirar o PIN.
- PC ainda não ligado à loja: a tela mostra "Ligar este PC à loja" (código HTTPS do PC).
- A chave "Pedir usuário e PIN neste PC" saiu de Contas e acesso.
- `SR_STUDIO_SKIP_LOGIN` pula a tela só rodando do código-fonte (testes e ferramentas); o programa instalado ignora.

## Abertura do Estúdio de Encartes (Beta 1.11)

`srstudio.app.shell_look.StudioOpening`: ao abrir o Estúdio de Encartes, os sete quadradinhos giram e se
juntam, o quadrado laranja do estúdio aparece com um pulso e o nome "ESTÚDIO DE ENCARTES" entra. Enquanto o
estúdio carrega, o laranja "respira" e o recado diz "Abrindo o projeto…". Quando a janela do estúdio aparece
(`host_window_visible`), a miniatura da janela se abre, aparece "Pronto para editar" e o estúdio vem para a
frente. Se a janela não for vista em 20 s, a abertura sai sozinha; um clique também a fecha. O estúdio em si
não mudou.

# Beta 1.12 - Pesquisar foto no Google

- Estúdio de Encartes: cada produto sem foto mostra **Pesquisar no Google** (abre o Google Imagens com o
  nome do produto) e **Colar imagem copiada** (a foto copiada no navegador com "Copiar imagem" vira a foto
  do produto, pelo mesmo caminho de "Adicionar ou substituir imagem"). As duas também estão no clique com o
  botão direito no produto. Na Biblioteca de fotos, os produtos "Sem foto" têm os mesmos botões.
- `srstudio.updater.beta_access`: o SR Studio Beta troca sozinho o `SR_Studio_Beta.exe` antigo pela tela de
  atualização nova. Procura onde o próprio programinha anotou (`Config/beta_access.json`), os atalhos e as
  pastas de costume; baixa o `SR_Studio_Beta.exe` do lançamento Beta e confere tamanho e SHA-256 do campo
  `beta_access` do manifesto Beta antes de trocar. O antigo fica como `.old` até a vez seguinte.
- A tela de login só aparece pronta (sem o instante em branco).

## Beta 1.13 — Notificações e modo noturno

- Todas as notificações do SR Studio ganharam o visual do estúdio: cartão azul-marinho, quadradinho colorido com ícone branco, título em Anton (PRONTO, AVISO, ATENÇÃO, NÃO DEU CERTO) e a barrinha que vai acabando. No máximo quatro na tela.
- A boas-vindas depois do login virou "BOA TARDE, LUCAS!" com os três quadradinhos balançando e a barra das sete cores.
- Sininho no canto de cima: mostra quantas não foram vistas e abre as recentes, por dia. Guarda as últimas 50 de cada usuário neste PC (`~/.srstudio5/notificacoes/<usuário>.json`).
- Modo noturno: cada peça já nasce na cor do tema (`ui_theme.install_live_theme`), então não há mais piscada branca ao trocar de menu, e as cores trocadas depois (passar o mouse, avisos) não voltam a ficar claras.
