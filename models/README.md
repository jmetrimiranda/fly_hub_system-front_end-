# Onde o peso do modelo mora

Esta pasta é o **ponto de entrega** do modelo de visão. O `make export` do
repositório do modelo copia dois arquivos para cá, e ninguém faz mais nada.

```
models/
├── README.md       este arquivo, versionado
├── .gitkeep        mantém a pasta no Git mesmo vazia
├── best.pt         ← o peso entregue        (ignorado pelo Git)
└── metrics.json    ← as métricas do treino  (ignorado pelo Git)
```

A aplicação lê `MODELS_DIR/best.pt` e o `metrics.json` ao lado dele:

| Onde a aplicação roda | `MODELS_DIR` |
| --- | --- |
| Produção nativa (Alienware) | `/home/jorgemetri/Desktop/git_repositories/beltsentinel/models`, **absoluto** |
| Dev Container | `/models`, montada a partir desta pasta |

`/models` só existe dentro de container. Em produção, com esse valor no `.env`,
o badge diz `SEM MODELO` mesmo com o arquivo aqui.

---

## O contrato

O treino mora noutro repositório, `modelo_visao_computacional_protecao_correia`
(branch `entrega-beltsentinel`):

```
1. make train      treina (no repositório do modelo)
2. make evaluate   P/R/mAP + alarme falso -> runs/detect/<treino>/metrics.json
3. make export     copia best.pt e DEPOIS metrics.json para esta pasta
4. Confira na tela Voo: badge "MODELO best.pt", classe Desprotegido, métricas
5. Commit no repositório do modelo (reports/entregas/*.json)
```

O `make export` confere que o `metrics.json` é daquele `best.pt` (sha256), copia
cada arquivo para um temporário e troca de nome de forma atômica. O destino
padrão é `../beltsentinel/models`; `BELTSENTINEL_MODELS_DIR` troca o destino.
O `notebooks/treino-yolo.ipynb` continua como alternativa e copia os mesmos dois
arquivos.

**Se algum passo exigir editar código, editar configuração ou rodar um comando
na aplicação, o desenho falhou e precisa ser corrigido**, e não contornado com
uma instrução a mais aqui. Não há endpoint de upload, não há migration, não há
reinício: a aplicação confere o arquivo sozinha, no máximo uma vez por segundo,
e recarrega quando o `mtime` muda.

A exceção conhecida é o limiar. O modelo `Desprotegido` pede **0,5**
(`limiar_recomendado` do `metrics.json`). Enquanto a plataforma não lê esse
campo, o valor vem de `MODEL_CONF` no `.env` (sem a linha, vale 0,25), e mudar
exige reiniciar o backend.

O passo 4 é a verificação, não uma formalidade. É ele que separa "copiei o
arquivo" de "a aplicação está usando o arquivo". O passo a passo, com o `curl`
autenticado que confere classe, limiar e sha256, está em
[Onde colocar o peso do modelo](../docs/modelo/index.md).

---

## Por que os pesos não vão para o Git

Um `best.pt` de YOLO tem dezenas de MB e **muda a cada treino**. O Git guarda
cada versão para sempre: em um ano de iteração o repositório passaria de
alguns MB para vários GB, e todo `git clone` — de qualquer pessoa, para
qualquer finalidade — pagaria por cada treino já feito, inclusive os
descartados. O histórico também não ajudaria a entender nada: o diff de dois
arquivos binários de pesos não é legível.

Por isso `models/*.pt` e `models/metrics.json` estão no `.gitignore` desta
plataforma. O peso **entregue** é versionado no repositório do modelo, por
**Git LFS**, em `models/desprotegido/`, junto com o código que o produz e o
histórico de entregas. Não o Git comum: ele não tem como devolver o espaço
depois, e reescrever histórico para remover binários quebra o clone de todo
mundo.

---

## O que a aplicação faz com cada arquivo

| Arquivo | Obrigatório | O que acontece |
| --- | --- | --- |
| `best.pt` | sim, para inferir | carregado no `Detector`; sem ele o vídeo passa cru e o badge diz `SEM MODELO` |
| `metrics.json` | não | vira as métricas na tela e linhas em `model_metrics`; ausente, o modelo funciona igual e a tela só não mostra mAP |

`metrics.json` é opcional de propósito: um `best.pt` copiado à mão, de outra
fonte, tem que funcionar. A ausência de métrica não é erro de modelo.

---

## Ligar e desligar a inferência

O botão fica na tela **Voo**, ao lado do painel Pipeline.

- **Desligar não descarrega os pesos.** O modelo continua em memória e religar
  volta a detectar no quadro seguinte, sem os segundos de carga. É o que
  permite comparar o mesmo voo com e sem detecção — o primeiro teste que se faz
  ao receber um modelo novo.
- **Recarregar** (`POST /api/v1/model/reload`) relê o disco. É outra ação, para
  o caso raro de o arquivo ser reescrito com o mesmo `mtime`.
- O estado do toggle é **persistido**. Reiniciar o backend não religa sozinho
  um modelo que alguém desligou de propósito.

---

## Quando o peso não carrega

Um `.pt` corrompido, incompatível ou treinado por uma versão incompatível do
Ultralytics **não derruba a aplicação**. O detector volta ao passthrough, o
vídeo continua passando, o badge fica vermelho com `MODELO NÃO CARREGOU — vídeo
cru` e a mensagem do erro aparece na tela. Um peso ruim não pode tirar a
plataforma do ar.
