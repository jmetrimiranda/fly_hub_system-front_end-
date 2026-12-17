#!/usr/bin/env bash
# Instala (ou atualiza) o BeltSentinel como serviço desta máquina.
#
# Idempotente: rodar de novo depois de um `git pull` é o caminho normal de
# atualização. Cada passo confere o que já existe antes de refazer.
#
#   sudo ./deploy/install.sh
#   sudo ./deploy/install.sh --skip-certbot     # atualização, sem tocar no TLS
#   sudo ./deploy/install.sh --vision           # + torch/ultralytics (inferência)
#   sudo CERTBOT_EMAIL=voce@dominio ./deploy/install.sh   # primeira emissão
#
# As opções combinam: `--skip-certbot --vision` é a atualização de produção.
#
# O guia completo — portas do roteador, reserva de DHCP, como parar tudo — está
# em docs/rodar/producao.md. Este script é a parte automatizável dele; o que
# depende do roteador e do provedor de DNS não é.
set -euo pipefail

DOMAIN="${FLYHUB_DOMAIN:-flyhub-jorge.ddns.net}"
# `pwd -P`: o caminho físico. Rodado através de um link simbólico (a ponte de
# uma renomeação de pasta), `pwd` gravaria o caminho do link em /etc, e as
# unidades quebrariam no dia em que a ponte saísse.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
CERT="/etc/letsencrypt/live/$DOMAIN/fullchain.pem"

say()  { printf '\n\033[36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33m    %s\033[0m\n' "$*"; }
die()  { printf '\033[31mERRO: %s\033[0m\n' "$*" >&2; exit 1; }

SKIP_CERTBOT=0
VISION=""
for arg in "$@"; do
    case "$arg" in
        --skip-certbot) SKIP_CERTBOT=1 ;;
        --vision)       VISION=1 ;;
        *) die "opção desconhecida: $arg (aceitas: --skip-certbot, --vision)" ;;
    esac
done

[ "$(id -u)" -eq 0 ] || die "rode com sudo — o script escreve em /etc"

# Quem vai ser dono dos serviços. `SUDO_USER` é quem chamou o sudo; rodar como
# root direto não dá para adivinhar, e um serviço rodando como root seria uma
# escolha, não um descuido.
OWNER="${SUDO_USER:-}"
[ -n "$OWNER" ] || die "rode via sudo a partir do seu usuário, não como root direto"
grep -qw docker <<<"$(id -nG "$OWNER")" || die "$OWNER precisa estar no grupo docker (usermod -aG docker $OWNER)"

say "Repositório: $ROOT"
say "Domínio: $DOMAIN"

# --- 1. pré-requisitos -------------------------------------------------------
say "Conferindo pré-requisitos"
for cmd in docker nginx python3 node npm; do
    command -v "$cmd" >/dev/null || die "$cmd não encontrado"
done
docker compose version >/dev/null 2>&1 || die "o plugin 'docker compose' não está instalado"
# A emissão do certificado precisa do e-mail da conta no Let's Encrypt (avisos
# de expiração). Vem do ambiente, não fixo no script, e é conferido aqui, antes
# de qualquer mudança: descobrir a falta dele no meio deixaria o nginx na
# configuração de arranque.
if [ ! -f "$CERT" ] && [ "$SKIP_CERTBOT" -eq 0 ] && [ -z "${CERTBOT_EMAIL:-}" ]; then
    die "não há certificado e CERTBOT_EMAIL está vazio: sudo CERTBOT_EMAIL=voce@dominio ./deploy/install.sh (ou --skip-certbot)"
fi
[ -f "$ROOT/.env" ] || die "$ROOT/.env não existe. Copie de .env.example e preencha."

# O .env é o único lugar com segredo, e ele nunca entra no Git. Uma permissão
# frouxa aqui expõe a senha da aplicação a qualquer conta da máquina.
chown "$OWNER:$OWNER" "$ROOT/.env"
chmod 600 "$ROOT/.env"

grep -q '^AUTH_PASSWORD=.\+' "$ROOT/.env" || die "AUTH_PASSWORD vazia no .env — ninguém conseguiria entrar"
grep -q '^AUTH_PASSWORD=31415926$' "$ROOT/.env" && \
    warn "AUTH_PASSWORD ainda é a do .env.example. Troque antes de expor a aplicação."
grep -q '^SECRET_KEY=.\+' "$ROOT/.env" || \
    warn "SECRET_KEY vazia: as sessões abertas vão cair a cada reinício do backend."

# --- 2. backend: venv --------------------------------------------------------
say "Ambiente Python do backend"
# Como o dono, nunca root, e com a HOME dele (`-H`): é lá que moram o uv e o
# cache de pacotes. O venv.sh é idempotente e se recusa a apagar um venv
# quebrado — nesse caso ele para aqui e diz o que fazer.
sudo -u "$OWNER" -H "$ROOT/deploy/venv.sh" ${VISION:+--vision}

# --- 3. frontend: build estático --------------------------------------------
say "Build do frontend"
# `npm ci` e não `install`: em produção o que vale é o lockfile, não a
# resolução de hoje. O `.env.production` do repositório faz `VITE_API_BASE_URL`
# sair relativo, servido pela mesma origem que a página.
sudo -u "$OWNER" npm --prefix "$ROOT/frontend" ci
sudo -u "$OWNER" npm --prefix "$ROOT/frontend" run build
[ -f "$ROOT/frontend/dist/index.html" ] || die "o build não gerou frontend/dist/index.html"

# O nginx roda como www-data e precisa **atravessar** os diretórios até o dist.
# Numa home com 0700 o build fica invisível para ele, e o sintoma é 403 sem
# explicação nenhuma no log de erro além de "Permission denied".
chmod o+x "$ROOT" "$ROOT/frontend" || true
if ! sudo -u www-data test -r "$ROOT/frontend/dist/index.html"; then
    warn "www-data não consegue ler $ROOT/frontend/dist — confira as permissões"
    warn "do caminho inteiro até a home. Sem isso o nginx devolve 403."
fi

# --- 4. unidades systemd -----------------------------------------------------
say "Unidades systemd"
for unit in flyhub-mediamtx flyhub-backend; do
    sed -e "s|__ROOT__|$ROOT|g" -e "s|__USER__|$OWNER|g" \
        "$ROOT/deploy/systemd/$unit.service.template" > "/etc/systemd/system/$unit.service"
done
systemctl daemon-reload
systemctl enable --now flyhub-mediamtx.service

# --- 5. nginx ----------------------------------------------------------------
install -d -o www-data -g www-data /var/www/certbot

install_nginx() {   # $1 = template
    sed -e "s|__ROOT__|$ROOT|g" -e "s|__DOMAIN__|$DOMAIN|g" \
        "$ROOT/deploy/nginx/$1" > /etc/nginx/sites-available/flyhub.conf
    ln -sf /etc/nginx/sites-available/flyhub.conf /etc/nginx/sites-enabled/flyhub.conf
    # O site padrão do Debian responde na 80 em `default_server` e sequestraria
    # o desafio do certbot.
    rm -f /etc/nginx/sites-enabled/default
    nginx -t
    systemctl reload nginx || systemctl start nginx
}

if [ ! -f "$CERT" ] && [ "$SKIP_CERTBOT" -eq 0 ]; then
    say "Ainda não há certificado — subindo o nginx só com HTTP"
    # A definitiva referencia o certificado, e o nginx se recusa a subir
    # apontando para um arquivo que não existe. O certbot, por sua vez, precisa
    # do nginx no ar para responder ao desafio. Daí a configuração de arranque.
    install_nginx flyhub-bootstrap.conf.template

    command -v certbot >/dev/null || die "certbot não encontrado (apt install certbot)"
    say "Emitindo o certificado para $DOMAIN"
    warn "A porta 80 precisa estar encaminhada no roteador ANTES deste passo."
    warn "O Let's Encrypt tem limite de tentativas: 5 falhas por hora, por domínio."
    read -r -p "    A 80 já está encaminhada e o domínio resolve para esta casa? [s/N] " ok
    [ "$ok" = "s" ] || die "encaminhe a 80 e rode de novo (ou use --skip-certbot)"

    # `--webroot`, e não `--nginx`: o plugin do nginx REESCREVE a configuração,
    # e levaria embora os blocos de MJPEG e SSE — que são justamente a parte que
    # não pode ser gerada automaticamente.
    #
    # O webroot exige a porta 80 alcançável de fora. No Alienware a operadora
    # bloqueia 80 e 443 de entrada: lá o site sai pelo Tailscale Funnel, que
    # termina o TLS com certificado próprio, e este passo não se aplica — use
    # `--skip-certbot` (docs/rodar/producao.md).
    certbot certonly --webroot -w /var/www/certbot -d "$DOMAIN" \
        --non-interactive --agree-tos -m "${CERTBOT_EMAIL:?defina CERTBOT_EMAIL}"
fi

if [ -f "$CERT" ]; then
    say "nginx com TLS"
    install_nginx flyhub.conf.template
    # O certbot instala o próprio timer; renovar é problema dele. O que ele não
    # sabe é que o nginx precisa reler o certificado novo.
    install -d /etc/letsencrypt/renewal-hooks/deploy
    printf '#!/bin/sh\nsystemctl reload nginx\n' \
        > /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
    chmod +x /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
    systemctl enable --now certbot.timer 2>/dev/null || \
        warn "certbot.timer não encontrado — confira se a renovação automática está ativa"
else
    warn "sem certificado: a aplicação NÃO está sendo servida (só o 503 de arranque)."
    warn "Rode 'sudo ./deploy/install.sh' de novo quando a porta 80 estiver encaminhada."
fi

# --- 6. backend --------------------------------------------------------------
say "Subindo o backend"
systemctl enable flyhub-backend.service
# Tolerante de propósito: um backend que não sobe precisa terminar o script com
# a instrução de onde olhar, não com um `set -e` mudo no meio.
systemctl restart flyhub-backend.service || warn "a unidade não subiu"

sleep 3
if curl -sf localhost:8000/api/v1/health >/dev/null; then
    say "Backend respondendo."
else
    warn "o backend não respondeu ainda. Veja: journalctl -u flyhub-backend -n 50"
fi

cat <<FIM

  Pronto.

    https://$DOMAIN

  Conferir:   systemctl status flyhub-backend flyhub-mediamtx nginx
  Logs:       journalctl -u flyhub-backend -f
  Parar tudo: sudo systemctl stop flyhub-backend flyhub-mediamtx nginx

  Nesta máquina, NÃO suba o serviço 'mediamtx' do docker-compose.yml (nem
  'docker compose up' sem nomear o serviço): ele disputa as portas 1935, 8554
  e 9997 com o flyhub-mediamtx. O Compose aqui é só para o banco, sempre com
  -f deploy/docker-compose.prod.yml.

  Publicação atrás de operadora que bloqueia 80/443: Tailscale Funnel
  apontando para https+insecure://localhost:443 ('tailscale funnel status').

FIM
