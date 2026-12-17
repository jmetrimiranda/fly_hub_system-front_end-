"""Visão: leitura da fonte de quadros, detecção e saída MJPEG.

A fonte tem duas implementações atrás da mesma interface (`source.py`): o
leitor RTSP do stream ao vivo e o leitor de arquivo do modo de teste.

Fica em `integrations/` e não em `services/` porque conversa com coisa externa
— o servidor RTSP e os pesos do modelo — e não contém regra de negócio. Quem
decide o que a tela mostra é `services/video_service.py`.

Esta plataforma **consome** o resultado do modelo; treinar é de outra equipe.
"""

from .detector import Detection, Detector, detector
from .file_reader import FileReader
from .metrics import RateMeter, ResolutionChange, VideoStats
from .reader import Consumers, Frame, RtspReader, next_backoff
from .source import FrameSource
from .stream import BOUNDARY, VideoStream, video

__all__ = [
    "BOUNDARY",
    "Consumers",
    "Detection",
    "Detector",
    "FileReader",
    "Frame",
    "FrameSource",
    "RateMeter",
    "ResolutionChange",
    "RtspReader",
    "VideoStats",
    "VideoStream",
    "detector",
    "next_backoff",
    "video",
]
