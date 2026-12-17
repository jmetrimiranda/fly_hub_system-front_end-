"""Fixtures de teste — SQLite em memória, sem depender do Postgres."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import issue_session
from app.db.session import get_session
from app.main import app
from app.models import Base


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as active:
        yield active
    await engine.dispose()


@pytest_asyncio.fixture
async def anon_client(session):
    """Cliente **sem** sessão. É com ele que se testa a porta de entrada."""
    app.dependency_overrides[get_session] = lambda: session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(session):
    """Cliente já autenticado — o padrão para os testes de domínio.

    Toda rota sob `/api/v1` exige sessão desde o ADR 007, e um teste de coleta
    não é um teste de login. O cookie é emitido direto por `issue_session()` em
    vez de passar pelo `POST /auth/login`: assim os testes de domínio não
    dependem do `AUTH_USER`/`AUTH_PASSWORD` da máquina de quem roda a suíte, e
    o login de verdade continua exercitado onde deve, em `test_auth.py`.
    """
    app.dependency_overrides[get_session] = lambda: session
    token, _ = issue_session(settings.auth_user or "teste")
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={settings.auth_cookie_name: token},
    ) as http:
        yield http
    app.dependency_overrides.clear()


@pytest.fixture
def anyio_backend():
    return "asyncio"
