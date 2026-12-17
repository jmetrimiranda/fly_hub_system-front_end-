# A aplicação em produção

Guia da instalação que fica de pé sozinha: sobe no boot, responde por HTTPS e
continua no ar depois de fechar o terminal.

Hoje ela roda no Alienware, em
`/home/jorgemetri/Desktop/git_repositories/beltsentinel`, e sai para a internet
em **<https://beltsentinel.taild6484b.ts.net>**, publicada pelo Tailscale
Funnel. O drone publica o vídeo em
`rtmp://flyhub-jorge.ddns.net:1935/live/m4td`.

Para desenvolver, veja [Como rodar](index.md). São caminhos **diferentes**, e
misturá-los quebra os dois.

!!! danger "Nunca abra o Dev Container nesta máquina"
    O `.devcontainer/devcontainer.json` usa o `docker-compose.yml` da raiz
    (projeto `flyhub`), com `runServices: ["db", ...]` e
    `shutdownAction: "stopCompose"`. Abrir o Dev Container aqui **recria o
    `flyhub-db-1` de produção** com a 5432 publicada em todas as interfaces (o
    `!override` que prende a porta ao loopback só existe em
    `deploy/docker-compose.prod.yml`). Fechar o VS Code depois **para o banco**
    de produção.

    Pela mesma razão: nada de `docker compose up` sem
    `-f deploy/docker-compose.prod.yml`, e **nunca** `docker compose down -v`,
    `docker volume rm` ou `docker volume prune`. O volume `flyhub_pgdata` é o
    banco, e o `flyhub_appdata` guarda os datasets v0.7–v1.0.

!!! danger "Um MediaMTX por máquina"
    A unidade `flyhub-mediamtx` e o serviço `mediamtx` do `docker-compose.yml`
    (que não tem profile: sobe com qualquer `docker compose up` sem nome de
    serviço) querem as mesmas portas: 1935, 8554 e 9997. **Nunca os
    dois na mesma máquina.** O segundo a subir falha ao abrir as portas ou, pior,
    sobe pela metade, e o backend passa a conversar com o broker errado.

    Em produção, só a unidade. O serviço do Compose é para a máquina de
    desenvolvimento.

## O que muda em relação ao desenvolvimento

| | Desenvolvimento | Produção |
| --- | --- | --- |
| Frontend | Vite em modo dev, porta 5173 | `dist/` estático servido pelo nginx |
| Backend | `uvicorn --reload` no terminal | `flyhub-backend.service` |
| Python | imagem do Dev Container | `.venv` do uv, Python 3.12, `--relocatable` |
| MediaMTX | serviço `mediamtx` do Compose | `flyhub-mediamtx.service` |
| Postgres | Docker Compose | Docker Compose, porta presa ao loopback |
| Endereço da API | `http://localhost:8000/api/v1` | `/api/v1`, mesma origem |
| CORS | Necessário | **Desligado**: não há origem cruzada |
| Publicação | `localhost` | Tailscale Funnel → nginx na 443 |
| Certificado público | Não há | O do Tailscale (`*.ts.net`), renovado por ele |

```mermaid
flowchart TB
    nav["Navegador<br/>(qualquer rede)"] -->|"HTTPS beltsentinel.taild6484b.ts.net"| funnel["Tailscale Funnel<br/>(relays do Tailscale)"]
    funnel -->|"conexão de saída do tailscaled<br/>https+insecure://localhost:443"| nginx
    drone["FlightHub / drone"] -->|"RTMP flyhub-jorge.ddns.net:1935<br/>NAT no roteador"| mtx["flyhub-mediamtx<br/>(Docker, systemd)"]
    nginx -->|"/"| dist["frontend/dist<br/>estático"]
    nginx -->|"/api/"| be["flyhub-backend<br/>uvicorn 127.0.0.1:8000"]
    be -->|"RTSP 127.0.0.1:8554"| mtx
    be -->|"127.0.0.1:5432"| pg["Postgres<br/>(Docker)"]
```

---

## Rede e publicação

### Por que Funnel, e não a 443 do roteador

**A operadora bloqueia as portas 80 e 443 de entrada.** O mapeamento no
roteador pode estar certo e, mesmo assim, de fora da rede a 443 dá timeout. Sem
a 80 também não há emissão de certificado por HTTP-01.

O Tailscale Funnel inverte a direção. O `tailscaled` desta máquina mantém uma
conexão **de saída** com os relays do Tailscale. Eles recebem o HTTPS público em
`beltsentinel.taild6484b.ts.net`, com certificado próprio e renovação
automática, e entregam a requisição ao nginx local. Nenhuma porta de entrada é
necessária para o site.

O RTMP do drone **não** passa pelo Funnel: ele continua entrando pela 1935,
que a operadora não bloqueia e o roteador encaminha.

### Tailscale Funnel

**Uma vez só, com sudo:** dê ao seu usuário o controle do `tailscaled`. Depois
disso, nenhum comando abaixo precisa de sudo.

```bash
# 🖥️ HOST
sudo tailscale set --operator=$USER
```

No painel do Tailscale, o tailnet precisa ter os certificados HTTPS ligados e o
atributo `funnel` liberado para este nó. Se faltar algum dos dois, o próprio
`tailscale funnel` imprime o link para habilitar.

**Ligar.** O `--bg` grava a configuração no `tailscaled`, e ela sobrevive a
reinício da máquina:

```bash
# 🖥️ HOST
tailscale funnel --bg https+insecure://localhost:443
```

**Conferir:**

```bash
# 🖥️ HOST
tailscale funnel status
```

```text
# Funnel on:
#     - https://beltsentinel.taild6484b.ts.net

https://beltsentinel.taild6484b.ts.net (Funnel on)
|-- / proxy https+insecure://localhost:443
```

**Desligar:**

```bash
# 🖥️ HOST
tailscale funnel --https=443 off    # tira só esta publicação
tailscale funnel reset              # apaga toda a configuração de serve/funnel
```

Por que `https+insecure://localhost:443`, e não `http://localhost:80`:

- **A 80 do nginx só redireciona para `https://$host`.** Pelo Funnel, isso
  manda o navegador de volta ao próprio Funnel, em laço.
- **A 443 do nginx é a configuração completa**, com os blocos do MJPEG e do SSE
  sem buffer.
- **O `+insecure` faz o Funnel aceitar o certificado local sem conferir.** Esse
  certificado é do `flyhub-jorge.ddns.net` e está vencido. O trecho é
  `localhost` e não sai da máquina.
- O `server_name` do nginx é `flyhub-jorge.ddns.net`. Como esse é o único
  servidor na 443, ele também atende o `Host: beltsentinel.taild6484b.ts.net`
  que o Funnel repassa.

O nome `beltsentinel` é o nome da máquina no tailnet. Se ela for renomeada no
painel do Tailscale, o endereço público muda junto.

### Roteador Huawei AX2S (`192.168.3.1`)

O painel fica em <http://192.168.3.1>. **Não resete o roteador:** o reset apaga
o login PPPoE da operadora e derruba a internet. Os nomes dos menus variam com o
firmware.

| O que | Configuração | Por quê |
| --- | --- | --- |
| Reserva de DHCP | MAC `b8:f7:75:fe:71:5d` → `192.168.3.38` | o NAT aponta para um IP fixo (ver abaixo) |
| NAT 1935/TCP | externa 1935 → `192.168.3.38:1935` | RTMP do drone, vindo do FlightHub |
| NAT 443/TCP | **só se um dia a operadora liberar a 443** → `192.168.3.38:443` | hoje é inútil: o site sai pelo Funnel |
| Gerência remota | desligada; se precisar dela, na **8443** e com senha forte | o painel do roteador não pode ocupar a 443 nem ficar aberto à toa |
| DDNS | No-IP, hostname `flyhub-jorge.ddns.net`, no próprio roteador | o IP público muda a cada reconexão da operadora |

**Sem a reserva de DHCP, a instalação quebra em silêncio.** Se o DHCP renovar e
der outro IP a esta máquina, o encaminhamento da 1935 passa a apontar para o
vazio. O domínio continua resolvendo, o drone continua tentando, e nada no log
de nenhuma máquina diz o que aconteceu.

```bash
# 🖥️ HOST: o MAC e o IP desta máquina (Wi-Fi; o Alienware não usa cabo)
ip -brief address show
ip -brief link show
```

**O DDNS fica no roteador**, e não num timer desta máquina. O roteador vê a
reconexão PPPoE primeiro e atualiza o No-IP sem depender de o Alienware estar
ligado. No plano gratuito, o No-IP pede que o hostname seja **confirmado a cada
30 dias** pelo painel ou pelo e-mail que ele manda. Atualizar o IP não conta
como confirmação.

```bash
# 🖥️ HOST: o DNS tem que bater com o IP público
# (o ns1.no-ip.com recusa consultas sobre ddns.net; os autoritativos são nf1..nf5)
dig +short A flyhub-jorge.ddns.net @nf1.no-ip.com
curl -4 -s https://api.ipify.org; echo
```

!!! warning "Não encaminhe mais nada"
    **8000** (backend), **5432** (Postgres), **8554** (RTSP) e **9997** (API do
    MediaMTX) não podem sair para a internet. A instalação já as prende ao
    `127.0.0.1` desta máquina: a unidade do MediaMTX publica RTSP e API só no
    loopback, o `deploy/docker-compose.prod.yml` faz o mesmo com a 5432, e o
    uvicorn escuta em `127.0.0.1`. Encaminhar qualquer uma delas desfaz isso.

### Energia: não feche a tampa

O `systemd-logind` está no padrão `HandleLidSwitch=suspend`: **fechar a tampa
suspende a máquina e tira tudo do ar**, inclusive o Funnel e o RTMP. A
suspensão por inatividade já está desligada na tomada. Deixe a tampa aberta.

Se um dia for preciso fechar a tampa, a mudança é de sistema (decisão sua, com
sudo): um arquivo em `/etc/systemd/logind.conf.d/` com
`HandleLidSwitchExternalPower=ignore`, que passa a valer depois de reiniciar a
máquina. Reiniciar o `systemd-logind` com a sessão gráfica aberta pode derrubar
a sessão.

---

## O `.env` de produção

Mesmo arquivo do desenvolvimento, `chmod 600`, na raiz do repositório. O
backend o lê de `backend/../.env`. Qualquer mudança só vale depois de
`sudo systemctl restart flyhub-backend`. **Nunca imprima o arquivo**: para
conferir, use só os nomes.

```bash
# 🖥️ HOST: nomes, sem valores
grep -oE '^[A-Z_][A-Z0-9_]*=' .env | tr -d = | sort
grep -cE '^(MODELS_DIR|DATA_ROOT|DATASETS_DIR|FLYHUB_PUBLIC_HOST|MODEL_CONF)=' .env   # 5
```

| Variável | Valor em produção | Observação |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://flyhub:<senha>@localhost:5432/flyhub` | **segredo**; `localhost` porque o backend é nativo (`db` só existe na rede do Compose) |
| `POSTGRES_USER` / `POSTGRES_DB` | `flyhub` / `flyhub` | |
| `POSTGRES_PASSWORD` | — | **segredo**; o container do banco lê na criação |
| `POSTGRES_HOST` / `POSTGRES_PORT` | `localhost` / `5432` | |
| `CORS_ORIGINS` | vazio | página e API na mesma origem; vazio desliga o middleware |
| `FLIGHT_SOURCE` | `real` | |
| `MEDIAMTX_API_URL` | `http://localhost:9997` | broker local |
| `MEDIAMTX_RTSP_URL` | `rtsp://localhost:8554` | |
| `FLYHUB_STREAM_PATH` | `live/m4td` | o path que o FlightHub publica; mudar exige reeditar o canal lá |
| `FLYHUB_RTMP_PORT` | `1935` | |
| `FLYHUB_PUBLIC_HOST` | `flyhub-jorge.ddns.net` | o host do endereço RTMP que a tela Voo mostra para colar no FlightHub |
| `TUNNEL_ENABLED` | `false` | o túnel (bore) é para máquina sem IP público |
| `DATA_ROOT` | `/var/lib/flyhub` | criada pela unidade (`StateDirectory=flyhub`) |
| `DATASETS_DIR` | `/var/lib/flyhub/datasets` | `/data` só existe dentro de container |
| `MODELS_DIR` | `/home/jorgemetri/Desktop/git_repositories/beltsentinel/models` | **absoluto**; `/models` só existe dentro de container |
| `MODEL_CONF` | `0.5` | limiar do modelo Desprotegido; sem a linha vale `0.25` do `config.py` |
| `AUTH_USER` / `AUTH_PASSWORD` | — | **segredo**; o par do `.env.example` é público |
| `AUTH_COOKIE_SECURE` | `auto` | o `Secure` sai certo porque o nginx manda `X-Forwarded-Proto: https` |
| `SECRET_KEY` | — | **segredo**; sem ela as sessões caem a cada reinício |
| `ROBOFLOW_API_KEY` | — | **segredo**; workspace e projeto ficam nas variáveis vizinhas |
| `APP_ENV` | `production` ou `development` | `production` só troca o log para JSON |
| `VITE_*` | não usadas | o build de produção lê `frontend/.env.production` (`VITE_API_BASE_URL=/api/v1`) |

```bash
# 🖥️ HOST: gerar a SECRET_KEY
python3 -c "import secrets,base64;print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

!!! warning "Datasets coletados antes da troca de pasta"
    Os datasets v0.7–v1.0 (22 imagens, 8 delas nunca enviadas ao Roboflow)
    estão **só** no volume Docker `flyhub_appdata`, com `storage_path`
    `/data/datasets/vX` no banco. Com `DATASETS_DIR=/var/lib/flyhub/datasets`,
    o backend nativo não alcança esses arquivos. A migração é decisão sua e
    está registrada em
    [Pendências do modelo Desprotegido](../tarefas/pos-modelo-desprotegido.md).
    Até lá, o volume não pode ser apagado.

---

## Instalar e atualizar

```bash
# 🖥️ HOST, na raiz do repositório: instalação e atualização de produção
sudo ./deploy/install.sh --skip-certbot --vision
```

O `install.sh` é idempotente. Rodar de novo depois de um `git pull` é o caminho
normal de atualização. Ele:

1. confere os pré-requisitos;
2. chama o `deploy/venv.sh` como você (nunca como root);
3. gera o `dist/`;
4. escreve as unidades systemd e a configuração do nginx **a partir dos
   templates**;
5. sobe tudo.

O `--skip-certbot` é o caso normal hoje (ver a nota sobre certificado abaixo).
O `--vision` repassa ao `venv.sh` a instalação de torch e ultralytics. **Sem
ele, o detector fica em passthrough.**

O ambiente Python também pode ser atualizado sozinho, sem sudo:

```bash
# 🖥️ HOST, como você
deploy/venv.sh --vision
```

O `deploy/venv.sh` cria o `.venv` com o uv (Python 3.12, `--seed`,
`--relocatable`) se ele não existir, e instala `backend/requirements.txt`. Com
`--vision`, instala também `backend/requirements-vision.txt` (torch,
torchvision e ultralytics fixados). Se o venv existir mas não abrir, o script
**para** e diz o que fazer: ele nunca apaga o venv sozinho, porque pode ser o
venv que o serviço está usando.

Depois de uma atualização de código do backend:

```bash
# 🖥️ HOST
sudo systemctl restart flyhub-backend
```

O frontend não precisa de restart: o nginx serve o `dist/` novo no próximo
acesso.

### Nota histórica: o certificado do Let's Encrypt

O desenho original servia a aplicação direto na 443, com certificado do Let's
Encrypt emitido pelo `install.sh` (HTTP-01 por webroot). Com a 80 bloqueada
pela operadora, chegou-se a emitir por DNS-01 manual (TXT
`_acme-challenge.flyhub-jorge.ddns.net` no No-IP). Com a 443 também bloqueada,
o Funnel virou o caminho principal, e o DNS-01 deixou de ser renovado.

O certificado em `/etc/letsencrypt/live/flyhub-jorge.ddns.net/` **venceu e
continua lá** só porque o nginx precisa de um arquivo para subir na 443. O
Funnel não o confere. Se um dia a operadora liberar a 443:

- emita de novo por DNS-01 manual (`sudo certbot certonly --manual
  --preferred-challenges dns -d flyhub-jorge.ddns.net`);
- confira o TXT em `@nf1.no-ip.com` antes de apertar Enter;
- use **nunca** `certbot --nginx` (ver Problemas conhecidos).

---

## Conferir

```bash
# 🖥️ HOST
systemctl status flyhub-mediamtx flyhub-backend nginx tailscaled
tailscale funnel status
journalctl -u flyhub-backend -f
```

O roteiro que importa:

1. `sudo systemctl restart flyhub-backend` → a aplicação volta sozinha.
2. `https://beltsentinel.taild6484b.ts.net` → tela de login, cadeado válido.
3. Login → vídeo ao vivo **por vários minutos**, sem travar.
4. A telemetria chega continuamente.
5. Reiniciar a máquina → tudo volta sem intervenção, inclusive o Wi-Fi e o
   Funnel.
6. De fora da rede, com o celular no 4G → mesmo comportamento.
7. De fora, a 1935 de `flyhub-jorge.ddns.net` aceita conexão (check-host.net,
   teste TCP).

**O passo 3 é o que mais falha.** Assista de verdade. Um quadro não prova nada,
porque o modo de falha é o vídeo parar depois de alguns segundos.

Se quiser medir em vez de olhar (a senha é lida sem eco e não fica no
histórico):

```bash
# 🖥️ HOST: entra e mede 30 s de vídeo
U=https://beltsentinel.taild6484b.ts.net
read -rp 'Usuário: ' USR; read -rsp 'Senha: ' P; echo
jq -n --arg u "$USR" --arg p "$P" '{username:$u,password:$p}' \
 | curl -s -c /tmp/bs.cookie -H 'content-type: application/json' --data @- \
   "$U/api/v1/auth/login" >/dev/null
unset P

timeout 30 curl -s -b /tmp/bs.cookie "$U/api/v1/flight/stream" -o /tmp/v.bin &
for i in $(seq 1 10); do sleep 3; stat -c%s /tmp/v.bin; done
```

Os números têm que crescer **de forma constante**. Um salto grande só no fim é
o nginx bufferizando, e significa que a configuração instalada não é a deste
repositório.

---

## Renomear a pasta

A pasta de produção passou de `fly_hub_system-front_end-` para `beltsentinel`
em dezembro de 2026. Renomear uma pasta parece inofensivo e não é. **A
produção guarda caminhos absolutos em vários lugares**, cada um falha de um
jeito diferente, e quase sempre só no próximo reinício, longe da mudança.

| Onde | O que guarda | Sintoma se esquecer |
| --- | --- | --- |
| `/etc/systemd/system/flyhub-backend.service` | `WorkingDirectory`, `ExecStart*` | o backend não sobe no próximo restart |
| `/etc/systemd/system/flyhub-mediamtx.service` | `-v <raiz>/deploy/mediamtx.yml` | o Docker cria um **diretório** vazio no lugar do arquivo |
| `/etc/nginx/sites-available/flyhub.conf` | `root <raiz>/frontend/dist` | página 404, com a API funcionando |
| `.venv` | o `python -m venv` grava o caminho no shebang de `bin/uvicorn` e `bin/alembic` | `bad interpreter`. Por isso o venv agora é do uv com `--relocatable` |
| `.env` → `MODELS_DIR` | caminho absoluto de `models/` | badge `SEM MODELO` com o arquivo em disco |
| Repositório do modelo | `make export` entrega em `../beltsentinel/models` | "a pasta de destino não existe"; `BELTSENTINEL_MODELS_DIR` corrige |
| Docker Compose | nada: `name: flyhub` está fixo no `docker-compose.yml` | sem o `name:`, o projeto mudaria de nome e subiria um banco **vazio** |
| Claude Code | histórico em `~/.claude/projects/<caminho>` | as sessões antigas não aparecem na pasta nova |

**A lição:** nada em `/etc` se edita à mão. As cópias são geradas dos
templates em `deploy/` (`__ROOT__`, `__DOMAIN__`, `__USER__`), e a troca de
pasta é regerá-las. Todo caminho absoluto novo que a produção passar a guardar
entra nesta tabela.

Como foi feito, sem derrubar o site por mais de alguns segundos:

1. **Backups**, em `~/flyhub-rename-backup`: as três confs de `/etc`, o `.env`,
   o dump do banco, o tar do volume `flyhub_appdata` e os `pip freeze`.
2. **Venv novo**, criado e testado na GPU já no caminho final, antes da troca.
3. **Um script, com uma senha só:** `mv` da pasta, symlink do nome antigo para
   o novo (a ponte, para nada cair no meio), confs de `/etc` regeradas dos
   templates, `nginx -t`, `daemon-reload`, `reload` do nginx e restart das duas
   unidades. A API fica fora de 10 a 20 s e o RTMP de 2 a 5 s.
4. **Conferência:**

    ```bash
    # 🖥️ HOST
    P=$(systemctl show -p MainPID --value flyhub-backend); readlink /proc/$P/cwd
    grep -c fly_hub_system-front_end- /etc/systemd/system/flyhub-*.service \
         /etc/nginx/sites-available/flyhub.conf               # 0 em todos
    docker inspect flyhub-mediamtx --format '{{range .Mounts}}{{.Source}}{{end}}'
    ```

5. **A ponte sai com `unlink`**, nunca com `rm -rf` (com barra no fim, ele
   apaga o conteúdo real).

---

## Quando a internet cai

Quando a conexão da operadora cai e volta, o IP público muda. Durante alguns
segundos, às vezes um minuto, **o roteador intercepta todo HTTPS** e responde
com um certificado autoassinado. Já aconteceu mais de uma vez nesta rede. Nos
logs aparece assim:

- **Claude Code:** `API Error: Unable to connect to API: Self-signed certificate
  detected (SELF_SIGNED_CERT_IN_CHAIN)`;
- **`tailscaled`:** `x509: certificate is not valid for any names` ao falar com
  `controlplane.tailscale.com`, e o Funnel fica fora nesse intervalo.

É **transitório**. Espere um minuto e tente de novo. Para confirmar que passou:

```bash
# 🖥️ HOST: emissor legítimo é "Google Trust Services"
echo | openssl s_client -connect api.anthropic.com:443 -servername api.anthropic.com 2>/dev/null \
  | openssl x509 -noout -issuer
```

- **Nunca** use `NODE_TLS_REJECT_UNAUTHORIZED=0` nem desligue a verificação de
  certificado para "passar".
- `claude --continue` retoma a conversa, mas **não** reexecuta o passo de um
  workflow que falhou. Peça para repetir esse passo.
- **O RTMP do drone também cai**, até o roteador atualizar o No-IP e o TTL de
  60 s do registro expirar: são alguns minutos com o domínio apontando para o IP
  antigo. Se o vídeo não voltar sozinho, desligue e religue o encaminhamento no
  FlightHub.
- O Funnel volta sozinho quando o `tailscaled` reconecta. Se não voltar, rode
  `tailscale status` e `tailscale funnel status`.

---

## Como parar tudo

```bash
# 🖥️ HOST
tailscale funnel --https=443 off                             # tira da internet
sudo systemctl stop flyhub-backend flyhub-mediamtx nginx     # para agora
sudo systemctl disable flyhub-backend flyhub-mediamtx        # não volta no boot
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml stop db
```

Para voltar, rode `enable --now` nas duas unidades e ligue o Funnel de novo.
Para desinstalar de vez:

```bash
# 🖥️ HOST
sudo systemctl disable --now flyhub-backend flyhub-mediamtx
sudo rm /etc/systemd/system/flyhub-{backend,mediamtx}.service
sudo rm /etc/nginx/sites-enabled/flyhub.conf /etc/nginx/sites-available/flyhub.conf
sudo systemctl daemon-reload && sudo systemctl reload nginx
```

Os dados ficam: os volumes do Docker e `/var/lib/flyhub` não são tocados.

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
configuração e leva os dois blocos embora. Para consertar:
`sudo ./deploy/install.sh --skip-certbot --vision`.

### A telemetria para de chegar

Mesma causa, mesma verificação. O SSE fica em silêncio entre eventos, e um
`proxy_read_timeout` curto interpreta silêncio como conexão morta. Por isso o
bloco dele tem `1h`, muito acima do heartbeat de 15 s do backend.

### O site não abre de fora

Na ordem:

```bash
# 🖥️ HOST
systemctl is-active tailscaled nginx flyhub-backend
tailscale funnel status          # tem que dizer "Funnel on"
curl -sk -o /dev/null -w '%{http_code}\n' https://localhost/    # 200
```

- Sem "Funnel on": ligue de novo (seção [Tailscale Funnel](#tailscale-funnel)).
- `curl` local diferente de 200: o problema é o nginx ou o `dist/`, não a rede.
- A máquina suspendeu? A tampa fechada desliga tudo.
- Logo depois de uma queda da operadora, veja
  [Quando a internet cai](#quando-a-internet-cai).

### O login funciona e a sessão não gruda

O cookie está saindo sem `Secure` num site HTTPS, ou com `Secure` num acesso
HTTP. Confira que o uvicorn está com `--proxy-headers`:

```bash
# 🖥️ HOST
systemctl cat flyhub-backend | grep proxy-headers
curl -sI https://beltsentinel.taild6484b.ts.net/api/v1/auth/me | grep -i set-cookie
```

Sem `--proxy-headers`, o backend vê `http` mesmo com o TLS terminado no nginx.
`AUTH_COOKIE_SECURE=true` no `.env` força o `Secure` enquanto isso não for
corrigido, mas é remendo: a causa é o proxy.

### Cinco erros de login trancam todo mundo

O bloqueio conta por IP. Sem `--proxy-headers`, o IP que o backend enxerga é
sempre o do nginx (`127.0.0.1`). Mesma correção.

Atrás do Funnel há uma camada a mais: o IP do cliente chega no
`X-Forwarded-For` que o Tailscale preenche. Em testes feitos desta máquina, o
log registrou o IP Tailscale do próprio nó (`100.104.134.4`). Se os acessos de
fora também aparecerem todos com o mesmo IP, cinco erros de qualquer pessoa
trancam todas. Confira:

```bash
# 🖥️ HOST
journalctl -u flyhub-backend --since today --no-pager | grep -E 'auth_login' | grep -o 'ip=[^ ]*' | sort | uniq -c
```

### 403 na página inicial

O nginx roda como `www-data` e precisa **atravessar** os diretórios até
`frontend/dist`. Numa home com `0700`, o build fica invisível para ele.

```bash
# 🖥️ HOST
sudo -u www-data test -r $PWD/frontend/dist/index.html && echo ok || echo "sem permissão"
```

O instalador avisa quando detecta isso, mas não corrige sozinho. Mexer nas
permissões da home de alguém não é decisão de script.

### `Postgres nao respondeu em 60 s` no arranque

Depois de um boot, o Docker pode demorar mais do que a unidade espera. A unidade
tem `Restart=always` e tenta de novo. Se persistir:

```bash
# 🖥️ HOST
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml logs db
```

### Um worker só, e isso é de propósito

`flyhub-backend.service` sobe o uvicorn com `--workers 1`. **Não aumente.**

A aplicação tem estado que vive no processo: o `EventBus` do SSE, o leitor de
vídeo e o slot de quadros, o gravador da coleta, o detector, o modo de teste e o
contador de tentativas de login. Com dois workers:

- um evento publicado em um não chega ao navegador ligado no outro;
- dois leitores abririam o mesmo RTSP;
- o modo de teste ligaria pela metade.

O limite está registrado no [ADR 002](../decisions/002-realtime-sse.md).
Passar dele exige Redis Pub/Sub, não uma flag.

Para o alcance pretendido, uma pessoa acessando de fora, um worker é folgado.

---

## O que está exposto, e o que não está

| Porta | Interface | Alcance |
| --- | --- | --- |
| 443 | todas | Rede local e tailnet. A internet chega pelo **Funnel**, não pelo roteador |
| 80 | todas | Rede local; só redireciona para HTTPS |
| 1935 | todas | **Internet**, pelo NAT do roteador: o drone publica aqui |
| 8000 | `127.0.0.1` | Só esta máquina (uvicorn) |
| 8554 | `127.0.0.1` | Só esta máquina (RTSP) |
| 9997 | `127.0.0.1` | Só esta máquina (API do MediaMTX) |
| 5432 | `127.0.0.1` | Só esta máquina (Postgres) |

Uma limitação assumida: **a 1935 aceita publicação sem credencial.** Quem
souber o domínio pode publicar no path, e o operador veria um vídeo que não é o
do drone dele. A URL que se cola no FlightHub não leva usuário nem senha hoje,
e mudar isso mudaria o fluxo de campo. A correção, se um dia importar, está
anotada em `deploy/mediamtx.yml`.

---

## Os arquivos

| Arquivo | O que é |
| --- | --- |
| `deploy/install.sh` | Instala e atualiza. Idempotente |
| `deploy/venv.sh` | Cria e atualiza o `.venv` com o uv (Python 3.12, relocável); `--vision` põe torch e ultralytics |
| `deploy/nginx/flyhub.conf.template` | A configuração real, com MJPEG e SSE |
| `deploy/nginx/flyhub-bootstrap.conf.template` | Só HTTP, para a primeira emissão de certificado (histórico) |
| `deploy/systemd/flyhub-backend.service.template` | uvicorn, com espera pelo Postgres |
| `deploy/systemd/flyhub-mediamtx.service.template` | O broker, em Docker |
| `deploy/wait-for-db.sh` | Sobe o Postgres e espera ele aceitar conexão |
| `deploy/mediamtx.yml` | Configuração do broker em produção |
| `deploy/docker-compose.prod.yml` | Prende a 5432 ao loopback |
| `frontend/.env.production` | `VITE_API_BASE_URL=/api/v1` (relativo) |

Os `.template` levam `__ROOT__`, `__DOMAIN__` e `__USER__`, substituídos na
instalação. **Edite os templates, nunca a cópia em `/etc`.** A próxima
atualização sobrescreve a cópia sem avisar.
