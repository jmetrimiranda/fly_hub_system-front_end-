import { api, apiUrl } from "./client";
import type {
  CollectionPreflight,
  CollectionSession,
  CollectionStartParams,
  FlightStatus,
  PipelineState,
  Telemetry,
  TestModeState,
} from "@/types/api";

/**
 * Voo, coleta e pipeline.
 *
 * O componente chama `flightService.startCollection()` e mais nada. Onde a
 * requisição vai, o que ela envia e como o erro é traduzido é assunto desta
 * camada.
 */
export const flightService = {
  getStatus: () => api.get<FlightStatus>("/flight/status").then((r) => r.data),

  /**
   * URL do vídeo com inferência. O `<img>` do player fala direto com o
   * backend — MJPEG não passa pelo axios —, mas o endereço continua saindo
   * daqui: componente não monta string de API.
   *
   * `attempt` existe para o botão de tentar de novo: a URL precisa mudar para
   * o navegador reabrir a conexão em vez de reaproveitar a que falhou.
   */
  streamUrl: (attempt = 0): string =>
    apiUrl(attempt > 0 ? `/flight/stream?tentativa=${attempt}` : "/flight/stream"),

  setEndpoint: (endpoint: string) =>
    api.put<FlightStatus>("/flight/endpoint", { endpoint }).then((r) => r.data),

  /**
   * Última posição conhecida, para o mapa se posicionar na montagem. Daí em
   * diante quem alimenta a tela é o evento SSE — isto não vira polling.
   * `204` significa que a fonte de voo ainda não produziu amostra alguma.
   */
  getTelemetry: (): Promise<Telemetry | null> =>
    api.get<Telemetry>("/flight/telemetry").then((r) => (r.status === 204 ? null : r.data)),

  getTestMode: () => api.get<TestModeState>("/flight/test-mode").then((r) => r.data),

  /**
   * Alterna entre o stream ao vivo e o vídeo de teste. Só a origem dos quadros
   * muda: o MJPEG continua sendo o mesmo endpoint, e por isso o player não
   * precisa reabrir a conexão — o próximo quadro já vem do arquivo.
   *
   * O servidor recusa ligar sem arquivo em disco; a tela desabilita o botão
   * antes disso, mas a guarda que vale é a de lá.
   */
  setTestMode: (enabled: boolean) =>
    api.post<TestModeState>("/flight/test-mode", { enabled }).then((r) => r.data),

  /**
   * As pré-condições da coleta. O botão consulta isto para habilitar ou não, e
   * o modal de erro lista o que voltou com `ok: false`.
   */
  getCollectionPreflight: () =>
    api.get<CollectionPreflight>("/flight/collection/preflight").then((r) => r.data),

  getCurrentCollection: () =>
    api.get<CollectionSession | null>("/flight/collection/current").then((r) => r.data),

  /** Os parâmetros vêm do modal de confirmação; o servidor revalida a guarda. */
  startCollection: (params: CollectionStartParams) =>
    api.post<CollectionSession>("/flight/collection/start", params).then((r) => r.data),

  pauseCollection: () =>
    api.post<CollectionSession>("/flight/collection/pause").then((r) => r.data),

  resumeCollection: () =>
    api.post<CollectionSession>("/flight/collection/resume").then((r) => r.data),

  saveCollection: () => api.post<CollectionSession>("/flight/collection/save").then((r) => r.data),

  cancelCollection: () =>
    api.post<CollectionSession>("/flight/collection/cancel").then((r) => r.data),

  getPipeline: () => api.get<PipelineState>("/flight/pipeline").then((r) => r.data),

  startPipeline: () => api.post<PipelineState>("/flight/pipeline/start").then((r) => r.data),

  stopPipeline: () => api.post<PipelineState>("/flight/pipeline/stop").then((r) => r.data),
};
