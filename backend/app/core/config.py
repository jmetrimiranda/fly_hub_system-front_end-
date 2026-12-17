"""Configuração da aplicação.

Toda a configuração entra por variável de ambiente — nada de valor sensível no
código. Ver `.env.example` na raiz do repositório.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# `backend/`, deduzido do próprio arquivo. As pastas da árvore do projeto —
# hoje só `data/samples` — precisam resolver igual nos três modos de subir:
# `uvicorn` a partir de `backend/` no Dev Container, `/app` no Compose puro e
# o `pytest` a partir de qualquer diretório. Derivar do `__file__` é o único
# que não depende do diretório corrente.
BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Aplicação
    app_name: str = "FlyHub System API"
    app_env: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    # NoDecode desliga o json.loads que a fonte de ambiente aplica a campos de
    # tipo complexo. Sem ele, `CORS_ORIGINS=a,b` estoura antes do validator
    # abaixo ser chamado — o parse acontece na leitura, não na validação.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # Banco
    database_url: str = "postgresql+asyncpg://flyhub:flyhub@db:5432/flyhub"

    # FlightHub / MediaMTX
    flyhub_rtmp_host: str = "mediamtx"
    flyhub_rtmp_port: int = 1935
    flyhub_stream_path: str = "live/m4td"
    mediamtx_api_url: str = "http://mediamtx:9997"
    mediamtx_rtsp_url: str = "rtsp://mediamtx:8554"
    # Endereço fixo que o operador cola no FlightHub. O M4TD deixou de depender
    # do túnel: com PUBLIC_HOST definido o endereço não muda entre reinícios.
    # Vazio faz o endereço ser montado com o host do próprio MediaMTX.
    flyhub_public_host: str = ""
    tunnel_enabled: bool = False
    tunnel_public_host: str = ""

    # Fonte de telemetria de voo
    # `fake` é o padrão de propósito: quem clona o repositório vê a aplicação
    # inteira funcionando — drone, decolagem, mapa — sem hardware nenhum.
    # `real` consulta o MediaMTX de verdade e consome o RTSP; a posição GPS
    # continua ausente até o FlightHub Sync entrar, e é isso que `mqtt` reserva.
    flight_source: Literal["fake", "real", "mqtt"] = "fake"
    fake_flight_interval: float = 1.0
    fake_flight_speed_ms: float = 6.0
    # Terminal Marítimo de Ponta Ubu, Anchieta/ES.
    fake_flight_center_lat: float = -20.78667
    fake_flight_center_lon: float = -40.57333

    # Vídeo e inferência
    # Pesos ausentes não são erro: é o estado inicial do projeto, e o detector
    # responde em passthrough. Ver `integrations/vision/detector.py`.
    model_weights: Path | None = None
    model_conf: float = 0.25
    jpeg_quality: int = 80

    # Vídeo de exemplo do modo de teste. Fica na árvore do projeto e **fora**
    # de `/data`, pela mesma razão de `models/`: `/data` é volume gerido pelo
    # Docker, e quem vai colocar o arquivo precisa de uma pasta que exista no
    # repositório clonado. Ausência não é erro — é indisponibilidade, e a tela
    # diz onde colocar. Ver `backend/data/samples/README.md`.
    samples_dir: Path = BACKEND_ROOT / "data" / "samples"
    test_video_name: str = "voo-exemplo.mp4"

    # Armazenamento
    data_root: Path = Path("/data")
    datasets_dir: Path = Path("/data/datasets")
    # `models/` do repositório, montada no container. Fica **fora** de `/data`
    # de propósito: `/data` é volume gerido pelo Docker, e a pessoa que treina
    # precisa de uma pasta que exista na árvore do projeto, para copiar o
    # arquivo sem saber o que é um volume. Ver `models/README.md`.
    models_dir: Path = Path("/models")
    # Acima disto a coleta não inicia e uma coleta em andamento é pausada. O
    # disco cheio no meio de um voo é o modo de falha mais caro: o operador só
    # descobre depois de pousar.
    disk_limit_pct: float = 90.0

    # Coleta de quadros
    # `collect_jpeg_quality` é maior que `jpeg_quality`: o MJPEG é descartável,
    # o quadro gravado vai treinar um modelo e não deve carregar artefato de
    # compressão que a câmera não produziu.
    collect_interval_seconds: float = 2.0
    collect_frame_limit: int = 500
    collect_jpeg_quality: int = 92
    collect_queue_max: int = 20
    collect_writers: int = 2
    collect_writer_nice: int = 10
    # Diferença média absoluta (0–255) abaixo da qual dois quadros são "o
    # mesmo". Medido no M4TD contra o drone pairando: 2.0 descarta o
    # enquadramento parado e mantém a translação lenta.
    dedup_threshold: float = 2.0

    # Split temporal
    split_train_ratio: float = 0.70
    split_valid_ratio: float = 0.15
    split_test_ratio: float = 0.15
    split_embargo_seconds: int = 5
    # O M4TD mede a margem em QUADROS (`DEFAULT_MARGIN = 5`), esta plataforma
    # media em SEGUNDOS. As duas sobrevivem porque protegem contra coisas
    # diferentes: a de tempo cobre o intervalo de amostragem irregular que a
    # deduplicação produz, a de quadros garante o mínimo de vizinhos
    # descartados quando o operador escolhe um intervalo longo. Aplica-se a
    # união das duas — nunca menos que o M4TD descartava.
    split_embargo_frames: int = 5

    # Autenticação
    # Senha única, compartilhada, para a aplicação inteira. Não há usuários nem
    # papéis — ver ADR 007. As duas saem do .env de propósito: senha em
    # código-fonte entra no Git, fica no histórico para sempre e é lida por
    # quem tem o repositório mas não deveria ter a aplicação. E trocar a senha
    # não pode exigir um commit.
    #
    # Vazias, a aplicação sobe e **recusa todo login**, dizendo o motivo. Não
    # há padrão: um par embutido seria a senha real de toda instalação que
    # esquecesse de trocá-la.
    auth_user: str = ""
    auth_password: str = ""
    auth_session_hours: int = 12
    auth_max_attempts: int = 5
    """Erros seguidos do mesmo IP antes do bloqueio."""
    auth_lockout_minutes: int = 15
    auth_cookie_name: str = "flyhub_session"
    # `Secure` no cookie de sessão. `auto` é o certo em quase todo lugar: segue
    # o esquema da requisição, e portanto sai marcado em produção (HTTPS) e não
    # sai em `http://localhost`, onde o navegador descartaria o cookie em
    # silêncio e o login simplesmente não funcionaria.
    #
    # Os dois valores fixos existem para o caso em que o esquema chega errado:
    # atrás de proxy reverso, o backend só enxerga `https` se o uvicorn subir
    # com `--proxy-headers`. Sem isso, `auto` marcaria como inseguro o cookie de
    # um site que é seguro — e `true` conserta enquanto o proxy não for
    # arrumado. `false` só serve para depuração.
    auth_cookie_secure: Literal["auto", "true", "false"] = "auto"

    # Segredo do processo. Deriva a chave que cifra credenciais do Roboflow em
    # repouso. Sem ele a aplicação sobe, mas recusa gravar credencial e diz o
    # motivo na tela — inventar um padrão daria falsa sensação de segredo.
    secret_key: str = ""

    # Roboflow
    roboflow_api_key: str = ""
    roboflow_workspace: str = ""
    roboflow_project: str = ""
    roboflow_api_url: str = "https://api.roboflow.com"

    @field_validator("model_weights", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: str | Path | None) -> str | Path | None:
        """`MODEL_WEIGHTS=` no .env significa "use o padrão", não `Path(".")`."""
        return value or None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: str | list[str]) -> list[str]:
        """Aceita `a,b` e `["a","b"]`.

        A vírgula é o formato do .env.example, por ser legível. O JSON é aceito
        porque é o que pydantic-settings faria por padrão, e porque plataformas
        de deploy costumam gerar variáveis nesse formato.
        """
        if not isinstance(value, str):
            return value
        text = value.strip()
        if text.startswith("["):
            return json.loads(text)
        return [item.strip() for item in text.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def roboflow_configured(self) -> bool:
        return bool(self.roboflow_api_key and self.roboflow_workspace and self.roboflow_project)

    @property
    def secret_configured(self) -> bool:
        """Há segredo para derivar a chave de cifragem das credenciais?"""
        return bool(self.secret_key.strip())

    @property
    def mediamtx_host(self) -> str:
        """Host de `MEDIAMTX_API_URL`. É onde o broker realmente está."""
        return urlparse(self.mediamtx_api_url).hostname or self.flyhub_rtmp_host

    @property
    def rtmp_publish_url(self) -> str:
        """Endereço que o operador cola no FlightHub 2 para publicar o stream.

        Ordem de precedência: o host público fixo, depois o túnel (que muda a
        cada reinício), depois o host do próprio broker. O primeiro é o modo
        que o M4TD passou a usar — endereço estável entre reinícios.
        """
        host = self.flyhub_public_host or self.tunnel_public_host or self.mediamtx_host
        if ":" not in host:
            host = f"{host}:{self.flyhub_rtmp_port}"
        return f"rtmp://{host}/{self.flyhub_stream_path}"

    @property
    def rtsp_url(self) -> str:
        """Endereço que o leitor de quadros consome."""
        return f"{self.mediamtx_rtsp_url.rstrip('/')}/{self.flyhub_stream_path}"

    @property
    def weights_path(self) -> Path:
        """Arquivo de pesos do detector. Pode não existir — e isso é normal."""
        return self.model_weights or (self.models_dir / "best.pt")

    @property
    def metrics_path(self) -> Path:
        """`metrics.json` do treino, sempre ao lado dos pesos.

        Derivado de `weights_path` em vez de configurável: os dois arquivos
        saem juntos do notebook e são copiados juntos. Uma variável separada só
        criaria a possibilidade de apontarem para treinos diferentes.
        """
        return self.weights_path.parent / "metrics.json"

    @property
    def auth_configured(self) -> bool:
        """Há usuário e senha para conferir? Sem os dois, ninguém entra."""
        return bool(self.auth_user.strip() and self.auth_password)

    def cookie_is_secure(self, scheme: str) -> bool:
        """O cookie de sessão sai com `Secure` nesta requisição?

        Sem HTTPS a senha e o cookie trafegam em texto puro, e toda a
        autenticação vira decoração. `Secure` é o que impede o navegador de
        mandar o cookie por HTTP depois de tê-lo recebido por HTTPS.
        """
        if self.auth_cookie_secure == "auto":
            return scheme == "https"
        return self.auth_cookie_secure == "true"

    @property
    def test_video_path(self) -> Path:
        """Arquivo do modo de teste. Pode não existir — e isso é normal."""
        return self.samples_dir / self.test_video_name

    @property
    def video_enabled(self) -> bool:
        """Só a fonte real consome RTSP; `fake` não tem broker para ler."""
        return self.flight_source != "fake"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
