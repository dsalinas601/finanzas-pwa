"""Raíz de composición HTTP de finanzas_pwa (punto de entrada ASGI ``finanzas_pwa.main:app``).

Único punto de cableado web autorizado a leer configuración de entorno, instanciar
adaptadores de infraestructura e inyectarlos en los servicios de aplicación y FastAPI.
"""

from collections.abc import Mapping
from typing import TextIO

from fastapi import FastAPI

from finanzas_pwa.application import (
    AutenticarUsuario,
    ConsultarAnalitica,
    ExportarReporte,
    GestionarEtiquetas,
    GestionarPlantillas,
    GestionarPresupuestos,
    RegistrarGasto,
    RelojUtc,
)
from finanzas_pwa.config import cargar_configuracion_app
from finanzas_pwa.infrastructure import (
    Argon2PasswordHasher,
    CsvReportExporter,
    InMemoryLoginRateLimiter,
    JsonEventLogger,
    MarkdownReportExporter,
    SignedCookieSessionAdapter,
    SqliteEtiquetaRepository,
    SqliteGastoRepository,
    SqlitePlantillaRepository,
    SqlitePresupuestoRepository,
    SqliteUsuarioRepository,
    inicializar_base_datos,
)
from finanzas_pwa.presentation import (
    ConfiguracionSesionHttp,
    ServiciosAplicacion,
    crear_app,
)

DEFAULT_UVICORN_APP = "finanzas_pwa.main:app"
DEFAULT_UVICORN_HOST = "0.0.0.0"
DEFAULT_UVICORN_PORT = 8000
DEFAULT_UVICORN_WORKERS = 1
DEFAULT_UVICORN_LOG_LEVEL = "info"
UVICORN_LOG_LEVELS: frozenset[str] = frozenset(
    {"critical", "error", "warning", "info", "debug", "trace"}
)


def construir_comando_uvicorn(
    *,
    app_target: str = DEFAULT_UVICORN_APP,
    host: str = DEFAULT_UVICORN_HOST,
    port: int = DEFAULT_UVICORN_PORT,
    workers: int = DEFAULT_UVICORN_WORKERS,
    log_level: str = DEFAULT_UVICORN_LOG_LEVEL,
    app_dir: str | None = None,
    proxy_headers: bool = False,
) -> list[str]:
    """Construye de forma pura el comando CLI verificado contra ``uvicorn --help``."""
    target_limpio = app_target.strip()
    if not target_limpio:
        raise ValueError("El parámetro 'app_target' no puede estar vacío.")

    host_limpio = host.strip()
    if not host_limpio:
        raise ValueError("El parámetro 'host' no puede estar vacío.")

    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise ValueError("El parámetro 'port' debe ser un entero entre 1 y 65535.")

    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
        raise ValueError("El parámetro 'workers' debe ser un entero >= 1.")

    nivel_norm = log_level.strip().lower()
    if nivel_norm not in UVICORN_LOG_LEVELS:
        permitidos = ", ".join(sorted(UVICORN_LOG_LEVELS))
        raise ValueError(
            f"El parámetro 'log_level' tiene un valor inválido ('{log_level}'). "
            f"Valores permitidos: {permitidos}."
        )

    comando = [
        "uvicorn",
        "--host",
        host_limpio,
        "--port",
        str(port),
        "--workers",
        str(workers),
        "--log-level",
        nivel_norm,
    ]
    if app_dir is not None:
        app_dir_limpio = app_dir.strip()
        if not app_dir_limpio:
            raise ValueError("El parámetro 'app_dir' no puede estar vacío si se especifica.")
        comando.extend(["--app-dir", app_dir_limpio])

    comando.append("--proxy-headers" if proxy_headers else "--no-proxy-headers")
    comando.append(target_limpio)
    return comando


def crear_app_desde_entorno(
    environ: Mapping[str, str] | None = None,
    *,
    reloj_utc: RelojUtc | None = None,
    stream_logs: TextIO | None = None,
) -> FastAPI:
    """Lee y valida entorno, cablea adaptadores y casos de uso y construye la app FastAPI."""
    config = cargar_configuracion_app(environ)

    usuario_repo = SqliteUsuarioRepository(config.database_path)
    gasto_repo = SqliteGastoRepository(config.database_path)
    etiqueta_repo = SqliteEtiquetaRepository(config.database_path)
    plantilla_repo = SqlitePlantillaRepository(config.database_path)
    presupuesto_repo = SqlitePresupuestoRepository(config.database_path)

    password_hasher = Argon2PasswordHasher()
    session_tokens = SignedCookieSessionAdapter(
        config.secret_key,
        session_days=config.session_days,
        reloj_utc=reloj_utc,
    )
    rate_limiter = InMemoryLoginRateLimiter(reloj_utc=reloj_utc)
    logger = JsonEventLogger(
        nivel_minimo=config.log_level,
        stream=stream_logs,
        reloj_utc=reloj_utc,
    )

    def _emitir_evento(
        evento: str,
        nivel: str,
        usuario_id: int | None,
        gasto_id: int | None,
        detalles: Mapping[str, object] | None,
    ) -> None:
        logger.registrar(
            evento,
            nivel=nivel,
            usuario_id=usuario_id,
            gasto_id=gasto_id,
            detalles=detalles,
        )

    servicios = ServiciosAplicacion(
        autenticar_usuario=AutenticarUsuario(
            usuario_repo=usuario_repo,
            password_hasher=password_hasher,
            session_tokens=session_tokens,
            rate_limiter=rate_limiter,
        ),
        registrar_gasto=RegistrarGasto(
            gasto_repo=gasto_repo,
            etiqueta_repo=etiqueta_repo,
            usuario_repo=usuario_repo,
            reloj_utc=reloj_utc,
        ),
        consultar_analitica=ConsultarAnalitica(
            gasto_repo=gasto_repo,
            reloj_utc=reloj_utc,
        ),
        exportar_reporte=ExportarReporte(
            gasto_repo=gasto_repo,
            exportadores={
                "csv": CsvReportExporter(),
                "markdown": MarkdownReportExporter(),
            },
            presupuesto_repo=presupuesto_repo,
            reloj_utc=reloj_utc,
        ),
        gestionar_etiquetas=GestionarEtiquetas(etiqueta_repo=etiqueta_repo),
        gestionar_plantillas=GestionarPlantillas(
            plantilla_repo=plantilla_repo,
            etiqueta_repo=etiqueta_repo,
        ),
        gestionar_presupuestos=GestionarPresupuestos(
            presupuesto_repo=presupuesto_repo,
            gasto_repo=gasto_repo,
            etiqueta_repo=etiqueta_repo,
            reloj_utc=reloj_utc,
        ),
        emitir_evento=_emitir_evento,
    )
    config_sesion = ConfiguracionSesionHttp(
        cookie_secure=config.cookie_secure,
        session_days=config.session_days,
    )

    def _inicializar_bd() -> None:
        inicializar_base_datos(config.database_path)

    return crear_app(
        servicios=servicios,
        config_sesion=config_sesion,
        on_startup=_inicializar_bd,
    )


def __getattr__(name: str) -> object:
    """Expone ``finanzas_pwa.main:app`` bajo demanda para uvicorn fallando sin SECRET_KEY."""
    if name == "app":
        return crear_app_desde_entorno()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
