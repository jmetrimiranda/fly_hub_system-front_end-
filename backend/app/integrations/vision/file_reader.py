"""Leitor de quadros de um arquivo local — o modo de teste.

Segunda implementação de `FrameSource` (ver `source.py`). Percorre um `.mp4` em
laço no lugar do stream ao vivo, para demonstrar a aplicação sem drone e sem
nenhuma dependência externa: nada de ffmpeg publicando, nada de path
alternativo no MediaMTX.

```text
data/samples/voo-exemplo.mp4 ──► leitor (thread) ──► slot de 1 quadro ──► worker
                                 respeita o FPS      o MESMO slot da       igual
                                 do arquivo          fonte ao vivo
```

Três decisões que o arquivo tem e o RTSP não:

* **O ritmo é o do vídeo, não o da decodificação.** Sem a espera entre quadros,
  um arquivo de trinta segundos passaria em dois: o `read()` de um arquivo
  local não espera nada, ao contrário do socket RTSP. O relógio é acumulado a
  partir do instante de abertura, não `sleep(1/fps)` a cada volta, para o
  atraso de um quadro lento não virar deriva.
* **O fim do arquivo reabre em vez de rebobinar.** Posicionar por quadro
  (`CAP_PROP_POS_FRAMES`) depende do contêiner e falha em silêncio em alguns;
  reabrir custa uma construção de `VideoCapture` por volta inteira do vídeo e
  funciona sempre.
* **A volta do laço não desconecta.** `connected` continua verdadeiro entre uma
  passagem e a seguinte, e o tempo de exibição conta desde que o modo de teste
  ligou — piscar "sem sinal" a cada volta seria ruído, não informação.

Arquivo ausente não é exceção: o leitor fica em espera dizendo o caminho, e a
tela mostra a mesma frase. Quem impede o modo de ser ligado sem arquivo é o
`TestModeService`.
"""

from __future__ import annotations

import itertools
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

from .metrics import RateMeter, VideoStats
from .reader import IDLE_TICK_S, Consumers, Frame, FrameSlot

log = get_logger(__name__)

DEFAULT_FPS = 30.0
"""Taxa assumida quando o contêiner não declara uma utilizável."""
MIN_FPS = 1.0
MAX_FPS = 120.0
"""Limites de sanidade: arquivo gerado por captura de tela costuma trazer 0, e
alguns contêineres trazem 1000. Os dois dariam ritmo absurdo."""
RETRY_S = 1.0
"""Espera entre tentativas quando o arquivo não está lá ou não abre."""


def _open_file(path: str) -> Any:
    """Abertura padrão, com OpenCV. Injetável para testar sem arquivo."""
    import cv2

    return cv2.VideoCapture(path)


def _declared_fps(capture: Any) -> float:
    """FPS do contêiner, saneado. Nunca levanta: taxa ruim vira a padrão."""
    import cv2

    try:
        value = float(capture.get(cv2.CAP_PROP_FPS))
    except (AttributeError, TypeError, ValueError):
        return DEFAULT_FPS
    return value if MIN_FPS <= value <= MAX_FPS else DEFAULT_FPS


class FileReader:
    """Thread que mantém o slot alimentado com os quadros do arquivo."""

    def __init__(
        self,
        *,
        path: Callable[[], Path] | None = None,
        open_capture: Callable[[str], Any] = _open_file,
        fps: Callable[[Any], float] = _declared_fps,
        consumers: Consumers | None = None,
        waiter: Callable[[float], Any] | None = None,
    ) -> None:
        self.slot = FrameSlot()
        self.consumers = consumers or Consumers()
        self._path = path or (lambda: settings.test_video_path)
        self._open = open_capture
        self._fps = fps

        self._stop = threading.Event()
        self._wait = waiter or self._stop.wait
        self._thread: threading.Thread | None = None

        self._lock = threading.Lock()
        self._capture_rate = RateMeter()
        self._seq = itertools.count(1)
        self._open_at: float | None = None
        self._source: str | None = None
        self._error: str | None = None
        self._frames = 0
        self._loops = 0
        self._resolution: tuple[int, int] | None = None

    # --- ciclo de vida --------------------------------------------------------

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self.run, name="video-file-reader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        self._thread = None

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    # --- laço -----------------------------------------------------------------

    def run(self) -> None:
        capture = None
        interval = 1.0 / DEFAULT_FPS
        next_frame_at = 0.0

        while not self._stop.is_set():
            if self.consumers.total() == 0:
                # Ninguém olhando: o arquivo não precisa ficar aberto.
                if capture is not None:
                    capture.release()
                    capture = None
                    self._close(None)
                self._wait(IDLE_TICK_S)
                continue

            if capture is None:
                path = self._path()
                if not _is_file(path):
                    self._close(f"nenhum vídeo de teste em {path}")
                    self._wait(RETRY_S)
                    continue

                capture = self._open(str(path))
                if not capture.isOpened():
                    capture.release()
                    capture = None
                    self._close(f"não foi possível abrir {path}")
                    self._wait(RETRY_S)
                    continue

                interval = 1.0 / self._fps(capture)
                self._opened(path)
                next_frame_at = time.monotonic()

            ok, image = capture.read()
            if not ok or image is None:
                # Fim do arquivo. Recomeça sem desconectar: a volta do laço não
                # é uma queda de sinal, e a tela não deve piscar por causa dela.
                capture.release()
                capture = None
                with self._lock:
                    self._loops += 1
                continue

            self._publish(image)

            next_frame_at += interval
            delay = next_frame_at - time.monotonic()
            if delay > 0:
                self._wait(delay)
            else:
                # Decodificação mais lenta que o vídeo: segue no ritmo possível
                # sem tentar recuperar o atraso, que só produziria avanço rápido.
                next_frame_at = time.monotonic()

        if capture is not None:
            capture.release()

    def _opened(self, path: Path) -> None:
        first = False
        with self._lock:
            self._error = None
            self._source = str(path)
            if self._open_at is None:
                # O relógio conta desde que o modo de teste ligou, não desde a
                # última volta do laço.
                self._open_at = time.monotonic()
                first = True
        if first:
            log.info("video_teste_aberto", arquivo=str(path))

    def _close(self, error: str | None) -> None:
        with self._lock:
            was_open = self._open_at is not None
            changed = error != self._error
            self._open_at = None
            self._error = error
        self._capture_rate.reset()
        self.slot.clear()
        if error and (was_open or changed):
            log.warning("video_teste_indisponivel", error=error)

    def _publish(self, image: Any) -> None:
        now = time.monotonic()
        with self._lock:
            started = self._open_at or now
            self._frames += 1
            height, width = image.shape[:2]
            self._resolution = (width, height)

        self._capture_rate.tick()
        self.slot.publish(
            Frame(
                image=image,
                seq=next(self._seq),
                captured_at=now,
                captured_epoch=time.time(),
                session_started_at=started,
            )
        )

    # --- estado ---------------------------------------------------------------

    @property
    def capture_fps(self) -> float:
        return self._capture_rate.value()

    @property
    def loops(self) -> int:
        """Quantas vezes o arquivo já recomeçou."""
        with self._lock:
            return self._loops

    def snapshot(self) -> VideoStats:
        """A metade da tabela CONEXÃO que o arquivo conhece.

        `retry_in_seconds` fica sempre vazio: não há backoff aqui. Um arquivo
        que não abre não melhora com espera exponencial — ou alguém copia o
        vídeo para a pasta, ou o modo de teste continua indisponível.
        """
        with self._lock:
            started = self._open_at
            error = self._error
            source = self._source
            frames = self._frames
            resolution = self._resolution

        now = time.monotonic()
        connected = started is not None
        return VideoStats(
            connected=connected,
            source=source,
            error=error,
            consumers=self.consumers.total(),
            capture_fps=self._capture_rate.value() if connected else None,
            dropped_frames=self.slot.dropped,
            frames=frames,
            uptime_seconds=int(now - started) if started else 0,
            resolution=f"{resolution[0]}×{resolution[1]}" if resolution else None,
        )


def _is_file(path: Path) -> bool:
    """Existe e é arquivo. Um erro de montagem responde "não", não levanta."""
    try:
        return path.is_file()
    except OSError:
        return False
