"""Modo de teste: vídeo local no lugar do stream ao vivo.

O que estes testes protegem não é o botão — é a impossibilidade de confundir
demonstração com voo. Três garantias, e cada uma tem aqui o seu teste: a escolha
sobrevive a um reinício, o resíduo de uma sessão anterior morre no start, e a
coleta fica bloqueada enquanto o modo estiver ligado.

O par que precisa continuar separado é o do meio. **Ligar é decisão consciente e
nada a desfaz durante a execução** — com o drone no ar, demonstrar a aplicação é
o caso mais comum, e um desligamento automático fazia o vídeo de teste sumir
segundos depois de aparecer. Ficar ligado *de antes* é outra coisa: ninguém
decidiu nada, e é isso que o `restore()` mata.

O quarto é o caso mais provável de todos na prática: não há vídeo nenhum em
disco. Ausência de arquivo tem que virar "indisponível" na tela, nunca exceção.
"""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.core.errors import TestModeUnavailableError
from app.integrations.flyhub.client import FlightProbe, StreamSnapshot
from app.services.app_settings_service import FLIGHT_TEST_MODE_ENABLED, AppSettingsService
from app.services.test_mode_service import TestModeService
from app.services.video_service import VideoService

pytestmark = pytest.mark.asyncio


class StubFlyHub:
    """FlyHubClient de mentira: responde o que o teste mandar, sem tocar na rede.

    Conta as consultas de propósito — parte do que se testa aqui é *quando* o
    broker é consultado, e a resposta é: só no start, e só com o modo gravado
    como ligado.
    """

    def __init__(self, ready: bool = False) -> None:
        self.ready = ready
        self.probes = 0

    async def probe(self, stream_path: str | None = None) -> FlightProbe:
        self.probes += 1
        return FlightProbe(broker_up=self.ready, stream=StreamSnapshot(ready=self.ready))


@pytest.fixture(autouse=True)
def restore_shared_video():
    """A fonte de quadros é única no processo, e o modo de teste a troca.

    Sem esta restauração um teste que liga o modo deixaria os seguintes rodando
    com o arquivo no lugar do stream — e a suíte passaria ou falharia conforme
    a ordem, que é o pior tipo de teste quebrado.
    """
    from app.integrations.vision import video

    yield
    video.set_test_mode(False)
    video.stop()


@pytest.fixture
def sample_video(tmp_path, monkeypatch):
    """Um "vídeo" em disco. O conteúdo não importa: ninguém o decodifica aqui."""
    monkeypatch.setattr(settings, "samples_dir", tmp_path)
    arquivo = tmp_path / settings.test_video_name
    arquivo.write_bytes(b"nao-e-um-mp4-de-verdade")
    return arquivo


@pytest.fixture
def sem_video(tmp_path, monkeypatch):
    """Pasta de amostras vazia — o estado de quem acabou de clonar."""
    monkeypatch.setattr(settings, "samples_dir", tmp_path)
    return tmp_path / settings.test_video_name


# --- persistência -------------------------------------------------------------


async def test_o_estado_sobrevive_a_um_reinicio(session, sample_video, monkeypatch):
    """Reiniciar não pode deixar em modo de teste sem ninguém saber — nem sair
    dele sozinho enquanto o stream real não chegou."""
    monkeypatch.setattr(settings, "flight_source", "fake")
    service = TestModeService(session, client=StubFlyHub(ready=False))

    state = await service.set(True)
    assert state.enabled is True
    assert VideoService.test_mode() is True
    assert await AppSettingsService(session).get(FLIGHT_TEST_MODE_ENABLED) == "true"

    # Um processo novo: a fonte volta ao padrão, o banco continua o mesmo.
    from app.integrations.vision import video

    video.set_test_mode(False)
    await TestModeService(session, client=StubFlyHub(ready=False)).restore()

    assert VideoService.test_mode() is True


async def test_subir_sem_nada_gravado_nao_liga_o_modo(session, sample_video):
    """O padrão é desligado: o modo de teste nunca se liga sozinho."""
    await TestModeService(session, client=StubFlyHub()).restore()

    assert VideoService.test_mode() is False
    assert await AppSettingsService(session).get(FLIGHT_TEST_MODE_ENABLED) is None


async def test_reiniciar_com_o_stream_real_no_ar_nao_deixa_em_modo_de_teste(
    session, sample_video, monkeypatch
):
    """Modo ligado mais drone publicando, **no start**, é resíduo de outra sessão.

    Esta é a única proteção contra o esquecimento — durante a execução nada
    interfere, de propósito.
    """
    monkeypatch.setattr(settings, "flight_source", "real")
    await AppSettingsService(session).set_bool(FLIGHT_TEST_MODE_ENABLED, True)

    await TestModeService(session, client=StubFlyHub(ready=True)).restore()

    assert VideoService.test_mode() is False
    # E a escolha é apagada: subir de novo, já sem stream, não pode ressuscitá-la.
    assert await AppSettingsService(session).get(FLIGHT_TEST_MODE_ENABLED) == "false"


async def test_reiniciar_sem_stream_real_mantem_o_modo_gravado(
    session, sample_video, monkeypatch
):
    """Sem drone publicando não há resíduo a limpar: a escolha continua valendo."""
    monkeypatch.setattr(settings, "flight_source", "real")
    await AppSettingsService(session).set_bool(FLIGHT_TEST_MODE_ENABLED, True)

    await TestModeService(session, client=StubFlyHub(ready=False)).restore()

    assert VideoService.test_mode() is True


async def test_com_a_fonte_simulada_o_start_nao_apaga_a_escolha(
    session, sample_video, monkeypatch
):
    """`FLIGHT_SOURCE=fake` responde "stream no ar" sempre.

    Obedecer a esse probe apagaria a escolha de quem trabalha exatamente nesse
    modo. E nem se pergunta ao broker: não há broker.
    """
    monkeypatch.setattr(settings, "flight_source", "fake")
    client = StubFlyHub(ready=True)
    await AppSettingsService(session).set_bool(FLIGHT_TEST_MODE_ENABLED, True)

    await TestModeService(session, client=client).restore()

    assert VideoService.test_mode() is True
    assert client.probes == 0


async def test_o_start_nao_consulta_o_broker_com_o_modo_desligado(
    session, sample_video, monkeypatch
):
    """A situação normal é o modo desligado, e ela não pode custar rede."""
    monkeypatch.setattr(settings, "flight_source", "real")
    client = StubFlyHub(ready=True)

    await TestModeService(session, client=client).restore()

    assert VideoService.test_mode() is False
    assert client.probes == 0


async def test_reiniciar_com_o_video_apagado_nao_deixa_em_modo_de_teste(session, sem_video):
    """O arquivo pode ter sumido enquanto a aplicação estava fora."""
    await AppSettingsService(session).set_bool(FLIGHT_TEST_MODE_ENABLED, True)

    await TestModeService(session, client=StubFlyHub()).restore()

    assert VideoService.test_mode() is False


# --- ligado à mão permanece ligado --------------------------------------------


async def test_ligar_a_mao_permanece_ligado_com_o_stream_real_no_ar(
    session, sample_video, monkeypatch
):
    """O caso que motivou esta correção: demonstrar com o drone transmitindo.

    Antes, o vídeo de teste sumia segundos depois de aparecer. Ligar é decisão
    consciente e vale até a mesma pessoa desligar — a proteção contra o
    esquecimento mudou de lugar, para o start.
    """
    monkeypatch.setattr(settings, "flight_source", "real")
    client = StubFlyHub(ready=True)
    service = TestModeService(session, client=client)

    await service.set(True)

    assert VideoService.test_mode() is True
    assert await AppSettingsService(session).get(FLIGHT_TEST_MODE_ENABLED) == "true"
    # E ligar nem pergunta ao broker: a existência de stream real não é condição
    # para nada durante a execução.
    assert client.probes == 0


async def test_so_o_mesmo_botao_desliga(session, sample_video, monkeypatch):
    monkeypatch.setattr(settings, "flight_source", "real")
    service = TestModeService(session, client=StubFlyHub(ready=True))
    await service.set(True)

    state = await service.set(False)

    assert state.enabled is False
    assert VideoService.test_mode() is False
    assert await AppSettingsService(session).get(FLIGHT_TEST_MODE_ENABLED) == "false"


# --- arquivo ausente ----------------------------------------------------------


async def test_arquivo_ausente_reporta_indisponivel_sem_levantar(session, sem_video):
    state = await TestModeService(session, client=StubFlyHub()).state()

    assert state.available is False
    assert state.enabled is False
    # A mensagem diz o caminho: "indisponível" seco faria procurar no lugar errado.
    assert str(sem_video) in state.message


async def test_ligar_sem_arquivo_e_recusado_com_o_caminho_na_mensagem(session, sem_video):
    service = TestModeService(session, client=StubFlyHub())

    with pytest.raises(TestModeUnavailableError) as erro:
        await service.set(True)

    assert str(sem_video) in str(erro.value)
    assert VideoService.test_mode() is False
    # E nada é gravado: um estado "ligado" sem arquivo reapareceria no reinício.
    assert await AppSettingsService(session).get(FLIGHT_TEST_MODE_ENABLED) is None


async def test_o_endpoint_recusa_ligar_sem_arquivo(client, sem_video):
    response = await client.post("/api/v1/flight/test-mode", json={"enabled": True})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TEST_MODE_UNAVAILABLE"


# --- coleta -------------------------------------------------------------------


async def test_o_preflight_recusa_coleta_em_modo_de_teste(
    client, session, sample_video, monkeypatch
):
    """Um dataset gerado do vídeo de exemplo entraria no banco indistinguível de
    uma coleta real e acabaria em treinamento."""
    monkeypatch.setattr(settings, "flight_source", "fake")
    await TestModeService(session, client=StubFlyHub()).set(True)

    response = await client.get("/api/v1/flight/collection/preflight")
    body = response.json()
    check = next(item for item in body["checks"] if item["key"] == "test_mode")

    assert body["ok"] is False
    assert check["ok"] is False
    assert check["blocking"] is True
    assert check["fix"]  # o modal precisa dizer o que fazer, não só que falhou
    assert "test_mode" in {item["key"] for item in body["failed"]}


async def test_iniciar_a_coleta_em_modo_de_teste_da_409(
    client, session, sample_video, monkeypatch
):
    """A guarda não é decorativa: uma segunda aba ou um `curl` chegam na rota."""
    monkeypatch.setattr(settings, "flight_source", "fake")
    await TestModeService(session, client=StubFlyHub()).set(True)

    response = await client.post("/api/v1/flight/collection/start", json={})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "COLLECTION_PREFLIGHT"


# --- tabela CONEXÃO -----------------------------------------------------------


async def test_a_tabela_conexao_descreve_o_video_exibido_nao_o_broker(
    client, session, sample_video, monkeypatch
):
    """Com o arquivo no ar, resolução, taxa e codec do broker são de outro vídeo.

    Manter os três ali faria a tabela afirmar números de um stream que não é o
    exibido — a confusão que o modo inteiro existe para impedir.
    """
    monkeypatch.setattr(settings, "flight_source", "fake")

    antes = (await client.get("/api/v1/flight/status")).json()["metrics"]
    assert antes["resolution"] and antes["bitrate_mbps"] and antes["codec"]

    await TestModeService(session, client=StubFlyHub()).set(True)
    depois = (await client.get("/api/v1/flight/status")).json()["metrics"]

    # Travessão na tela, não número herdado: ninguém está publicando.
    assert depois["bitrate_mbps"] is None
    assert depois["codec"] is None
    # A resolução, quando existe, é a medida no leitor — não a do broker.
    assert depois["resolution"] != antes["resolution"] or depois["resolution"] is None


# --- contrato da rota ---------------------------------------------------------


async def test_o_endpoint_alterna_nos_dois_sentidos(client, sample_video, monkeypatch):
    monkeypatch.setattr(settings, "flight_source", "fake")

    inicial = await client.get("/api/v1/flight/test-mode")
    assert inicial.status_code == 200
    assert inicial.json() == {
        "enabled": False,
        "available": True,
        "video_path": str(sample_video),
        "video_name": settings.test_video_name,
        "message": inicial.json()["message"],
    }
    assert inicial.json()["message"]  # sempre há uma frase para o operador

    ligado = await client.post("/api/v1/flight/test-mode", json={"enabled": True})
    assert ligado.json()["enabled"] is True

    desligado = await client.post("/api/v1/flight/test-mode", json={"enabled": False})
    assert desligado.json()["enabled"] is False
