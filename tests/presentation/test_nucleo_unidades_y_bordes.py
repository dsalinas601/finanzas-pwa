"""Pruebas unitarias de bordes para constructores, esquemas, errores y sesión HTTP (#8)."""

import pydantic
import pytest
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.testclient import TestClient

from finanzas_pwa.application import AutenticarUsuario
from finanzas_pwa.domain import AutenticacionError, DominioError, Usuario
from finanzas_pwa.presentation import (
    ConfiguracionSesionHttp,
    ServiciosAplicacion,
    UsuarioResponse,
    construir_parametros_fastapi,
    construir_parametros_field,
    construir_parametros_response,
    construir_parametros_router,
    crear_app,
    es_ruta_api_protegida,
    mapear_excepcion_dominio,
    obtener_usuario_actual,
)
from finanzas_pwa.presentation.errores import (
    _extraer_campo_de_loc,
    _traducir_error_validacion,
)


class _UsuarioRepoMemoria:
    def __init__(self, usuario: Usuario | None = None) -> None:
        self._usuario = usuario

    def obtener_por_username(self, username: str) -> Usuario | None:
        if self._usuario is not None and self._usuario.username == username:
            return self._usuario
        return None

    def obtener_por_id(self, usuario_id: int) -> Usuario | None:
        if self._usuario is not None and self._usuario.id == usuario_id:
            return self._usuario
        return None

    def crear(self, usuario: Usuario) -> Usuario:
        self._usuario = usuario
        return usuario

    def actualizar_password_hash(self, usuario_id: int, password_hash: str) -> Usuario:
        assert self._usuario is not None and self._usuario.id == usuario_id
        self._usuario = Usuario(
            id=self._usuario.id,
            username=self._usuario.username,
            nombre_visible=self._usuario.nombre_visible,
            password_hash=password_hash,
            activo=self._usuario.activo,
        )
        return self._usuario


class _HasherSimple:
    def hashear(self, password_plano: str) -> str:
        return f"hash:{password_plano}"

    def verificar(self, password_hash: str, password_plano: str) -> bool:
        return password_hash == f"hash:{password_plano}"


class _SessionSimple:
    def emitir(self, usuario_id: int) -> str:
        return f"tok:{usuario_id}"

    def validar(self, token: str) -> int | None:
        if token.startswith("tok:"):
            return int(token.split(":", maxsplit=1)[1])
        return None

    def renovar(self, token: str) -> str | None:
        uid = self.validar(token)
        return f"tok:{uid}" if uid is not None else None


class _RateLimiterSimple:
    def esta_bloqueado(self, username: str) -> bool:
        return False

    def registrar_fallo(self, username: str) -> None:
        return None

    def reiniciar(self, username: str) -> None:
        return None


def test_constructores_validan_parametros_y_bordes_8() -> None:
    """Valida bordes en constructores puros de FastAPI, APIRouter, Response y Field (#8)."""
    with pytest.raises(ValueError, match="title"):
        construir_parametros_fastapi(title="  ")
    with pytest.raises(ValueError, match="version"):
        construir_parametros_fastapi(version="")
    with pytest.raises(ValueError, match="max_body_size"):
        construir_parametros_fastapi(max_body_size=-1)

    dep = Depends(obtener_usuario_actual)
    params_router = construir_parametros_router(
        prefix="/api/demo",
        tags=["demo"],
        dependencies=[dep],
    )
    assert params_router["prefix"] == "/api/demo"
    assert params_router["dependencies"] == [dep]
    assert construir_parametros_router() == {"prefix": ""}
    with pytest.raises(ValueError, match="prefix"):
        construir_parametros_router(prefix="sin-slash")

    params_resp = construir_parametros_response(
        status_code=204,
        headers={"X-Test": "1"},
    )
    assert params_resp["status_code"] == 204
    assert params_resp["headers"] == {"X-Test": "1"}
    with pytest.raises(ValueError, match="status_code"):
        construir_parametros_response(status_code=99)

    params_field = construir_parametros_field(ge=1, le=100, strict=True)
    assert params_field == {"ge": 1, "le": 100, "strict": True}


def test_esquemas_y_sesion_bordes_unitarios_8() -> None:
    """Valida bordes de UsuarioResponse, LoginRequest, ConfiguracionSesionHttp y rutas (#8)."""
    usuario_sin_id = Usuario(
        username="daniel",
        nombre_visible="Daniel",
        password_hash="hash-valido",
    )
    with pytest.raises(ValueError, match="id"):
        UsuarioResponse.desde_entidad(usuario_sin_id)

    with pytest.raises(ValueError, match="session_days"):
        ConfiguracionSesionHttp(cookie_secure=False, session_days=0)
    with pytest.raises(ValueError, match="cookie"):
        ConfiguracionSesionHttp(cookie_secure=False, session_days=30, nombre_cookie="   ")

    assert es_ruta_api_protegida("GET", "/") is False
    assert es_ruta_api_protegida("GET", "/manifest.json") is False
    assert es_ruta_api_protegida("GET", "/api/health") is False
    assert es_ruta_api_protegida("POST", "/api/auth/login") is False
    assert es_ruta_api_protegida("GET", "/api/auth/me") is True
    assert es_ruta_api_protegida("GET", "/api") is True

    request_sin_usuario = Request(
        {"type": "http", "method": "GET", "path": "/api/auth/me", "headers": []}
    )
    with pytest.raises(AutenticacionError):
        obtener_usuario_actual(request_sin_usuario)


def test_errores_helpers_y_http_exception_personalizada_8() -> None:
    """Cubre mapeo genérico de DominioError, extracción de loc y traducciones (#8)."""
    assert mapear_excepcion_dominio(DominioError("Error base", campo="x")) == (
        422,
        "error_dominio",
        "Error base",
        "x",
    )

    assert _extraer_campo_de_loc("no-secuencia") is None
    assert _extraer_campo_de_loc(()) is None
    assert _extraer_campo_de_loc(("body",)) is None
    assert _extraer_campo_de_loc(("body", "gasto", "monto_cop")) == "gasto.monto_cop"
    assert _extraer_campo_de_loc(("monto_cop",)) == "monto_cop"

    assert "no está permitido" in _traducir_error_validacion(
        {"type": "extra_forbidden", "msg": "Extra inputs are not permitted"},
        "extra",
    )
    assert "debe ser texto" in _traducir_error_validacion(
        {"type": "string_type", "msg": "Input should be a valid string"},
        "descripcion",
    )
    assert "número entero" in _traducir_error_validacion(
        {"type": "int_parsing", "msg": "Input should be a valid integer"},
        "monto_cop",
    )
    assert "booleano" in _traducir_error_validacion(
        {"type": "bool_parsing", "msg": "Input should be a valid boolean"},
        "es_hormiga",
    )
    assert "demasiado corto" in _traducir_error_validacion(
        {"type": "string_too_short", "msg": "String should have at least 1 character"},
        "username",
    )
    assert "longitud máxima" in _traducir_error_validacion(
        {"type": "string_too_long", "msg": "String should have at most 64 characters"},
        "username",
    )
    assert (
        _traducir_error_validacion({"type": "otro", "msg": "Mensaje específico"}, None)
        == "Mensaje específico"
    )
    assert "validación" in _traducir_error_validacion({"type": "otro", "msg": ""}, None)


def test_app_sin_on_startup_ni_emitir_evento_y_validaciones_pydantic_8() -> None:
    """Ejecuta crear_app en memoria sin on_startup ni callback de logs y cubre rutas no-API (#8)."""
    usuario = Usuario(
        id=1,
        username="daniel",
        nombre_visible="Daniel",
        password_hash="hash:clave123",
    )
    autenticar = AutenticarUsuario(
        usuario_repo=_UsuarioRepoMemoria(usuario),
        password_hasher=_HasherSimple(),
        session_tokens=_SessionSimple(),
        rate_limiter=_RateLimiterSimple(),
    )
    app = crear_app(
        servicios=ServiciosAplicacion(autenticar_usuario=autenticar),
        config_sesion=ConfiguracionSesionHttp(cookie_secure=False, session_days=30),
    )

    router_extra = APIRouter(prefix="/publico")

    @router_extra.get("/error-personalizado")
    def lanzar_http_personalizado() -> None:
        raise HTTPException(
            status_code=400,
            detail="Parámetro de consulta inválido.",
            headers={"X-Motivo": "prueba"},
        )

    class _ModeloPrueba(pydantic.BaseModel):
        entero: int

    @router_extra.post("/validar")
    def validar_modelo(payload: _ModeloPrueba) -> dict[str, int]:
        return {"entero": payload.entero}

    app.include_router(router_extra)

    with TestClient(app) as client:
        resp_login = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": "clave123"},
        )
        assert resp_login.status_code == 200

        resp_pass_vacia = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": "   "},
        )
        assert resp_pass_vacia.status_code == 422
        assert resp_pass_vacia.json()["campo"] == "password"

        resp_extra = client.post(
            "/api/auth/login",
            json={"username": "daniel", "password": "clave123", "no_permitido": 1},
        )
        assert resp_extra.status_code == 422
        assert resp_extra.json()["campo"] == "no_permitido"

        resp_http = client.get("/publico/error-personalizado")
        assert resp_http.status_code == 400
        assert resp_http.headers["x-motivo"] == "prueba"
        assert resp_http.json() == {
            "error": "solicitud_invalida",
            "detalle": "Parámetro de consulta inválido.",
            "campo": None,
        }

        resp_int = client.post("/publico/validar", json={"entero": "abc"})
        assert resp_int.status_code == 422
        assert resp_int.json()["campo"] == "entero"
