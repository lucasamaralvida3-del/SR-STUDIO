#!/usr/bin/env python3
"""Prepare a certified G2 Beta Windows release for the legacy launcher.

The caller must verify/upload the resulting ZIP before publishing the manifest.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

SOURCE_COMMIT = __import__("os").environ.get("GITHUB_SHA", "")
REPO = "lucasamaralvida3-del/SR-STUDIO"
DELTA_VERSIONS = 10  # de quantas versões atrás o pacote pequeno ainda serve
DELTA_LIGHT_BYTES = 60 * 1024 * 1024
STEPS_SEED = Path(__file__).with_name("beta_delta_steps.json")  # etapas publicadas antes de irem no manifesto

RELEASES = {
    68: ("G2 Beta 68 - Agrupamento ampliado CISS", "Beta 68: reconhecimento ampliado de variantes CISS 782, sabores compostos, marcas compostas, abreviacoes e familias revisadas. Stable intacta."),
    69: (
        "G2 Beta 69 - Solicitações Android",
        "Recebimento de solicitações de cartazes de Promoção, Clube Exclusivo e Atacado pela rede local, com aprovação e impressão no PC.",
    ),
    70: (
        "G2 Beta 70 - Catálogo de cartazes Android",
        "Catálogo de planilhas importadas, promoções ativas pela validade e seleção da quantidade de cópias por cartaz no Android 1.1.",
    ),
    71: (
        "G2 Beta 71 - Fila HTTPS de cartazes",
        "O Android 1.2 envia pedidos pela internet. A fila HTTPS guarda os pedidos até o PC sincronizar para revisão, aprovação e impressão.",
    ),
    72: (
        "G2 Beta 72 - Painel de solicitações e relatório 782",
        "Novo painel de solicitações no PC e validação de duas horas do relatório 782 para pedidos de Atacado.",
    ),
    73: ("G2 Beta 73 - Compatibilidade Mobile e validação da fila", "Capacidades do protocolo local e validação de pedidos sincronizados para Android Mobile 2.0 Beta 4 e APK experimental 1.2."),
    74: ("G2 Beta 74 - Diagnóstico de pedidos na fila HTTPS", "Mostra protocolos e motivos de pedidos incompatíveis; pedidos válidos do mesmo lote continuam sincronizando."),
    75: ("G2 Beta 75 - Gerenciamento de usuários Mobile", "Criação, redefinição e desativação de contas móveis no PC via fila HTTPS."),
    76: ("G2 Beta 76 - PIN de 4 dígitos no Mobile", "Contas móveis no PC com PIN numérico a partir de quatro dígitos."),
    77: ("G2 Beta 77 - Atualizações rápidas", "Pacote incremental no canal Beta para baixar apenas os arquivos alterados."),
    78: ("G2 Beta 78 - Biblioteca unificada", "Produtos, imagens, planilhas e modelos reunidos em uma aba. Validação e exportação saem do menu lateral e permanecem no fluxo de trabalho."),
    79: ("G2 Beta 79 - Encartes fiéis aos originais", "Montar automaticamente recria Terça Verde, Quarta Café com Pão, Quinta Filé e Ofertas Especiais no padrão original: fundo, selo, fonte, cores, cidade e data. Corrige preço do clube no Slot Único e a leitura de unidade e colunas de preço da planilha."),
    80: ("G2 Beta 80 - Memória de layouts e banco de fotos", "Montar automaticamente ganha 12 campanhas com 82 layouts aprendidos dos PPTX originais. A planilha importada já recebe a foto conferida de mais de 400 produtos pelo nome. Fundos traz fundos, logos e personagens dos encartes para usar soltos."),
    81: ("G2 Beta 81 - Planilha real e modelo Grade", "Novo modelo Grade no Montar automaticamente, com destaque automático das melhores ofertas. A data e a cidade são lidas do título da planilha, a coluna 'codigos' é reconhecida e a foto escolhida para um produto continua valendo nas próximas planilhas."),
    82: ("G2 Beta 82 - Acervo completo de encartes", "Montar automaticamente chega a 39 campanhas: Economia, Limpeza, Fim de Semana, Churrasco, Açougue, Bebidas, Baby, Aniversário, Rodeio, Pescados, Páscoa, Ano Novo e outras, tiradas dos PPTX originais. O banco passa de 450 para mais de 1.000 produtos com foto conferida, ligados automaticamente à planilha importada."),
    83: ("G2 Beta 83 - Refino e velocidade", "Editor mais rápido ao clicar, mover e desfazer, principalmente em encartes com muitos produtos. Nomes pequenos dos encartes ficam maiores quando há espaço livre. Corrige nomes trocados em um layout do Ofertão Fim de Semana, sobras de texto antigo em seis layouts e a leitura de preços como 1,299.90 e 2,99 UN."),
    84: ("G2 Beta 84 - Encarte por categoria", "Nova opção Separar por categoria ao lado do Montar automaticamente: cesta básica e continuação, higiene, limpeza, bebidas e os demais setores, cada um nas suas páginas. Funciona em todas as campanhas, mostra a divisão na prévia e dá o nome do setor a cada página. A opção fica lembrada."),
    85: ("G2 Beta 85 - Foto sem cobrir preço", "Corrige a foto do produto cobrindo o preço ou o nome, nos cartões, no destaque, no modelo Grade e na faixa de vários itens. A foto usa o maior tamanho que deixa preço e nome livres. Encartes antigos são corrigidos ao abrir; foto movida à mão é mantida. Nos modelos aprendidos, produtos baixos não somem mais atrás do preço."),
    86: ("G2 Beta 86 - Layouts e slots prontos", "Novas abas Layouts e Slots com os modelos dos PPTX, todos com miniatura: 130 layouts prontos e 40 slots para montar à mão. Foto acompanha o mouse, o scroll aumenta a foto inteira e cada produto ocupa melhor o espaço livre. Encarte aparece inteiro e centralizado, miniaturas das páginas fiéis e sem os layouts vagos de 5 e 6 produtos."),
    87: ("G2 Beta 87 - Edição livre", "Corrige as fotos achatadas ou cortadas na tela. A foto enche o cartão e passa por trás do preço, como nos encartes originais. Edição manual no estilo do Canva: barra de ferramentas no item, guias de alinhamento, texto editado na página, corte pela lateral, laço de seleção, cópia com Alt, setas do teclado e imagem solta do computador."),
    88: ("G2 Beta 88 - Enunciados", "Planilha com vários enunciados: cada um sai com o seu fundo. Arrastar um produto para um slot ocupado move o produto, e o que estava ali volta para a lista. Favoritos valem só para a planilha em que foram marcados. A barra lateral direita saiu; nome e preço são editados no próprio item."),
    89: ("G2 Beta 89 - Trocar layout", "Botão Trocar layout na página: muda só a posição das ofertas e mantém fundo, logo, produtos e fotos. Enunciados e favoritos também funcionam quando a planilha foi aberta na tela de Cartazes."),
    90: ("G2 Beta 90 - Dois preços", "Produto com dois preços sai como nos originais: preço do Clube SR em destaque e uma plaquinha NA PROMOÇÃO com o outro preço, no cartão, no destaque e na barra de itens."),
    91: ("G2 Beta 91 - Conferência", "Conferência do encarte com a planilha antes de exportar, preços novos em encarte pronto sem perder layout nem fotos, e visual com mais cor, ícones novos e animações."),
    92: ("G2 Beta 92 - Páginas que se ajustam", "Setores com poucos produtos dividem a página com o mais parecido. Um produto pode ir de uma página para outra, e o layout das duas se ajusta sozinho."),
    93: ("G2 Beta 93 - Nomes da planilha e exportação leve", "O nome do produto sai igual ao da planilha. O PNG sai bem mais leve, com a mesma qualidade. Os parênteses do rodapé e o À LATA saem inteiros."),
    94: ("G2 Beta 94 - Exportar tudo de uma vez", "Exporte todas as páginas de uma vez em PNG ou JPG e escolha a qualidade. O SR Studio ganhou o mesmo visual do estúdio de encartes."),
    95: ("G2 Beta 95 - Encartes no celular", "Em Exportar, o botão Compartilhar com o app envia os encartes prontos para o celular. No app, eles aparecem em Encartes."),
    96: ("G2 Beta 96 - Mais estável e fotos na Biblioteca", "As fotos do estúdio de encartes aparecem em Biblioteca, Imagens, com busca, troca de foto e produtos sem foto. O SR Studio não trava mais ao abrir o estúdio, importar campanha e gerar PNG. O banco de imagens se recupera sozinho se o arquivo for danificado. O PDF de Atacado respeita a quantidade de cópias."),
    97: ("G2 Beta 97 - Planilha nova, vídeo e TV", "Importou a planilha corrigida? O encarte pronto continua e o estúdio mostra o que mudou, com produtos novos e retirados. Exportar agora gera vídeo animado e telas para a TV da loja. Escolha o destaque de cada página. Em Pedir, escreva ou fale o que mudar no encarte. A tela inicial mostra os encartes da semana."),
    98: ("G2 Beta 98 - Copiar estilo de uma foto", "Viu um encarte bonito? Em Layouts, Copiar estilo de uma foto tira as cores, o lugar das ofertas e o formato do preço de qualquer foto ou print, e monta o seu encarte com o logo do SR. Dá para ajustar tudo antes de salvar, e o estilo fica na lista de campanhas. Também foi corrigida a primeira mudança depois de abrir o estúdio, que às vezes demorava a aparecer na tela."),
    99: ("G2 Beta 99 - Painel de 3 TVs", "O encarte agora sai no formato do painel da loja, com as 3 TVs trabalhando juntas. Em Exportar, TV: Painel normal gera as imagens de 5760 x 1080, e Painel animado gera o vídeo em 4K em três estilos: Completo, Um por vez e Esteira. Funciona com todas as campanhas."),
    100: ("G2 Beta 100 - Aba TV com 21 animações", "Aba TV no estúdio de encartes: escolha o destaque de cada tela, quais ofertas tomam as 3 TVs, troque os lugares arrastando e veja a animação tocando antes de gerar o vídeo. São 21 estilos, com ritmo, abertura, frases, efeitos e cores para mudar."),
    101: ("G2 Beta 101 - Layouts para o painel da TV", "Na aba TV agora dá para escolher também o layout da tela: são 12, com os produtos soltos no fundo, uma oferta por TV, prateleira, faixas, tabela de preços e outros, sem o quadro branco. No destaque das 3 TVs a foto ocupa a TV inteira."),
    102: ("G2 Beta 102 - Aba TV mais leve", "A aba TV ficou muito mais leve: a tela responde na hora a cada escolha e a prévia toca sem engasgar, mesmo com muitos produtos. A gravação do vídeo agora pode ser cancelada. As teclas Delete e Ctrl+V não mexem mais no encarte escondido atrás da aba, e uma foto com problema não derruba mais a prévia."),
    103: ("Beta 1.03 - TV viva", "Seis efeitos novos na aba TV, cada um com seu botão de ligar e desligar: cenário vivo que combina com a campanha, produto que sai da tela em 3D, foto viva, duelo de ofertas, carrinho que atravessa as três TVs e assinatura com o logo da loja. O vídeo grava mais rápido e pode usar a placa de vídeo do computador."),
    104: ("Beta 1.04 - Editar foto", "Um editor de foto dentro do encarte: seleção inteligente com o pincel ou com a caixa, apagar sujeira e objetos completando o fundo, carimbo, borracha, restaurar, cortar, girar e ajustes de cor prontos para carne, verdura, bebida e pão. A foto original nunca é alterada e dá para guardar a editada para os próximos encartes."),
    105: ("Beta 1.05 - Editor completo", "O montador virou editor: efeitos em qualquer item (sombra, contorno, brilho, volume 3D, relevo e degradê) com a opção de valer para o encarte inteiro, texto em curva, 28 formas prontas, caneta para desenhar a sua e arquivos do Photoshop, que abrem e salvam com as camadas separadas."),
    106: ("Beta 1.06 - Níveis de acesso", "Cada pessoa entra com o seu nível: Operador, Divulgação, Encartes, Gestor ou Dono, com permissões que você ajusta por pessoa. Registro mostra quem fez o quê no PC e no celular. Pedir usuário ao abrir o PC é opcional."),
    107: ("Beta 1.07 - Encarte pelo celular", "Mande a planilha pelo celular e o PC da loja monta o encarte. Gestor aprova ou devolve com recado antes de aparecer para compartilhar. Foto do produto tirada no celular entra no banco sem o fundo."),
    108: ("Beta 1.08 - Preços na TV", "Na aba TV, todos os layouts mostram o preço do Clube, o preço da promoção e o limite por CPF, como o layout Cartões."),
    109: ("Beta 1.09 - Preços na TV mais bonitos", "Na TV, cada layout mostra o preço da promoção na plaquinha do encarte e o selo NO CLUBE SR e limite por CPF, na forma e nas cores do layout."),
    110: ("Beta 1.10 - Visual novo do SR Studio", "Menu lateral novo, com a cor de cada área. Abertura animada ao abrir o programa. Tela de atualização que mostra o andamento e o que tem de novo."),
    111: ("Beta 1.11 - Tela de login", "Tela de login toda vez que o SR Studio abre. O PC lembra só o último usuário e o PIN é digitado sempre. Sem internet, entra quem já entrou neste PC."),
    112: ("Beta 1.12 - Pesquisar foto no Google", "Produto sem foto: Pesquisar no Google e Colar imagem copiada. A tela de atualização nova é instalada sozinha. A tela de login abre sem piscar em branco."),
    113: ("Beta 1.13 - Notificações e modo noturno", "Notificações novas no visual do estúdio, com boas-vindas e sininho das recentes. Modo noturno sem partes brancas e sem piscar ao trocar de menu."),
    114: ("Beta 1.14 - Imprimir direto e conferência de preços", "Imprimir direto em Promoções e Atacado, com a configuração da impressora. Plaquinhas sem o .json ao lado. Conferência de preços e validade no Estúdio de Encartes. Mensagens mais simples."),
    115: ("Beta 1.15 - Impressora principal", "Em Configurações dá para escolher a impressora principal do botão Imprimir e abrir a configuração dela."),
    116: ("Beta 1.16 - Mais rápido", "Clique no Estúdio de Encartes responde na hora, modo noturno tão rápido quanto o claro e programa abre mais rápido. Correções na impressão e na recuperação de projeto."),
    117: ("Beta 1.17 - Estúdio mais leve", "Mover itens e trocar de página no Estúdio ficou mais rápido: a tela só refaz o que mudou."),
    118: ("Beta 1.18 - Personagem na capa", "Quarta Café com Pão de Natal. A página com personagem abre sempre o encarte, e trocar o layout não cobre mais o personagem."),
    119: ("Beta 1.19 - Natal de Ofertas", "Tema novo do Fim de Semana: Natal de Ofertas, com o Papai Noel na capa e outro na página de produto único."),
    120: ("Beta 1.20 - Cartaz Manual", "Cartaz manual com cinco modelos e prévia na hora. Central com o que resolver hoje e consulta de preço. Perfil no canto, limpar pedidos do celular, som nas notificações e o programa sempre maximizado."),
    121: ("Beta 1.21 - Capa certa", "Correção: a capa com personagem tem sempre a quantidade original de produtos, não importa quantos você marca como individuais."),
    122: ("Beta 1.22 - Estúdio simples e TV de comercial", "Exclua uma página ou todas, com Desfazer. Estúdio com menos botões, Ajuda passo a passo e troca de campanha por miniatura. TV: validade sempre legível, carrinho realista, 3 layouts e 4 estilos novos."),
    123: ("Beta 1.23 - Informação certa", "Validade inteira nos cartazes, aviso de produto sem preço, segundo preço na TV e troca da própria senha"),
    124: ("Beta 1.24 - Datas e cores", "Data grande em todos os temas, preços com cor que dá para ler, páginas sem vazio e TV certa com uma ou duas ofertas"),
    125: ("Beta 1.25 - Dia a dia", "Situação dos pedidos no celular, cópia de segurança por dia, Estúdio mais rápido e leitura segura de arquivos"),
    126: ("Beta 1.26 - Planilhas e custos", "Planilhas guardadas para usar de novo e aviso de oferta abaixo do custo"),
    127: ("Beta 1.27 - Programa mais leve", "Instalação bem menor, partes sem uso retiradas e tela do Estúdio dividida em arquivos menores"),
    128: ("Beta 1.28 - Hora da Gelada Natal", "Tema novo: Hora da Gelada de Natal, igual ao PPTX e com página pronta de 1 a 10 produtos. Preço com dois ou mais dígitos cabe inteiro na tampinha, e a etiqueta PROMOÇÃO não some mais atrás de foto larga."),
    129: ("Beta 1.29 - Açougue de Natal", "Tema novo: Ofertas do Açougue de Natal, igual ao PPTX, com o Papai Noel na capa e outro na página de produto único."),
    130: ("Beta 1.30 - Fundo automático", "Toda foto de produto importada perde o fundo sozinha: o programa reconhece o produto e tira o que está atrás dele, sem internet. Vale para o encarte, a biblioteca, a planilha e o celular, com o botão Devolver fundo para voltar atrás."),
    131: ("Beta 1.31 - Espaço liberado", "As cópias antigas do programa, de quase 1 GB cada, agora são apagadas sozinhas. O recorte do fundo ocupa menos disco e memória, entra em grupo no encarte e um Ctrl+Z desfaz tudo. Correções nos ajustes e nas trocas de oferta."),
    132: ("Beta 1.32 - Seu trabalho guardado", "Preço mudado enquanto os cartazes são preparados não sai mais com o valor antigo no papel. O encarte montado não se perde mais: dá para reabrir um salvo, voltar ao anterior e continuar o que ficou sem salvar. Mudar o preço de uma oferta com Clube não troca mais o preço normal pelo do Clube, e a cor, a foto e o texto mudados à mão ficam. As telas cabem em notebook, a tabela de cartazes anda com Tab e setas, e o programa ocupa menos espaço no computador."),
    133: ("Beta 1.33 - Quinta Filé de Natal", "Tema novo Quinta Filé · Natal, com capa do Papai Noel, página de vários produtos e página de um produto. Planilha com Quinta e Natal no nome já abre nele."),
    134: ("Beta 1.34 - Exportar corrigido", "Exportar todas as páginas em JPG ou PNG volta a abrir a janela para escolher a pasta. A promoção que termina hoje não aparece mais como vencida, e a validade com horário, como 24/12 até 23h, é lida certo."),
    135: ("Beta 1.35 - Válidas somente dia", "Promoção de um dia só sai com Válidas somente dia em cima da data, e a de vários dias com Válidas de. O programa percebe sozinho pela data, em todos os temas que trazem a frase."),
    136: ("Beta 1.36 - Hortifruti de Natal", "Tema novo Ofertas do Hortifruti · Natal, com capa do Papai Noel, página de vários produtos e página de um produto. Planilha com Hortifruti e Natal no nome já abre nele."),
    137: ("Beta 1.37 - Escolher o encarte", "Escolha do encarte por tipo, com miniatura: Terça Verde, Limpeza, Economia e outros, cada um com os modelos novos, antigos e de datas festivas juntos. A janela Montar encarte ficou mais limpa, com um cartão para cada enunciado da planilha."),
    138: ("Beta 1.38 - Réveillon e Ano Novo", "Encarte novo Réveillon de Ofertas, e sete temas com o logo do SR dourado para a semana do Ano Novo: Terça Verde, Quarta Café, Quinta Filé, Fim de Semana, Limpeza, Economia e Churrasco. Planilha com Réveillon ou Ano Novo no nome já abre no encarte certo."),
    139: ("Beta 1.39 - Planilha no encarte certo", "A planilha abre no encarte do nome dela: Fim de Semana, Churrasco, Açougue, Limpeza, Cerveja, Quartou, Quintou e Sextou. A frase da validade ganhou sombra e dá para ler em fundo claro. Novo aviso quando o preço parece digitado errado."),
    140: ("Beta 1.40 - Estúdio em peças", "Arrumação por dentro: a tela do Estúdio de Encartes foi dividida em 14 arquivos menores, para as próximas melhorias saírem mais rápidas e seguras. Nada muda no visual nem no jeito de usar."),
    141: ("Beta 1.41 - Mais fotos de produtos", "150 fotos novas de produtos no banco, tiradas dos encartes do Canva e conferidas uma a uma: bebidas, limpeza, higiene, mercearia, congelados e material escolar."),
    142: ("Beta 1.42 - Volta às Aulas", "Encarte novo Volta às Aulas, nas versões laranja e verde, copiado do Canva da loja. Planilha com Volta às Aulas ou Material Escolar no nome já abre nele."),
    143: ("Beta 1.43 - Tutorial do primeiro acesso", "Mini tutorial no primeiro acesso: depois da pergunta da senha, o SR Studio mostra cada aba do menu, uma por vez. Dá para pular e ver de novo clicando no seu nome."),
    144: ("Beta 1.44 - Tutorial do Estúdio", "Tutorial do Estúdio de Encartes no primeiro acesso: como gerar o encarte, separar por categoria, ajustar, conferir e exportar, e o que faz cada aba. Para ver de novo: Ajuda, Ver o tutorial."),
    200: ("Beta 2.0 - Montador de promoção e a loja toda pelo CISS", "Montador de promoção: cole os nomes, bipe ou mande a foto do caderno; o SR Studio acha os produtos no CISS, com custo, venda e a última promoção do sistema e do Clube. Imprima a folha para pôr os preços e o que estiver errado aparece na hora. Em Promoções, Conferir no CISS compara cada cartaz com a oferta cadastrada e com o Clube. Em Verduras, Loja toda mostra o que mudou de preço em cada setor. Resultados diz o que vendeu mais e o que só deu desconto. No Estúdio, o vídeo do painel vai direto para as TVs do meio, com data para sair. A Central ganhou o resumo da manhã. Pelo celular, na Beta 14 do aplicativo, dá para bipar, fotografar, pôr preço e aprovar. O SR Studio não muda nada no CISS nem no Clube."),
    201: ("Beta 2.01 - A planilha da loja no Montador", "O Montador salva a planilha igual à da loja, com as cores, as colunas e o último preço do sistema e do Clube. Na Segunda da Limpeza, cada parte tem a sua caixa: Limpeza, Economia e Cervejas; o mesmo vale para Carnes e Verduras, Quinta Filé e Fim de Semana. Usar as da última traz as cervejas com promoção, Clube e limite já preenchidos, com custo e venda de agora. Salvar planilha grava direto no computador, com ou sem preço; saiu o botão de imprimir a lista. A lista que chega do celular aparece na Central 5.0 e no Montador vazio. A Central não trava mais com avisos compridos. No celular, a Beta 15 do aplicativo separa os produtos por parte e também repete as cervejas."),
    202: ("Beta 2.02 - Promoções da Scanntech", "Aba nova Scanntech: mostra as promoções que a loja aceitou no Clube de Promoções, com preço por unidade, limite e validade. Marque as que quer e imprima o cartaz na hora. No Montador, a Segunda da Limpeza e o Fim de Semana ganharam a escolha das aceitas, que saem na parte SCAN da planilha. O programa avisa quando a promoção está repetida, vale só com cartão, não está mais barata que o preço da loja ou termina antes da sua. Você entra com o seu usuário da Scanntech; a senha fica só na memória até fechar o programa. O SR Studio só consulta: não aceita nem rejeita nada no site."),
    203: ("Beta 2.03 - Mandar para o Clube SR", "No Cartaz manual, ao marcar PRODUTO PRÓXIMO À VALIDADE, aparece o botão Mandar para o Clube SR. Uma janela mostra foto, códigos, preço normal, preço Clube, limite e datas antes de mandar. Vai só para a loja de Santa Juliana, com a validade do cartaz. Na primeira vez o SR Studio cria um cadastro novo; depois atualiza sempre o mesmo. Dos cadastros antigos ele aproveita a foto e os códigos de barras da família, sem mexer neles. Sem foto no Clube, você escolhe uma. Depois de mandar, o programa abre o cadastro e confere; se o preço ou a loja ficarem diferentes, tira do ar. Na aba Scanntech, clicar em uma promoção de caixa ou de leve e pague não dá mais erro."),
    204: ("Beta 2.04 - Envio para o Clube SR corrigido", "Mandar para o Clube SR: corrige o aviso Não achei o campo preco unitario. O envio agora segue o formulário de verdade do site e foi conferido com ele. A foto dos cadastros antigos vem no tamanho original quando o site tem. Se o Clube recusar um cadastro, o motivo aparece na tela e a resposta do site fica guardada em logs, só neste computador."),
    205: ("Beta 2.05 - Correções do Clube e do Montador", "Mandar para o Clube SR: quando o site desvia a consulta para outra página, o programa tenta de novo e, se precisar, pede para entrar, em vez de dizer que o cadastro não existe. Montador: um texto que a busca do CISS não aceita não dá mais erro; o programa tenta só com as palavras e avisa quando não acha."),
    206: ("Beta 2.06 - Código do produto no Cartaz manual", "Cartaz manual: um campo em cima do nome para bipar ou digitar o código. O nome, a unidade e o preço vêm do sistema: o da promoção que vale hoje, com a data dela, ou o de venda. Busca por código: agora acha também os códigos de balança com um ou dois números, como o 86 da asa de frango, e os outros códigos de barras do mesmo produto, no Montador, nas Verduras e no celular."),
    222: ("Beta 2.22 - Um encarte por enunciado pelo celular", "Pelo celular, dá para escolher um encarte para cada enunciado da planilha, e os produtos sem foto voltam com nome para você mandar a foto. O SR Studio não abre mais nenhuma busca escondida do Windows quando inicia, o que ajudava o antivírus a desconfiar. No Estúdio, a foto ou a logo escolhida do computador ganha uma cópia guardada: se o arquivo for apagado depois, o encarte continua exportando. E se o antivírus tirar o programa do lugar, o aviso explica o que houve."),
    221: ("Beta 2.21 - Encarte completo pelo celular", "Com o computador ligado, o celular manda a planilha e recebe o encarte pronto. No aplicativo você escolhe o estilo, os produtos individuais, o destaque e se quer dividir por categoria; o SR Studio monta tudo sozinho e devolve no celular. Produto sem preço de promoção fica de fora e o aviso diz qual. Precisa do aplicativo Mobile 2.0 Beta 16."),
    220: ("Beta 2.20 - Identificação do programa", "Correção para o aviso do antivírus do Windows: o SR Studio e o Estúdio agora levam nome, empresa e versão dentro do programa. Antes de publicar, o pacote inteiro passa pelo antivírus do Windows atualizado, e se ele acusar algo a versão não sai. Nada muda nas telas."),
    219: ("Beta 2.19 - Códigos que faltavam no Montador", "No Montador, o código de barras secundário do produto também é reconhecido sozinho. Quando um código não entra, a própria linha diz o motivo: não está no CISS, está inativo ou sem preço, ou tem mais de um produto com o mesmo código. A janela de escolher já abre procurando."),
    218: ("Beta 2.18 - Montador procura os produtos sozinho", "No Montador, os produtos que chegam do celular ou do leitor só com o código agora são procurados no CISS sozinhos ao abrir a lista. Se o computador ainda não entrou no CISS, a tela avisa, e Atualizar do CISS pede o acesso e procura todos de uma vez. Preços e limites já escritos ficam, e só sobra para escolher o que o CISS não achou ou o que deixa dúvida."),
    217: ("Beta 2.17 - Cores do encarte e Ano Novo de Ofertas", "No Estúdio, em Fundos, a parte Cores e logo muda a cor das ofertas, da barra da cidade e da barra da data, todas juntas ou uma por vez, e troca a logo da promoção no mesmo lugar, por uma do programa ou do computador. A letra escurece ou clareia sozinha para continuar legível, e Cor original volta tudo. Encarte novo: Ano Novo de Ofertas, com logo dourada, em Datas e festas."),
    216: ("Beta 2.16 - Revisão geral do programa", "Revisão geral. O Montador agora manda a lista direto para o Clube, com os sabores e a data de cada produto. As fotos trocadas no Estúdio e na Biblioteca valem nos dois. A Central se atualiza sozinha. No Clube, o programa confere unidade e limite depois de salvar e para se o site gravar errado. No Atacado, imprimir usa sempre a quantidade da tela. No Estúdio, voltaram os botões Bloquear e Esconder das camadas e a página não fica mais presa em Ajustar espaços. Tudo mais leve: configurações, cartazes, salvamento automático e fotos."),
    215: ("Beta 2.15 - KG ou UN no nome do Clube", "Trava no envio para o Clube: carne, verdura, padaria e tudo o que é vendido por quilo só vão com KG ou UN no fim do nome, como PICANHA KG. O programa coloca sozinho, conforme o CISS diz que o produto é vendido, e troca se a unidade mudar. Vale na aba Mandar para o Clube e no Cartaz manual."),
    214: ("Beta 2.14 - Ofertas do Hortifruti dourado", "Encarte novo no Estúdio: Ofertas do Hortifruti com a logo dourada de fim de ano. Tem os mesmos estilos do normal, para qualquer quantidade de produtos, com o de um produto só. Fica em Terça Verde, com a etiqueta Ano Novo, e é escolhido sozinho quando a planilha se chama Ofertas do Hortifruti Ano Novo ou Réveillon."),
    213: ("Beta 2.13 - Clube com categoria, foto e limite certos", "Na aba Mandar para o Clube: a categoria do aplicativo é escolhida sozinha pelo produto, e se você trocar o programa lembra. Quando o Clube não tem a foto, ele busca no banco de imagens; se só achar parecida, mostra para você escolher. O botão Escolher foto abre o banco de fotos, com busca, foto do computador e foto copiada do Google. O limite em caixas da planilha vira unidades: 6 CX de 12 são 72. Quando o nome não diz o tamanho da caixa, vale o limite que o Clube já usava, com um aviso. O mesmo vale para o Clube no Cartaz manual."),
    212: ("Beta 2.12 - Lista inteira para o Clube SR", "Aba nova: Mandar para o Clube. Cole a lista de produtos ou abra a planilha da promoção e mande tudo de uma vez para o aplicativo, com data e hora para começar e terminar. Os códigos de barras vêm do CISS: todos os da mesma cadeia de preço entram juntos no mesmo cadastro. Os cadastros antigos do Clube só são consultados, para a foto, o nome e para avisar se algum código ficou de fora. O programa manda um por um, confere cada um no site e mostra o que faltou arrumar. Só na loja de Santa Juliana, e nada sai sem você apertar o botão."),
    211: ("Beta 2.11 - Hora da Gelada dourada", "Encarte novo no Estúdio: Hora da Gelada do Ano Novo, com a logo dourada. Tem os estilos de espaço da versão de Natal, de 1 a 10 produtos, com o de um produto só, e o preço da promoção ao lado da tampinha. Fica em Bebidas, com a etiqueta Ano Novo, e é escolhido sozinho quando o nome da planilha tem gelada e ano novo ou réveillon."),
    210: ("Beta 2.10 - Cartaz sai mesmo sem o PowerPoint", "Quando o PowerPoint abre o modelo mas não deixa escrever nele, os cartazes não ficam mais em ERRO: o próprio SR Studio desenha no lugar, com o mesmo modelo, preço, data e limite, e eles podem ser impressos. Vale para Promoções, Atacado e os pedidos do celular. Um aviso conta quantos foram desenhados, e o PowerPoint é tentado de novo na próxima vez que o programa abrir."),
    209: ("Beta 2.09 - Fim do travamento de vez", "Achado e corrigido um travamento de vez, daqueles em que o SR Studio para de responder e só resta fechar: ele podia acontecer a qualquer hora, ao trocar de aba, quando uma tarefa trabalhava em segundo plano. Também foi corrigido o programa travar ou fechar sozinho quando a tela mudava com o menu do botão direito aberto. Os recados da busca no Montador não apagam mais um aviso mais novo. Nenhuma tela mudou."),
    208: ("Beta 2.08 - Mais firme e sem travar", "Noite inteira tentando quebrar o SR Studio, e o que quebrou foi corrigido. Atacado com muitos produtos abre na hora: antes a tela podia parar por vários segundos. Buscar e filtrar com muitos produtos marcados também não para mais. O programa não fica mais pesado depois de horas aberto. Se um arquivo estragar em uma queda de luz, o SR Studio abre do mesmo jeito e volta a última cópia boa, também no Estúdio de Encartes; dos produtos e custos, ele guarda uma cópia por dia. Uma lista estragada não derruba mais a Central nem o Montador. Texto colado do Excel com quebra de linha entra no Cartaz manual. Um celular com sinal ruim não segura os outros. Nenhuma tela mudou de lugar."),
    207: ("Beta 2.07 - Colar a lista das verduras", "Verduras: página nova Colar lista. Cole a mensagem com as plaquinhas que estão faltando, do jeito que ela chega no celular. O programa acha cada verdura, traz o preço de agora do CISS e deixa pronto para imprimir; você só escolhe quantas de cada. Quando o nome serve para mais de um produto, como tomate, ele pergunta uma vez e lembra. O que já saiu no papel fica marcado para não imprimir de novo."),
    153: ("Beta 1.53 - Verduras e custos direto do CISS", "Verduras e o custo das ofertas agora vêm direto do CISS, sem gerar PDF. Clique em Atualizar do CISS, na aba Verduras ou em Biblioteca, Planilhas, e entre com o seu usuário das Ferramentas SR: vale até as 4h da manhã e a senha não fica guardada. O SR Studio só consulta, não muda nada no CISS. Em Falta alguma?, a busca procura na loja toda. O aviso de oferta abaixo do custo agora reconhece o código de barras da planilha. Sem rede, ficam os últimos preços com data e hora, e o PDF 208 continua valendo. O Atacado não mudou."),
    152: ("Beta 1.52 - Imprimir em A4 ou A5", "Em Promoções e no Cartaz manual, o botão Imprimir agora mostra as folhas A4 e A5 na tela. Clique na folha, confira e confirme. A A4 sai da bandeja normal e a A5 da bandeja multi. Se o programa não reconhecer a bandeja da sua impressora, ele pergunta uma vez e lembra. No Atacado e nas Verduras, o Imprimir continua como era. O Cartaz manual ficou mais leve em tela pequena, e saiu um aviso de erro que o vídeo do encarte deixava no registro."),
    151: ("Beta 1.51 - Verduras sem as frutas picadas", "As frutas picadas, que no CISS começam com V FRUT, não aparecem mais na aba Verduras. Se um dia precisar de alguma, ela está em Falta alguma?."),
    150: ("Beta 1.50 - A lista de verduras da loja", "A aba Verduras agora reconhece os produtos do hortifruti da loja, os que têm V na frente no CISS, já com o nome certo para o cartaz e com quilo ou cada. Onde o relatório não deixa claro se é por quilo ou por unidade, aparece um ponto de interrogação e o programa pergunta uma vez antes de imprimir. O relatório que você já importou continua valendo. O cartaz usa a fonte Algerian, a mesma do arquivo original, e o programa avisa se ela faltar no computador."),
    149: ("Beta 1.49 - Mais de um PC na loja", "Agora dá para entrar em outros computadores. No PC principal, clique no seu nome, Contas e acesso, PCs da loja, Copiar código. No outro PC, cole o código e entre com a conta de um Dono; depois disso todas as contas entram nele. Os pedidos do celular continuam chegando só no PC principal, e dá para trocar qual é o principal ou remover um PC. A tela de entrada avisa quando o código colado é o do celular."),
    148: ("Beta 1.48 - Cartazes de verduras pelo relatório 208", "Aba nova Verduras: importe o relatório 208 do CISS e as verduras aparecem sozinhas, com o que mudou de preço já marcado, duas em cada folha. O programa lembra os nomes que você corrigir e o que já virou cartaz. No Cartaz manual, o modelo novo Meio a meio aceita um produto em cima e outro embaixo, e mostra as verduras do relatório para escolher quais imprimir."),
    147: ("Beta 1.47 - CADA no lugar de UN e produto próximo à validade", "Nos encartes, na TV e nos slots a unidade sai escrita CADA em vez de UN, com tamanho e lugar ajustados em cada etiqueta. KG, À LATA e as outras continuam iguais. No Cartaz manual, opção de sair com a faixa PRODUTO PRÓXIMO À VALIDADE, e uma data para a frente sai como VÁLIDO ATÉ."),
    146: ("Beta 1.46 - Ofertas do Hortifruti", "Encarte Ofertas do Hortifruti (o normal, sem Natal), com o fundo e o título do original e páginas para qualquer quantidade de produtos."),
    145: ("Beta 1.45 - Encartes que faltavam do Canva", "Nove encartes do Canva que faltavam: Bateu a Fome Aí da lanchonete, com espaço para escrever os sabores no banner de um produto, Dia do Consumidor, Black Friday, Dia dos Pais, Natal de Ofertas claro, Ofertas Especiais de Natal, Show de Ofertas, Ofertas do Açougue na tábua e Oferta Especial na placa de madeira."),
}


def version_name(beta: int) -> str:
    """Como a versão aparece para as pessoas: 103 é a Beta 1.03."""
    return f"Beta {beta // 100}.{beta % 100:02d}" if beta > 102 else f"G2 Beta {beta}"


REQUIRED = {
    "SR Studio 5.exe",
    "Graphics2Host/SRGraphicsEngine2Host.exe",
    "Graphics2Host/_internal/srstudio/graphics2/qml/GraphicsEditor.qml",
    "Graphics2Host/_internal/srstudio/graphics2/qml/SceneImage.qml",
    "Graphics2Host/_internal/srstudio/assets/campaigns/catalog.json",
}


MANIFEST_READABLE_BYTES = 300_000
MANIFEST_MAX_BYTES = 950_000


def sha256_file(path: Path) -> str:
    result = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


PREVIOUS = {200: 153}  # a Beta 2.0 veio logo depois da 1.53


def before_of(beta: int) -> int:
    """A versão que tem de estar no canal antes desta."""
    return PREVIOUS.get(beta, beta - 1)


def safe_member(path: str) -> str:
    """Reject zip-slip, symlinks are rejected separately via mode bits."""
    value = path.replace("\\", "/")
    bits = PurePosixPath(value).parts
    if not value or value.startswith("/") or "\x00" in value or ":" in value or ".." in bits or "." in bits or "//" in value:
        raise ValueError(f"Unsafe release path: {path!r}")
    return value


def prepare(source: Path, target: Path, existing_manifest: Path, result_manifest: Path, *, beta: int = 68) -> dict:
    label, notes = RELEASES[beta]
    version = f"5.0.0-hybrid.g2beta.{beta}"
    tag = f"g2-beta-{beta}"
    asset = f"SR_STUDIO_G2_BETA_{beta}_LAUNCHER_BUNDLE.zip"
    url = f"https://github.com/{REPO}/releases/download/{tag}/{asset}"
    base = json.loads(existing_manifest.read_text(encoding="utf-8-sig"))
    if base.get("channel") != "beta" or base.get("version") != f"5.0.0-hybrid.g2beta.{before_of(beta)}":
        raise ValueError(f"Beta channel must currently point to Beta{before_of(beta)}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(source, "r") as previous, ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=3, allowZip64=True) as out:
        members = {safe_member(x.filename): x for x in previous.infolist() if not x.is_dir()}
        if not REQUIRED.issubset(members):
            raise ValueError(f"Required program files absent: {sorted(REQUIRED - set(members))}")
        if len(members) != sum(not x.is_dir() for x in previous.infolist()):
            raise ValueError("Duplicate archive names")
        # The built-in promotion gallery must truly be present in the Windows
        # launcher payload. Reject a build with missing/corrupt logos or thumbs.
        base_path = "Graphics2Host/_internal/srstudio/assets/campaigns/"
        catalog = json.loads(previous.read(base_path + "catalog.json"))
        if catalog.get("format") != "SRSTUDIO_BUILTIN_CAMPAIGN_ART_1":
            raise ValueError("Built-in artwork catalog missing or incompatible")
        assets = catalog.get("assets", [])
        if (len(assets) != 12 or
                sum(a.get("kind") == "background" for a in assets) != 4 or
                sum(a.get("kind") == "seal" for a in assets) != 8):
            raise ValueError("The release must ship 4 backgrounds and 8 promotional logos")
        for item in assets:
            for path_key, size_key, hash_key in (
                ("path", "size", "sha256"),
                ("thumbnail", "thumbnail_size", "thumbnail_sha256")):
                relative = safe_member(str(item[path_key]))
                full = base_path + relative
                if full not in members:
                    raise ValueError(f"Missing built-in campaign image: {full}")
                image = previous.read(full)
                if len(image) != item[size_key] or sha256(image).hexdigest() != item[hash_key]:
                    raise ValueError(f"Corrupt built-in campaign image: {full}")
        for name, member in members.items():
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"Archive symlink not supported: {name}")
            with previous.open(member) as file_in, out.open("files/SRStudio5/" + name, "w", force_zip64=True) as file_out:
                shutil.copyfileobj(file_in, file_out, length=4 * 1024 * 1024)
        out.writestr("files/VERSAO.txt", f"{version_name(beta).upper()}\n")
        out.writestr("files/version.json", json.dumps({
            "version": version,
            "release": tag,
            "source_commit": SOURCE_COMMIT,
            "entrypoint": "SRStudio5/SR Studio 5.exe",
        }, ensure_ascii=False, indent=2) + "\n")
    with ZipFile(target, "r") as generated:
        actual = set(generated.namelist())
        if not all("files/SRStudio5/" + name in actual for name in REQUIRED):
            raise AssertionError("Launcher ZIP structure verification failed")
        if "files/version.json" not in actual or generated.testzip() is not None:
            raise AssertionError("Launcher ZIP content verification failed")
    return write_manifest(target, base, result_manifest, beta=beta, source_commit=SOURCE_COMMIT)


def write_manifest(target: Path, base: dict, result_manifest: Path, *, beta: int, source_commit: str) -> dict:
    """Manifest for a finished launcher bundle, new or already published."""
    label, notes = RELEASES[beta]
    version, tag = f"5.0.0-hybrid.g2beta.{beta}", f"g2-beta-{beta}"
    asset = f"SR_STUDIO_G2_BETA_{beta}_LAUNCHER_BUNDLE.zip"
    url = f"https://github.com/{REPO}/releases/download/{tag}/{asset}"
    size = target.stat().st_size
    digest = sha256_file(target)
    manifest = {
        "format": "SRSTUDIO_HYBRID_BUNDLE_1",
        "product": "SR Studio",
        "channel": "beta",
        "version": version,
        "product_version": "5.0.0",
        "release_label": label,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "min_launcher": base.get("min_launcher", "4.0.1-hybrid.base2.6"),
        "min_launcher_version": base.get("min_launcher_version", "4.0.1-hybrid.base2.6"),
        "bundle": {"url": url, "sha256": digest, "size": size, "member_prefix": "files/"},
        "url": url,
        "bundle_url": url,
        "sha256": digest,
        "size": size,
        "member_prefix": "files/",
        "previous_version": base["version"],
        "entrypoint": "SRStudio5/SR Studio 5.exe",
        "graphics2_test": True,
        "graphics2_primary": True,
        "launcher_path_safe": True,
        "source_commit": source_commit,
        "public_asset_verified": True,
        "tag": tag,
        "asset": asset,
        "notes": notes,
    }
    result_manifest.parent.mkdir(parents=True, exist_ok=True)
    result_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared launcher bundle: {size} bytes, sha256={digest}")
    return manifest


def _bundle_members(archive: ZipFile) -> dict[str, tuple[object, str]]:
    members = {}
    for item in archive.infolist():
        if item.is_dir():
            continue
        name = safe_member(item.filename)
        if not name.startswith("files/") or name == "files/" or name[6:] in members:
            raise ValueError(f"Invalid or duplicate bundle member: {name}")
        if (item.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError(f"Archive symlink not supported: {name}")
        digest = sha256()
        with archive.open(item) as source:
            for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
        members[name[6:]] = (item, digest.hexdigest())
    return members


def _known_steps(before: dict) -> list[dict]:
    """O que mudou em cada uma das últimas versões, até a que está publicada. Sem buracos, ou nada."""
    steps = (before.get("delta") or {}).get("steps")
    if not steps and STEPS_SEED.is_file():
        steps = json.loads(STEPS_SEED.read_text(encoding="utf-8"))
        steps = steps[:next((i + 1 for i, step in enumerate(steps) if step["to"] == before["version"]), 0)]
    steps = list(steps or [])
    linked = all(left["to"] == right["from"] for left, right in zip(steps, steps[1:]))
    if not steps or not linked or steps[-1]["to"] != before["version"]:
        return []
    return steps


def _delta_plan(before: dict, after: dict, old: dict, new: dict) -> tuple[list[dict], list[str], list[str]]:
    """Etapas, arquivos enviados e arquivos apagados do pacote de atualização.

    O pacote leva tudo o que mudou desde a versão mais antiga da lista. Um arquivo que já está igual no
    PC é só gravado de novo, então o mesmo pacote serve para quem está em qualquer uma dessas versões.
    """
    changed = sorted(path for path, (_, digest) in new.items() if path not in old or digest != old[path][1])
    if not changed:
        raise ValueError("Delta has no changed files")
    step = {"from": before["version"], "to": after["version"], "changed": changed, "removed": sorted(set(old) - set(new))}
    steps = [*_known_steps(before), step][-DELTA_VERSIONS:]

    def touched(rows: list[dict]) -> set[str]:
        return {path for row in rows for path in (*row["changed"], *row["removed"])}

    def weight(paths: set[str]) -> int:
        return sum(new[path][0].compress_size for path in paths if path in new)

    # Uma versão antiga com muita coisa sai da lista para não pesar em toda atualização.
    limit = max(DELTA_LIGHT_BYTES, int(weight(touched([step])) * 1.25))
    while len(steps) > 1 and weight(touched(steps)) > limit:
        steps.pop(0)
    paths = touched(steps)
    # No Windows, vcruntime140.dll e VCRUNTIME140.dll são o mesmo arquivo: trocar só as maiúsculas não é apagar.
    kept = {path.casefold() for path in new}
    gone = {path.casefold(): path for path in sorted(paths - set(new)) if path.casefold() not in kept}
    return steps, sorted(paths & set(new)), sorted(gone.values())


def prepare_delta(previous_bundle: Path, current_bundle: Path, previous_manifest: Path,
                  current_manifest: Path, delta_path: Path, *, max_ratio: float = 0.8) -> dict:
    """Add a verified file delta to a Beta manifest, keeping its full bundle fallback."""
    before = json.loads(previous_manifest.read_text(encoding="utf-8-sig"))
    after = json.loads(current_manifest.read_text(encoding="utf-8-sig"))
    if before.get("channel") != "beta" or after.get("channel") != "beta":
        raise ValueError("Delta requires Beta manifests")
    if before.get("version") != after.get("previous_version"):
        raise ValueError("Delta base version differs")
    for bundle, manifest in ((previous_bundle, before), (current_bundle, after)):
        expected = manifest["bundle"]
        if bundle.stat().st_size != expected["size"] or sha256_file(bundle) != expected["sha256"]:
            raise ValueError("Bundle hash or size differs from manifest")
    with ZipFile(previous_bundle) as previous, ZipFile(current_bundle) as current:
        old = _bundle_members(previous)
        new = _bundle_members(current)
        steps, changes, removed = _delta_plan(before, after, old, new)
        delta_path.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(delta_path, "w", compression=ZIP_DEFLATED, compresslevel=3, allowZip64=True) as out:
            for path in changes:
                with current.open(new[path][0]) as source, out.open("files/" + path, "w", force_zip64=True) as target:
                    shutil.copyfileobj(source, target, length=4 * 1024 * 1024)
    return _write_delta(before, after, new, steps, changes, removed, current_manifest, delta_path, max_ratio)


def manifest_text(manifest: dict) -> str:
    """O programa baixa este arquivo a cada abertura, e o GitHub só o devolve inteiro até 1 MB."""
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if len(text.encode("utf-8")) > MANIFEST_READABLE_BYTES:  # a 1.27 lista milhares de arquivos que saem do PC
        text = json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(text.encode("utf-8")) > MANIFEST_MAX_BYTES:
        raise ValueError("Manifest too large for the update channel")
    return text


def _write_delta(before, after, new, steps, changes, removed, current_manifest, delta_path, max_ratio) -> dict:
    size = delta_path.stat().st_size
    if size >= after["bundle"]["size"] * max_ratio:
        delta_path.unlink()
        raise ValueError(f"Delta too large ({size} bytes); optimize the build before publishing")
    tag = after["tag"]
    url = f"https://github.com/{REPO}/releases/download/{tag}/{delta_path.name}"
    after["delta"] = {
        "from_version": before["version"], "target_version": after["version"],
        # Atualizador base2.6.1 ou mais novo: quem pulou versões também usa este pacote.
        "from_versions": [step["from"] for step in reversed(steps)],
        "url": url, "size": size, "sha256": sha256_file(delta_path),
        "files": [{"path": path, "size": new[path][0].file_size, "sha256": new[path][1]}
                  for path in changes],
        "delete": removed,
        "steps": steps,
    }
    current_manifest.write_text(manifest_text(after), encoding="utf-8")
    print(f"Prepared Beta delta: {size} bytes, {len(changes)} changed files, {len(removed)} removed, from {len(steps)} versions")
    return after


def manifest_from_published(previous_bundle: Path, current_bundle: Path, delta: Path, existing_manifest: Path,
                            result_manifest: Path, *, beta: int, max_ratio: float = 0.8) -> dict:
    """Rebuild the manifest of a published release, byte-checking every file.

    Used when the assets were uploaded but the channel was not activated.
    """
    before = json.loads(existing_manifest.read_text(encoding="utf-8-sig"))
    if before.get("channel") != "beta" or before.get("version") != f"5.0.0-hybrid.g2beta.{before_of(beta)}":
        raise ValueError(f"Beta channel must currently point to Beta{before_of(beta)}")
    if (previous_bundle.stat().st_size != before["bundle"]["size"]
            or sha256_file(previous_bundle) != before["bundle"]["sha256"]):
        raise ValueError("Previous bundle differs from the active manifest")
    with ZipFile(current_bundle) as archive:
        identity = json.loads(archive.read("files/version.json"))
    if identity["version"] != f"5.0.0-hybrid.g2beta.{beta}" or not identity["source_commit"]:
        raise ValueError("Published bundle identity differs")
    after = write_manifest(current_bundle, before, result_manifest, beta=beta, source_commit=identity["source_commit"])
    with ZipFile(previous_bundle) as previous, ZipFile(current_bundle) as current, ZipFile(delta) as patch:
        old, new, sent = _bundle_members(previous), _bundle_members(current), _bundle_members(patch)
    steps, changes, removed = _delta_plan(before, after, old, new)
    if {path: digest for path, (_, digest) in sent.items()} != {path: new[path][1] for path in changes}:
        raise ValueError("Published delta differs from the bundles")
    return _write_delta(before, after, new, steps, changes, removed, result_manifest, delta, max_ratio)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--beta", type=int, choices=sorted(RELEASES), default=68)
    p.add_argument("--input", type=Path)
    p.add_argument("--from-published", action="store_true",
                   help="use the already published bundle and delta instead of building new ones")
    p.add_argument("--bundle-output", type=Path, required=True)
    p.add_argument("--existing-manifest", type=Path, required=True)
    p.add_argument("--manifest-output", type=Path, required=True)
    p.add_argument("--delta-base", type=Path)
    p.add_argument("--delta-output", type=Path)
    args = p.parse_args()
    if args.from_published:
        if not args.delta_base or not args.delta_output:
            p.error("--from-published requires --delta-base and --delta-output")
        manifest_from_published(args.delta_base, args.bundle_output, args.delta_output, args.existing_manifest,
                                args.manifest_output, beta=args.beta)
        return 0
    if not args.input:
        p.error("--input is required")
    prepare(args.input, args.bundle_output, args.existing_manifest, args.manifest_output, beta=args.beta)
    if args.delta_base or args.delta_output:
        if not args.delta_base or not args.delta_output:
            p.error("--delta-base and --delta-output must be used together")
        prepare_delta(args.delta_base, args.bundle_output, args.existing_manifest,
                      args.manifest_output, args.delta_output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
