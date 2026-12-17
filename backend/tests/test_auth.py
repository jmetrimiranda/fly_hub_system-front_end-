"""A porta de entrada.

A aplicação vai ficar exposta na internet, e antes desta tarefa qualquer pessoa
que alcançasse o endereço via o vídeo ao vivo do drone, iniciava coleta e lia as
credenciais do Roboflow. O que estes testes protegem é isso — não o formulário.

Quatro propriedades, e nenhuma delas é sobre a tela: rota protegida recusa sem
sessão, credencial certa emite cookie que vale, cinco erros bloqueiam o
endereço, e sessão vencida deixa de valer sozinha.
"""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.core.security import issue_session, password_matches, read_session
from app.services.auth_service import LoginThrottle, throttle

# Sem `pytestmark` de módulo: parte dos testes aqui é síncrona (assinatura de
# token e contador de tentativas não precisam de laço de eventos) e a marca de
# módulo aplicada a função síncrona vira aviso do pytest-asyncio.
asyncio_test = pytest.mark.asyncio

USER = "porto"
PASSWORD = "31415926"  # noqa: S105 — credencial de teste, não é segredo de nada


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    """Credenciais conhecidas, independentes do `.env` de quem roda a suíte."""
    monkeypatch.setattr(settings, "auth_user", USER)
    monkeypatch.setattr(settings, "auth_password", PASSWORD)
    return USER, PASSWORD


@pytest.fixture(autouse=True)
def clean_throttle():
    """O contador é único no processo e mora em memória.

    Sem limpá-lo, um teste que bloqueia um IP faria o seguinte falhar — e a
    suíte passaria ou não conforme a ordem, que é o pior tipo de teste quebrado.
    """
    throttle._records.clear()
    yield
    throttle._records.clear()


# --- a porta ------------------------------------------------------------------


@asyncio_test
async def test_rota_protegida_recusa_sem_sessao(anon_client):
    response = await anon_client.get("/api/v1/flight/status")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


@asyncio_test
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard/summary",
        "/api/v1/datasets",
        "/api/v1/model",
        "/api/v1/inspections",
        "/api/v1/flight/collection/preflight",
        # O mapa da aplicação também não é público: expor o esquema inteiro a
        # quem não entrou não seria "uma porta na frente".
        "/openapi.json",
        "/docs",
    ],
)
async def test_nada_da_aplicacao_responde_sem_sessao(anon_client, path):
    assert (await anon_client.get(path)).status_code == 401


@asyncio_test
async def test_o_health_check_continua_publico(anon_client):
    """É o que um balanceador ou o Docker consultam, e eles não fazem login."""
    response = await anon_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@asyncio_test
async def test_me_responde_sem_sessao_em_vez_de_recusar(anon_client):
    """É a pergunta que a interface faz para decidir se mostra o login."""
    response = await anon_client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json() == {"authenticated": False, "username": None, "expires_at": None}


# --- entrar -------------------------------------------------------------------


@asyncio_test
async def test_credenciais_corretas_emitem_cookie_que_vale(anon_client):
    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["authenticated"] is True
    assert response.json()["username"] == USER

    cookie = response.cookies.get(settings.auth_cookie_name)
    assert cookie and read_session(cookie) == USER

    # E o cookie recém-emitido abre uma rota que estava fechada.
    assert (await anon_client.get("/api/v1/flight/status")).status_code == 200


@asyncio_test
async def test_o_token_nunca_aparece_no_corpo_da_resposta(anon_client):
    """Ele é `httpOnly`. Devolvê-lo no JSON daria ao JavaScript da página
    exatamente o que o `httpOnly` existe para negar."""
    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
    )

    assert "token" not in response.json()
    assert PASSWORD not in response.text


@asyncio_test
async def test_o_cookie_e_httponly_e_samesite_lax(anon_client):
    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
    )

    header = response.headers["set-cookie"].lower()
    assert "httponly" in header
    assert "samesite=lax" in header
    # Sobre http, `Secure` faria o navegador descartar o cookie em silêncio e o
    # login simplesmente não funcionaria em desenvolvimento.
    assert "secure" not in header


@asyncio_test
@pytest.mark.parametrize(
    ("modo", "esperado"),
    [("auto", False), ("true", True), ("false", False)],
)
async def test_o_secure_do_cookie_segue_a_configuracao(anon_client, monkeypatch, modo, esperado):
    """Sem HTTPS a senha e o cookie trafegam em texto puro, e a autenticação
    inteira vira decoração. `Secure` é o que impede o navegador de mandar o
    cookie por HTTP depois de tê-lo recebido por HTTPS.

    Os testes falam `http://test`, então `auto` não marca — é o comportamento
    que faz o login funcionar em `http://localhost`. `true` existe para o caso
    em que o backend está atrás de proxy e não enxerga o esquema real.
    """
    monkeypatch.setattr(settings, "auth_cookie_secure", modo)

    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
    )

    assert ("secure" in response.headers["set-cookie"].lower()) is esperado


@asyncio_test
@pytest.mark.parametrize(
    ("username", "password"),
    [(USER, "errada"), ("outro", PASSWORD), ("outro", "errada")],
)
async def test_erro_generico_nao_distingue_usuario_de_senha(anon_client, username, password):
    """Dizer "usuário não existe" entrega metade do par — e com senha única a
    outra metade é tudo."""
    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )

    assert response.status_code == 401
    error = response.json()["error"]
    assert error["code"] == "INVALID_CREDENTIALS"
    assert error["message"] == "Usuário ou senha inválidos."


@asyncio_test
async def test_sem_credenciais_configuradas_ninguem_entra(anon_client, monkeypatch):
    """Vazio no `.env` não pode virar "qualquer senha serve"."""
    monkeypatch.setattr(settings, "auth_password", "")

    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_NOT_CONFIGURED"


@asyncio_test
async def test_sair_apaga_o_cookie(client):
    response = await client.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert response.json()["authenticated"] is False
    assert 'flyhub_session=""' in response.headers["set-cookie"] or (
        "flyhub_session=;" in response.headers["set-cookie"]
    )


# --- bloqueio por tentativas --------------------------------------------------


@asyncio_test
async def test_cinco_erros_bloqueiam_o_endereco_com_o_tempo_restante(anon_client):
    """Uma senha de oito dígitos cai em minutos de tentativa automatizada."""
    for _ in range(settings.auth_max_attempts - 1):
        assert (
            await anon_client.post(
                "/api/v1/auth/login", json={"username": USER, "password": "errada"}
            )
        ).status_code == 401

    bloqueio = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": "errada"}
    )

    assert bloqueio.status_code == 429
    error = bloqueio.json()["error"]
    assert error["code"] == "TOO_MANY_ATTEMPTS"
    assert error["details"]["retry_after_seconds"] > 0
    assert "min" in error["message"]  # quanto falta, não só "bloqueado"


@asyncio_test
async def test_bloqueado_nem_a_senha_certa_passa(anon_client):
    """Do contrário o bloqueio seria decorativo: quem adivinhasse na sexta
    tentativa entraria assim mesmo."""
    for _ in range(settings.auth_max_attempts):
        await anon_client.post(
            "/api/v1/auth/login", json={"username": USER, "password": "errada"}
        )

    response = await anon_client.post(
        "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
    )

    assert response.status_code == 429


@asyncio_test
async def test_acertar_a_senha_zera_o_historico_do_endereco(anon_client):
    """Errar duas vezes hoje e uma amanhã não pode somar até o bloqueio."""
    for _ in range(settings.auth_max_attempts - 1):
        await anon_client.post(
            "/api/v1/auth/login", json={"username": USER, "password": "errada"}
        )

    assert (
        await anon_client.post(
            "/api/v1/auth/login", json={"username": USER, "password": PASSWORD}
        )
    ).status_code == 200
    # O contador zerou: o erro seguinte é o primeiro, não o quinto.
    assert (
        await anon_client.post(
            "/api/v1/auth/login", json={"username": USER, "password": "errada"}
        )
    ).status_code == 401


def test_o_contador_nao_cresce_sem_limite():
    """Sob ataque distribuído seria um IP por origem, para sempre.

    Inclusive os que **nunca** chegaram a bloquear: quatro erros e silêncio.
    Expirar só bloqueio vencido deixaria esses de fora, e o contador passaria a
    ser "cinco erros desde sempre" em vez de "cinco erros em quinze minutos".

    O relógio é adiantado à mão em vez de dormir quinze minutos — é a mesma
    coisa que o `_prune` enxerga, e a suíte continua rodando em segundos.
    """
    limiter = LoginThrottle(limit=5, lockout_minutes=15)

    for octeto in range(50):
        limiter.record_failure(f"10.0.0.{octeto}")  # um erro cada, nenhum bloqueio
    assert len(limiter._records) == 50

    for record in limiter._records.values():
        record.last_failure -= 16 * 60

    assert limiter.retry_after("10.0.0.0") == 0
    assert limiter._records == {}


def test_o_erro_antigo_nao_soma_com_o_de_hoje():
    """Quatro erros ontem e um agora não podem bloquear ninguém."""
    limiter = LoginThrottle(limit=5, lockout_minutes=15)
    for _ in range(4):
        limiter.record_failure("203.0.113.7")

    limiter._records["203.0.113.7"].last_failure -= 16 * 60

    assert limiter.record_failure("203.0.113.7") == 0  # é o primeiro, não o quinto
    assert limiter.retry_after("203.0.113.7") == 0


def test_o_bloqueio_e_por_endereco_e_nao_global():
    """Um IP bloqueado não pode trancar o operador que está em campo."""
    limiter = LoginThrottle(limit=2, lockout_minutes=15)

    limiter.record_failure("203.0.113.7")
    assert limiter.record_failure("203.0.113.7") > 0

    assert limiter.retry_after("203.0.113.7") > 0
    assert limiter.retry_after("192.168.0.10") == 0


# --- sessão -------------------------------------------------------------------


@asyncio_test
async def test_sessao_expirada_e_recusada(anon_client):
    """A validade viaja assinada dentro do token: um cliente que simplesmente
    não apague o cookie não continua entrando para sempre."""
    vencido, _ = issue_session(USER, hours=-1)
    anon_client.cookies.set(settings.auth_cookie_name, vencido)

    assert read_session(vencido) is None
    assert (await anon_client.get("/api/v1/flight/status")).status_code == 401


@asyncio_test
@pytest.mark.parametrize(
    "token",
    [
        "",
        "nao-e-um-token",
        "v1.cG9ydG8.99999999999.assinaturaforjada",
        "v2.cG9ydG8.99999999999.assinaturaforjada",
    ],
)
async def test_token_forjado_ou_corrompido_nao_abre_nada(anon_client, token):
    anon_client.cookies.set(settings.auth_cookie_name, token)

    assert read_session(token) is None
    assert (await anon_client.get("/api/v1/flight/status")).status_code == 401


def test_a_assinatura_cobre_a_expiracao(monkeypatch):
    """Esticar a validade à mão invalida o token — é o ponto de assiná-la."""
    token, _ = issue_session(USER, hours=1)
    versao, usuario, expira, assinatura = token.split(".")

    esticado = f"{versao}.{usuario}.{int(expira) + 86_400}.{assinatura}"

    assert read_session(token) == USER
    assert read_session(esticado) is None


def test_a_senha_e_conferida_por_digest_e_nao_por_igualdade():
    """Comparar as strings vazaria o número de caracteres certos pelo tempo."""
    assert password_matches(USER, PASSWORD) is True
    assert password_matches(USER, PASSWORD + "x") is False
    assert password_matches("outro", PASSWORD) is False


# --- fluxos longos ------------------------------------------------------------


@asyncio_test
async def test_o_sse_e_verificado_na_abertura(anon_client):
    """SSE e MJPEG são conexões longas, e o guarda é ASGI puro justamente para
    não as embrulhar. A verificação acontece na abertura, como em qualquer rota.
    """
    async with anon_client.stream("GET", "/api/v1/flight/events") as response:
        assert response.status_code == 401


@asyncio_test
async def test_o_mjpeg_e_verificado_na_abertura(anon_client):
    async with anon_client.stream("GET", "/api/v1/flight/stream") as response:
        assert response.status_code == 401
