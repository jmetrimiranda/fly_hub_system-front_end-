#!/usr/bin/env bash
# Sobe o Postgres e espera ele ACEITAR CONEXÃO. Chamado pelo
# `ExecStartPre` de flyhub-backend.service.
#
#   ./deploy/wait-for-db.sh <raiz-do-repositório> [segundos]
#
# Existe como script, e não como uma linha na unidade, por dois motivos:
#
#   * `$` em linha `Exec=` do systemd é expansão de variável dele, não do
#     shell. Um `$(seq 1 60)` ali é a classe de erro que passa na revisão e
#     falha no primeiro boot — que é o pior lugar para descobrir.
#   * Assim dá para rodar à mão quando o arranque falha, e ver o que ele vê.
#
# Container "de pé" não é o mesmo que Postgres "aceitando conexão". Sem esta
# espera, o primeiro arranque depois de um boot pega o banco ainda inicializando
# e morre com "connection refused" — e a unidade entra em ciclo de restart até o
# Postgres ganhar a corrida por acaso.
set -euo pipefail

ROOT="${1:?uso: wait-for-db.sh <raiz-do-repositorio> [segundos]}"
LIMITE="${2:-60}"

COMPOSE=(docker compose -f "$ROOT/docker-compose.yml" -f "$ROOT/deploy/docker-compose.prod.yml")

# Idempotente: com o container já de pé, não faz nada.
"${COMPOSE[@]}" up -d db

i=0
while [ "$i" -lt "$LIMITE" ]; do
    if "${COMPOSE[@]}" exec -T db pg_isready -q; then
        exit 0
    fi
    i=$((i + 1))
    sleep 1
done

echo "wait-for-db: o Postgres não respondeu em ${LIMITE}s." >&2
echo "  docker compose -f $ROOT/docker-compose.yml -f $ROOT/deploy/docker-compose.prod.yml logs db" >&2
exit 1
