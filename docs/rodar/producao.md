# A aplicação em produção

Guia da instalação que fica de pé sozinha: sobe no boot, responde por HTTPS e
continua no ar depois de fechar o terminal.

Para desenvolver, veja [Como rodar](index.md) — são caminhos **diferentes**, e
misturá-los quebra os dois.

!!! danger "Um MediaMTX por máquina"
    O `start.sh` do M4TD e a unidade `flyhub-mediamtx` sobem, cada um, um
    MediaMTX que quer as portas 1935, 8554 e 9997. **Nunca os dois na mesma
    máquina.** O segundo a subir falha na abertura das portas, ou — pior —
    sobe parcialmente e o backend passa a conversar com o broker errado.

    Em produção: só a unidade. O `start.sh` continua existindo para a máquina
    de desenvolvimento.

## O que muda em relação ao desenvolvimento

| | Desenvolvimento | Produção |
| --- | --- | --- |
| Frontend | Vite em modo dev, porta 5173 | `dist/` estático servido pelo nginx |
| Backend | `uvicorn --reload` no terminal | `flyhub-backend.service` |
| MediaMTX | `./start.sh` do M4TD | `flyhub-mediamtx.service` |
| Postgres | Docker Compose | Docker Compose (não muda) |
| Endereço da API | `http://localhost:8000/api/v1` | `/api/v1`, mesma origem |
| CORS | Necessário | **Desligado** — não há origem cruzada |
| TLS | Não há | Let's Encrypt, renovação automática |

```mermaid
flowchart TB
    net["Internet"] -->|443| nginx
    net -->|1935 RTMP| mtx["flyhub-mediamtx<br/>(Docker, systemd)"]
    nginx -->|"/"| dist["frontend/dist<br/>estático"]
    nginx -->|"/api/"| be["flyhub-backend<br/>uvicorn 127.0.0.1:8000"]
    be -->|"RTSP 127.0.0.1:8554"| mtx
    be -->|"127.0.0.1:5432"| pg["Postgres<br/>(Docker)"]
```

---

## Pré-requisitos

### 1. Reserva de DHCP — faça isto primeiro

**Sem isto a instalação quebra em silêncio.** O roteador encaminha as portas
para um endereço IP fixo (`192.168.3.38`). Se o DHCP renovar e der outro IP a
esta máquina, o encaminhamento passa a apontar para o vazio: o domínio continua
resolvendo, o navegador continua tentando, e o resultado é uma espera até o
tempo esgotar. Nada no log de nenhuma máquina diz o que aconteceu.

No roteador, procure por *DHCP* → *Reserva de endereço* (ou *Address
Reservation*, *Static Lease*, *DHCP Binding* — o nome varia). Amarre o MAC desta
máquina ao `192.168.3.38`.

```bash
# 🖥️ HOST — o MAC e o IP atual desta máquina
ip -brief address show
```

Confirme depois de reiniciar o roteador: o IP tem que ser o mesmo.

### 2. Encaminhamento de portas

| Porta | Para quê | Já existia? |
| --- | --- | --- |
| 80 | Emissão e renovação do certificado | Não — acrescente |
| 443 | A aplicação | Não — acrescente |
| 1935 | RTMP do drone, vindo do FlightHub | Sim |

Todas para `192.168.3.38`.

!!! warning "Não encaminhe mais nada"
    **8000** (backend), **5432** (Postgres), **8554** (RTSP) e **9997** (API do
    MediaMTX) não podem sair para a internet. A instalação já as prende ao
    `127.0.0.1` desta máquina — a unidade do MediaMTX publica RTSP e API só no
    loopback, o `deploy/docker-compose.prod.yml` faz o mesmo com a 5432, e o
    uvicorn escuta em `127.0.0.1`. Encaminhar qualquer uma delas desfaz isso.

### 3. DNS

`flyhub-jorge.ddns.net` precisa resolver para o IP público desta casa, e o
cliente de DDNS precisa estar acompanhando as trocas.

```bash
# 🖥️ HOST
dig +short flyhub-jorge.ddns.net
curl -s ifconfig.me    # tem que dar o mesmo
```

### 4. Pacotes

```bash
# 🖥️ HOST
sudo apt install nginx certbot python3-venv
```

Docker e o plugin `docker compose` já estão instalados (o desenvolvimento os
usa). O usuário precisa estar no grupo `docker`.

---

## O `.env` de produção

Mesmo arquivo, valores diferentes. Comece do `.env.example` e ajuste:

```bash
# --- diferenças de produção -------------------------------------------------

# O backend roda nativo; `db` só resolve dentro da rede do Compose.
DATABASE_URL=postgresql+asyncpg://flyhub:flyhub@localhost:5432/flyhub

# `/data` é volume do Docker e não existe fora do container. A unidade cria
# `/var/lib/flyhub` com StateDirectory= e dono certo.
DATA_ROOT=/var/lib/flyhub
DATASETS_DIR=/var/lib/flyhub/datasets

# Página e API na mesma origem: não há CORS a autorizar. Vazio desliga o
# middleware inteiro.
CORS_ORIGINS=

# O broker é local.
MEDIAMTX_API_URL=http://localhost:9997
MEDIAMTX_RTSP_URL=rtsp://localhost:8554
FLIGHT_SOURCE=real

# O endereço fixo que o operador cola no FlightHub.
FLYHUB_PUBLIC_HOST=flyhub-jorge.ddns.net

# TROQUE. O par do .env.example é público — está no repositório.
AUTH_USER=porto
AUTH_PASSWORD=<uma senha de verdade>
AUTH_COOKIE_SECURE=auto

# Sem ela as sessões caem a cada reinício do backend.
SECRET_KEY=<gere abaixo>
```

```bash
# 🖥️ HOST
python3 -c "import secrets,base64;print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

`MODELS_DIR` continua apontando para a pasta `models/` do repositório — é lá que
quem treina copia o `best.pt`, e o caminho tem que existir na árvore do projeto.

---

## Instalar

```bash
# 🖥️ HOST, na raiz do repositório
sudo ./deploy/install.sh
```

O script é idempotente: rodar de novo depois de um `git pull` é o caminho normal
de atualização. Ele confere os pré-requisitos, cria o ambiente Python, gera o
`dist/`, escreve as unidades systemd e a configuração do nginx, emite o
certificado e sobe tudo.

A emissão do certificado tem uma sequência que parece torta e não é:

1. O nginx sobe com uma configuração **só de HTTP**, servindo o desafio do
   certbot e um `503` para o resto.
2. O certbot emite o certificado por essa rota.
3. O nginx troca para a configuração definitiva, com TLS.

O motivo é circular: a configuração definitiva referencia o certificado, e o
nginx se recusa a subir apontando para um arquivo que não existe — mas o certbot
precisa do nginx no ar para provar o domínio.

!!! tip "Atualizar sem tocar no TLS"
    ```bash
    sudo ./deploy/install.sh --skip-certbot
    ```
    O Let's Encrypt limita tentativas por domínio (5 falhas por hora). Numa
    atualização de rotina não há razão para chegar perto disso.

---

## Conferir

```bash
# 🖥️ HOST
systemctl status flyhub-mediamtx flyhub-backend nginx
journalctl -u flyhub-backend -f
```

O roteiro que importa, da rede local:

1. `sudo systemctl restart flyhub-backend` → a aplicação volta sozinha
2. `https://flyhub-jorge.ddns.net` → tela de login, cadeado válido
3. Login → vídeo ao vivo **por vários minutos**, sem travar
4. Telemetria chegando continuamente
5. `http://flyhub-jorge.ddns.net` → redireciona para HTTPS
6. Reiniciar a máquina → tudo volta sem intervenção
7. De fora da rede — celular em 4G — mesmo comportamento

**O passo 3 é o que mais falha.** Assista de verdade; um quadro não prova nada,
porque o modo de falha é o vídeo parar depois de alguns segundos.

Se quiser medir em vez de olhar:

```bash
# 🖥️ HOST — entra e mede 30 s de vídeo
curl -s -c /tmp/c -X POST https://flyhub-jorge.ddns.net/api/v1/auth/login \
  -H 'content-type: application/json' \
  -d '{"username":"porto","password":"SUA-SENHA"}' >/dev/null

timeout 30 curl -s -b /tmp/c https://flyhub-jorge.ddns.net/api/v1/flight/stream -o /tmp/v.bin &
for i in $(seq 1 10); do sleep 3; stat -c%s /tmp/v.bin; done
```

Os números têm que crescer **de forma constante**. Um salto grande só no fim é
o nginx bufferizando, e significa que a configuração instalada não é a deste
repositório.

---

## Como parar tudo

```bash
# 🖥️ HOST
sudo systemctl stop flyhub-backend flyhub-mediamtx nginx     # para agora
sudo systemctl disable flyhub-backend flyhub-mediamtx        # não volta no boot
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml stop db
```

Para voltar, `enable --now` nas duas unidades. Para desinstalar de vez:

```bash
# 🖥️ HOST
sudo systemctl disable --now flyhub-backend flyhub-mediamtx
sudo rm /etc/systemd/system/flyhub-{backend,mediamtx}.service
sudo rm /etc/nginx/sites-enabled/flyhub.conf /etc/nginx/sites-available/flyhub.conf
sudo systemctl daemon-reload && sudo systemctl reload nginx
```

Os dados ficam: o volume do Postgres e `/var/lib/flyhub` não são tocados.

---

## Problemas conhecidos

### O vídeo trava depois de alguns segundos

O sintoma clássico de `proxy_buffering` ligado. Confirme que a configuração
instalada tem os blocos `location = /api/v1/flight/stream` e
`location = /api/v1/flight/events`:

```bash
# 🖥️ HOST
grep -c proxy_buffering /etc/nginx/sites-enabled/flyhub.conf   # tem que dar 2
```

Se der zero, alguém rodou `certbot --nginx`: o plugin **reescreve** a
configuração e leva os dois blocos embora. Use sempre `certbot certonly
--webroot`, que é o que o instalador faz. Para consertar:
`sudo ./deploy/install.sh --skip-certbot`.

### A telemetria para de chegar

Mesma causa, mesma verificação. O SSE fica em silêncio entre eventos, e um
`proxy_read_timeout` curto interpreta silêncio como conexão morta — daí o
`1h` no bloco dele, muito acima do heartbeat de 15 s do backend.

### O login funciona e a sessão não gruda

O cookie está saindo sem `Secure` num site HTTPS, ou com `Secure` num acesso
HTTP. Confira que o uvicorn está com `--proxy-headers`:

```bash
# 🖥️ HOST
systemctl cat flyhub-backend | grep proxy-headers
curl -sI https://flyhub-jorge.ddns.net/api/v1/auth/me | grep -i set-cookie
```

Sem `--proxy-headers` o backend vê `http` mesmo com o TLS terminado no nginx.
`AUTH_COOKIE_SECURE=true` no `.env` força enquanto isso não for corrigido, mas é
remendo — a causa é o proxy.

### Cinco erros de login trancam todo mundo

O bloqueio conta por IP, e sem `--proxy-headers` o IP que o backend enxerga é
sempre o do nginx (`127.0.0.1`). Mesma correção.

### 403 na página inicial

O nginx roda como `www-data` e precisa **atravessar** os diretórios até
`frontend/dist`. Numa home com `0700`, o build fica invisível para ele.

```bash
# 🖥️ HOST
sudo -u www-data test -r $PWD/frontend/dist/index.html && echo ok || echo "sem permissão"
```

O instalador avisa quando detecta isso, mas não corrige sozinho — mexer nas
permissões da home de alguém não é decisão de script.

### `Postgres nao respondeu em 60 s` no arranque

Depois de um boot, o Docker pode demorar mais que a unidade espera. A unidade
tem `Restart=always` e tenta de novo; se persistir:

```bash
# 🖥️ HOST
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml logs db
```

### Um worker só, e isso é de propósito

`flyhub-backend.service` sobe o uvicorn com `--workers 1`. **Não aumente.**

A aplicação tem estado que vive no processo: o `EventBus` do SSE, o leitor de
vídeo e o slot de quadros, o gravador da coleta, o detector, o modo de teste e o
contador de tentativas de login. Com dois workers, um evento publicado em um não
chega ao navegador ligado no outro, dois leitores abririam o mesmo RTSP, e o
modo de teste ligaria pela metade. O limite está registrado no
[ADR 002](../decisions/002-realtime-sse.md); passar dele exige Redis Pub/Sub,
não uma flag.

Para o alcance pretendido — uma pessoa acessando de fora — um worker é folgado.

---

## O que está exposto, e o que não está

| Porta | Interface | Alcance |
| --- | --- | --- |
| 443 | todas | Internet — a aplicação |
| 80 | todas | Internet — redireciona e renova o certificado |
| 1935 | todas | Internet — o drone publica aqui |
| 8000 | `127.0.0.1` | Só esta máquina (uvicorn) |
| 8554 | `127.0.0.1` | Só esta máquina (RTSP) |
| 9997 | `127.0.0.1` | Só esta máquina (API do MediaMTX) |
| 5432 | `127.0.0.1` | Só esta máquina (Postgres) |

Uma limitação assumida: **a 1935 aceita publicação sem credencial.** Quem
souber o domínio pode publicar no path, e o sintoma seria o operador ver um
vídeo que não é o do drone dele. A URL que se cola no FlightHub não leva usuário
nem senha hoje, e mudar isso mudaria o fluxo de campo. A correção, se um dia
importar, está anotada em `deploy/mediamtx.yml`.

---

## Os arquivos

| Arquivo | O que é |
| --- | --- |
| `deploy/install.sh` | Instala e atualiza. Idempotente |
| `deploy/nginx/flyhub.conf.template` | A configuração real, com MJPEG e SSE |
| `deploy/nginx/flyhub-bootstrap.conf.template` | Só HTTP, para a primeira emissão |
| `deploy/systemd/flyhub-backend.service.template` | uvicorn, com espera pelo Postgres |
| `deploy/systemd/flyhub-mediamtx.service.template` | O broker, em Docker |
| `deploy/wait-for-db.sh` | Sobe o Postgres e espera ele aceitar conexão |
| `deploy/mediamtx.yml` | Configuração do broker em produção |
| `deploy/docker-compose.prod.yml` | Prende a 5432 ao loopback |
| `frontend/.env.production` | `VITE_API_BASE_URL=/api/v1` (relativo) |

Os `.template` levam `__ROOT__`, `__DOMAIN__` e `__USER__`, substituídos na
instalação. **Edite os templates, nunca a cópia em `/etc`** — a próxima
atualização sobrescreve a cópia sem avisar.
