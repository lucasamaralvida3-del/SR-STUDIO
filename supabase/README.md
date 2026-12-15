# Fila HTTPS do SR Studio

O Windows publica as listas de cartazes no Supabase e consulta a fila. O Android consulta o último catálogo publicado e envia pedidos. Os pedidos ficam gravados em Postgres até que o Windows confirme que os salvou na fila local. A aprovação, os PDFs e a impressão ficam no Windows.

## Usar

1. Na prévia de Windows, abra **Solicitações Android → Configurar PC** no painel HTTPS. Cole o código de PC emitido para a loja e clique em **Ativar sincronização**.
2. Copie a **Conexão no Android** que o Windows mostra ao conectar. No APK 1.2, abra **Configurar conexão** e cole esse código. Se precisar cancelar os códigos antigos, use **Trocar código Android** no Windows.
3. Abra no Windows o projeto com as listas importadas. O celular pode enviar pedidos pela internet, inclusive pelo 4G ou 5G. Se o PC estiver desligado, os pedidos ficam gravados. Ao reconectar, o SR Studio os busca para revisão.
4. Se a saída HTTPS da loja estiver restrita, solicite à TI acesso ao domínio Supabase neste código pela porta 443.

O servidor usa o fuso configurado para a loja para decidir quais promoções estão ativas. Uma loja tem um PC receptor. Os caminhos locais das imagens ficam fora do catálogo publicado.

## Implantação

O projeto Supabase precisa aplicar a migração em `migrations/` e publicar a função `sr-relay` em `functions/`. A função autentica o código do PC ou Android antes de acessar a fila. As tabelas ficam protegidas por RLS e pela restrição de permissões. A chave do serviço fica no ambiente da função.

Para provisionar uma loja, gere um ID com 12 bytes aleatórios em hexadecimal e um código de PC com 32 bytes aleatórios em base64url sem padding. Grave apenas seu SHA-256 em `public.sr_relay_stores.desktop_hash`, junto ao identificador e ao fuso da loja. Entregue o endereço da função seguido de `/<id>/<código>` ao PC. O aplicativo do PC gera o código separado do Android após se conectar.

Se for preciso trocar o PC, emita um novo código de PC, atualize o hash na mesma loja e limpe o campo `instance`. A fila e o catálogo permanecem na loja. O novo PC permite gerar outro código Android.

## Contas móveis

A migração `20261215103600_sr_relay_users.sql` acrescenta usuários e sessões por loja. A função `sr-relay` aceita criação, listagem, redefinição e desativação de usuários pelo código do PC. O login usa o código Android apenas para localizar a loja e recebe usuário e senha por HTTPS. O Postgres guarda hash bcrypt da senha e hash SHA-256 do token temporário. A sessão dura 12 horas. Desativar ou redefinir a conta remove as sessões anteriores.

Instale primeiro a migração, depois a versão correspondente da Edge Function. Verifique o login, a desativação e o envio de um pedido por uma sessão ativa antes de publicar um APK que exige autenticação. Clientes antigos continuam nas rotas atuais durante a migração. O código Android compartilhado desses clientes ainda oferece acesso legado e será substituído por credenciais por aparelho em um ciclo posterior.

A migração `20261215120000_sr_relay_pin_4.sql` permite criar ou redefinir contas com PIN numérico de 4 a 72 dígitos. A Edge Function valida o mesmo formato antes de gravar. As contas com senhas anteriores continuam entrando até que sejam redefinidas; o bloqueio de 15 minutos após cinco tentativas incorretas continua ativo.

A migração `20261215130000_sr_relay_persistent_sessions.sql` acrescenta sessões persistentes para o Mobile que solicita `persistent: true`. O token permanece apenas em hash no servidor; `POST auth/logout` o revoga, e desativar ou redefinir o usuário no PC revoga todas as suas sessões. Clientes antigos continuam com sessões de 12 horas. O aplicativo deve proteger o token no Android Keystore, nunca salvar o PIN e consultar `GET auth/session` para identificar revogação quando houver conexão.
