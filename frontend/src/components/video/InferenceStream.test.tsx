import { fireEvent, render, screen } from "@testing-library/react";
import { ChakraProvider } from "@chakra-ui/react";
import { describe, expect, it, vi } from "vitest";
import { system } from "@/theme";
import type { ConnectionMetrics, TestModeState } from "@/types/api";
import { InferenceStream, TEST_MODE_BANNER } from "./InferenceStream";

const metrics = (overrides: Partial<ConnectionMetrics> = {}): ConnectionMetrics => ({
  resolution: "960×720",
  bitrate_mbps: 0.41,
  capture_fps: 30,
  inference_fps: 30,
  latency_ms: 12,
  dropped_frames: 0,
  stream_uptime_seconds: 42,
  codec: "H264",
  model_loaded: false,
  model_enabled: true,
  model_version: null,
  model_error: null,
  resolution_change: null,
  stream_error: null,
  ...overrides,
});

const testMode = (overrides: Partial<TestModeState> = {}): TestModeState => ({
  enabled: false,
  available: true,
  video_path: "/app/data/samples/voo-exemplo.mp4",
  video_name: "voo-exemplo.mp4",
  message: "Exibe voo-exemplo.mp4 em laço no lugar do stream, para demonstrar sem drone.",
  ...overrides,
});

const renderStream = (connected: boolean, overrides: Partial<ConnectionMetrics> = {}) =>
  render(
    <ChakraProvider value={system}>
      <InferenceStream connected={connected} metrics={metrics(overrides)} />
    </ChakraProvider>,
  );

const renderWithTestMode = (
  connected: boolean,
  state: TestModeState,
  onToggle = vi.fn(),
) => {
  render(
    <ChakraProvider value={system}>
      <InferenceStream
        connected={connected}
        metrics={metrics()}
        testMode={state}
        onToggleTestMode={onToggle}
      />
    </ChakraProvider>,
  );
  return onToggle;
};

describe("InferenceStream", () => {
  it("desconectado mantém o placeholder e não abre o stream", () => {
    renderStream(false);

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText(/Sem sinal/)).toBeInTheDocument();
  });

  it("conectado aponta o <img> para o endpoint MJPEG", () => {
    renderStream(true);

    const image = screen.getByRole("img");
    expect(image.getAttribute("src")).toContain("/flight/stream");
    expect(screen.getByText("Conectando ao stream…")).toBeInTheDocument();
  });

  it("sem pesos, o badge diz que o vídeo é cru", () => {
    renderStream(true);
    expect(screen.getByText("SEM MODELO — vídeo cru")).toBeInTheDocument();
  });

  it("com pesos carregados, o badge nomeia o arquivo", () => {
    renderStream(true, { model_loaded: true, model_version: "best.pt" });
    expect(screen.getByText("MODELO best.pt")).toBeInTheDocument();
  });

  it("inferência desligada não é o mesmo que não ter modelo", () => {
    // Os dois casos dão a mesma imagem — vídeo cru, sem caixa. O badge é a
    // única coisa que separa "escolhi desligar" de "não há peso nenhum".
    renderStream(true, { model_loaded: true, model_enabled: false, model_version: "best.pt" });

    expect(screen.getByText("MODELO DESLIGADO — vídeo cru")).toBeInTheDocument();
    expect(screen.queryByText("SEM MODELO — vídeo cru")).not.toBeInTheDocument();
  });

  it("pesos que existem mas não carregam são o terceiro estado", () => {
    renderStream(true, { model_error: "ultralytics indisponível" });
    expect(screen.getByText("MODELO NÃO CARREGOU — vídeo cru")).toBeInTheDocument();
  });

  it("erro no stream vira mensagem tratada, não imagem quebrada", () => {
    renderStream(true, { stream_error: "stream interrompido" });

    fireEvent.error(screen.getByRole("img"));

    expect(screen.getByText(/stream interrompido/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Tentar novamente/ })).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("tentar de novo reabre a conexão com uma URL diferente", () => {
    renderStream(true);
    const first = screen.getByRole("img").getAttribute("src");

    fireEvent.error(screen.getByRole("img"));
    fireEvent.click(screen.getByRole("button", { name: /Tentar novamente/ }));

    const retried = screen.getByRole("img").getAttribute("src");
    expect(retried).not.toBe(first);
    expect(retried).toContain("tentativa=1");
  });

  // --- modo de teste ---------------------------------------------------------

  it("com o modo ligado, a faixa diz que não é o voo ao vivo", () => {
    renderWithTestMode(false, testMode({ enabled: true }));

    expect(screen.getByText(TEST_MODE_BANNER)).toBeInTheDocument();
    // E o vídeo aparece mesmo sem sinal do drone: é o caso que o modo cobre.
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("com o modo desligado, nada na tela sugere vídeo gravado", () => {
    renderWithTestMode(true, testMode());

    expect(screen.queryByText(TEST_MODE_BANNER)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Vídeo de teste desligado/ })).toBeEnabled();
  });

  it("sem arquivo em disco, o botão fica desabilitado explicando onde colocá-lo", () => {
    const ausente = testMode({
      available: false,
      message:
        "Nenhum vídeo em /app/data/samples/voo-exemplo.mp4. Copie um arquivo com esse nome " +
        "para a pasta e o botão habilita sozinho, sem reiniciar.",
    });
    renderWithTestMode(true, ausente);

    const botao = screen.getByRole("button", { name: /Vídeo de teste/ });
    expect(botao).toBeDisabled();
    // A explicação vive no invólucro: navegador nenhum mostra tooltip de
    // elemento desabilitado.
    expect(botao.parentElement).toHaveAttribute("title", ausente.message);
  });

  it("clicar alterna para o estado oposto", () => {
    const onToggle = renderWithTestMode(true, testMode({ enabled: true }));

    fireEvent.click(screen.getByRole("button", { name: /Vídeo de teste ligado/ }));

    expect(onToggle).toHaveBeenCalledWith(false);
  });
});