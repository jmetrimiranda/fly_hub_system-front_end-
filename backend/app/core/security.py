"""Conferência da senha e assinatura do cookie de sessão.

Separado de `crypto.py` de propósito: aquele cifra credencial de terceiro em
repouso (Fernet, reversível); este confere quem está entrando e assina um
token (hash e HMAC, não reversíveis). Misturar os dois faria uma mudança de
chave em um dos usos quebrar o outro sem aviso.

## A senha

`AUTH_PASSWORD` chega do `.env` em texto claro — não há como ser diferente, o
processo precisa conferir contra alguma coisa. **O hash aqui não esconde a
senha do processo**, e afirmar o contrário seria mentira: ele existe para duas
coisas concretas.

* **Comparação em tempo constante.** `candidata == configurada` vaza o número
  de caracteres corretos pelo tempo de resposta. Comparar dois digests de 32
  bytes com `compare_digest` não vaza nada.
* **Custo por tentativa.** `scrypt` a n=2^14 leva ~0,1 s e 16 MB. É irrelevante
  para quem digita a senha uma vez a cada 12 horas, e multiplica por milhões o
  custo de quem tenta adivinhar — a segunda linha de defesa depois do bloqueio
  por IP.

É `hashlib.scrypt` e não `passlib`: mesma primitiva que o `cryptography` já
instalado ofereceria, sem uma dependência nova para um único uso. O sal é
sorteado por processo — não há banco de senhas para persistir sal, e a única
coisa que ele protege aqui é a comparação, não um arquivo roubado.

## A sessão

Token assinado com HMAC-SHA256: `v1.<usuário>.<expiração>.<assinatura>`. Não é
cifrado, e não precisa ser — não há segredo dentro dele, só a afirmação de que
alguém passou pelo login e até quando isso vale. O que importa é que não possa
ser forjado nem ter a validade estendida por quem o recebeu.

A chave de assinatura sai de `SECRET_KEY`, com prefixo próprio para não ser a
mesma que o Fernet deriva. Sem `SECRET_KEY` a aplicação **não recusa subir**:
sorteia uma chave efêmera e avisa no log. A diferença para `crypto.py` é o que
está em jogo — lá, um segredo efêmero produziria um banco que não reabre; aqui,
apenas as sessões abertas caem no reinício seguinte e todo mundo faz login de
novo. Recusar seria trancar a aplicação inteira para evitar um inconveniente.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

SESSION_VERSION = "v1"

# n=2^14, r=8, p=1: o padrão recomendado para uso interativo. 128*n*r = 16 MB,
# abaixo do teto de 32 MB que o OpenSSL aplica quando `maxmem` não é informado.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}

_SALT = secrets.token_bytes(16)
"""Por processo. Ver a nota do módulo: aqui o sal protege a comparação, não um
arquivo de senhas — não há o que persistir."""


def _digest(password: str) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=_SALT, **_SCRYPT)


@lru_cache(maxsize=2)
def _expected(password: str) -> bytes:
    """Digest da senha configurada, calculado uma vez.

    Cacheado pelo valor, e não por processo: trocar `AUTH_PASSWORD` no `.env` e
    recriar o container passa a valer sem ninguém lembrar de limpar cache. A
    candidata **não** é cacheada — repetir uma tentativa tem que custar de novo.
    """
    return _digest(password)


def password_matches(username: str, password: str) -> bool:
    """As duas credenciais conferem?

    Uma resposta só, de propósito: quem tenta não pode descobrir que acertou o
    usuário. Os dois lados são comparados em tempo constante mesmo quando o
    primeiro já falhou — sair no primeiro erro devolveria a distinção pelo
    tempo, que é o mesmo vazamento por outra porta.
    """
    if not settings.auth_configured:
        return False
    user_ok = hmac.compare_digest(username.encode("utf-8"), settings.auth_user.encode("utf-8"))
    password_ok = hmac.compare_digest(_digest(password), _expected(settings.auth_password))
    return user_ok and password_ok


# --- sessão -------------------------------------------------------------------


@lru_cache(maxsize=1)
def _signing_key() -> bytes:
    """Chave do HMAC. Derivada do `SECRET_KEY`, ou sorteada com aviso."""
    if settings.secret_configured:
        # Prefixo próprio: a chave do Fernet é `sha256(secret_key)` puro, e
        # duas chaves diferentes para dois usos diferentes é higiene barata.
        return hashlib.sha256(f"flyhub-session:{settings.secret_key}".encode()).digest()
    log.warning(
        "auth_sessao_efemera",
        motivo="SECRET_KEY não definida",
        efeito="as sessões abertas caem a cada reinício do backend",
        acao="defina SECRET_KEY no .env para as sessões sobreviverem",
    )
    return secrets.token_bytes(32)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _sign(payload: str) -> str:
    return _b64(hmac.new(_signing_key(), payload.encode("utf-8"), hashlib.sha256).digest())


def issue_session(username: str, hours: int | None = None) -> tuple[str, datetime]:
    """Emite o token e devolve junto o instante em que ele deixa de valer.

    A expiração viaja **dentro** do payload assinado, não só no atributo do
    cookie: o navegador é quem decide quando apagar um cookie, e um cliente que
    simplesmente não o apague continuaria entrando para sempre.
    """
    ttl = hours if hours is not None else settings.auth_session_hours
    expires_at = datetime.now(UTC) + timedelta(hours=ttl)
    payload = f"{SESSION_VERSION}.{_b64(username.encode('utf-8'))}.{int(expires_at.timestamp())}"
    return f"{payload}.{_sign(payload)}", expires_at


def read_session(token: str | None) -> str | None:
    """Usuário do token, ou `None` se ele for inválido, forjado ou expirado.

    Nunca levanta: um cookie corrompido, de outra instalação ou de uma versão
    anterior do formato é indistinguível de "não há cookie" para quem chama, e
    tratar cada caso daria à porta de entrada uma superfície que ela não precisa
    ter.
    """
    if not token:
        return None
    parts = token.split(".")
    if len(parts) != 4 or parts[0] != SESSION_VERSION:
        return None

    payload, signature = token.rsplit(".", 1)
    if not hmac.compare_digest(_sign(payload), signature):
        return None

    try:
        expires_at = int(parts[2])
        username = base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None

    if datetime.now(UTC).timestamp() >= expires_at:
        return None
    return username
