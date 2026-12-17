# BeltSentinel — AI Belt Guard Inspection

Plataforma de inspeções por drone. React 19 + FastAPI + PostgreSQL.

Este arquivo é lido automaticamente a cada sessão. As decisões abaixo já foram
tomadas e justificadas — os ADRs em `docs/decisions/` explicam o porquê e o que
foi descartado. Não reabra uma decisão sem ler o ADR correspondente.

---

## Fora de escopo

Não implemente, não sugira, não altere: treinamento de rede neural, arquitetura
YOLO, modelo de visão computacional, processamento pesado de vídeo, infra de IA.
Outra equipe cuida disso. Esta plataforma **consome** o resultado do modelo.

## Fronteiras entre camadas

| Camada | Pode | Não pode |
| --- | --- | --- |
| React | Renderizar, capturar intenção, exibir estado | Regra de negócio, `fetch` solto, dividir dataset |
| Rotas FastAPI | Validar, chamar um service, devolver schema | Consultar banco, chamar integração, calcular |
| Services | Toda a regra de negócio, transação | Conhecer HTTP |
| Integrations | Falar com FlightHub, MediaMTX, Roboflow | Regra de negócio |

Rota com mais de cinco linhas provavelmente tem regra de negócio no lugar errado.

## Regras que não se negociam

1. **Nenhum `fetch` ou `axios` fora de `frontend/src/services/api/`.** O ESLint
   bloqueia. Se precisar de um endpoint novo, adicione um método ao service.
2. **Resposta de API não é copiada para dentro de um store.** TanStack Query
   guarda estado de servidor; Zustand guarda só o que é do cliente (sidebar, SSE
   conectado, toasts). Cópia entre os dois é a origem clássica de tela velha.
3. **Chaves de cache só em `frontend/src/lib/queryKeys.ts`**, hierárquicas.
   Invalidação errada é o modo de falha mais provável do TanStack Query.
4. **Split de dataset é temporal, nunca aleatório.** Frames vizinhos a 30 fps são
   quase idênticos; dividir ao acaso vaza dados e infla o próprio MAPE que o
   Dashboard exibe. Ver `docs/decisions/004-split-temporal.md`.
5. **Dataset mostra a imagem ORIGINAL. Voo mostra a imagem PROCESSADA.**
   Nunca misture as duas, em nenhuma tela.
6. **Dependência externa indisponível degrada, não derruba.** MediaMTX fora do ar
   significa "sem sinal", não erro 503. Só operações que realmente exigem o
   broker (iniciar coleta, iniciar pipeline) usam `require_broker()`.
7. **Evento SSE não carrega o dado.** Ele diz "isto mudou" e o TanStack Query
   revalida. Assim payload e endpoint não podem divergir.
8. **Toda rota sob `/api/v1` exige sessão.** As exceções são quatro e moram numa
   lista só, em `api/middleware.py`: `/auth/login`, `/auth/logout`, `/auth/me` e
   `/health`. Rota nova nasce protegida — não acrescente exceção sem ler o
   ADR 007. Nos testes, a fixture `client` já entra autenticada; `anon_client` é
   quem testa a porta.

## Ordem ao implementar algo novo

Schema Pydantic → regra no service → rota fina → teste → tipo em
`frontend/src/types/api.ts` → método no service → hook → componente → documentar
a cadeia. Começar pela tela leva a descobrir no fim que o dado não existe.

Um botão sem a cadeia completa não está pronto. `docs/flight.md` e
`docs/roboflow.md` mostram o formato: diagrama de sequência mais tabela arquivo
por arquivo, do componente React até a persistência.

## Armadilhas já encontradas neste código

- **`def list()` em classe de service sombreia o builtin `list`.** Anotações são
  avaliadas no escopo do corpo da classe, então `-> list[X]` depois de um método
  chamado `list` quebra com `'function' object is not subscriptable`. Os services
  afetados já têm `from __future__ import annotations`. Mantenha.
- **`CORS_ORIGINS` separado por vírgula exige `NoDecode`.** pydantic-settings faz
  `json.loads` em campos de tipo complexo antes de qualquer validator rodar.
- **Contar rotas com `len(app.routes)` dá número errado.** FastAPI recente guarda
  um marcador `_IncludedRouter` e expande depois. Use
  `len(app.openapi()["paths"])`.
- **Compilar não é validar.** `compileall` passa em código que estoura no import.
  Antes de dar algo por pronto: `python -c "from app.main import app"` e `pytest`.
- **Valor fixo no bloco `environment:` do compose sobrepõe o `.env`, em
  silêncio.** O sintoma é comportamento antigo sem mensagem de erro nenhuma.
  Todo valor ali é repasse — `${VAR:-padrao}`, com o padrão sendo o que funciona
  no Compose puro. Some-se a isso que o `env_file` é lido só na *criação* do
  container: editar o `.env` com ele de pé não muda nada, e `restart` não
  resolve, só `up -d --force-recreate`.
- **Caminho de API em `<img src>` some sem erro nenhum.** O backend devolve
  `url`/`thumb_url` como `/api/v1/…`; a tag HTML não passa pelo axios e resolve
  isso contra a origem da *página*, que em dev é o Vite na 5173. O Vite responde
  `index.html` a rota desconhecida, o navegador recebe HTML onde esperava JPEG e
  não desenha nada — console limpo e nenhuma requisição no Network. Quem resolve
  é `apiUrl()` em `services/api/client.ts`, aplicado dentro do service; o ESLint
  recusa literal `/api/` em componente.
- **`docker compose build` não substitui o Rebuild do Dev Container.** O Compose
  constrói apenas o Dockerfile; as features (git, Node, Claude Code) vivem noutra
  camada e somem. O sintoma é `claude: command not found`.
- **A marca é BeltSentinel; `flyhub*` nos identificadores técnicos é de
  propósito.** Banco, volumes, unidades systemd, `FLYHUB_*` e o cookie
  `flyhub_session` foram mantidos — não renomear sem plano de migração.

## Comandos

```bash
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
cd backend && pytest -q
cd backend && alembic revision --autogenerate -m "descrição"
cd backend && python -m app.db.seed --clear            # tira a demonstração
cd backend && python -m app.db.maintenance prune-empty # coletas sem imagem
cd frontend && npm run lint && npm test
```

Docker sempre pela raiz do repositório, o que restringe ao projeto `flyhub`.
**Nunca** `docker stop`/`docker rm` por nome nem `docker system prune` — a
máquina tem containers de outros projetos rodando.

## Entrega do modelo

Uma pessoa **só** treina e entrega o `.pt`. Ela não edita código, não edita
configuração e não roda migration. O treino mora noutro repositório,
`modelo_visao_computacional_protecao_correia` (branch `entrega-beltsentinel`),
e o fluxo dela é: treina lá → `make evaluate && make export` → confere o badge
na tela Voo. **Sem reiniciar nada.**

O `make export` copia primeiro o `best.pt` e depois o `metrics.json` para a
pasta `models/` desta plataforma (padrão `../beltsentinel/models`;
`BELTSENTINEL_MODELS_DIR` troca o destino), com troca atômica de nome, recusa
um `metrics.json` que não seja daquele `best.pt` (sha256) e guarda o histórico
em `reports/entregas/` do repositório do modelo. Em produção nativa
`MODELS_DIR` no `.env` é o caminho **absoluto** dessa pasta; `/models` só
existe dentro de container. O `notebooks/treino-yolo.ipynb` continua como
alternativa, copiando os mesmos dois arquivos.

**Se um passo exigir mexer na aplicação, o desenho falhou** — corrija o desenho,
não acrescente instrução. Não existe endpoint de upload nem reinício: o vigia em
`services/model_service.py` percebe o arquivo, lê o `metrics.json`, grava em
`model_metrics` e publica `model.changed`.

Exceção conhecida, até a plataforma ler `limiar_recomendado` do
`metrics.json`: o limiar vem de `MODEL_CONF` no `.env` (padrão 0,25 no
`config.py`) e mudar exige reiniciar o backend. O modelo `Desprotegido`
entregue em 17/dez pede **0,5**. A tarefa que remove a exceção está em
`docs/tarefas/pos-modelo-desprotegido.md`.

Toggle e reload são ações **distintas**: `toggle` liga e desliga a inferência
mantendo os pesos em memória, `reload` relê o disco. Juntá-las impediria
comparar detecção ligada e desligada no mesmo voo. O toggle é persistido em
`app_settings` — reiniciar não religa o que foi desligado de propósito.

## Demonstração versus voo

Toda linha de `datasets`, `inspections`, `model_metrics` e `sap_notes` carrega
`source` (`seed` | `collected`), gravado no INSERT. Nunca deduza a origem por
data, id ou padrão de nome. `python -m app.db.seed --clear` e
`DELETE /api/v1/admin/seed` compartilham a mesma regra, em
`services/demo_data_service.py`.

O **modo de teste** da tela Voo é o mesmo problema um passo antes: ele exibe
`backend/data/samples/voo-exemplo.mp4` em laço no lugar do stream, e a coleta é
**bloqueada** enquanto estiver ligado — um dataset saído dali entraria no banco
indistinguível de uma coleta real. Aqui dá para impedir que os dados existam, e
é o que se faz. Ligar é decisão consciente e **nada desfaz durante a execução**
— demonstrar com o drone no ar é o caso mais comum. A limpeza do esquecimento
acontece no start: modo ativo mais stream real disponível é resíduo de outra
sessão. Não reintroduza vigia contínuo. O estado mora em `app_settings` e a
troca de fonte é mecânica, em `integrations/vision/`. Ver
`services/test_mode_service.py` e `docs/flight.md`.

## Autenticação

Uma senha única, compartilhada, vinda do `.env` (`AUTH_USER`/`AUTH_PASSWORD`).
Não há usuários, papéis nem perfis, e **não há como saber quem fez o quê** — a
decisão e o preço estão no ADR 007. Se surgir a necessidade de distinguir
pessoas, a resposta é um modelo de usuários de verdade, não um segundo
`AUTH_USER`.

O guarda é middleware ASGI puro, e não `@app.middleware("http")`: o
`BaseHTTPMiddleware` embrulha a resposta, e o MJPEG e o SSE não sobrevivem a
isso. Ele também precisa ficar **por dentro** do CORS — no Starlette o último
`add_middleware` é o mais externo, então em `main.py` o guarda vem primeiro.

## Ambiente

**Produção (o Alienware):** nativa, via systemd, em
`/home/jorgemetri/Desktop/git_repositories/beltsentinel`. `flyhub-backend`
(uvicorn, um worker) roda no `.venv` da raiz, criado pelo uv com Python 3.12 e
`--relocatable`, já com torch e ultralytics (`deploy/venv.sh --vision`);
`flyhub-mediamtx` é Docker dirigido pelo systemd; o nginx serve
`frontend/dist`; o Postgres é o container `flyhub-db-1` (volume
`flyhub_pgdata`). A operadora bloqueia 80/443 de entrada, então o site sai por
**Tailscale Funnel** (`https://beltsentinel.taild6484b.ts.net`); o RTMP do drone
entra pela 1935 mapeada no roteador (`flyhub-jorge.ddns.net`, DDNS feito pelo
próprio roteador). Guia: `docs/rodar/producao.md`.

**Nunca abra o Dev Container nesta máquina.** Ele usa o compose da raiz (projeto
`flyhub`) com `runServices: ["db", ...]` e `shutdownAction: "stopCompose"`:
recria o `flyhub-db-1` de produção com a 5432 publicada em todas as interfaces
(o `!override` para o loopback só existe em `deploy/docker-compose.prod.yml`), e
fechar o VS Code para o banco de produção. Pelo mesmo motivo, nada de
`docker compose up` sem o `-f deploy/docker-compose.prod.yml`, nem
`docker compose down -v` ou `docker volume rm/prune` — `flyhub_pgdata` é o
banco e `flyhub_appdata` guarda os datasets v0.7–v1.0.

**Desenvolvimento (outro PC):** Dev Container. Workspace em
`/workspaces/fly_hub_system-front_end-`, usuário `flyhub` (não-root). Banco em
`db:5432`. Frontend em container próprio na 5173. MediaMTX fica fora do
`runServices` do Dev Container (o serviço do Compose não tem profile) e
normalmente não está no ar em dev — as telas devem funcionar assim mesmo.

## Contexto que muda o julgamento

Isto não é greenfield, e a migração terminou. O protótipo M4TD
(`flyhub_connecting`) fazia MediaMTX, túnel, coleta, particionamento e SSE; tudo
isso foi portado para esta arquitetura. A pasta local foi removida e o código
dele fica no GitHub, congelado no commit `9e6b6d7`
(<https://github.com/jmetrimiranda/flyhub_connecting/tree/9e6b6d7>). Quando
uma decisão herdada parecer estranha, confira lá como o protótipo resolvia
antes de inventar do zero — e não volte a montá-lo no Dev Container.

## Pendências de decisão

- Coordenadas GPS via FlightHub Sync (MQTT) ainda não implementadas. Quando
  forem, exigem interpolação entre amostras (~0,5 Hz) e frames (30 fps), e
  compensação da defasagem do pipeline de vídeo.
- O M4TD media o impacto da coleta no FPS (antes × durante) e avisava acima de 20%
  de queda. Os mecanismos de proteção foram portados; a medição que confirma que
  eles funcionaram, não.
- O `metrics.json` traz o `weights.sha256` do `best.pt` que avaliou; a
  plataforma usa esse valor como versão (`best@<sha12>`) e o devolve em
  `/model`, mas não confere contra o arquivo carregado. Também não há
  exemplos de predição na tela Modelo. Ambos registrados em
  `docs/tarefas/pos-modelo-desprotegido.md`, junto com o limiar.

Resolvidas na migração das fases 2–4:

- **Proporções do split.** A nota de que o M4TD usava 50/2/7 estava errada — ele
  usa 70/15/15, igual a esta plataforma. O que divergia era a unidade do
  embargo: quadros lá, segundos aqui. As duas foram mantidas e são aplicadas em
  união, nunca menos que o protótipo descartava. Ver ADR 004.
- **`stream_path` no banco versus `FLYHUB_STREAM_PATH`.** A coluna foi removida;
  a configuração é a fonte única.
