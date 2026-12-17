# Beta 1.06: níveis de acesso e registro

| Nível | Pode |
| --- | --- |
| Operador | pedir cartazes |
| Divulgação | + ver e compartilhar encartes |
| Encartes | + criar encarte |
| Gestor | + mudar preço, aprovar, ver o registro |
| Dono | + cuidar das contas |

Cada conta pode ter exceções (`grants`), que vencem o nível.

* **Quem decide é o servidor** (`sr_relay_permissions`, conferido na função `sr-relay`). Esconder botão no app ou no PC é conforto.
* As contas "Operador" que já existiam viraram **Divulgação**, para ninguém perder os encartes que já via.
* `require_account`: a loja pode recusar aplicativos antigos, sem conta. Vem desligado.
* Sempre sobra pelo menos um Dono ativo: o servidor recusa tirar o último.
* No PC, pedir usuário e PIN é opcional e vem desligado. Serve para organizar e registrar quem fez; não substitui a senha do Windows, porque os
  arquivos continuam no computador. Para ligar, é preciso confirmar com o PIN de um Dono.
* Sem internet, entra quem já entrou neste PC. Só a forma embaralhada do PIN (scrypt) fica guardada.
* Preço só muda por quem tem a permissão, por qualquer caminho do estúdio (`price_guard.py` no roteador de comandos).
* Registro: seis meses, com app e PC. O PC guarda as anotações em arquivos e manda quando houver internet.

Servidor: `supabase/migrations/20261218010000_sr_relay_access.sql`. Só acrescenta; suba o banco antes da função.
Testes: `tools/test_sr_relay_access.sql` (regras) e `tools/test_sr_relay_e2e.ts` (função de verdade com Postgres de verdade).
