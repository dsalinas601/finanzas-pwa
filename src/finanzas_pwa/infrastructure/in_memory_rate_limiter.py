"""Adaptador en memoria para protección contra fuerza bruta en login."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from threading import Lock

MAX_INTENTOS_FALLIDOS = 5
VENTANA_BLOQUEO_SEGUNDOS = 15 * 60


def _normalizar_username(username: str) -> str:
    """Normaliza un nombre de usuario para agrupar intentos sin distinguir mayúsculas ni bordes."""
    return username.strip().lower()


class InMemoryLoginRateLimiter:
    """Implementación en memoria de LoginRateLimiterPort (5 fallos / 15 minutos por username)."""

    def __init__(
        self,
        *,
        max_intentos: int = MAX_INTENTOS_FALLIDOS,
        ventana_segundos: int = VENTANA_BLOQUEO_SEGUNDOS,
        reloj_utc: Callable[[], datetime] | None = None,
    ) -> None:
        if isinstance(max_intentos, bool) or not isinstance(max_intentos, int) or max_intentos < 1:
            raise ValueError("El parámetro 'max_intentos' debe ser un entero >= 1.")
        if (
            isinstance(ventana_segundos, bool)
            or not isinstance(ventana_segundos, int)
            or ventana_segundos < 1
        ):
            raise ValueError("El parámetro 'ventana_segundos' debe ser un entero >= 1.")

        self._max_intentos = max_intentos
        self._ventana = timedelta(seconds=ventana_segundos)
        self._reloj_utc = reloj_utc
        self._intentos_por_usuario: dict[str, list[datetime]] = {}
        self._lock = Lock()

    def _ahora_utc(self) -> datetime:
        if self._reloj_utc is not None:
            return self._reloj_utc().astimezone(UTC)
        return datetime.now(UTC)

    def _depurar_expirados(self, clave: str, ahora: datetime) -> list[datetime]:
        """Conserva únicamente los intentos fallidos dentro de la ventana deslizante activa."""
        historial = self._intentos_por_usuario.get(clave)
        if not historial:
            return []

        limite = ahora - self._ventana
        vigentes = [instante for instante in historial if instante > limite]
        if vigentes:
            self._intentos_por_usuario[clave] = vigentes
        else:
            self._intentos_por_usuario.pop(clave, None)
        return vigentes

    def esta_bloqueado(self, username: str) -> bool:
        """Indica si el username alcanzó el máximo de intentos fallidos en la ventana activa."""
        clave = _normalizar_username(username)
        ahora = self._ahora_utc()
        with self._lock:
            vigentes = self._depurar_expirados(clave, ahora)
            return len(vigentes) >= self._max_intentos

    def registrar_fallo(self, username: str) -> None:
        """Registra un intento fallido de autenticación en la ventana deslizante del username."""
        clave = _normalizar_username(username)
        ahora = self._ahora_utc()
        with self._lock:
            vigentes = self._depurar_expirados(clave, ahora)
            vigentes.append(ahora)
            self._intentos_por_usuario[clave] = vigentes

    def reiniciar(self, username: str) -> None:
        """Reinicia el contador de intentos fallidos del username tras una autenticación exitosa."""
        clave = _normalizar_username(username)
        with self._lock:
            self._intentos_por_usuario.pop(clave, None)
