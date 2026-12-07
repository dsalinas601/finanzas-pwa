"""Caso de uso RespaldarBaseDatos: delegación pura hacia DatabaseBackupPort."""

from finanzas_pwa.application.filtros import RelojUtc, obtener_ahora_utc
from finanzas_pwa.application.puertos import DatabaseBackupPort
from finanzas_pwa.domain import validar_texto_requerido


class RespaldarBaseDatos:
    """Orquesta la generación de un respaldo consistente delegando en DatabaseBackupPort."""

    def __init__(
        self,
        backup_port: DatabaseBackupPort,
        *,
        reloj_utc: RelojUtc | None = None,
    ) -> None:
        self._backup_port = backup_port
        self._reloj_utc = reloj_utc

    def ejecutar(self, directorio_destino: str) -> str:
        """Solicita el respaldo consistente en directorio_destino y retorna la ruta generada."""
        destino_limpio = validar_texto_requerido(
            directorio_destino,
            campo="directorio_destino",
            max_longitud=500,
        )
        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        return self._backup_port.crear_respaldo(destino_limpio, ahora_utc=ahora_utc)
