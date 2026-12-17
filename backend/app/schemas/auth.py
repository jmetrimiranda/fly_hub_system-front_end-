"""Schemas da autenticação.

Uma senha única para a aplicação inteira, sem usuários nem papéis — ADR 007.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ApiModel


class Credentials(BaseModel):
    """O que o formulário de login envia.

    Os limites de tamanho não são zelo de esquema: sem eles, um corpo de dez
    megabytes vira dez megabytes de `scrypt` antes de qualquer verificação.
    """

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class Session(ApiModel):
    """Estado da sessão, do jeito que a interface precisa para decidir.

    `token` fica **fora** da resposta (`exclude=True`): ele viaja no cookie
    `httpOnly` e mais nada. Devolvê-lo no corpo daria ao JavaScript da página
    exatamente o que o `httpOnly` existe para negar, e o primeiro XSS levaria a
    sessão junto.
    """

    authenticated: bool
    username: str | None = None
    expires_at: datetime | None = None
    token: str | None = Field(default=None, exclude=True)
