"""Capa de infraestructura: adaptadores de salida, persistencia SQLite y seguridad."""

from finanzas_pwa.infrastructure.argon2_password_hasher import (
    DEFAULT_ARGON2_ENCODING,
    DEFAULT_ARGON2_HASH_LEN,
    DEFAULT_ARGON2_MEMORY_COST,
    DEFAULT_ARGON2_PARALLELISM,
    DEFAULT_ARGON2_SALT_LEN,
    DEFAULT_ARGON2_TIME_COST,
    DEFAULT_ARGON2_TYPE,
    Argon2HasherParams,
    Argon2PasswordHasher,
    construir_parametros_argon2,
)
from finanzas_pwa.infrastructure.csv_report_exporter import (
    CSV_DELIMITER,
    CSV_EXTENSION,
    CSV_HEADERS,
    CSV_MEDIA_TYPE,
    UTF8_BOM,
    CsvReportExporter,
)
from finanzas_pwa.infrastructure.in_memory_rate_limiter import (
    MAX_INTENTOS_FALLIDOS,
    VENTANA_BLOQUEO_SEGUNDOS,
    InMemoryLoginRateLimiter,
)
from finanzas_pwa.infrastructure.json_logger import (
    EVENTOS_PERMITIDOS,
    MARCADOR_REDACTADO,
    NIVELES_LOG,
    JsonEventLogger,
)
from finanzas_pwa.infrastructure.markdown_report_exporter import (
    MARKDOWN_EXTENSION,
    MARKDOWN_MEDIA_TYPE,
    MONEDA_REPORTE,
    TIPO_REPORTE_MARKDOWN,
    VERSION_FORMATO_MARKDOWN,
    ZONA_HORARIA_REPORTE,
    MarkdownReportExporter,
)
from finanzas_pwa.infrastructure.signed_cookie_session import (
    DEFAULT_SESSION_DAYS,
    DEFAULT_SESSION_SALT,
    MIN_SECRET_KEY_LENGTH,
    SEGUNDOS_POR_DIA,
    SerializerParams,
    SignedCookieSessionAdapter,
    construir_parametros_serializer,
)
from finanzas_pwa.infrastructure.sqlite_backup import SqliteDatabaseBackup
from finanzas_pwa.infrastructure.sqlite_db import (
    ETIQUETAS_SEMILLA,
    abrir_conexion,
    aplicar_migraciones,
    cargar_etiquetas_semilla,
    inicializar_base_datos,
    transaccion,
)
from finanzas_pwa.infrastructure.sqlite_etiqueta_repository import SqliteEtiquetaRepository
from finanzas_pwa.infrastructure.sqlite_gasto_repository import SqliteGastoRepository
from finanzas_pwa.infrastructure.sqlite_plantilla_repository import SqlitePlantillaRepository
from finanzas_pwa.infrastructure.sqlite_presupuesto_repository import SqlitePresupuestoRepository
from finanzas_pwa.infrastructure.sqlite_usuario_repository import SqliteUsuarioRepository

__all__: tuple[str, ...] = (
    "Argon2HasherParams",
    "Argon2PasswordHasher",
    "CSV_DELIMITER",
    "CSV_EXTENSION",
    "CSV_HEADERS",
    "CSV_MEDIA_TYPE",
    "CsvReportExporter",
    "DEFAULT_ARGON2_ENCODING",
    "DEFAULT_ARGON2_HASH_LEN",
    "DEFAULT_ARGON2_MEMORY_COST",
    "DEFAULT_ARGON2_PARALLELISM",
    "DEFAULT_ARGON2_SALT_LEN",
    "DEFAULT_ARGON2_TIME_COST",
    "DEFAULT_ARGON2_TYPE",
    "DEFAULT_SESSION_DAYS",
    "DEFAULT_SESSION_SALT",
    "ETIQUETAS_SEMILLA",
    "EVENTOS_PERMITIDOS",
    "InMemoryLoginRateLimiter",
    "JsonEventLogger",
    "MARCADOR_REDACTADO",
    "MARKDOWN_EXTENSION",
    "MARKDOWN_MEDIA_TYPE",
    "MAX_INTENTOS_FALLIDOS",
    "MIN_SECRET_KEY_LENGTH",
    "MONEDA_REPORTE",
    "MarkdownReportExporter",
    "NIVELES_LOG",
    "SEGUNDOS_POR_DIA",
    "SerializerParams",
    "SignedCookieSessionAdapter",
    "SqliteDatabaseBackup",
    "SqliteEtiquetaRepository",
    "SqliteGastoRepository",
    "SqlitePlantillaRepository",
    "SqlitePresupuestoRepository",
    "SqliteUsuarioRepository",
    "TIPO_REPORTE_MARKDOWN",
    "UTF8_BOM",
    "VENTANA_BLOQUEO_SEGUNDOS",
    "VERSION_FORMATO_MARKDOWN",
    "ZONA_HORARIA_REPORTE",
    "abrir_conexion",
    "aplicar_migraciones",
    "cargar_etiquetas_semilla",
    "construir_parametros_argon2",
    "construir_parametros_serializer",
    "inicializar_base_datos",
    "transaccion",
)
