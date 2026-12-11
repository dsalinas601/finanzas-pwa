"""Pruebas del logger estructurado JSON Lines y redacción de secretos (#3)."""

import json
from datetime import UTC, datetime
from io import StringIO

import pytest

from finanzas_pwa.infrastructure.json_logger import EVENTOS_PERMITIDOS, JsonEventLogger


def test_json_logger_emite_todos_los_eventos_permitidos_a_stdout_3(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verifica formato JSON Lines en stdout con timestamp UTC ISO-8601 y los 9 eventos (#3)."""
    instante = datetime(2026, 12, 7, 14, 30, 5, tzinfo=UTC)
    logger = JsonEventLogger(nivel_minimo="DEBUG", reloj_utc=lambda: instante)

    esperados = frozenset(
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
    assert set(EVENTOS_PERMITIDOS) == set(esperados)

    for evento in sorted(EVENTOS_PERMITIDOS):
        logger.registrar(
            evento,
            nivel="INFO",
            usuario_id=1,
            gasto_id=42 if evento.startswith("gasto_") else None,
        )

    lineas = capsys.readouterr().out.strip().splitlines()
    assert len(lineas) == 13

    for linea, evento in zip(lineas, sorted(EVENTOS_PERMITIDOS), strict=True):
        registro = json.loads(linea)
        assert registro["timestamp"] == "2026-12-07T14:30:05Z"
        assert datetime.fromisoformat(registro["timestamp"]).tzinfo is not None
        assert registro["nivel"] == "INFO"
        assert registro["evento"] == evento
        assert registro["usuario_id"] == 1
        assert registro["gasto_id"] == (42 if evento.startswith("gasto_") else None)


def test_json_logger_redacta_campos_sensibles_sin_fuga_de_secretos_3() -> None:
    """Verifica que nunca se filtran password, password_hash, secret_key ni cookie (#3)."""
    buffer = StringIO()
    logger = JsonEventLogger(
        nivel_minimo="INFO",
        stream=buffer,
        reloj_utc=lambda: datetime(2026, 12, 7, 16, 0, 0, tzinfo=UTC),
    )

    logger.registrar(
        "login_fail",
        nivel="WARNING",
        usuario_id=2,
        detalles={
            "password": "SuperSecretPassword123!",
            "password_hash": "$argon2id$v=19$hash_real",
            "SECRET_KEY": "clave_muy_secreta_de_mas_de_32_caracteres",
            "cookie": "session=signed.cookie.value",
            "anidado": {
                "Set-Cookie": "finanzas_session=xyz",
                "session_token": "tok_123",
                "motivo": "credenciales_invalidas",
            },
            "lista": [{"password": "oculto"}],
            "tupla": ({"cookie": "secreto_tupla"}, "ok"),
            "formato": "csv",
        },
    )

    salida = buffer.getvalue()
    assert "SuperSecretPassword123!" not in salida
    assert "$argon2id$v=19$hash_real" not in salida
    assert "clave_muy_secreta_de_mas_de_32_caracteres" not in salida
    assert "signed.cookie.value" not in salida
    assert "finanzas_session=xyz" not in salida
    assert "tok_123" not in salida
    assert "oculto" not in salida
    assert "secreto_tupla" not in salida

    registro = json.loads(salida.strip())
    assert registro["evento"] == "login_fail"
    assert registro["nivel"] == "WARNING"
    assert registro["usuario_id"] == 2
    assert registro["gasto_id"] is None
    assert registro["detalles"]["password"] == "[REDACTADO]"
    assert registro["detalles"]["password_hash"] == "[REDACTADO]"
    assert registro["detalles"]["SECRET_KEY"] == "[REDACTADO]"
    assert registro["detalles"]["cookie"] == "[REDACTADO]"
    assert registro["detalles"]["anidado"]["Set-Cookie"] == "[REDACTADO]"
    assert registro["detalles"]["anidado"]["session_token"] == "[REDACTADO]"
    assert registro["detalles"]["anidado"]["motivo"] == "credenciales_invalidas"
    assert registro["detalles"]["lista"][0]["password"] == "[REDACTADO]"
    assert registro["detalles"]["formato"] == "csv"


def test_json_logger_filtra_por_nivel_y_rechaza_evento_o_nivel_invalido_3() -> None:
    """Verifica filtrado por nivel mínimo y rechazo de eventos o niveles no permitidos (#3)."""
    buffer = StringIO()
    logger = JsonEventLogger(nivel_minimo="WARNING", stream=buffer)

    logger.registrar("gasto_creado", nivel="INFO", usuario_id=1, gasto_id=10)
    assert buffer.getvalue() == ""

    logger.registrar("login_rate_limited", nivel="WARNING", usuario_id=None)
    assert len(buffer.getvalue().strip().splitlines()) == 1

    with pytest.raises(ValueError, match="Evento"):
        logger.registrar("evento_inventado", nivel="INFO")

    with pytest.raises(ValueError, match="Nivel"):
        logger.registrar("login_ok", nivel="TRACE")

    with pytest.raises(ValueError, match="Nivel"):
        JsonEventLogger(nivel_minimo="INVALIDO")
