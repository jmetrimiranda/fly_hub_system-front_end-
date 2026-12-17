"""O guarda de sessão: nada da API responde sem cookie válido.

## Por que ASGI puro e não `@app.middleware("http")`

O atalho do FastAPI é o `BaseHTTPMiddleware` do Starlette, que **embrulha a
resposta** para poder inspecioná-la. Duas rotas desta aplicação não sobrevivem a
isso: o MJPEG de `/flight/stream`, que é um `multipart` que nunca termina, e o
SSE de `/flight/events`. Nos dois, o embrulho bufferiza, atrasa o
desligamento e transforma um fluxo contínuo em blocos.

Este middleware não toca em resposta nenhuma. Ele lê o cabeçalho de cookie do
`scope`, e faz uma de duas coisas: chama a aplicação exatamente como recebeu, ou
responde 401 sem nunca chamá-la. Os dois fluxos longos continuam sendo
verificados **na abertura**, como qualquer outra rota — que é onde a sessão
importa: quem abriu o stream com sessão válida segue transmitindo até fechar,
como acontece com qualquer conexão longa.

## Ordem em relação ao CORS

Este middleware precisa ficar **por dentro** do `CORSMiddleware`. No Starlette,
o último `add_middleware` é o mais externo — então em `main.py` o guarda é
adicionado primeiro e o CORS depois. Invertendo, o guarda responderia 401 ao
`OPTIONS` de preflight antes de o CORS existir, e o navegador nem chegaria a
mandar o login. Com esta ordem, o preflight é respondido pelo CORS e até o 401
sai com os cabeçalhos que o JavaScript da página precisa para lê-lo.

## O que fica público

Só o que precisa: as três rotas de autenticação e o health check. A lista é
explícita e mora aqui — uma rota que se declarasse pública sozinha, no próprio
arquivo dela, seria fácil de acrescentar sem ninguém notar numa revisão.

`/docs`, `/redoc` e `/openapi.json` **não** são públicos, embora estejam fora de
`/api/v1`. A tarefa pedia o prefixo da API; expor o mapa completo da aplicação a
quem não entrou não seria coerente com "uma porta na frente", e o Swagger
continua funcionando normalmente depois do login.
"""

from __future__ import annotations

from http.cookies import SimpleCookie

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings
from app.core.errors import AuthRequiredError
from app.core.security import read_session


def public_paths() -> frozenset[str]:
    """As rotas que respondem sem sessão. Derivadas do prefixo configurado."""
    prefix = settings.api_prefix.rstrip("/")
    return frozenset(
        {
            f"{prefix}/health",
            f"{prefix}/auth/login",
            f"{prefix}/auth/logout",
            f"{prefix}/auth/me",
        }
    )


def _cookie(scope: Scope) -> str | None:
    """Valor do cookie de sessão, direto do `scope`.

    Sem construir um `Request`: a única coisa necessária é um cabeçalho, e
    montar o objeto inteiro em toda requisição da aplicação é trabalho para
    nada. Cabeçalho malformado devolve `None` — é indistinguível de não ter
    cookie, e é assim que deve ser tratado.
    """
    for name, value in scope.get("headers") or []:
        if name != b"cookie":
            continue
        jar = SimpleCookie()
        try:
            jar.load(value.decode("latin-1"))
        except Exception:  # cabeçalho de terceiro: nunca derruba a requisição
            return None
        morsel = jar.get(settings.auth_cookie_name)
        return morsel.value if morsel else None
    return None


class SessionGuard:
    """Recusa qualquer requisição HTTP sem sessão, fora das exceções."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._allowed(scope):
            await self.app(scope, receive, send)
            return

        error = AuthRequiredError()
        response = JSONResponse(
            status_code=error.http_status,
            content={"error": {"code": error.code, "message": error.message}},
        )
        await response(scope, receive, send)

    @staticmethod
    def _allowed(scope: Scope) -> bool:
        # A lista é recalculada por requisição de propósito: `api_prefix` e o
        # nome do cookie saem da configuração, e um teste que os troque precisa
        # valer sem reconstruir a aplicação inteira. São quatro strings.
        path = scope.get("path", "").rstrip("/") or "/"
        if path in public_paths():
            return True
        return read_session(_cookie(scope)) is not None
