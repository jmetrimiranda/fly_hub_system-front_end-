"""Inferência sobre o quadro e saída MJPEG.

Segundo estágio do arranjo descrito em `reader.py`:

```text
leitor ──► slot ──► worker (thread) ──► slot ──► N clientes
                    detect + overlay   de 1     GET /flight/stream
                    + imencode         JPEG
```

A inferência roda **uma vez por quadro, não uma vez por cliente**: dois
navegadores abertos não dobram o custo, os dois leem do mesmo slot de saída.

O gerador MJPEG não encerra quando não há sinal — emite um quadro sintético com
o motivo, a ~1 fps. Encerrar o multipart deixaria um ícone quebrado na tela e
obrigaria o navegador a reconectar; assim, quando o stream volta, a imagem
volta sozinha na mesma conexão.

A **origem** dos quadros é trocável: `set_test_mode()` põe o leitor de arquivo
no lugar do leitor RTSP. Do slot para a frente nada muda — detector,
sobreposição, HUD, MJPEG e coleta continuam idênticos. Ver `source.py`.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from app.core.config import settings
from app.core.logging import get_logger

from .detector import Detection, Detector, detector
from .file_reader import FileReader
from .metrics import RateMeter, VideoStats
from .reader import Consumers, Frame, FrameSlot, RtspReader
from .source import FrameSource

log = get_logger(__name__)

BOUNDARY = "frame"
WORKER_TICK_S = 0.5
PLACEHOLDER_SIZE = (360, 640)
HUD_HEIGHT = 26
FAKE_RESOLUTION = "960×720"

_PROCESS_STARTED_AT = time.monotonic()


@dataclass(slots=True)
class Rendered:
    """O que sai do worker: o JPEG anotado e o quadro cru que o gerou.

    O quadro cru fica preservado: a sobreposição existe só para o operador
    olhar, e é a imagem original que a coleta grava.
    """

    jpeg: bytes
    frame: Frame
    detections: list[Detection] = field(default_factory=list)
    latency_ms: float = 0.0


def fake_stats() -> VideoStats:
    """Números plausíveis para `FLIGHT_SOURCE=fake`.

    Mesma razão do `FAKE_PROBE` em `integrations/flyhub/client.py`: sem broker
    não há o que medir, e uma tabela inteira de travessões faria parecer que a
    tela está quebrada. São os valores que o M4TD reportava publicando de
    verdade — a tela diz `SEM MODELO — vídeo cru` do mesmo jeito.
    """
    return VideoStats(
        connected=True,
        source="simulado",
        capture_fps=30.0,
        inference_fps=30.0,
        latency_ms=12,
        uptime_seconds=int(time.monotonic() - _PROCESS_STARTED_AT),
        resolution=FAKE_RESOLUTION,
    )


class VideoStream:
    """Leitor, worker e saída MJPEG — um por processo."""

    def __init__(
        self,
        reader: RtspReader | None = None,
        model: Detector | None = None,
        file_reader: FileReader | None = None,
    ) -> None:
        self._live: FrameSource = reader or RtspReader()
        # O registro de consumidores é o mesmo para as duas fontes: quem está
        # assistindo não deixa de estar assistindo porque a origem mudou.
        self._file: FrameSource = file_reader or FileReader(consumers=self._live.consumers)
        self._reader: FrameSource = self._live
        self._detector = model or detector
        self._out = FrameSlot()
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None

        self._lock = threading.Lock()
        self._infer_rate = RateMeter()
        self._latency_ms = 0.0
        self._placeholder: tuple[str, bytes] | None = None

        self._swap = threading.Lock()
        self._test_mode = False
        self._generation = 0
        """Muda a cada troca de fonte. O worker o observa para zerar a
        numeração do slot — os dois leitores contam a partir do próprio um."""

    @property
    def consumers(self) -> Consumers:
        return self._live.consumers

    # --- ciclo de vida --------------------------------------------------------

    def start(self) -> None:
        """Sobe as threads. Elas ficam ociosas até alguém pedir vídeo."""
        if not (settings.video_enabled or self._test_mode):
            log.info("video_desligado", motivo="FLIGHT_SOURCE=fake")
            return
        if self._worker and self._worker.is_alive():
            return
        self._stop.clear()
        self._reader.start()
        self._worker = threading.Thread(target=self._run, name="video-worker", daemon=True)
        self._worker.start()
        log.info("video_iniciado", source=settings.rtsp_url)

    def stop(self) -> None:
        self._stop.set()
        # As duas fontes, não só a ativa: `set_test_mode` já encerra a que sai,
        # mas parar por nome deixaria uma thread viva se essa ordem mudar.
        self._live.stop()
        self._file.stop()
        if self._worker:
            self._worker.join(timeout=3)
        self._worker = None

    # --- origem dos quadros ---------------------------------------------------

    @property
    def test_mode(self) -> bool:
        """A fonte atual é o arquivo local?"""
        return self._test_mode

    def set_test_mode(self, enabled: bool) -> bool:
        """Troca a fonte de quadros e devolve o estado resultante.

        Bloqueia enquanto a thread anterior encerra — o chamador é `async` e
        manda isto para uma thread.

        Não há guarda de arquivo ausente aqui de propósito: esta é a peça
        mecânica, e quem decide se o modo *pode* ser ligado é
        `services/test_mode_service.py`. Duas guardas para a mesma regra
        divergem no dia em que uma das duas mudar.
        """
        with self._swap:
            if enabled == self._test_mode:
                return self._test_mode

            previous = self._reader
            self._test_mode = enabled
            self._reader = self._file if enabled else self._live
            self._generation += 1
            # O último JPEG renderizado é da fonte antiga. Mantê-lo faria a tela
            # exibir um quadro do voo ao vivo já dentro do modo de teste.
            self._out.clear()

            previous.stop()
            running = bool(self._worker and self._worker.is_alive())
            # Com `FLIGHT_SOURCE=fake` o leitor ao vivo não sobe: não há broker
            # para consumir, e subi-lo só produziria tentativas de RTSP contra
            # um endereço que não existe.
            if running and (enabled or settings.video_enabled):
                self._reader.start()

        if enabled:
            # O worker pode nunca ter subido (fonte simulada). O modo de teste é
            # justamente o caso em que ele precisa rodar mesmo assim.
            self.start()

        log.info("video_fonte_trocada", modo_teste=enabled)
        return self._test_mode

    # --- worker ---------------------------------------------------------------

    def _run(self) -> None:
        last_seq = 0
        generation = self._generation
        while not self._stop.is_set():
            if self.consumers.total() == 0:
                self._stop.wait(WORKER_TICK_S)
                continue

            if generation != self._generation:
                # A fonte trocou: a numeração do slot recomeça, e comparar com a
                # da fonte anterior travaria o worker até o número ser
                # ultrapassado.
                generation = self._generation
                last_seq = 0

            source = self._reader
            item = source.slot.take(last_seq, WORKER_TICK_S)
            if item is None:
                continue
            frame, last_seq = item

            _, detections = self._detector.detect(frame.image)

            annotated = frame.image.copy()
            self._detector.draw(annotated, detections)
            self._hud(annotated, frame, len(detections), source)

            ok, buffer = cv2.imencode(
                ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), settings.jpeg_quality]
            )
            if not ok:
                continue

            latency_ms = (time.monotonic() - frame.captured_at) * 1000
            with self._lock:
                self._latency_ms = latency_ms
            self._infer_rate.tick()
            self._out.publish(
                Rendered(
                    jpeg=buffer.tobytes(),
                    frame=frame,
                    detections=detections,
                    latency_ms=latency_ms,
                )
            )

    def _hud(self, image: Any, frame: Frame, detections: int, source: FrameSource) -> None:
        """Faixa preta no topo: FPS, resolução, contador e o modo do modelo.

        Três textos, não dois: "sem modelo" e "modelo desligado" parecem a
        mesma coisa no vídeo — quadro cru, nenhuma caixa — e são causas
        opostas. Quem grava a tela para revisar depois precisa saber qual dos
        dois estava valendo.

        O aviso do modo de teste é desenhado **no quadro**, e não só na
        interface: um print de tela ou uma gravação circula sem o resto da
        página, e nele o pixel é a única coisa que sobra.
        """
        width, height = frame.size
        active = self._detector.is_active
        if active:
            mode = "modelo ativo"
        elif self._detector.is_loaded:
            mode = "modelo desligado"
        else:
            mode = "sem modelo"
        prefix = "VÍDEO DE TESTE  " if self._test_mode else ""
        left = f"{prefix}{source.capture_fps:.1f} fps  {width}×{height}  #{frame.seq}"
        right = f"{mode}  {detections} det" if active else mode

        cv2.rectangle(image, (0, 0), (width, HUD_HEIGHT), (0, 0, 0), -1)
        cv2.putText(
            image, left, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 237, 243), 1, cv2.LINE_AA
        )
        (text_width, _), _ = cv2.getTextSize(right, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        color = (80, 200, 120) if active else (34, 153, 210)
        cv2.putText(
            image,
            right,
            (max(width - text_width - 8, 8), 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1,
            cv2.LINE_AA,
        )

    # --- quadro sintético -----------------------------------------------------

    @staticmethod
    def _wrap(text: str, max_width: int, scale: float) -> list[str]:
        lines: list[str] = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            (width, _), _ = cv2.getTextSize(candidate, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
            if width > max_width and current:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines[:3]

    def _waiting_frame(self) -> bytes:
        snapshot = self._reader.snapshot()
        if self._test_mode:
            detail = snapshot.error or "abrindo o vídeo de teste…"
        elif not settings.video_enabled:
            detail = "fonte de voo simulada (FLIGHT_SOURCE=fake) — não há stream para exibir"
        else:
            detail = snapshot.error or "nenhum quadro recebido ainda"
            if snapshot.retry_in_seconds:
                detail += f" — nova tentativa em {snapshot.retry_in_seconds:.0f} s"

        if self._placeholder and self._placeholder[0] == detail:
            return self._placeholder[1]

        height, width = PLACEHOLDER_SIZE
        canvas = np.full((height, width, 3), 18, dtype=np.uint8)
        cv2.putText(
            canvas,
            "Aguardando stream",
            (40, 150),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (230, 237, 243),
            2,
            cv2.LINE_AA,
        )
        for index, line in enumerate(self._wrap(detail, width - 80, 0.5)):
            cv2.putText(
                canvas,
                line,
                (40, 186 + index * 22),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (139, 148, 158),
                1,
                cv2.LINE_AA,
            )
        ok, buffer = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        data = buffer.tobytes() if ok else b""
        self._placeholder = (detail, data)
        return data

    # --- saída ----------------------------------------------------------------

    def latest(self) -> Rendered | None:
        """Último quadro renderizado, com a sobreposição. É o que a tela Voo vê."""
        return self._out.peek()

    def raw_frame(self) -> Frame | None:
        """Último quadro **original**, direto do leitor e antes do detector.

        É daqui que a coleta grava. Ler de `latest()` pegaria a imagem já
        anotada e contaminaria o dataset com a saída do modelo anterior — a
        fronteira que o projeto inteiro depende de não cruzar.

        `peek` não consome: a coleta olhar o slot não tira o quadro do worker
        de inferência.
        """
        return self._reader.slot.peek()

    async def mjpeg(self) -> AsyncIterator[bytes]:
        """Gerador `multipart/x-mixed-replace`. Um consumidor por cliente.

        `take` bloqueia numa `Condition`, então roda em thread: dentro do laço
        de eventos ele seguraria todas as outras requisições da aplicação.
        """
        self.start()
        token = self.consumers.add("mjpeg")
        last_seq = 0
        try:
            while not self._stop.is_set():
                item = await asyncio.to_thread(self._out.take, last_seq, 1.0)
                if item is None:
                    jpeg = await asyncio.to_thread(self._waiting_frame)  # timeout => ~1 fps
                else:
                    rendered, last_seq = item
                    jpeg = rendered.jpeg
                yield (
                    b"--"
                    + BOUNDARY.encode()
                    + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpeg)).encode()
                    + b"\r\n\r\n"
                    + jpeg
                    + b"\r\n"
                )
        finally:
            self.consumers.discard(token)

    # --- estado ---------------------------------------------------------------

    def stats(self) -> VideoStats:
        """Tabela CONEXÃO completa: o que o leitor mede mais o que o worker mede.

        No modo de teste os números são reais — do arquivo, não do voo. Devolver
        `fake_stats()` aqui mostraria a taxa que o M4TD media publicando de
        verdade ao lado de um vídeo gravado, que é exatamente a confusão que a
        tela inteira existe para impedir.
        """
        if not settings.video_enabled and not self._test_mode:
            return fake_stats()

        stats = self._reader.snapshot()
        rendered = self._out.peek()
        with self._lock:
            latency = self._latency_ms
        if stats.connected:
            stats.inference_fps = self._infer_rate.value()
            stats.latency_ms = round(latency) if latency else None
        stats.detections = len(rendered.detections) if rendered else 0
        return stats


video = VideoStream()
"""Instância única do processo."""
