"""Logger estructurado JSON Lines hacia stdout con redacción estricta de secretos."""

import json
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import TextIO

EVENTOS_PERMITIDOS: frozenset[str] = frozenset(
    {
        "login_ok",
        "login_fail",
        "login_rate_limited",
        "logout",
        "gasto_creado",
        "gasto_editado",
        "gasto_eliminado",
        "presupuesto_creado",
        "presupuesto_editado",
        "presupuesto_eliminado",
        "presupuesto_repetido",
        "export_descargado",
        "backup_creado",
    }
)

NIVELES_LOG: dict[str, int] = {
    "DEBUG": 10,
    "INFO": 20,
    "WARNING": 30,
    "ERROR": 40,
}

_PALABRAS_CLAVE_SENSIBLES: tuple[str, ...] = (
    "password",
    "passwd",
    "pwd",
    "hash",
    "secret",
    "cookie",
    "token",
    "authorization",
)

MARCADOR_REDACTADO = "[REDACTADO]"


def _es_clave_sensible(clave: str) -> bool:
    """Determina si un nombre de campo podría contener credenciales, hashes o secretos."""
    clave_norm = clave.strip().lower()
    return any(palabra in clave_norm for palabra in _PALABRAS_CLAVE_SENSIBLES)


def _sanitizar_valor(valor: object) -> object:
    """Redacta recursivamente valores asociados a claves sensibles dentro de estructuras."""
    if isinstance(valor, Mapping):
        resultado: dict[str, object] = {}
        for clave_raw, subvalor in valor.items():
            clave = str(clave_raw)
            if _es_clave_sensible(clave):
                resultado[clave] = MARCADOR_REDACTADO
            else:
                resultado[clave] = _sanitizar_valor(subvalor)
        return resultado
    if isinstance(valor, list):
        return [_sanitizar_valor(item) for item in valor]
    if isinstance(valor, tuple):
        return [_sanitizar_valor(item) for item in valor]
    return valor


class JsonEventLogger:
    """Emisor de eventos de auditoría en formato JSON Lines hacia stdout."""

    def __init__(
        self,
        *,
        nivel_minimo: str = "INFO",
        stream: TextIO | None = None,
        reloj_utc: Callable[[], datetime] | None = None,
    ) -> None:
        nivel_norm = nivel_minimo.strip().upper()
        if nivel_norm not in NIVELES_LOG:
            raise ValueError(
                f"Nivel de logging no permitido: '{nivel_minimo}'. "
                f"Valores válidos: {', '.join(NIVELES_LOG)}."
            )
        self._nivel_minimo = NIVELES_LOG[nivel_norm]
        self._stream = stream
        self._reloj_utc = reloj_utc

    def _ahora_utc(self) -> datetime:
        if self._reloj_utc is not None:
            return self._reloj_utc().astimezone(UTC)
        return datetime.now(UTC)

    def registrar(
        self,
        evento: str,
        *,
        nivel: str = "INFO",
        usuario_id: int | None = None,
        gasto_id: int | None = None,
        detalles: Mapping[str, object] | None = None,
    ) -> None:
        """Emite una línea JSON válida por evento permitido redactando campos sensibles."""
        if evento not in EVENTOS_PERMITIDOS:
            raise ValueError(f"Evento de auditoría no permitido: '{evento}'.")

        nivel_norm = nivel.strip().upper()
        if nivel_norm not in NIVELES_LOG:
            raise ValueError(f"Nivel de logging no permitido: '{nivel}'.")

        if NIVELES_LOG[nivel_norm] < self._nivel_minimo:
            return

        registro: dict[str, object] = {
            "timestamp": self._ahora_utc().isoformat().replace("+00:00", "Z"),
            "nivel": nivel_norm,
            "evento": evento,
            "usuario_id": usuario_id,
            "gasto_id": gasto_id,
        }
        if detalles:
            registro["detalles"] = _sanitizar_valor(detalles)

        destino = self._stream if self._stream is not None else sys.stdout
        destino.write(json.dumps(registro, ensure_ascii=False) + "\n")
        destino.flush()
