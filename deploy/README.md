# deploy/

O que faz a aplicação virar serviço desta máquina, em vez de terminal aberto.

**Nada aqui vale para desenvolvimento.** Para desenvolver, ver
[`docs/rodar/index.md`](../docs/rodar/index.md); o guia desta pasta é
[`docs/rodar/producao.md`](../docs/rodar/producao.md), e é ele que tem as portas
do roteador, a reserva de DHCP e o roteiro de conferência.

```bash
sudo CERTBOT_EMAIL=voce@dominio ./deploy/install.sh   # primeira instalação
sudo ./deploy/install.sh --skip-certbot --vision      # atualizar a produção
deploy/venv.sh --vision                               # só o venv, sem sudo
```

`--vision` instala torch e ultralytics (inferência de verdade); sem ele o
detector fica em passthrough. `--skip-certbot` não toca no TLS.

| Arquivo | O que é |
| --- | --- |
| `install.sh` | Instalador idempotente. Rodar de novo é o caminho de atualização |
| `venv.sh` | Cria ou atualiza o `.venv` da raiz com o uv (Python 3.12, relocável). Roda como o seu usuário, nunca root |
| `nginx/flyhub.conf.template` | A configuração real: estáticos, proxy, MJPEG e SSE |
| `nginx/flyhub-bootstrap.conf.template` | Só HTTP, usada até o certificado existir |
| `systemd/flyhub-backend.service.template` | uvicorn, com espera pelo Postgres |
| `systemd/flyhub-mediamtx.service.template` | O broker RTMP/RTSP, em Docker |
| `wait-for-db.sh` | Sobe o Postgres e espera ele aceitar conexão |
| `mediamtx.yml` | Configuração do broker em produção |
| `docker-compose.prod.yml` | Sobreposição: prende a 5432 ao loopback |

## Quatro coisas que parecem detalhe e não são

**Os `.template` são a fonte.** `__ROOT__`, `__DOMAIN__` e `__USER__` são
substituídos na instalação. Editar a cópia em `/etc` funciona até a próxima
atualização apagá-la em silêncio — edite aqui e rode o instalador de novo.

**`certbot certonly --webroot`, nunca `--nginx`.** O plugin do nginx reescreve a
configuração, e leva junto os blocos de MJPEG e SSE. O sintoma aparece dias
depois, na primeira renovação: o vídeo trava e a telemetria some, sem nada ter
mudado no código.

Onde a operadora bloqueia 80 e 443 de entrada (o caso do Alienware), não há
webroot possível: o site sai pelo **Tailscale Funnel**
(`https://beltsentinel.taild6484b.ts.net` → `https+insecure://localhost:443`),
que termina o TLS com certificado próprio. O nginx continua servindo a 443 local
e a instalação usa `--skip-certbot`. O RTMP do drone não passa pelo Funnel:
entra pela 1935 mapeada no roteador.

**Um MediaMTX por máquina.** O serviço `mediamtx` do `docker-compose.yml` e o
`flyhub-mediamtx.service` disputam as portas 1935, 8554 e 9997. Em produção, só
a unidade: o Compose sobe apenas o banco, sempre com
`-f deploy/docker-compose.prod.yml`, e nunca `docker compose up` sem nomear o
serviço.

**Um venv quebrado não é apagado sozinho.** O `venv.sh` para e explica como
tirá-lo do caminho: ele pode ser o venv que o serviço está usando naquele
momento, e apagar derrubaria a produção sem aviso.
