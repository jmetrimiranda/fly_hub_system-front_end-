"""A porta de entrada. As três únicas rotas que dispensam sessão.

Elas e `/health` — todo o resto de `/api/v1` passa pelo `SessionGuard`, em
`api/middleware.py`. A lista de exceções mora **lá**, não aqui: uma rota que se
declarasse pública sozinha seria fácil de acrescentar sem ninguém notar.
"""

from fastapi import APIRouter, Request, Response

from app.core.config import settings
from app.schemas.auth import Credentials, Session
from app.schemas.common import ErrorResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["autenticação"])


def _set_cookie(response: Response, request: Request, token: str, max_age: int) -> None:
    """Grava o cookie de sessão.

    `httpOnly` porque nenhum JavaScript da página tem o que fazer com ele — e
    porque é isso que impede um XSS de levar a sessão embora. `SameSite=Lax`
    porque a interface só faz requisições de navegação e de mesma origem: `None`
    abriria a porta para CSRF sem necessidade nenhuma.

    `Secure` sai do esquema da requisição (`AUTH_COOKIE_SECURE=auto`, o padrão):
    marcado em produção, não marcado em `http://localhost`, onde o navegador
    descartaria o cookie em silêncio e o login não funcionaria. Em produção isso
    exige o uvicorn com `--proxy-headers` — sem ele o backend vê `http` mesmo
    com o TLS terminado no nginx. `AUTH_COOKIE_SECURE=true` força enquanto o
    proxy não estiver arrumado. Ver `core/config.py`.
    """
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_is_secure(request.url.scheme),
        path="/",
    )


@router.post(
    "/login",
    response_model=Session,
    responses={
        401: {"model": ErrorResponse, "description": "Usuário ou senha inválidos"},
        429: {"model": ErrorResponse, "description": "Tentativas demais deste endereço"},
        503: {"model": ErrorResponse, "description": "AUTH_USER/AUTH_PASSWORD ausentes"},
    },
    summary="Entrar",
)
async def login(payload: Credentials, request: Request, response: Response) -> Session:
    """Confere as credenciais e devolve o cookie de sessão.

    O erro nunca distingue usuário inexistente de senha errada, e cinco recusas
    do mesmo endereço bloqueiam novas tentativas por quinze minutos.
    """
    session = AuthService.login(
        payload.username, payload.password, request.client.host if request.client else None
    )
    _set_cookie(response, request, session.token or "", settings.auth_session_hours * 3600)
    return session


@router.post("/logout", response_model=Session, summary="Sair")
async def logout(request: Request, response: Response) -> Session:
    """Apaga o cookie. Público de propósito: sair sem sessão válida não é erro.

    Os atributos repetem os do `set_cookie` porque o navegador só descarta um
    cookie quando `path` e os demais atributos batem — apagar com atributos
    diferentes deixa o original de pé.
    """
    response.delete_cookie(
        key=settings.auth_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_is_secure(request.url.scheme),
        path="/",
    )
    return Session(authenticated=False)


@router.get("/me", response_model=Session, summary="A sessão atual")
async def me(request: Request) -> Session:
    """Responde **200 mesmo sem sessão**, com `authenticated: false`.

    É a pergunta que a interface faz na montagem para decidir entre a aplicação
    e a tela de login. Um 401 aqui dispararia o mesmo tratamento global de
    sessão perdida que ela está justamente tentando evitar.
    """
    return AuthService.current(request.cookies.get(settings.auth_cookie_name))
