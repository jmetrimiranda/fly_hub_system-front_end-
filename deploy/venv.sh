#!/usr/bin/env bash
# Cria ou atualiza o ambiente Python do backend: `.venv` na raiz do repositório.
#
#   deploy/venv.sh            # só a aplicação (o detector fica em passthrough)
#   deploy/venv.sh --vision   # + torch e ultralytics: inferência de verdade
#
# Roda como o usuário dono do repositório, NUNCA como root: um venv de root
# deixaria arquivos que o serviço (que roda como você) não consegue atualizar.
# O `install.sh` chama este script com `sudo -u <você> -H`.
#
# Idempotente: rodar de novo só instala o que falta. Usa o uv
# (https://docs.astral.sh/uv/) com Python 3.12 e `--relocatable`, para que
# renomear a pasta do repositório não quebre o venv; os pacotes vêm do cache do
# uv por hardlink, então numa máquina que já os tem quase não ocupa disco.
#
# Um venv que não abre NÃO é apagado aqui. Ele pode ser o que o serviço está
# usando neste momento; apagar sozinho derrubaria a produção sem aviso.
set -euo pipefail

die() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

VISION=0
VFLAG=""        # para repetir o comando certo nas mensagens
for arg in "$@"; do
    case "$arg" in
        --vision) VISION=1; VFLAG=" --vision" ;;
        -h|--help) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) die "argumento desconhecido: $arg (uso: deploy/venv.sh [--vision])" ;;
    esac
done

if [ "$(id -u)" -eq 0 ]; then
    die "não rode como root. Rode como o seu usuário: deploy/venv.sh$VFLAG"
fi

# `pwd -P`: o caminho físico. Se a pasta for alcançada por um link simbólico
# (a ponte de uma renomeação), é o caminho real que deve ir para o venv e para
# as mensagens.
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
[ -f "$R/backend/requirements.txt" ] || die "não achei $R/backend/requirements.txt"

if [ -z "${UV:-}" ]; then
    if [ -x "$HOME/.local/bin/uv" ]; then
        UV="$HOME/.local/bin/uv"
    else
        UV="$(command -v uv || true)"
    fi
fi
[ -n "$UV" ] && [ -x "$UV" ] || die "uv não encontrado. Instale com:
    curl -LsSf https://astral.sh/uv/install.sh | sh
e rode de novo (ou aponte UV=/caminho/do/uv)."

VENV="$R/.venv"
PY="$VENV/bin/python"

# --- 1. o venv --------------------------------------------------------------
if [ -e "$VENV" ] || [ -L "$VENV" ]; then
    if ! "$PY" -c '' 2>/dev/null; then
        die "o venv em $VENV existe mas não abre (Python ausente ou quebrado).
Este script não o apaga sozinho, porque o serviço pode estar usando-o. Faça:
    sudo systemctl stop flyhub-backend
    mv $VENV $VENV.quebrado-\$(date +%Y%m%d%H%M)
    $R/deploy/venv.sh$VFLAG
    sudo systemctl start flyhub-backend
e apague o .quebrado-* depois de conferir que tudo voltou."
    fi
    VER="$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
    say "venv existente em $VENV (Python $VER)"
    [ "$VER" = "3.12" ] || printf '    aviso: o recomendado é Python 3.12 (é nele que torch e ultralytics estão fixados).\n'
else
    say "criando o venv em $VENV (Python 3.12, relocável)"
    "$UV" venv --python 3.12 --seed --relocatable "$VENV"
fi

# --- 2. pacotes --------------------------------------------------------------
# `requirements*.txt` e não `-e backend`: é o mesmo arquivo que o Dockerfile
# usa, e o backend não é um pacote instalável (não há `[build-system]` no
# pyproject.toml). A aplicação é achada pelo `WorkingDirectory` da unidade.
ARGS=(-r "$R/backend/requirements.txt")
if [ "$VISION" -eq 1 ]; then
    # O requirements-vision.txt já inclui o requirements.txt.
    ARGS=(-r "$R/backend/requirements-vision.txt")
    # O ultralytics declara `opencv-python`, que grava a mesma pasta `cv2/` do
    # `opencv-python-headless`. Excluído da resolução, o cv2 fica de um pacote
    # só. O arquivo de exclusão é temporário porque é um detalhe deste script.
    EXC="$(mktemp)"
    trap 'rm -f "$EXC"' EXIT
    printf 'opencv-python\n' > "$EXC"
    ARGS+=(--excludes "$EXC")
    say "instalando a aplicação + visão (torch, ultralytics) — pode levar minutos"
else
    say "instalando a aplicação"
fi
"$UV" pip install --python "$PY" "${ARGS[@]}"

if "$UV" pip show --python "$PY" opencv-python >/dev/null 2>&1 \
    && "$UV" pip show --python "$PY" opencv-python-headless >/dev/null 2>&1; then
    printf '    aviso: opencv-python e opencv-python-headless estão instalados juntos\n'
    printf '    (os dois gravam cv2/). Para deixar só o headless:\n'
    printf '      %s pip uninstall --python %s opencv-python\n' "$UV" "$PY"
    printf '      %s pip install --python %s --reinstall-package opencv-python-headless -r %s\n' \
        "$UV" "$PY" "$R/backend/requirements.txt"
fi

# --- 3. conferência ----------------------------------------------------------
# A falta do `opencv-python` é proposital (ver acima) e o `uv pip check` a
# acusa; qualquer outra incompatibilidade é erro.
if ! CHECK="$("$UV" pip check --python "$PY" 2>&1)"; then
    OUTRAS="$(printf '%s\n' "$CHECK" | grep -E '^The package|conflict' \
        | grep -v 'requires `opencv-python' || true)"
    if [ -n "$OUTRAS" ] || ! grep -q 'requires `opencv-python' <<<"$CHECK"; then
        printf '%s\n' "$CHECK" >&2
        die "uv pip check encontrou dependência incompatível (acima)"
    fi
    say "uv pip check: só falta o opencv-python, de propósito (o cv2 vem do headless)"
fi

# "Compilar não é validar" (CLAUDE.md): a prova é importar a aplicação.
# PYTHONDONTWRITEBYTECODE para não deixar __pycache__ como efeito colateral.
(cd "$R/backend" && PYTHONDONTWRITEBYTECODE=1 "$PY" -c "from app.main import app") \
    || die "o venv instalou, mas 'from app.main import app' falhou (rode em $R/backend para ver o erro)"
if [ "$VISION" -eq 1 ]; then
    (cd "$R/backend" && PYTHONDONTWRITEBYTECODE=1 "$PY" -c \
        "import cv2, torch, ultralytics; print('    torch', torch.__version__, '| CUDA', torch.version.cuda, '| GPU disponível:', torch.cuda.is_available(), '| ultralytics', ultralytics.__version__, '| cv2', cv2.__version__)") \
        || die "torch/ultralytics não importam neste venv"
fi
say "venv pronto: $VENV"
