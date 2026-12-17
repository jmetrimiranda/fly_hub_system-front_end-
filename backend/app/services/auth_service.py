"""A porta de entrada: login, bloqueio por tentativas e leitura de sessão.

Uma senha única para a aplicação inteira. Não há usuários, papéis nem perfis —
a decisão e o que ela custa estão no ADR 007. O resumo do que custa:

> **Não há como saber quem fez o quê.** Duas pessoas com a mesma senha são
> indistinguíveis no log, na coleta e na exclusão de dataset. Enquanto houver um
> operador isso é aceitável; no dia em que houver dois, é preciso um modelo de
> usuários de verdade, e não um segundo `AUTH_USER`.

Este service não toca no banco. Não há tabela de usuários, não há sessões
persistidas: as credenciais vêm da configuração e a sessão é um token assinado
que o próprio cliente carrega (`core/security.py`). O único estado é o contador
de tentativas, em memória — e ele é assim de propósito, ver `LoginThrottle`.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from app.core.config import settings
from app.core.errors import (
    AuthNotConfiguredError,
    InvalidCredentialsError,
    TooManyAttemptsError,
)
from app.core.logging import get_logger
from app.core.security import issue_session, password_matches, read_session
from app.schemas.auth import Session

log = get_logger(__name__)

UNKNOWN_IP = "desconhecido"


@dataclass(slots=True)
class _Record:
    failures: int = 0
    last_failure: float = 0.0
    """`time.monotonic()` do último erro. É por ele que o contador esfria."""
    blocked_until: float = 0.0
    """`time.monotonic()` do fim do bloqueio. Zero quando não há bloqueio."""

    def stale(self, now: float, window: float) -> bool:
        """Já não diz nada sobre este IP?

        Duas formas de morrer, e as duas importam. O bloqueio vencido é a
        óbvia. A outra é o registro que **nunca** chegou a bloquear: quatro
        erros e silêncio. Sem expirá-lo, o contador seria "cinco erros desde
        sempre" em vez de "cinco erros em quinze minutos" — e o dicionário
        cresceria um IP por origem, para sempre, que é exatamente o que um
        ataque distribuído produz.
        """
        if self.blocked_until:
            return self.blocked_until <= now
        return now - self.last_failure >= window


class LoginThrottle:
    """Contador de tentativas erradas por IP.

    Uma senha de oito dígitos cai em minutos de tentativa automatizada, e a
    aplicação vai ficar na internet aberta. O `scrypt` do
    `core/security.py` encarece cada tentativa; este contador limita quantas
    existem.

    **Em memória, e não no banco, de propósito.** O que se protege é uma janela
    de quinze minutos: um reinício zera o contador, e um atacante que consiga
    reiniciar o backend já tem problemas maiores à disposição. Uma tabela para
    isso custaria migration, escrita a cada tentativa errada e um `DELETE`
    periódico, para comprar quase nada.

    O IP vem de `request.client.host`. Atrás de proxy reverso isso é o IP do
    proxy — e a correção é subir o uvicorn com `--proxy-headers
    --forwarded-allow-ips=<proxy>`, que reescreve `request.client`. Ler
    `X-Forwarded-For` aqui seria pior que não limitar nada: o cabeçalho é
    escolhido por quem chama, e cada tentativa poderia inventar um IP novo.
    """

    def __init__(self, limit: int | None = None, lockout_minutes: float | None = None) -> None:
        self._limit = limit if limit is not None else settings.auth_max_attempts
        self._lockout = (
            lockout_minutes if lockout_minutes is not None else settings.auth_lockout_minutes
        ) * 60.0
        self._lock = threading.Lock()
        self._records: dict[str, _Record] = {}

    def retry_after(self, ip: str) -> int:
        """Segundos que faltam para o IP poder tentar de novo. Zero se liberado.

        Arredonda para cima: dizer "faltam 0 s" e recusar em seguida seria pior
        que não dizer nada.
        """
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            record = self._records.get(ip)
            if record is None or record.blocked_until <= now:
                return 0
            return int(record.blocked_until - now) + 1

    def record_failure(self, ip: str) -> int:
        """Conta um erro e devolve os segundos de bloqueio, ou zero."""
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            record = self._records.setdefault(ip, _Record())
            record.failures += 1
            record.last_failure = now
            if record.failures >= self._limit:
                record.blocked_until = now + self._lockout
                record.failures = 0
                return int(self._lockout)
            return 0

    def reset(self, ip: str) -> None:
        """Login certo limpa o histórico do IP. Errar duas vezes hoje e uma
        amanhã não pode somar até o bloqueio."""
        with self._lock:
            self._records.pop(ip, None)

    def _prune(self, now: float) -> None:
        """Descarta o que já não diz nada. Chamado sob o lock, pelas duas
        entradas públicas que já o seguram."""
        for ip in [ip for ip, record in self._records.items() if record.stale(now, self._lockout)]:
            del self._records[ip]


throttle = LoginThrottle()
"""Instância única do processo."""


class AuthService:
    """Sem estado e sem banco: só configuração, token assinado e o contador."""

    @staticmethod
    def login(username: str, password: str, client_ip: str | None) -> Session:
        """Confere as credenciais e emite a sessão. Levanta em qualquer recusa."""
        if not settings.auth_configured:
            raise AuthNotConfiguredError()

        ip = client_ip or UNKNOWN_IP
        remaining = throttle.retry_after(ip)
        if remaining:
            # A checagem vem antes de conferir a senha: dentro do bloqueio nem se
            # gasta o scrypt, que é justamente o custo que o atacante quer impor.
            raise TooManyAttemptsError(_lockout_message(remaining), retry_after_seconds=remaining)

        if not password_matches(username, password):
            lockout = throttle.record_failure(ip)
            log.warning("auth_login_recusado", ip=ip, bloqueado_por=lockout or None)
            if lockout:
                raise TooManyAttemptsError(_lockout_message(lockout), retry_after_seconds=lockout)
            raise InvalidCredentialsError()

        throttle.reset(ip)
        token, expires_at = issue_session(username)
        log.info("auth_login", ip=ip, expira_em=expires_at.isoformat())
        return Session(
            authenticated=True, username=username, expires_at=expires_at, token=token
        )

    @staticmethod
    def current(token: str | None) -> Session:
        """Quem está na sessão deste cookie. Nunca levanta.

        `/auth/me` responde 200 mesmo sem sessão, com `authenticated: false`: é
        a pergunta que a interface faz para decidir se mostra o login, e um 401
        aqui dispararia o mesmo tratamento global de sessão perdida que ela está
        justamente tentando evitar.
        """
        username = read_session(token)
        if username is None:
            return Session(authenticated=False)
        return Session(authenticated=True, username=username)


def _lockout_message(seconds: int) -> str:
    minutes = seconds // 60
    restante = f"{minutes} min" if minutes else f"{seconds} s"
    return (
        f"Tentativas demais deste endereço. Tente de novo em {restante}. "
        "O bloqueio existe porque a aplicação fica exposta na internet."
    )
