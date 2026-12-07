"""Pruebas unitarias de InMemoryLoginRateLimiter (#4)."""

from datetime import UTC, datetime, timedelta

import pytest

from finanzas_pwa.application.puertos import LoginRateLimiterPort
from finanzas_pwa.infrastructure.in_memory_rate_limiter import (
    MAX_INTENTOS_FALLIDOS,
    VENTANA_BLOQUEO_SEGUNDOS,
    InMemoryLoginRateLimiter,
)


class _RelojControlado:
    """Reloj UTC mutable para probar ventanas deslizantes sin esperas reales."""

    def __init__(self, inicial: datetime) -> None:
        self.actual = inicial

    def __call__(self) -> datetime:
        return self.actual

    def avanzar(self, delta: timedelta) -> None:
        self.actual = self.actual + delta


def test_rate_limiter_bloquea_tras_5_fallos_en_15_minutos_y_aisla_usuarios_4() -> None:
    """Verifica bloqueo al 5to fallo en 15 min, normalización de username y aislamiento (#4)."""
    reloj = _RelojControlado(datetime(2026, 12, 7, 9, 0, 0, tzinfo=UTC))
    limiter: LoginRateLimiterPort = InMemoryLoginRateLimiter(reloj_utc=reloj)

    assert MAX_INTENTOS_FALLIDOS == 5
    assert VENTANA_BLOQUEO_SEGUNDOS == 15 * 60
    assert limiter.esta_bloqueado("daniel") is False

    variantes = ["daniel", "  Daniel ", "DANIEL", "DaNiEl\t"]
    for variante in variantes:
        limiter.registrar_fallo(variante)
        assert limiter.esta_bloqueado("daniel") is False

    # 5to fallo dentro de la ventana de 15 minutos
    reloj.avanzar(timedelta(minutes=5))
    limiter.registrar_fallo("  DANIEL  ")

    assert limiter.esta_bloqueado("daniel") is True
    assert limiter.esta_bloqueado(" Daniel ") is True
    # Otro username no se ve afectado
    assert limiter.esta_bloqueado("lina") is False


def test_rate_limiter_reinicia_contador_tras_exito_4() -> None:
    """Verifica que reiniciar limpia los intentos acumulados del username (#4)."""
    reloj = _RelojControlado(datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC))
    limiter = InMemoryLoginRateLimiter(reloj_utc=reloj)

    for _ in range(4):
        limiter.registrar_fallo("daniel")
    assert limiter.esta_bloqueado("daniel") is False

    limiter.reiniciar("  DANIEL ")
    # Tras reiniciar, un nuevo fallo no debe disparar bloqueo inmediato
    limiter.registrar_fallo("daniel")
    assert limiter.esta_bloqueado("daniel") is False

    # Incluso tras bloqueo, reiniciar libera inmediatamente
    for _ in range(4):
        limiter.registrar_fallo("daniel")
    assert limiter.esta_bloqueado("daniel") is True
    limiter.reiniciar("daniel")
    assert limiter.esta_bloqueado("daniel") is False
    # Reiniciar un usuario sin historial no lanza error
    limiter.reiniciar("sin_historial")


def test_rate_limiter_libera_automaticamente_al_vencer_ventana_de_15_minutos_4() -> None:
    """Verifica liberación automática al vencer la ventana de 15 minutos (#4)."""
    reloj = _RelojControlado(datetime(2026, 12, 7, 11, 0, 0, tzinfo=UTC))
    limiter = InMemoryLoginRateLimiter(reloj_utc=reloj)

    # 3 fallos en t=0 y 2 fallos en t=5 min -> total 5 fallos
    for _ in range(3):
        limiter.registrar_fallo("lina")
    reloj.avanzar(timedelta(minutes=5))
    for _ in range(2):
        limiter.registrar_fallo("lina")
    assert limiter.esta_bloqueado("lina") is True

    # A los 14m 59s desde los primeros fallos sigue bloqueada
    reloj.avanzar(timedelta(minutes=9, seconds=59))
    assert limiter.esta_bloqueado("lina") is True

    # A los 15m 01s desde los primeros 3 fallos, esos 3 expiran y quedan solo 2 activos -> libre
    reloj.avanzar(timedelta(seconds=2))
    assert limiter.esta_bloqueado("lina") is False

    # Si acumula 3 nuevos fallos mientras los 2 anteriores siguen vigentes, vuelve a bloquearse
    for _ in range(3):
        limiter.registrar_fallo("lina")
    assert limiter.esta_bloqueado("lina") is True

    # Tras avanzar más de 15 minutos desde todos los fallos, queda completamente libre y limpio
    reloj.avanzar(timedelta(minutes=16))
    assert limiter.esta_bloqueado("lina") is False


def test_rate_limiter_reloj_por_defecto_y_validacion_parametros_4() -> None:
    """Verifica operación con reloj UTC por defecto y validación de parámetros (#4)."""
    limiter = InMemoryLoginRateLimiter()
    assert limiter.esta_bloqueado("daniel") is False
    limiter.registrar_fallo("daniel")
    assert limiter.esta_bloqueado("daniel") is False
    limiter.reiniciar("daniel")

    with pytest.raises(ValueError, match="max_intentos"):
        InMemoryLoginRateLimiter(max_intentos=0)

    with pytest.raises(ValueError, match="max_intentos"):
        InMemoryLoginRateLimiter(max_intentos=True)

    with pytest.raises(ValueError, match="ventana_segundos"):
        InMemoryLoginRateLimiter(ventana_segundos=0)

    with pytest.raises(ValueError, match="ventana_segundos"):
        InMemoryLoginRateLimiter(ventana_segundos=False)
