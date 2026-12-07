"""Pruebas HTTP de integración para núcleo API, autenticación deslizante y errores únicos (#8)."""

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter
from fastapi.testclient import TestClient

from finanzas_pwa.domain import (
    ConflictoError,
    NoEncontradoError,
    ValidacionDominioError,
)
from finanzas_pwa.infrastructure import (
    Argon2PasswordHasher,
    SqliteUsuarioRepository,
    inicializar_base_datos,
)
from finanzas_pwa.main import crear_app_desde_entorno
from finanzas_pwa.presentation import NOMBRE_COOKIE_SESION

SECRET_KEY_VALIDA = "clave-secreta-super-segura-de-al-menos-32-caracteres"


class RelojControlado:
    """Reloj UTC mutable para simular avance de tiempo en pruebas de sesión y rate limit."""

    def __init__(self, instante_inicial: datetime) -> None:
        self.actual = instante_inicial

    def __call__(self) -> datetime:
        return self.actual

    def avanzar(self, delta: timedelta) -> None:
        self.actual = self.actual + delta


def _crear_usuario_prueba(
    ruta_db: Path,
    *,
    username: str = "daniel",
    nombre_visible: str = "Daniel",
    password: str = "secreto-daniel-123",
    activo: bool = True,
) -> int:
    """Inicializa la BD y registra un usuario de prueba con hash Argon2id real."""
    inicializar_base_datos(ruta_db)
    hasher = Argon2PasswordHasher()
    repo = SqliteUsuarioRepository(ruta_db)
    from finanzas_pwa.domain import Usuario

    creado = repo.crear(
        Usuario(
            username=username,
            nombre_visible=nombre_visible,
            password_hash=hasher.hashear(password),
            activo=activo,
        )
    )
    assert creado.id is not None
    return creado.id


def _leer_eventos_json(buffer: io.StringIO) -> list[dict[str, object]]:
    """Parsea todas las líneas JSON Lines emitidas al buffer de logs."""
    lineas = [linea for linea in buffer.getvalue().splitlines() if linea.strip()]
    return [json.loads(linea) for linea in lineas]


def test_health_publico_y_proteccion_401_rutas_api_8(tmp_path: Path) -> None:
    """GET /api/health responde 200 sin cookie; rutas privadas bajo /api/* responden 401 (#8)."""
    ruta_db = tmp_path / "finanzas.db"
    buffer_logs = io.StringIO()
    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
        },
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client:
        resp_health = client.get("/api/health")
        assert resp_health.status_code == 200
        assert resp_health.json() == {"status": "ok"}

        resp_me = client.get("/api/auth/me")
        assert resp_me.status_code == 401
        cuerpo_me = resp_me.json()
        assert set(cuerpo_me.keys()) == {"error", "detalle", "campo"}
        assert cuerpo_me["error"] == "no_autenticado"
        assert cuerpo_me["campo"] is None
        assert isinstance(cuerpo_me["detalle"], str) and cuerpo_me["detalle"]

        resp_desconocida = client.get("/api/ruta-que-no-existe")
        assert resp_desconocida.status_code == 401
        cuerpo_desc = resp_desconocida.json()
        assert set(cuerpo_desc.keys()) == {"error", "detalle", "campo"}
        assert cuerpo_desc["error"] == "no_autenticado"

        client.cookies.set(NOMBRE_COOKIE_SESION, "cookie-adulterada-invalida")
        resp_adulterada = client.get("/api/auth/me")
        assert resp_adulterada.status_code == 401
        assert resp_adulterada.json()["error"] == "no_autenticado"


def test_errores_unicos_404_409_422_y_formato_validacion_8(tmp_path: Path) -> None:
    """Los errores 404, 409 y 422 (dominio y Pydantic) usan formato JSON único en español (#8)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuario_prueba(ruta_db)
    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
        },
        stream_logs=io.StringIO(),
    )

    router_prueba = APIRouter(prefix="/api/prueba")

    @router_prueba.get("/conflicto")
    def provocar_conflicto() -> None:
        raise ConflictoError("La etiqueta ya existe.", campo="slug")

    @router_prueba.get("/no-encontrado")
    def provocar_no_encontrado() -> None:
        raise NoEncontradoError("El gasto solicitado no existe.", campo="id")

    @router_prueba.get("/validacion-dominio")
    def provocar_validacion_dominio() -> None:
        raise ValidacionDominioError("El monto debe ser positivo.", campo="monto_cop")

    app.include_router(router_prueba)

    with TestClient(app) as client:
        # 422 por payload Pydantic inválido en login (campo faltante)
        resp_faltante = client.post("/api/auth/login", json={"username": "daniel"})
        assert resp_faltante.status_code == 422
        cuerpo_faltante = resp_faltante.json()
        assert set(cuerpo_faltante.keys()) == {"error", "detalle", "campo"}
        assert cuerpo_faltante["error"] == "error_validacion"
        assert cuerpo_faltante["campo"] == "password"
        assert "detail" not in cuerpo_faltante

        # 422 por campo vacío validado por field_validator
        resp_vacio = client.post(
            "/api/auth/login",
            json={"username": "   ", "password": "secreto-daniel-123"},
        )
        assert resp_vacio.status_code == 422
        assert resp_vacio.json()["error"] == "error_validacion"
        assert resp_vacio.json()["campo"] == "username"

        # 422 por JSON malformado
        resp_json_roto = client.post(
            "/api/auth/login",
            content=b"{no-es-json",
            headers={"content-type": "application/json"},
        )
        assert resp_json_roto.status_code == 422
        assert set(resp_json_roto.json().keys()) == {"error", "detalle", "campo"}
        assert resp_json_roto.json()["error"] == "error_validacion"

        # Autenticar para probar 404, 409 y 422 de dominio en rutas privadas
        resp_login = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": "secreto-daniel-123"},
        )
        assert resp_login.status_code == 200

        resp_404_ruta = client.get("/api/no-existe-esta-ruta")
        assert resp_404_ruta.status_code == 404
        assert resp_404_ruta.json() == {
            "error": "no_encontrado",
            "detalle": "El recurso solicitado no existe.",
            "campo": None,
        }

        resp_404_dom = client.get("/api/prueba/no-encontrado")
        assert resp_404_dom.status_code == 404
        assert resp_404_dom.json() == {
            "error": "no_encontrado",
            "detalle": "El gasto solicitado no existe.",
            "campo": "id",
        }

        resp_409 = client.get("/api/prueba/conflicto")
        assert resp_409.status_code == 409
        assert resp_409.json() == {
            "error": "conflicto",
            "detalle": "La etiqueta ya existe.",
            "campo": "slug",
        }

        resp_422_dom = client.get("/api/prueba/validacion-dominio")
        assert resp_422_dom.status_code == 422
        assert resp_422_dom.json() == {
            "error": "error_validacion",
            "detalle": "El monto debe ser positivo.",
            "campo": "monto_cop",
        }


def test_login_cookie_deslizante_expiracion_y_logout_con_logs_seguros_8(tmp_path: Path) -> None:
    """Valida login, cookie HttpOnly/SameSite=Lax, renovación deslizante, logout y logs (#8)."""
    ruta_db = tmp_path / "finanzas.db"
    password_daniel = "ClaveSuperSecreta-2026!"
    usuario_id = _crear_usuario_prueba(ruta_db, password=password_daniel)
    reloj = RelojControlado(datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()

    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
            "COOKIE_SECURE": "false",
            "SESSION_DAYS": "10",
            "LOG_LEVEL": "INFO",
        },
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client:
        resp_login = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": password_daniel},
        )
        assert resp_login.status_code == 200
        assert resp_login.json() == {
            "id": usuario_id,
            "username": "daniel",
            "nombre_visible": "Daniel",
        }

        set_cookie_login = resp_login.headers.get("set-cookie", "")
        assert f"{NOMBRE_COOKIE_SESION}=" in set_cookie_login
        assert "httponly" in set_cookie_login.lower()
        assert "samesite=lax" in set_cookie_login.lower()
        assert "max-age=864000" in set_cookie_login.lower()
        assert "path=/" in set_cookie_login.lower()
        assert "secure" not in set_cookie_login.lower()
        token_inicial = client.cookies.get(NOMBRE_COOKIE_SESION)
        assert token_inicial is not None

        # Avanzar 6 días (dentro de los 10 días): GET /api/auth/me debe renovar cookie deslizante
        reloj.avanzar(timedelta(days=6))
        resp_me = client.get("/api/auth/me")
        assert resp_me.status_code == 200
        assert resp_me.json() == {
            "id": usuario_id,
            "username": "daniel",
            "nombre_visible": "Daniel",
        }
        set_cookie_me = resp_me.headers.get("set-cookie", "")
        assert f"{NOMBRE_COOKIE_SESION}=" in set_cookie_me
        assert "max-age=864000" in set_cookie_me.lower()
        token_renovado = client.cookies.get(NOMBRE_COOKIE_SESION)
        assert token_renovado is not None
        assert token_renovado != token_inicial

        # Avanzar otros 6 días (12 días desde login, solo 6 desde renovación -> vigente)
        reloj.avanzar(timedelta(days=6))
        resp_me_vigente = client.get("/api/auth/me")
        assert resp_me_vigente.status_code == 200

        # Logout borra la cookie y no la renueva
        resp_logout = client.post("/api/auth/logout")
        assert resp_logout.status_code == 200
        assert resp_logout.json() == {"status": "ok"}
        set_cookie_logout = resp_logout.headers.get("set-cookie", "")
        assert f"{NOMBRE_COOKIE_SESION}=" in set_cookie_logout
        assert "max-age=0" in set_cookie_logout.lower()

        # Tras logout, consultar /api/auth/me responde 401
        resp_post_logout = client.get("/api/auth/me")
        assert resp_post_logout.status_code == 401

        # Verificar expiración de sesión tras superar SESSION_DAYS sin actividad
        resp_relogin = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": password_daniel},
        )
        assert resp_relogin.status_code == 200
        reloj.avanzar(timedelta(days=10, seconds=1))
        resp_expirada = client.get("/api/auth/me")
        assert resp_expirada.status_code == 401
        assert resp_expirada.json()["error"] == "no_autenticado"

    salida_cruda = buffer_logs.getvalue()
    eventos = _leer_eventos_json(buffer_logs)
    nombres_eventos = [evento["evento"] for evento in eventos]
    assert "login_ok" in nombres_eventos
    assert "logout" in nombres_eventos
    # Ningún secreto puede filtrarse a stdout
    assert password_daniel not in salida_cruda
    assert SECRET_KEY_VALIDA not in salida_cruda
    assert token_inicial not in salida_cruda
    assert token_renovado not in salida_cruda
    assert "$argon2" not in salida_cruda


def test_login_cookie_secure_true_emite_flag_secure_8(tmp_path: Path) -> None:
    """Cuando COOKIE_SECURE=true la cookie incluye atributo Secure y respeta SESSION_DAYS (#8)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuario_prueba(ruta_db, password="password-segura-123")
    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
            "COOKIE_SECURE": "true",
            "SESSION_DAYS": "30",
        },
        stream_logs=io.StringIO(),
    )

    with TestClient(app, base_url="https://testserver") as client:
        resp = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": "password-segura-123"},
        )
        assert resp.status_code == 200
        set_cookie = resp.headers.get("set-cookie", "")
        assert "secure" in set_cookie.lower()
        assert "httponly" in set_cookie.lower()
        assert "samesite=lax" in set_cookie.lower()
        assert "max-age=2592000" in set_cookie.lower()

        resp_me = client.get("/api/auth/me")
        assert resp_me.status_code == 200


def test_login_rate_limit_429_y_eventos_json_8(tmp_path: Path) -> None:
    """5 fallos devuelven 401 (login_fail) y el 6to devuelve 429 (login_rate_limited) (#8)."""
    ruta_db = tmp_path / "finanzas.db"
    password_real = "password-real-daniel"
    password_erronea = "clave-equivocada-xyz"
    _crear_usuario_prueba(ruta_db, password=password_real)
    reloj = RelojControlado(datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()

    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
        },
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client:
        for _ in range(5):
            resp = client.post(
                "/api/auth/login",
                json={"username": "daniel", "password": password_erronea},
            )
            assert resp.status_code == 401
            cuerpo = resp.json()
            assert set(cuerpo.keys()) == {"error", "detalle", "campo"}
            assert cuerpo["error"] == "no_autenticado"

        resp_6to = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": password_real},
        )
        assert resp_6to.status_code == 429
        cuerpo_429 = resp_6to.json()
        assert set(cuerpo_429.keys()) == {"error", "detalle", "campo"}
        assert cuerpo_429["error"] == "demasiados_intentos"
        assert cuerpo_429["campo"] == "username"

        # Tras vencer 15 minutos, puede volver a iniciar sesión
        reloj.avanzar(timedelta(minutes=15, seconds=1))
        resp_ok = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": password_real},
        )
        assert resp_ok.status_code == 200

    salida_cruda = buffer_logs.getvalue()
    eventos = _leer_eventos_json(buffer_logs)
    nombres = [evento["evento"] for evento in eventos]
    assert nombres.count("login_fail") == 5
    assert nombres.count("login_rate_limited") == 1
    assert nombres.count("login_ok") == 1
    assert password_erronea not in salida_cruda
    assert password_real not in salida_cruda


def test_limite_tamano_payload_json_413_8(tmp_path: Path) -> None:
    """Rechaza payloads JSON sobredimensionados respetando max_body_size (§6.5) (#8)."""
    ruta_db = tmp_path / "finanzas.db"
    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
        },
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client:
        payload_gigante = json.dumps({"username": "daniel", "password": "a" * 100_000}).encode()
        resp = client.post(
            "/api/auth/login",
            content=payload_gigante,
            headers={"content-type": "application/json"},
        )
        assert resp.status_code == 413
        assert resp.text
