"""Capa de infraestructura: adaptadores de salida y persistencia SQLite."""

from finanzas_pwa.infrastructure.json_logger import (
    EVENTOS_PERMITIDOS,
    MARCADOR_REDACTADO,
    NIVELES_LOG,
    JsonEventLogger,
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
from finanzas_pwa.infrastructure.sqlite_usuario_repository import SqliteUsuarioRepository

__all__: tuple[str, ...] = (
    "ETIQUETAS_SEMILLA",
    "EVENTOS_PERMITIDOS",
    "JsonEventLogger",
    "MARCADOR_REDACTADO",
    "NIVELES_LOG",
    "SqliteDatabaseBackup",
    "SqliteEtiquetaRepository",
    "SqliteGastoRepository",
    "SqlitePlantillaRepository",
    "SqliteUsuarioRepository",
    "abrir_conexion",
    "aplicar_migraciones",
    "cargar_etiquetas_semilla",
    "inicializar_base_datos",
    "transaccion",
)
