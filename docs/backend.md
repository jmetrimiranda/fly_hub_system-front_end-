# Backend

FastAPI + SQLAlchemy 2.0 (async) + Pydantic v2 + PostgreSQL.

## Camadas

```text
routes/      valida entrada, chama um service, devolve schema
services/    toda a regra de negócio
integrations/ FlightHub, MediaMTX, Roboflow
models/      tabelas
schemas/     contratos de API
core/        config, logging, erros, event bus, segurança
api/middleware.py  o guarda de sessão, antes de tudo
```

## A porta de entrada

Antes de qualquer rota existe o `SessionGuard` (`api/middleware.py`): **toda**
requisição sob `/api/v1` — mais `/docs`, `/redoc` e `/openapi.json` — precisa de
cookie de sessão válido. As exceções são quatro, declaradas numa lista só:
`/auth/login`, `/auth/logout`, `/auth/me` e `/health`. Rota nova nasce
protegida, sem precisar lembrar de nada.

Duas armadilhas que o arquivo explica em detalhe e que não devem ser desfeitas:
ele é **ASGI puro** e não `BaseHTTPMiddleware` (que embrulharia a resposta e
quebraria o MJPEG e o SSE), e é registrado **antes** do CORS para acabar por
dentro dele (no Starlette o último `add_middleware` é o mais externo).

Uma senha só, sem usuários — e portanto sem saber quem fez o quê. A decisão e o
preço estão no [ADR 007](decisions/007-autenticacao-senha-unica.md).

Uma rota deve caber em poucas linhas:

```python
@router.post("/collection/start", response_model=CollectionSession, status_code=201)
async def start_collection(service: CollectionDep) -> CollectionSession:
    return await service.start()
```

Se uma rota passa de cinco linhas, provavelmente há regra de negócio nela.
A regra vale porque o service é testável sem subir a aplicação, sem cliente
HTTP e sem se importar com códigos de status.

## Injeção de dependência

`api/v1/deps.py` centraliza a montagem. Cada rota declara o que precisa:

```python
async def start_collection(service: CollectionDep) -> CollectionSession: ...
```

Nos testes, `app.dependency_overrides` troca a sessão por SQLite em memória —
sem Postgres, sem Docker, sem mock de banco.

## Erros

Erro previsto é uma classe em `core/errors.py`, com código, mensagem em
português e status HTTP. Erro imprevisto vira `500` genérico e um
`log.exception` completo.

```python
raise CollectionStateError("A coleta não está no estado necessário para esta ação.")
```

O handler converte no envelope `{"error": {...}}`. O que o usuário vê e o que o
log registra nunca são a mesma coisa.

## Logging

`structlog`: JSON em produção, colorido em desenvolvimento. Eventos com nome
estável e campos nomeados, não frase interpolada:

```python
log.info("collection_saved", dataset_id=dataset.id, images=len(images), embargoed=r.embargoed)
```

Assim dá para filtrar por `event=collection_saved` sem escrever regex.

## Async de ponta a ponta

O gargalo aqui é I/O — rede para o MediaMTX, disco para os frames, HTTP para o
Roboflow. Com `asyncpg` e `httpx`, um upload longo não bloqueia o
`GET /flight/status` de outro operador.

## Testes

```bash
pytest -q
```

- `tests/test_splitting.py` — a regra mais fácil de errar em silêncio, testada
  por propriedade (`max(train) < min(valid) < min(test)`), não por valor fixo.
- `tests/test_api.py` — contrato das rotas: forma da resposta e formato de erro.
