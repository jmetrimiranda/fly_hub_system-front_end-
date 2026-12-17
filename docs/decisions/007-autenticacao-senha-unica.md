# ADR 007 — Uma senha única, sem modelo de usuários

**Estado:** aceita · **Data:** 2026-09-01

## Problema

A aplicação vai ficar acessível pela internet. Até aqui não havia autenticação
nenhuma: qualquer pessoa que alcançasse o endereço via o vídeo ao vivo do drone,
iniciava e parava coletas, apagava datasets e lia a tela de credenciais do
Roboflow.

Era preciso uma porta na frente. A pergunta não era *se*, e sim *quanto*.

## Decisão

**Uma senha única, compartilhada, para toda a aplicação.** Sem usuários, sem
papéis, sem perfis. Quem tem a senha entra e pode tudo; quem não tem não vê
nada.

As credenciais saem do `.env` (`AUTH_USER`, `AUTH_PASSWORD`) e nunca do código.
A sessão é um cookie `httpOnly` assinado com HMAC, válido por 12 horas. Um
middleware ASGI recusa qualquer requisição sem sessão, com quatro exceções
declaradas em um único lugar: as três rotas de `/auth` e o health check.

| Peça | Arquivo |
| --- | --- |
| Hash da senha e assinatura da sessão | `backend/app/core/security.py` |
| Login, bloqueio por tentativas | `backend/app/services/auth_service.py` |
| O guarda | `backend/app/api/middleware.py` |
| Rotas | `backend/app/api/v1/routes/auth.py` |
| Portão da interface | `frontend/src/components/auth/AuthGate.tsx` |
| Tela | `frontend/src/pages/login/LoginPage.tsx` |

## A limitação, dita em voz alta

> **Não há como saber quem fez o quê.**

Duas pessoas com a mesma senha são indistinguíveis no log, na coleta que iniciou,
no dataset que sumiu. `auth_login` registra o IP e nada mais, porque não há mais
nada para registrar. Se um dia a plataforma tiver dois operadores e essa pergunta
importar, a resposta é um modelo de usuários de verdade — **não** um segundo
`AUTH_USER`.

A decisão é aceitável hoje porque a plataforma tem um operador. É uma aposta
sobre o presente, e este parágrafo existe para que ela não seja confundida com
uma aposta sobre o futuro.

## Por que não mais que isso

- **Usuários com papéis** — tabela, migration, tela de cadastro, recuperação de
  senha, e a pergunta "quem pode o quê" respondida em cada rota. Peso morto para
  um operador, e peso que precisaria ser mantido enquanto ainda for um.
- **OAuth / SSO** — depende de um provedor de identidade que não existe neste
  contexto, e transformaria "subir a aplicação" em "configurar um provedor".
- **HTTP Basic** — o navegador guarda a credencial e a reenvia em toda
  requisição, sem sessão para expirar e sem forma decente de sair.
- **Token no `localStorage`** — legível por qualquer JavaScript da página, o que
  faz de um XSS um roubo de sessão. O `httpOnly` existe exatamente para isso.

## Decisões menores, e o motivo de cada uma

- **Middleware ASGI puro, não `BaseHTTPMiddleware`.** O atalho do FastAPI
  embrulha a resposta, e duas rotas não sobrevivem a isso: o MJPEG de
  `/flight/stream` e o SSE de `/flight/events`. O guarda lê o cookie do `scope`
  e não toca em resposta nenhuma; os dois fluxos longos são verificados **na
  abertura**, como qualquer rota.
- **O guarda fica por dentro do CORS.** Invertido, ele responderia 401 ao
  preflight `OPTIONS` antes de o CORS existir, e o navegador nem chegaria a
  mandar o login.
- **`scrypt` da biblioteca padrão, não `passlib`.** Mesma primitiva que o
  `cryptography` já instalado ofereceria, sem dependência nova para um uso só.
  O hash **não esconde a senha do processo** — ela vem do `.env` em texto claro,
  e afirmar o contrário seria mentira. Ele compra duas coisas concretas:
  comparação em tempo constante e ~0,1 s de custo por tentativa.
- **Bloqueio por IP em memória.** Cinco erros, quinze minutos. Uma senha de oito
  dígitos cai em minutos de tentativa automatizada. Persistir o contador
  custaria migration e escrita a cada erro para proteger uma janela de quinze
  minutos; um reinício zerar o contador é aceitável.
- **O IP vem de `request.client.host`, não de `X-Forwarded-For`.** O cabeçalho é
  escolhido por quem chama: lê-lo deixaria cada tentativa inventar um IP novo, o
  que é pior que não limitar nada. Atrás de proxy, a correção é subir o uvicorn
  com `--proxy-headers --forwarded-allow-ips=<proxy>`.
- **`/docs`, `/redoc` e `/openapi.json` também ficam atrás da porta**, embora
  estejam fora de `/api/v1`. Expor o mapa completo da aplicação a quem não
  entrou não seria coerente com "uma porta na frente".
- **Sem `SECRET_KEY` a aplicação não recusa subir**, ao contrário do que
  `core/crypto.py` faz para as credenciais do Roboflow. A diferença é o que está
  em jogo: lá, um segredo efêmero produziria um banco que não reabre; aqui,
  apenas as sessões caem no reinício seguinte e todo mundo entra de novo.
  Recusar seria trancar a aplicação para evitar um inconveniente.

## Como trocar a senha

Editar `AUTH_PASSWORD` no `.env` e recriar o container do backend
(`up -d --force-recreate backend`). Não há commit, não há migration e não há
tela de administração — trocar a senha não pode exigir um `git push`. O passo a
passo está em [Como rodar](../rodar/index.md#login).
