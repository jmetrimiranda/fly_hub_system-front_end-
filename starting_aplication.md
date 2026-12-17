# Como subir a aplicação

Este guia mudou de lugar: ele agora vive dentro da documentação, em
[`docs/rodar/index.md`](docs/rodar/index.md), onde o MkDocs consegue alcançá-lo
— a navegação não segue caminho para fora de `docs/`, e enquanto o arquivo
estava aqui ele simplesmente não aparecia no site.

**Para ler navegando:**

```bash
make docs        # http://localhost:8001 → Executar → Como rodar
```

**Para ler direto no repositório:**

| Documento | O que é |
| --- | --- |
| [Como rodar a aplicação](docs/rodar/index.md) | **desenvolvimento**: do zero ao navegador aberto, host × container, problemas conhecidos |
| [A aplicação em produção](docs/rodar/producao.md) | **produção**: systemd, nginx, Tailscale Funnel, roteador, `.env`, renomear a pasta, quedas da internet |
| [Onde colocar o peso do modelo](docs/modelo/index.md) | para quem só treina: onde o `best.pt` vai e como confirmar que carregou |
| [Fluxo de branches](docs/rodar/branches.md) | `main`, `develop`, `release` e o caminho de um peso novo até produção |

## Dois caminhos, e eles não se misturam

**Desenvolvimento** depende de terminal aberto e morre quando você fecha:
uvicorn com `--reload`, Vite em modo dev, MediaMTX pelo serviço `mediamtx` do
Compose, quando precisar. É para **outro PC**: nunca abra o
Dev Container na máquina de produção, porque ele recria o banco de produção.

```bash
# 🖥️ HOST
cp .env.example .env
code .          # Ctrl+Shift+P → Dev Containers: Reopen in Container

# 🐳 CONTAINER
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

A aplicação abre em <http://localhost:5173>.

**Produção** sobe no boot e fica na internet: unidades systemd, nginx servindo o
`dist/` estático e o venv do uv (Python 3.12, relocável) em
`/home/jorgemetri/Desktop/git_repositories/beltsentinel`. A operadora bloqueia
80/443 de entrada, então o site sai pelo Tailscale Funnel.

```bash
# 🖥️ HOST — na máquina que vai hospedar
sudo ./deploy/install.sh --skip-certbot --vision   # chama o deploy/venv.sh como você
tailscale funnel --bg https+insecure://localhost:443
```

A aplicação abre em <https://beltsentinel.taild6484b.ts.net>. O drone publica em
`rtmp://flyhub-jorge.ddns.net:1935/live/m4td` (porta 1935 mapeada no roteador).
O passo a passo — roteador, **reserva de DHCP** (sem ela o RTMP quebra em
silêncio), o `.env`, a tampa do notebook e como parar tudo — está em
[A aplicação em produção](docs/rodar/producao.md).

> ⚠️ **Um MediaMTX por máquina.** A unidade `flyhub-mediamtx` e o serviço
> `mediamtx` do Compose querem as mesmas portas: 1935, 8554 e 9997. Em produção,
> só a unidade. O diagnóstico está em
> [Problemas conhecidos](docs/rodar/index.md#mediamtx-do-compose-brigando-com-outro-mediamtx).
