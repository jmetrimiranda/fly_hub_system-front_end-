# deploy/

O que faz a aplicação virar serviço desta máquina, em vez de terminal aberto.

**Nada aqui vale para desenvolvimento.** Para desenvolver, ver
[`docs/rodar/index.md`](../docs/rodar/index.md); o guia desta pasta é
[`docs/rodar/producao.md`](../docs/rodar/producao.md), e é ele que tem as portas
do roteador, a reserva de DHCP e o roteiro de conferência.

```bash
sudo ./deploy/install.sh                  # instalar ou atualizar
sudo ./deploy/install.sh --skip-certbot   # atualizar sem tocar no TLS
```

| Arquivo | O que é |
| --- | --- |
| `install.sh` | Instalador idempotente. Rodar de novo é o caminho de atualização |
| `nginx/flyhub.conf.template` | A configuração real: estáticos, proxy, MJPEG e SSE |
| `nginx/flyhub-bootstrap.conf.template` | Só HTTP, usada até o certificado existir |
| `systemd/flyhub-backend.service.template` | uvicorn, com espera pelo Postgres |
| `systemd/flyhub-mediamtx.service.template` | O broker RTMP/RTSP, em Docker |
| `wait-for-db.sh` | Sobe o Postgres e espera ele aceitar conexão |
| `mediamtx.yml` | Configuração do broker em produção |
| `docker-compose.prod.yml` | Sobreposição: prende a 5432 ao loopback |

## Três coisas que parecem detalhe e não são

**Os `.template` são a fonte.** `__ROOT__`, `__DOMAIN__` e `__USER__` são
substituídos na instalação. Editar a cópia em `/etc` funciona até a próxima
atualização apagá-la em silêncio — edite aqui e rode o instalador de novo.

**`certbot certonly --webroot`, nunca `--nginx`.** O plugin do nginx reescreve a
configuração, e leva junto os blocos de MJPEG e SSE. O sintoma aparece dias
depois, na primeira renovação: o vídeo trava e a telemetria some, sem nada ter
mudado no código.

**Um MediaMTX por máquina.** O `start.sh` do M4TD e `flyhub-mediamtx.service`
disputam as portas 1935, 8554 e 9997. Em produção, só a unidade.
