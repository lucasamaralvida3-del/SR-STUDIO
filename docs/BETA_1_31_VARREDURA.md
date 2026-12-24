# Beta 1.31 - Espaço liberado

## Versões antigas do programa

Ao atualizar pelo pacote completo, o Launcher copia a versão instalada para `%LOCALAPPDATA%/SRStudio/Backups/bundle_<data>`
antes de trocar os arquivos, e nunca apagava essas cópias (perto de 1 GB cada). `updater/old_versions.py` limpa um minuto
depois que o programa abre:

- fica só a cópia mais nova, por 7 dias;
- sobras de atualização interrompida em `Staging` também saem;
- pastas mexidas nas últimas 6 horas não são tocadas, porque uma atualização pode estar em andamento;
- só entram pastas com o nome que o Launcher dá, e atalhos para outros lugares não são seguidos.

Configurações mostra quanto ocupam e tem o botão Limpar. O Launcher, que a Estável também usa, não mudou.

## Recorte do fundo

- As fotos da planilha entram no encarte em grupos de seis, e todas são um passo só do Ctrl+Z.
- O lote do banco de imagens entra na hora; o fundo sai depois.
- O arquivo recortado não guarda mais o fundo escondido, e a biblioteca não gera uma segunda cópia.
- A memória dos modelos (perto de 550 MB) é devolvida depois de 30 segundos sem uso, também no "Selecionar o produto".

## Ajustes

Um valor estranho em `settings.json` perde só ele mesmo; arquivo cortado vira `settings.danificado.json`; ajuste gravado por uma
versão mais nova é mantido; e o SR Studio e o Estúdio podem gravar ao mesmo tempo.

## Achados com ações aleatórias

Ações sorteadas no Estúdio e 1.000 planilhas tortas. Três defeitos: trocar uma oferta com um lugar vazio dava erro técnico, o
Refazer esquecia o destaque da página, e um produto repetido podia sair de um lugar sem a tela se atualizar.

## Código

Saíram funções que nada usava. A conferência no GitHub roda testes e telas lado a lado; o trecho que repetia testes da lista
completa saiu, e a lista completa continua inteira.
