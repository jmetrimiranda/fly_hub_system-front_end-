# Onde colocar o peso do modelo

Esta página é para quem **treina o modelo** e não mexe na aplicação. Ela não
supõe que você conheça o resto do sistema.

O treino mora noutro repositório,
[`modelo_visao_computacional_protecao_correia`](https://github.com/jmetrimiranda/modelo_visao_computacional_protecao_correia)
(branch `entrega-beltsentinel`). O que você precisa fazer, inteiro:

```
1. Treine no repositório do modelo           make train
2. Avalie                                    make evaluate
3. Entregue para a plataforma                make export
4. Confira na tela Voo: badge, classe e métricas
5. Commit no repositório do modelo (o histórico da entrega vai junto)
```

**Se algum passo pedir para editar código, editar configuração ou rodar um
comando na aplicação, o desenho falhou.** Abra uma issue em vez de contornar.
Não existe endpoint de upload, migration a rodar nem serviço a reiniciar.

A única exceção conhecida é o **limiar de confiança**, explicado
[mais abaixo](#o-limiar-05-e-por-que-ele-ainda-mora-no-env).

**Toda linha de comando aqui é marcada com onde ela roda:**

- 🖥️ **HOST**: seu terminal normal. Em produção, é o Alienware.
- 🐳 **CONTAINER**: terminal dentro do Dev Container, prompt `flyhub@...`. Só na
  máquina de desenvolvimento.

---

## O caminho exato

A plataforma lê `MODELS_DIR/best.pt` e o `metrics.json` ao lado dele. A pasta é
a `models/` na raiz do repositório da plataforma:

```
models/
├── README.md
├── .gitkeep
├── best.pt        ← o peso entregue
└── metrics.json   ← as métricas dele
```

| Onde a aplicação roda | `MODELS_DIR` |
| --- | --- |
| Produção nativa (Alienware) | `/home/jorgemetri/Desktop/git_repositories/beltsentinel/models`, **caminho absoluto** |
| Dev Container | `/models`, montada a partir de `./models` |

`/models` só existe dentro de container. No `.env` da produção, o valor tem que
ser o caminho absoluto. Com `/models` ali, o backend procura numa pasta que não
existe e o badge diz `SEM MODELO`, mesmo com o arquivo em disco.

---

## Entregar com `make export`

```bash
# 🖥️ HOST
cd ~/Desktop/git_repositories/modelo_visao_computacional_protecao_correia
make evaluate && make export
```

O `make evaluate` gera `runs/detect/<treino>/metrics.json` com:

- precisão, recall e mAP no valid;
- alarme falso por imagem nos limiares 0,25, 0,40 e 0,50;
- `split_check_ok`;
- `limiar_recomendado`.

O `make export`, nesta ordem:

1. **Escolhe o treino:** a variável `RUN`, ou o `desprotegido*` terminado mais
   recente.
2. **Confere** que o `metrics.json` é daquele `best.pt` (sha256). Se não for,
   para e manda rodar `make evaluate`.
3. **Copia o `best.pt` primeiro e o `metrics.json` depois.** Cada cópia vai
   para um arquivo temporário, é conferida e só então troca de nome (atômico).
   A plataforma nunca lê um arquivo pela metade.
4. **Grava o histórico** em `reports/entregas/<data>_<treino>_<sha12>.json`,
   que vai para o Git do repositório do modelo.

Se o destino já tiver os dois arquivos iguais, ele diz `ja entregue` e não
copia nada. O destino padrão é `../beltsentinel/models`, e a pasta **tem que
existir**: caminho errado dá erro, não cria pasta nova.

```bash
# 🖥️ HOST: variações
RUN=desprotegido-20261220-1030 make export              # um treino específico
BELTSENTINEL_MODELS_DIR=/outra/pasta/models make export # outro destino
```

**Nada é reiniciado.** O vigia da plataforma percebe o arquivo novo em
segundos, lê o `metrics.json`, grava as métricas no banco e avisa a tela.

### Sem o repositório do modelo

O `notebooks/treino-yolo.ipynb` desta plataforma continua como alternativa, e
também dá para copiar à mão, de outra máquina. Copie **primeiro o `best.pt`,
depois o `metrics.json`**:

```bash
# 🖥️ HOST
cp /caminho/do/treino/weights/best.pt  ~/Desktop/git_repositories/beltsentinel/models/
cp /caminho/do/treino/metrics.json     ~/Desktop/git_repositories/beltsentinel/models/
```

`metrics.json` é **opcional**. Um `best.pt` copiado sem métricas funciona igual;
a tela apenas não mostra mAP. A ausência de métrica não é erro de modelo.

---

## O modelo entregue hoje

| | |
| --- | --- |
| Classe | `Desprotegido` (grade de proteção faltando na correia) |
| Base | `yolo26s.pt`, `imgsz` 1280, 150 épocas (melhor: 126) |
| Peso | `best.pt`, sha256 `47ea1ad44b27…`, 20,4 MB |
| Valid (106 imagens, 36 com falha) | P 0,977 · R 0,962 · mAP50 0,992 · mAP50-95 0,503 |
| Alarme falso a 0,25 | 1/70 negativas do valid · 2/49 do test |
| Alarme falso a 0,40 | 1/70 · 0/49 |
| Alarme falso a **0,50** | **0/70 · 0/49**, com 36/36 imagens com falha detectadas |
| `limiar_recomendado` | **0,5** |

O que esses números **não** dizem (auditoria de 17/dez):

- o test não tem nenhuma imagem com falha, então o mAP de test não vale;
- o modelo conhece um tipo de falha só, e a avaliação não mede o local novo;
- num voo inteiro a 1 quadro/s houve 7 quadros com alarme falso a 0,50
  (passarela, escada, bordas, estrutura de transferência);
- exigindo 2 quadros seguidos, sobra cerca de 1 evento falso por voo.

A confirmação em 2 quadros ainda não existe na plataforma. Está registrada em
[Pendências do modelo Desprotegido](../tarefas/pos-modelo-desprotegido.md).

---

## O limiar 0,5, e por que ele ainda mora no `.env`

A plataforma passa ao `predict` o valor de `MODEL_CONF` do `.env`. Sem a linha,
vale `0.25`, o padrão do `config.py`. Com 0,25, este modelo dá alarme falso em
1 de 70 negativas do valid e 2 de 49 do test. Com 0,5, em nenhuma.

Por isso a produção precisa de `MODEL_CONF=0.5`, e mudar esse valor exige
`sudo systemctl restart flyhub-backend`. É a **exceção** à regra "entregar não
mexe na aplicação", e vale até a plataforma ler o `limiar_recomendado` do
próprio `metrics.json` (tarefa registrada). O `make export` lembra disso ao
final.

Para conferir o limiar em uso, veja o campo `conf` de `/model`
([Pela API](#pela-api)).

---

## Como confirmar que carregou

### Na tela Voo

Abra a tela **Voo**:

- produção: <https://beltsentinel.taild6484b.ts.net/voo>;
- desenvolvimento: <http://localhost:5173/voo>.

Duas coisas mudam, em segundos, sem você reiniciar nada.

**O badge sobre o vídeo**, no canto inferior esquerdo:

| Você vê | Significa |
| --- | --- |
| `SEM MODELO — vídeo cru` | não há `best.pt` em `MODELS_DIR` |
| `MODELO NÃO CARREGOU — vídeo cru` | o arquivo existe e a carga falhou (o motivo aparece no painel) |
| `MODELO DESLIGADO — vídeo cru` | pesos carregados, inferência desligada **de propósito** |
| `MODELO best.pt` | inferindo: é este que você quer ver |

Os três primeiros produzem a **mesma imagem**: vídeo passando, nenhuma caixa
desenhada. É por isso que o badge nunca fica em silêncio. Ver vídeo cru achando
que o modelo não achou nada é pior do que não ver vídeo.

**O painel Modelo**, na coluna da direita, mostra:

- o nome do arquivo e a data do treino;
- a classe `Desprotegido`;
- mAP@50, precisão e recall;
- o aviso de partição, se `split_check_ok` for falso.

**Sobre o vídeo:**

- o HUD diz `modelo ativo N det`;
- cada grade faltando ganha uma caixa com o rótulo `Desprotegido 0.xx`. Hoje a
  caixa sai em verde, a mesma cor de qualquer classe; a caixa vermelha para
  alarme é tarefa registrada.

Sem drone no ar, use o [modo de teste](#testar-sem-drone) com um vídeo que
tenha trecho de correia sem proteção.

### No log

```bash
# 🖥️ HOST, produção
journalctl -u flyhub-backend --since "-5 min" --no-pager | grep -E "detector_|model_"
```

No desenvolvimento, as mesmas linhas aparecem no terminal do uvicorn
(🐳 CONTAINER). O esperado:

```
detector_carregado      weights=.../beltsentinel/models/best.pt treinado_em=...
                        classes=['Desprotegido'] metricas=.../beltsentinel/models/metrics.json
model_metrics_gravadas  model_version=best@47ea1ad44b27 metricas=4
model_changed           loaded=True enabled=True classes=['Desprotegido'] error=None
```

- Se o arquivo não carregou, a linha é `detector_falhou`, com o motivo.
- Se não há arquivo, é `detector_sem_pesos`, e isso não é erro.
- `model_metrics_gravadas` aparece uma vez por versão. Entregar o mesmo
  `best.pt` de novo não duplica linhas.

### Pela API

Toda rota sob `/api/v1`, menos `/health` e as de login, exige sessão
([ADR 007](../decisions/007-autenticacao-senha-unica.md)). Sem o cookie, a
resposta é `401 AUTH_REQUIRED`. Entre uma vez e guarde o cookie (a senha é
lida sem eco e não fica no histórico):

```bash
# 🖥️ HOST (produção: o uvicorn escuta em 127.0.0.1:8000)
B=http://localhost:8000/api/v1
read -rp 'Usuário: ' U; read -rsp 'Senha: ' P; echo
jq -n --arg u "$U" --arg p "$P" '{username:$u,password:$p}' \
 | curl -s -c /tmp/bs.cookie -H 'content-type: application/json' --data @- "$B/auth/login" >/dev/null
unset P

curl -s -b /tmp/bs.cookie "$B/model" \
 | jq '{loaded, active, weights_exists, classes, conf, error, metrics_error, sha: .metrics.weights_sha256}'
sha256sum ~/Desktop/git_repositories/beltsentinel/models/best.pt   # tem que bater com o sha
```

O esperado para o modelo de hoje:

- `loaded`, `active` e `weights_exists` verdadeiros;
- `classes: ["Desprotegido"]`;
- `conf: 0.5`;
- `error` e `metrics_error` nulos;
- `sha` igual ao `sha256sum` do arquivo.

O campo `message` é uma frase pronta que diz em qual dos quatro estados o
modelo está.

---

## Testar sem drone

Você não precisa de aeronave nem de FlightHub para ver a inferência rodando.

### Modo de teste (o caminho normal)

O botão **Vídeo de teste**, no card de vídeo da tela Voo, troca o stream por
`backend/data/samples/voo-exemplo.mp4` em laço. O detector, as caixas e o HUD
são os mesmos de um voo. Enquanto o modo está ligado, a coleta fica
**bloqueada**. **Desligue ao terminar.** As instruções do arquivo estão em
`backend/data/samples/README.md`.

Para ver caixas `Desprotegido`, o vídeo precisa ter trecho de correia sem
proteção. Se o trecho vier de um voo usado no treino, ele prova que a cadeia
funciona, mas não mede o modelo.

### Publicando um vídeo no broker (desenvolvimento)

Na máquina de desenvolvimento, sem MediaMTX de produção:

```bash
# 🖥️ HOST
docker compose up -d mediamtx
scripts/fake_stream.sh                       # padrão colorido de teste
scripts/fake_stream.sh seu_video.mp4         # seu vídeo, em laço
```

O script publica em `rtmp://localhost:1935/live/m4td`. Para outro path, use
`STREAM_PATH=...`. Depois aponte a aplicação para o broker:

```bash
# 🖥️ HOST, no .env
FLIGHT_SOURCE=real
MEDIAMTX_API_URL=http://mediamtx:9997
MEDIAMTX_RTSP_URL=rtsp://mediamtx:8554
```

```bash
# 🖥️ HOST
docker compose -f docker-compose.yml \
               -f .devcontainer/docker-compose.devcontainer.yml \
               up -d --force-recreate backend
```

Editar o `.env` com o container de pé **não** basta, porque o `env_file` só é
lido na criação. O `--force-recreate` resolve; `restart` não. Depois, reinicie o
uvicorn no terminal do container.

!!! warning "Não faça isto na produção"
    No Alienware, o `flyhub-mediamtx` já ocupa a 1935. Publicar um vídeo falso
    em `live/m4td` toma o lugar do drone. Ali, use o modo de teste.

---

## O que fazer quando o badge não muda

Na ordem, do mais comum ao mais raro.

**1. O arquivo está no lugar certo?**

```bash
# 🖥️ HOST, produção
ls -l ~/Desktop/git_repositories/beltsentinel/models/
grep -c '^MODELS_DIR=/home/jorgemetri/Desktop/git_repositories/beltsentinel/models$' \
     ~/Desktop/git_repositories/beltsentinel/.env      # 1
```

O segundo comando confere o valor sem imprimir o `.env`. Tem de ser a `models/`
na **raiz do repositório** da plataforma. Não vale `backend/models/` nem
`data/models/`, que era o caminho antigo, de antes de a pasta sair do volume do
Docker.

**2. O container enxerga o arquivo?** (só no Dev Container)

```bash
# 🐳 CONTAINER
ls -l /models
```

Pasta vazia aqui, com o arquivo presente no host, significa que o volume não
está montado. Confira `./models:/models` no `docker-compose.yml` e recrie o
container.

**3. A inferência está desligada?**

O badge diz `MODELO DESLIGADO — vídeo cru`. O toggle da tela Voo está
desligado, e ele **sobrevive a reinício de propósito** (veja a seção seguinte).
Ligue no painel Modelo.

**4. O que a API diz?** (com o cookie, como em [Pela API](#pela-api))

```bash
# 🖥️ HOST
curl -s -b /tmp/bs.cookie localhost:8000/api/v1/model | jq '{weights_path, weights_exists, error}'
```

- `weights_exists: false`: a aplicação está procurando noutro caminho.
  `weights_path` diz qual, e ele vem de `MODEL_WEIGHTS`/`MODELS_DIR` no `.env`.
- `error` preenchido: o arquivo existe e não carregou. A mensagem traz o motivo:
  peso corrompido, incompatível ou `ultralytics` ausente no venv. Em produção,
  o venv precisa ter sido criado com `deploy/venv.sh --vision`.

**5. O arquivo foi reescrito com o mesmo `mtime`?**

É raro, mas acontece com algumas ferramentas de cópia. A detecção é por
`mtime`, então nada muda. Use **Recarregar**, no painel Modelo. O `make export`
não tem esse problema, porque grava arquivo novo.

Nada disso derruba a aplicação. Um peso corrompido volta ao passthrough, o
vídeo continua passando e o erro aparece na tela. **Um modelo ruim não pode
tirar a plataforma do ar.**

---

## Como o toggle funciona, e por que ele não descarrega os pesos

O botão fica no painel **Modelo**, na tela Voo.

**Desligar mantém os pesos em memória.** Religar volta a detectar no quadro
seguinte, sem os segundos de carga. São duas ações distintas:

| Ação | O que faz | O que **não** faz |
| --- | --- | --- |
| **Inferência** (toggle) | liga e desliga a detecção sobre o vídeo | não descarrega, não relê o disco |
| **Recarregar** | relê `best.pt` do disco agora | não liga nem desliga nada |

Juntar as duas num botão só impediria o teste que se faz sempre ao receber um
modelo novo: alternar durante o **mesmo voo** e comparar a imagem com e sem
detecção. Se desligar descarregasse, cada alternância pagaria de novo a carga
do modelo, e a comparação deixaria de ser prática.

**O estado do toggle é gravado no banco**, não numa variável do processo.
Reiniciar o backend não religa sozinho um modelo que alguém desligou de
propósito. Se religasse, um restart no meio de um teste mudaria em silêncio o
que está sendo medido.

```bash
# 🖥️ HOST: as três rotas, com o cookie de "Pela API"
curl -s -b /tmp/bs.cookie localhost:8000/api/v1/model
curl -s -b /tmp/bs.cookie -X POST localhost:8000/api/v1/model/toggle -H 'Content-Type: application/json' -d '{"enabled": false}'
curl -s -b /tmp/bs.cookie -X POST localhost:8000/api/v1/model/reload
```

---

## Por que os pesos não vão para o Git

Isto vale para o Git **desta plataforma**. Um `best.pt` de YOLO tem dezenas de
MB e **muda a cada treino**. O Git guarda cada versão para sempre: em um ano de
iteração, o repositório passaria de alguns MB para vários GB, e todo
`git clone`, de qualquer pessoa e para qualquer finalidade, pagaria por cada
treino já feito, inclusive os descartados. O histórico também não ajudaria,
porque o diff de dois binários de pesos não é legível.

Por isso `models/*.pt` e `models/metrics.json` estão no `.gitignore` daqui.

O peso **entregue** é versionado no repositório do modelo, por **Git LFS**, em
`models/desprotegido/` (`best.pt` sha `47ea1ad44b27…` mais o `metrics.json`).
O Git comum não serve para isso: ele não devolve o espaço depois, e reescrever
histórico para remover binários quebra o clone de todo mundo.

---

## Antes de treinar: preserve a partição

Ao gerar a versão no Roboflow, escolha **manter a divisão existente**
(*Keep existing split*), nunca *Rebalance*. O rebalanceamento redistribui as
imagens ao acaso e desfaz o split temporal. Quadros vizinhos no tempo voltam a
cair em partições diferentes, o modelo memoriza, e a métrica de validação sobe
para um número que não se sustenta em voo novo. Nada no treino indica que isso
aconteceu.

O `make evaluate` (e o notebook) conferem a partição e registram o resultado em
`metrics.json → dataset.split_check_ok`. Quando ele é `false`, o painel Modelo
mostra o aviso junto das métricas. O porquê está no
[ADR 004](../decisions/004-split-temporal.md) e em
[`notebooks/README.md`](https://github.com/jmetrimiranda/fly_hub_system-front_end-/blob/main/notebooks/README.md).
