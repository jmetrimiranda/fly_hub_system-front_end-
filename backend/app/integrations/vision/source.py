"""A fonte de quadros, atrás de uma interface só.

Duas implementações, o mesmo contrato:

* `RtspReader` (`reader.py`) — o stream ao vivo, vindo do MediaMTX.
* `FileReader` (`file_reader.py`) — um `.mp4` local em laço, para demonstrar a
  aplicação sem drone.

Quem escolhe é `services/video_service.py`; quem troca é `VideoStream`. **Do
slot para a frente nada muda** — detector, sobreposição, HUD, MJPEG e coleta
continuam idênticos, porque o que troca é só de onde o quadro veio.

O `Consumers` é compartilhado entre as duas de propósito: quem está assistindo
não deixa de estar assistindo porque a origem mudou, e um registro por fonte
faria o leitor recém-ativado se achar ocioso e não abrir nada.
"""

from __future__ import annotations

from typing import Protocol

from .metrics import VideoStats
from .reader import Consumers, FrameSlot


class FrameSource(Protocol):
    """O que o worker de inferência precisa saber sobre a origem dos quadros."""

    slot: FrameSlot
    """Espaço de um quadro. Publicar sobrescreve; ninguém enfileira."""

    consumers: Consumers
    """Quem precisa da fonte aberta. Zero significa que ela pode fechar."""

    def start(self) -> None:
        """Sobe a thread. Ela fica ociosa até haver consumidor."""
        ...

    def stop(self) -> None:
        """Encerra a thread e libera o recurso subjacente."""
        ...

    @property
    def capture_fps(self) -> float:
        """Taxa medida na captura, em janela deslizante."""
        ...

    def snapshot(self) -> VideoStats:
        """A metade da tabela CONEXÃO que a fonte conhece."""
        ...
