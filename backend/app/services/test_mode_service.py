"""Modo de teste do vídeo: um arquivo local no lugar do stream ao vivo.

Existe para demonstrar a aplicação sem drone — e para tornar **impossível**
confundir a demonstração com um voo. Três regras sustentam isso, e nenhuma delas
é conveniência de interface:

1. **O estado persiste em `app_settings`**, como o toggle do modelo. Reiniciar o
   backend não pode deixar a aplicação em modo de teste sem ninguém saber, nem
   ligá-lo sozinho.
2. **Ligar é decisão consciente e vale até alguém desligar.** Nada interfere
   durante a execução: com o drone no ar, demonstrar a aplicação é justamente o
   caso mais comum, e um desligamento automático fazia o vídeo de teste sumir
   segundos depois de aparecer. A limpeza acontece **no start**, em `restore()`:
   modo ativo mais stream real disponível quer dizer resíduo de uma sessão
   anterior — ninguém decidiu nada, e é isso que precisa morrer sozinho.

   A consequência é assumida: dá para ficar em modo de teste com o drone ao vivo
   por tempo indeterminado. Vale porque a interface avisa o tempo todo — faixa,
   borda, marca no HUD e cards esmaecidos. Se um dia ficar claro que o aviso não
   basta, o problema é o aviso; não reintroduza o vigia.
3. **A coleta fica bloqueada** enquanto o modo estiver ativo. Um dataset gerado
   do vídeo de exemplo entraria no banco indistinguível de uma coleta real e
   acabaria em treinamento — o mesmo problema que a marca `source` resolveu para
   os dados de demonstração. A guarda está em `collection_service.preflight()`.

Fronteira com a integração: aqui mora *quando* cada fonte vale; a troca em si é
mecânica e está em `integrations/vision/stream.py`.

Uma sutileza que parece bug e não é: com `FLIGHT_SOURCE=fake` a limpeza do start
**nunca** dispara. O probe simulado responde "stream no ar" sempre, e obedecê-lo
apagaria a escolha de quem trabalha exatamente nesse modo. "Stream real
disponível" só quer dizer alguma coisa quando há broker de verdade para
perguntar.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import TestModeUnavailableError
from app.core.events import bus
from app.core.logging import get_logger
from app.integrations.flyhub.client import FlyHubClient
from app.schemas.flight import TestModeState
from app.services.app_settings_service import FLIGHT_TEST_MODE_ENABLED, AppSettingsService
from app.services.video_service import VideoService

log = get_logger(__name__)


def video_path() -> Path:
    """Onde o vídeo de exemplo deve estar."""
    return settings.test_video_path


def available() -> bool:
    """Há arquivo para exibir?

    Ausência não é erro e não levanta: é indisponibilidade, e a tela diz o
    caminho. Um erro de montagem responde "não" pelo mesmo motivo — a pergunta
    que interessa ao operador é se dá para ligar, não por que não dá.
    """
    try:
        return video_path().is_file()
    except OSError:
        return False


class TestModeService:
    def __init__(self, session: AsyncSession, client: FlyHubClient | None = None) -> None:
        self._session = session
        self._settings = AppSettingsService(session)
        self._client = client or FlyHubClient()

    # --- leitura --------------------------------------------------------------

    async def state(self) -> TestModeState:
        """Estado atual e disponibilidade do arquivo.

        A verdade do que está sendo exibido é a fonte em memória, não a linha do
        banco: a limpeza do start mexe nas duas, e ler do banco daria o estado
        que foi gravado, não o que está passando na tela.
        """
        return _to_state(VideoService.test_mode())

    # --- ações ----------------------------------------------------------------

    async def set(self, enabled: bool) -> TestModeState:
        """Liga ou desliga o modo de teste e **persiste** a escolha."""
        if enabled and not available():
            raise TestModeUnavailableError(
                f"Nenhum vídeo de teste em {video_path()}. Copie um arquivo com esse "
                "nome para a pasta e o botão habilita sozinho, sem reiniciar."
            )
        await self._settings.set_bool(FLIGHT_TEST_MODE_ENABLED, enabled)
        await VideoService.set_test_mode(enabled)
        # O evento não carrega o vídeo, e sim o aviso de que a origem mudou: as
        # outras abas revalidam `test-mode`, `status` e a guarda da coleta
        # (ADR 002). O `restore` de propósito não publica — anunciar "mudou" no
        # start faria toda tela recém-aberta piscar.
        await bus.publish("flight.test_mode", enabled=enabled)
        log.info("flight_test_mode", enabled=enabled)
        return _to_state(VideoService.test_mode())

    async def restore(self) -> None:
        """Aplica o estado gravado. Chamado uma vez, no start.

        Duas guardas antes de obedecer ao banco: um arquivo que sumiu enquanto a
        aplicação estava fora, e o stream real já no ar. Nas duas, subir em modo
        de teste seria pior que não subir nele.
        """
        enabled = await self._settings.get_bool(FLIGHT_TEST_MODE_ENABLED, default=False)

        if enabled and not available():
            enabled = await self._forget("o vídeo de teste não está mais em disco")
        if enabled and await self._live_stream_ready():
            # Aviso, não informação: este é o cenário do esquecimento entre
            # sessões, e a verificação daqui é a **única** proteção contra ele.
            # Quem for ler o log depois precisa achar o instante.
            enabled = await self._forget("o stream real está disponível", level="warning")

        await VideoService.set_test_mode(enabled)
        log.info("flight_test_mode_restaurado", enabled=enabled, arquivo=str(video_path()))

    # --- apoio ----------------------------------------------------------------

    async def _forget(self, reason: str, level: str = "info") -> bool:
        """Apaga o modo gravado e devolve `False`, para encadear na leitura."""
        await self._settings.set_bool(FLIGHT_TEST_MODE_ENABLED, False)
        getattr(log, level)("flight_test_mode_descartado", motivo=reason)
        return False

    async def _live_stream_ready(self) -> bool:
        """O stream **real** está no ar?

        Com `FLIGHT_SOURCE=fake` a resposta é sempre não — ver a nota no topo
        do módulo.
        """
        if not settings.video_enabled:
            return False
        probe = await self._client.probe(settings.flyhub_stream_path)
        return probe.broker_up and probe.stream.ready


# --- tradução -----------------------------------------------------------------


def _to_state(enabled: bool) -> TestModeState:
    path = video_path()
    exists = available()
    return TestModeState(
        enabled=enabled,
        available=exists,
        video_path=str(path),
        video_name=path.name,
        message=_message(enabled, exists, path),
    )


def _message(enabled: bool, exists: bool, path: Path) -> str:
    """A frase que a tela mostra. Os três estados, nenhum deles silêncio."""
    if not exists:
        return (
            f"Nenhum vídeo em {path}. Copie um arquivo com esse nome para a pasta e o "
            "botão habilita sozinho, sem reiniciar."
        )
    if enabled:
        return (
            "O que está na tela é um arquivo gravado, em laço — não é o voo ao vivo. "
            "A coleta fica bloqueada, e só este botão volta ao stream real."
        )
    return f"Exibe {path.name} em laço no lugar do stream, para demonstrar sem drone."
