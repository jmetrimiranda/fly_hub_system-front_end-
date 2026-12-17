/**
 * Fundo da tela de login: o vídeo de um voo real de inspeção, escurecido.
 *
 * É decoração, e se comporta como tal:
 *
 * - **Some para leitor de tela** (`aria-hidden`) e não recebe foco nem clique.
 *   O formulário é o único conteúdo da página.
 * - **Nunca é o que garante a leitura.** Por baixo do vídeo fica o poster (o
 *   primeiro quadro, em JPEG) sobre o `ink.950`, e por cima uma película escura.
 *   Se o vídeo não carregar, o navegador não decodificar o formato, ou o
 *   autoplay for barrado (modo economia de bateria), sobra o poster — a mesma
 *   imagem parada — e o login funciona igual.
 * - **Com `prefers-reduced-motion: reduce` o vídeo nem é montado.** Não basta
 *   escondê-lo com CSS: um `<video autoplay>` escondido continua baixando e
 *   decodificando. Fica só o poster.
 * - **Pode ser pausado** (WCAG 2.2.2): movimento automático com mais de cinco
 *   segundos ao lado de outro conteúdo precisa de um jeito de parar.
 *
 * Os arquivos estão em `public/media/` — 14,5 s em laço, sem áudio, 720p.
 * O WebM (VP9) vem antes do MP4 (H.264) por ser menor; quem não o decodifica
 * pula para o seguinte. O quadro foi recortado (faixa de cima, ~8%) para tirar
 * o rótulo vermelho "SEM PROTECAO" gravado no vídeo: com `object-fit: cover`
 * ele aparecia cortado pela metade no canto, e numa tela de login lê-se como
 * alerta de segurança. Ao trocar o vídeo, refaça o recorte junto com o poster.
 */
import { useCallback, useRef, useState } from "react";
import { Box, IconButton, chakra } from "@chakra-ui/react";
import { Pause, Play } from "lucide-react";
import { usePrefersReducedMotion } from "@/components/drone3d/usePrefersReducedMotion";

const MEDIA = `${import.meta.env.BASE_URL}media`;
const LOGIN_VIDEO = {
  webm: `${MEDIA}/login-bg.webm`,
  mp4: `${MEDIA}/login-bg.mp4`,
  poster: `${MEDIA}/login-bg-poster.jpg`,
} as const;

export function LoginBackdrop() {
  const reduced = usePrefersReducedMotion();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [playing, setPlaying] = useState(false);
  // Erro na última `<source>` quer dizer que nenhuma serviu: fica o poster, e o
  // botão de pausar sai junto, porque não haveria o que pausar.
  const [failed, setFailed] = useState(false);

  // O React passa `muted` como propriedade, não como atributo, e o Safari do
  // iOS olha o atributo para liberar o autoplay. `defaultMuted` é o atributo.
  const attachVideo = useCallback((node: HTMLVideoElement | null) => {
    videoRef.current = node;
    if (node) {
      node.defaultMuted = true;
      node.muted = true;
    }
  }, []);

  const togglePlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      // Recusado pelo navegador, fica o quadro parado — não há o que avisar.
      video.play()?.catch(() => {});
    } else {
      video.pause();
    }
  };

  return (
    <>
      <Box
        position="fixed"
        inset={0}
        zIndex={0}
        overflow="hidden"
        pointerEvents="none"
        aria-hidden="true"
        bg="ink.950"
        bgImage={`url("${LOGIN_VIDEO.poster}")`}
        bgSize="cover"
        bgPos="center"
        bgRepeat="no-repeat"
      >
        {!reduced && (
          <chakra.video
            ref={attachVideo}
            autoPlay
            muted
            loop
            playsInline
            preload="metadata"
            poster={LOGIN_VIDEO.poster}
            disablePictureInPicture
            tabIndex={-1}
            aria-hidden="true"
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            display="block"
            w="100%"
            h="100%"
            objectFit="cover"
            objectPosition="center"
          >
            <source src={LOGIN_VIDEO.webm} type="video/webm" />
            <source src={LOGIN_VIDEO.mp4} type="video/mp4" onError={() => setFailed(true)} />
          </chakra.video>
        )}

        {/* Película: 60% de ink.950 até o meio, escurecendo para 88% embaixo,
            onde ficam o texto solto e o botão de pausa. Com 60% no mínimo, até
            um quadro todo branco deixa texto branco acima de 4,5:1 (WCAG AA). */}
        <Box
          position="absolute"
          inset={0}
          bgGradient="to-b"
          gradientFrom="ink.950/60"
          gradientVia="ink.950/60"
          gradientTo="ink.950/88"
        />
      </Box>

      {!reduced && !failed && (
        <IconButton
          aria-label={playing ? "Pausar vídeo de fundo" : "Reproduzir vídeo de fundo"}
          title={playing ? "Pausar vídeo de fundo" : "Reproduzir vídeo de fundo"}
          onClick={togglePlayback}
          position="fixed"
          bottom={4}
          right={4}
          zIndex={2}
          size="sm"
          variant="plain"
          color="white"
          bg="blackAlpha.600"
          backdropFilter="blur(8px)"
          rounded="control"
          _hover={{ bg: "blackAlpha.700" }}
        >
          {playing ? <Pause size={16} /> : <Play size={16} />}
        </IconButton>
      )}
    </>
  );
}
