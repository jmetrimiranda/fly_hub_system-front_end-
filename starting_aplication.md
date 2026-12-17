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
| [A aplicação em produção](docs/rodar/producao.md) | **produção**: systemd, nginx, HTTPS, portas do roteador, reserva de DHCP |
| [Onde colocar o peso do modelo](docs/modelo/index.md) | para quem só treina: onde o `best.pt` vai e como confirmar que carregou |
| [Fluxo de branches](docs/rodar/branches.md) | `main`, `develop`, `release` e o caminho de um peso novo até produção |

## Dois caminhos, e eles não se misturam

**Desenvolvimento** depende de terminal aberto e morre quando você fecha:
uvicorn com `--reload`, Vite em modo dev, MediaMTX pelo `start.sh` do M4TD.

```bash
# 🖥️ HOST
cp .env.example .env
code .          # Ctrl+Shift+P → Dev Containers: Reopen in Container

# 🐳 CONTAINER
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

A aplicação abre em <http://localhost:5173>.

**Produção** sobe no boot e fica na internet, por HTTPS: três unidades systemd,
nginx servindo o `dist/` estático, certificado do Let's Encrypt.

```bash
# 🖥️ HOST — na máquina que vai hospedar
sudo ./deploy/install.sh
```

A aplicação abre em <https://flyhub-jorge.ddns.net>. O passo a passo — portas do
roteador, **reserva de DHCP** (sem ela a instalação quebra em silêncio) e como
parar tudo — está em [A aplicação em produção](docs/rodar/producao.md).

> ⚠️ **Nunca os dois na mesma máquina.** O `start.sh` do M4TD e a unidade
> `flyhub-mediamtx` sobem, cada um, um MediaMTX que quer as portas 1935, 8554
> e 9997.

## Nota de ambiente: `mediamtx` do Compose × MediaMTX do M4TD

O `docker-compose.yml` traz um serviço `mediamtx`; o M4TD sobe outro no host,
pelo `./start.sh`. Os dois disputam as portas 1935, 8554 e 9997, e é o do host
que recebe o stream real. Nesta máquina o serviço foi retirado do `runServices`
do `.devcontainer/devcontainer.json` por causa disso — **mas em Codespaces ele é
necessário**, porque lá não existe MediaMTX no host.

A escolha é feita editando `runServices` por ambiente. Não há solução definitiva
no repositório. O diagnóstico completo está em
[Problemas conhecidos](docs/rodar/index.md#mediamtx-do-compose-brigando-com-o-mediamtx-do-m4td).
