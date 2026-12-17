/**
 * Player do vídeo com inferência.
 *
 * MJPEG dispensa hls.js e video.js: um `<img>` apontando para o endpoint basta,
 * e o navegador troca o quadro sozinho enquanto a resposta multipart estiver
 * aberta. Fechar a aba encerra a resposta, e o backend libera o RTSP.
 *
 * O que o quadro mostra é a imagem **processada** — o resultado do modelo, com
 * a sobreposição desenhada pelo backend. A imagem original é assunto da tela
 * Dataset, e as duas nunca se misturam.
 *
 * O **modo de teste** troca a origem dos quadros por um arquivo local, e é o
 * mesmo endpoint: a conexão multipart nem se refaz, o próximo quadro já vem do
 * arquivo. Por isso a tela precisa gritar qual dos dois está no ar — faixa,
 * borda de aviso e rótulo no botão. Ver vídeo gravado achando que é o voo é o
 * pior erro possível numa tela de inspeção.
 *
 * Componente sem hook de dados de propósito: quem consulta e quem alterna é a
 * página. Assim ele continua testável sem TanStack Query no meio.
 */
import { useEffect, useState } from "react";
import { Box, Button, Flex, Text } from "@chakra-ui/react";
import { AlertTriangle, FlaskConical, RotateCw } from "lucide-react";
import { StatusDot } from "@/components/ui/StatusDot";
import { flightService } from "@/services/api";
import type { ConnectionMetrics, TestModeState } from "@/types/api";

interface Props {
  /** Só monta o `<img>` com sinal: desconectado mantém o placeholder. */
  connected: boolean;
  metrics: ConnectionMetrics;
  /** Vídeo de teste. `undefined` enquanto o servidor ainda não respondeu. */
  testMode?: TestModeState;
  onToggleTestMode?: (enabled: boolean) => void;
  toggling?: boolean;
}

type Phase = "loading" | "playing" | "error";

export const TEST_MODE_BANNER = "VÍDEO DE TESTE — NÃO É O VOO AO VIVO";

/**
 * O badge nunca fica em silêncio, e é por isso que ele tem quatro rótulos.
 *
 * Os três primeiros são causas diferentes para a **mesma imagem**: vídeo cru,
 * sem caixa nenhuma. Sem pesos, com pesos que não carregaram, e com pesos
 * carregados e a inferência desligada de propósito. Quem olha a tela precisa
 * saber em qual dos três está — ver vídeo cru achando que o modelo não achou
 * nada é pior que não ver vídeo.
 */
function modelBadge(metrics: ConnectionMetrics): { tone: "live" | "warn" | "down"; label: string } {
  if (metrics.model_loaded && metrics.model_enabled) {
    return { tone: "live", label: `MODELO ${metrics.model_version ?? "ativo"}` };
  }
  if (metrics.model_loaded) {
    return { tone: "warn", label: "MODELO DESLIGADO — vídeo cru" };
  }
  if (metrics.model_error) {
    return { tone: "down", label: "MODELO NÃO CARREGOU — vídeo cru" };
  }
  return { tone: "warn", label: "SEM MODELO — vídeo cru" };
}

export function InferenceStream({ connected, metrics, testMode, onToggleTestMode, toggling }: Props) {
  const [attempt, setAttempt] = useState(0);
  const [phase, setPhase] = useState<Phase>("loading");

  const testing = testMode?.enabled ?? false;
  // Com o modo de teste ligado há vídeo mesmo sem sinal do drone — é o caso que
  // ele existe para cobrir.
  const visible = connected || testing;

  // Reconectar depois de uma queda: o estado volta a "carregando" tanto quando
  // o operador insiste quanto quando o sinal volta sozinho. A dependência é o
  // `<img>` estar montado, não `connected`: alternar o modo de teste mantém a
  // mesma resposta multipart aberta, e zerar aqui deixaria o "Conectando…"
  // cobrindo um vídeo que já está passando — o `onLoad` não se repete.
  useEffect(() => {
    setPhase("loading");
  }, [attempt, visible]);

  const badge = modelBadge(metrics);

  return (
    <Box
      rounded="card"
      overflow="hidden"
      bg="bg.viewer"
      borderWidth={testing ? "2px" : "1px"}
      borderColor={testing ? "signal.warn" : "border.subtle"}
      minH="460px"
      position="relative"
    >
      {/* Faixa persistente, não dispensável: enquanto o arquivo estiver no ar,
          o aviso vale. */}
      {testing && (
        <Flex
          position="absolute"
          top={0}
          left={0}
          right={0}
          zIndex={2}
          align="center"
          justify="center"
          gap={2}
          bg="signal.warn"
          color="ink.950"
          px={3}
          py={1.5}
        >
          <AlertTriangle size={14} />
          <Text textStyle="readout" fontSize="xs" fontWeight="700" letterSpacing="0.04em">
            {TEST_MODE_BANNER}
          </Text>
        </Flex>
      )}

      {visible && phase !== "error" && (
        <img
          key={attempt}
          src={flightService.streamUrl(attempt)}
          alt={
            testing
              ? "Vídeo de teste em laço, com as detecções do modelo"
              : "Vídeo do voo com as detecções do modelo"
          }
          onLoad={() => setPhase("playing")}
          onError={() => setPhase("error")}
          style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}
        />
      )}

      {(!visible || phase !== "playing") && (
        <Flex
          position="absolute"
          inset={0}
          align="center"
          justify="center"
          direction="column"
          gap={2}
          textAlign="center"
          px={6}
        >
          {!visible && (
            <>
              <Text textStyle="label" color="whiteAlpha.700">
                Stream com inferência
              </Text>
              <Text fontSize="sm" color="whiteAlpha.600" maxW="46ch">
                Sem sinal. Publique o endereço abaixo no FlightHub para começar.
              </Text>
            </>
          )}

          {visible && phase === "loading" && (
            <Text fontSize="sm" color="whiteAlpha.600">
              {testing ? "Abrindo o vídeo de teste…" : "Conectando ao stream…"}
            </Text>
          )}

          {visible && phase === "error" && (
            <>
              <Box color="signal.down">
                <AlertTriangle size={20} />
              </Box>
              <Text fontSize="sm" color="whiteAlpha.800" maxW="46ch">
                {metrics.stream_error
                  ? `O vídeo foi interrompido: ${metrics.stream_error}.`
                  : "O vídeo foi interrompido."}{" "}
                O restante da tela continua funcionando.
              </Text>
              <Button size="sm" variant="outline" mt={2} onClick={() => setAttempt((n) => n + 1)}>
                <RotateCw size={14} /> Tentar novamente
              </Button>
            </>
          )}
        </Flex>
      )}

      <Flex
        position="absolute"
        left={4}
        bottom={4}
        align="center"
        gap={2}
        bg="blackAlpha.600"
        px={3}
        py={1.5}
        rounded="control"
      >
        <StatusDot tone={badge.tone} />
        <Text textStyle="readout" fontSize="xs" color="white">
          {badge.label}
        </Text>
      </Flex>

      <TestModeButton
        state={testMode}
        pending={toggling}
        onToggle={(enabled) => onToggleTestMode?.(enabled)}
      />
    </Box>
  );
}

/**
 * O botão fica junto do badge de modo, no próprio card de vídeo: é ali que se
 * olha para saber o que está passando, e é ali que se troca.
 *
 * Sem arquivo em disco ele é **desabilitado**, não escondido: um botão que some
 * não ensina onde colocar o vídeo. O caminho vai no `title` — e o servidor
 * recusa do mesmo jeito, porque desabilitar na tela é conveniência, não guarda.
 */
function TestModeButton({
  state,
  pending,
  onToggle,
}: {
  state?: TestModeState;
  pending?: boolean;
  onToggle: (enabled: boolean) => void;
}) {
  const enabled = state?.enabled ?? false;
  const available = state?.available ?? false;

  return (
    // O `title` fica no invólucro: navegador nenhum mostra tooltip de elemento
    // desabilitado, e é justamente desabilitado que ele precisa explicar.
    <Box position="absolute" right={4} bottom={4} title={state?.message}>
      <Button
        size="xs"
        variant={enabled ? "solid" : "subtle"}
        colorPalette={enabled ? "orange" : "gray"}
        disabled={!state || !available || pending}
        loading={pending}
        onClick={() => onToggle(!enabled)}
      >
        <FlaskConical size={14} /> Vídeo de teste {enabled ? "ligado" : "desligado"}
      </Button>
    </Box>
  );
}
