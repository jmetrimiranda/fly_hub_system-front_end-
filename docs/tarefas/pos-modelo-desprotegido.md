# Pendências depois do modelo Desprotegido

!!! note "Só registro"
    Nada aqui foi implementado. Esta página junta o que a entrega do modelo
    `Desprotegido` (17/dez) e a auditoria do dataset deixaram pendente na
    plataforma. Cada item vira uma tarefa própria quando for priorizado, no
    formato de `_TEMPLATE.md`. Os números de linha valem para o commit em que
    esta página entrou.

## Contexto

O primeiro modelo real chegou: uma classe, `Desprotegido` (grade de proteção
faltando na correia), `yolo26s` com `imgsz` 1280, entregue por `make export` do
repositório `modelo_visao_computacional_protecao_correia`. O `metrics.json` dele
traz mais do que a plataforma lê hoje: `limiar_recomendado` (0,5),
`alarme_falso` por limiar e o `weights.sha256` do peso avaliado.

A auditoria do dataset mediu o comportamento num voo inteiro, a 1 quadro/s:

- a 0,50, houve 7 quadros de alarme falso fora do trecho das falhas;
- exigindo 2 quadros seguidos, sobra cerca de 1 evento falso por voo, e as 11
  falhas encenadas continuam detectadas;
- o modelo, que é *NMS-free*, às vezes emite **duas caixas para a mesma
  abertura** (IoU acima de 0,8).

A plataforma foi desenhada antes de existir modelo: cor única para qualquer
classe, card de MAPE (métrica de regressão) no Dashboard e nenhuma persistência
de detecção.

## Objetivo

A plataforma usa o que o `metrics.json` já entrega, sem reinício nem edição de
`.env` a cada modelo novo. Ela também mostra um alarme confiável: confirmado
em 2 quadros, sem caixa duplicada, em vermelho e registrado no banco.

## Arquivos envolvidos

| Arquivo | O que muda |
| --- | --- |
| `backend/app/integrations/vision/detector.py` | limiar vindo do `metrics.json` (`:72`, `:303`); deduplicação de caixas; cor por estado (`:53`, `:337-342`) |
| `backend/app/integrations/vision/stream.py` | HUD conta detecções deduplicadas e mostra o estado de alarme (`:264`) |
| `backend/app/services/model_service.py` | conferência do sha (`:171-180`); expor `limiar_recomendado` e `alarme_falso` |
| `backend/app/schemas/model.py` | `TrainingMetrics` ganha `limiar_recomendado`, `alarme_falso` e `sha_confere` |
| `backend/app/services/dashboard_service.py` | card de mAP e de alarme falso no lugar do MAPE (`:31-44`) |
| `backend/app/models/inspection.py` | `Damage` (`:41`) recebe as detecções confirmadas |
| `frontend/src/components/model/ModelPanel.tsx` | limiar em uso e origem dele, alarme falso, aviso de sha, exemplos de predição |
| `frontend/src/pages/dashboard/DashboardPage.tsx` | os cards novos |
| `CLAUDE.md`, `docs/flight.md`, `docs/modelo/index.md` | remover a exceção do `MODEL_CONF` quando o item 1 estiver pronto |

## Passos

1. **Ler `limiar_recomendado` do `metrics.json`.**
   - O `Detector` usa o `limiar_recomendado` do `metrics.json` ao lado do
     `best.pt`. O `MODEL_CONF` vira reserva, para quando não houver
     `metrics.json` ou o campo faltar.
   - **Decidir antes:** um `MODEL_CONF` escrito no `.env` deve vencer o
     `metrics.json` (override consciente) ou não?
   - `/model` devolve `conf` e a origem dele (`metrics` ou `env`).
   - Isto acaba com a exceção "mudar o limiar exige reiniciar".
2. **Ler `alarme_falso` do `metrics.json`.**
   - O painel Modelo mostra, para o limiar em uso, a taxa de alarme falso nas
     negativas (por exemplo, `0/70 valid · 0/49 test`) e as positivas
     detectadas (`36/36`).
   - Campo opcional: `metrics.json` antigo não pode virar `metrics_error`.
3. **Conferir o sha.**
   - Calcular o sha256 do `best.pt` carregado e comparar com
     `metrics.weights.sha256`.
   - Se divergir, mostrar um aviso no painel: as métricas são de outro peso.
     O peso continua carregado.
   - Hoje o sha só vira a versão (`best@<sha12>`). O `make export` já recusa
     entregar par trocado, mas uma cópia manual não passa por essa trava.
4. **Alarme só com 2 quadros seguidos.**
   - Uma detecção só vira **alarme** quando aparece em 2 quadros analisados
     seguidos, como na auditoria.
   - Cuidados:
     - a auditoria analisou 1 quadro/s, e a plataforma infere várias vezes por
       segundo. A regra precisa ser definida em tempo (por exemplo, persistir
       por cerca de 1 s), não em quadros do worker;
     - **evento não é falha.** As 11 falhas de um trecho contínuo viram 1
       evento sem rastreio por posição. Contar falhas exige associar caixas
       entre quadros (IoU ou centro).
5. **Caixas duplicadas do YOLO26 sem NMS.**
   - Antes de desenhar e contar, fundir caixas da mesma classe com IoU acima de
     um limiar (0,7 é um começo).
   - Ou avaliar a opção do Ultralytics de NMS para modelos *end-to-end*.
   - Medir no vídeo do voo `desprotegido_00`: nos quadros 599 e 1229 houve
     duplicata. Hoje o HUD mostra `N det` com a duplicata contada.
6. **Caixa vermelha para alarme.**
   - Hoje toda caixa sai em `BOX_COLOR = (80, 200, 120)` (verde, BGR), a cor de
     "tudo certo".
   - Detecção confirmada (item 4) deve sair em vermelho, e detecção ainda não
     confirmada, em amarelo.
   - A regra fica no backend, porque o quadro é desenhado lá. A classe de
     alarme não pode ser fixa no código: vem do `metrics.json` ou vale para
     qualquer classe.
7. **Card de mAP e de alarme falso no lugar do MAPE.**
   - O card MAPE do Dashboard lê `model_metrics.metric == "mape"`, que um
     detector nunca produz: ele mostra 0.
   - Trocar por mAP@50 do modelo vigente e pela taxa de alarme falso no limiar
     em uso.
   - Revisar a regra 4 do `CLAUDE.md`, que cita o MAPE.
8. **Persistir as detecções.**
   - Alarmes confirmados viram linhas em `damages`, com `label`, `confidence`,
     `detected_at`, `frame_reference` e bbox.
   - **Decidir antes:**
     - qual `inspection` recebe as linhas (uma por voo?);
     - se o quadro é gravado em disco;
     - como isso convive com o modo de teste, cujas detecções **não** podem
       entrar no banco como voo.
9. **Exemplos de predição na tela Modelo.**
   - O M4TD mostrava três imagens do conjunto de teste com as predições
     desenhadas, geradas em segundo plano com cache em disco
     ([`app/samples.py`](https://github.com/jmetrimiranda/flyhub_connecting/blob/9e6b6d7/app/samples.py)).
   - Portar a ideia, sem inferir na requisição.
10. **Migrar os datasets v0.7–v1.0 do volume `flyhub_appdata`** (decisão do
    usuário).
    - **Situação:**
      - 4 datasets `source=collected`, com 22 imagens, 8 delas nunca enviadas
        ao Roboflow (v0.7 e v1.0);
      - os arquivos estão **só** no volume Docker `flyhub_appdata`, e o
        `datasets.storage_path` é `/data/datasets/vX`;
      - em produção nativa, `DATASETS_DIR=/var/lib/flyhub/datasets`, então o
        backend não alcança esses arquivos (`roboflow_service.py:113` usa o
        `storage_path` direto).
    - **Proposta:**
      - copiar o conteúdo do volume para `/var/lib/flyhub/datasets`, mantendo
        dono `jorgemetri`;
      - `UPDATE datasets SET storage_path = replace(storage_path,
        '/data/datasets/', '/var/lib/flyhub/datasets/') WHERE storage_path
        LIKE '/data/datasets/%'`. As imagens guardam `relative_path` e não
        mudam;
      - backup antes: o tar de 17/dez está em
        `~/flyhub-rename-backup/flyhub_appdata-20261217.tgz`.
    - **Até lá:** nunca `docker compose down -v` nem
      `docker volume rm/prune`.

## Restrições

- **Entregar modelo não mexe na aplicação.** Tudo o que o item 1 e o item 2
  leem vem do `metrics.json`, e um `metrics.json` ausente ou antigo continua
  funcionando (é opcional por contrato).
- **Um modelo ruim não derruba a plataforma.** Sha divergente e campo ilegível
  viram aviso, não exceção.
- **Modo de teste não gera dado.** Detecção do vídeo de exemplo não vira
  `Damage`.
- **Evento SSE não carrega o dado.** O alarme publica "mudou", e a tela
  revalida.
- **A marca é BeltSentinel, e `flyhub*` fica.** Nenhuma tabela, volume ou
  unidade muda de nome.
- Ordem de implementação do `CLAUDE.md`: schema → service → rota → teste →
  tipo → service do front → hook → componente → docs.

## Como verificar

```bash
cd backend && pytest -q
cd frontend && npm run lint && npm test
```

Ponta a ponta, no modo de teste, com um vídeo que tenha trecho sem proteção
(ver `backend/data/samples/README.md`):

- **item 1:** `/model` devolve `conf: 0.5` com origem `metrics`, sem
  `MODEL_CONF` no `.env`;
- **item 3:** um `metrics.json` de outro peso gera o aviso de sha no painel;
- **itens 4 e 6:** as caixas só ficam vermelhas depois de persistirem; um
  quadro isolado não dispara alarme;
- **item 5:** os quadros 599 e 1229 do voo `desprotegido_00` mostram uma caixa
  por abertura;
- **item 8:** com o modo de teste ligado, nenhuma linha nova em `damages`.

## Pronto quando

- [ ] O limiar vem do `metrics.json`, e a exceção do `MODEL_CONF` sai do
      `CLAUDE.md` e da documentação
- [ ] O painel Modelo mostra alarme falso e o aviso de sha
- [ ] O alarme exige confirmação e sai em vermelho; não há caixa duplicada
- [ ] O Dashboard não mostra mais MAPE
- [ ] Os alarmes confirmados de voo real ficam em `damages`
- [ ] Os datasets v0.7–v1.0 estão acessíveis ao backend nativo, ou a decisão
      de não migrar está registrada
- [ ] `pytest -q` passa
- [ ] `npm run lint` passa
- [ ] Documentação em `docs/` atualizada
