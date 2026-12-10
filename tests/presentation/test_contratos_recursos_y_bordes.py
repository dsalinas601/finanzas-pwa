"""Contract tests sin mocks de esquemas HTTP/routers y bordes unitarios de presentación (#9)."""

import ast
import inspect
from datetime import date
from pathlib import Path

import fastapi
import pydantic
import pytest

from finanzas_pwa.domain import (
    AutenticacionError,
    Beneficiario,
    Categoria,
    Etiqueta,
    Gasto,
    MetodoPago,
    Pagador,
    PlantillaRapida,
    Usuario,
)
from finanzas_pwa.presentation import (
    ESPECIFICACION_VALIDATOR_BEFORE,
    ESPECIFICACIONES_FIELD_RECURSOS,
    CatalogosResponse,
    DefaultsFormularioResponse,
    EtiquetaActualizarRequest,
    EtiquetaCrearRequest,
    EtiquetaResponse,
    GastoRequest,
    GastoResponse,
    PlantillaRequest,
    PlantillaResponse,
    construir_parametros_router,
)
from finanzas_pwa.presentation.errores import _traducir_error_validacion
from finanzas_pwa.presentation.rutas_recursos import (
    _requerir_usuario_id,
    _resolver_nombre_autor,
)

RAIZ_PRESENTATION = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "presentation"


def test_contract_field_y_field_validator_esquemas_recursos_contra_pydantic_9() -> None:
    """Valida vía AST e inspect.signature real todos los kwargs de Field y field_validator (#9)."""
    firma_field = inspect.signature(pydantic.Field)
    parametros_validos_field = {
        nombre
        for nombre, param in firma_field.parameters.items()
        if param.kind != inspect.Parameter.VAR_KEYWORD
    }
    assert ESPECIFICACIONES_FIELD_RECURSOS
    for nombre_campo, kwargs_field in ESPECIFICACIONES_FIELD_RECURSOS.items():
        assert set(kwargs_field.keys()).issubset(parametros_validos_field), nombre_campo
        firma_field.bind(**kwargs_field)
        info = pydantic.Field(**kwargs_field)
        assert info is not None

    firma_validator = inspect.signature(pydantic.field_validator)
    assert set(ESPECIFICACION_VALIDATOR_BEFORE.keys()).issubset(
        set(firma_validator.parameters.keys())
    )
    firma_validator.bind("monto_cop", **ESPECIFICACION_VALIDATOR_BEFORE)

    archivo_esquemas = RAIZ_PRESENTATION / "esquemas_recursos.py"
    arbol = ast.parse(archivo_esquemas.read_text(encoding="utf-8"), filename=str(archivo_esquemas))
    llamadas_field = 0
    llamadas_validator = 0
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
            if nodo.func.id == "Field":
                llamadas_field += 1
                for kw in nodo.keywords:
                    assert kw.arg in parametros_validos_field, (
                        f"Kwarg inválido en Field de esquemas_recursos.py: {kw.arg}"
                    )
            elif nodo.func.id == "field_validator":
                llamadas_validator += 1
                for kw in nodo.keywords:
                    assert kw.arg in firma_validator.parameters, (
                        f"Kwarg inválido en field_validator de esquemas_recursos.py: {kw.arg}"
                    )

    assert llamadas_field >= 20
    assert llamadas_validator >= 5

    for modelo in (
        DefaultsFormularioResponse,
        CatalogosResponse,
        GastoRequest,
        GastoResponse,
        EtiquetaCrearRequest,
        EtiquetaActualizarRequest,
        EtiquetaResponse,
        PlantillaRequest,
        PlantillaResponse,
    ):
        assert issubclass(modelo, pydantic.BaseModel)
        assert inspect.signature(modelo) is not None


def test_contract_routers_recursos_contra_apirouter_signature_9() -> None:
    """Verifica los parámetros de APIRouter para los 4 routers contra inspect.signature (#9)."""
    firma_router = inspect.signature(fastapi.APIRouter.__init__)
    rutas = (
        ("/api/catalogos", ["catalogos"]),
        ("/api/gastos", ["gastos"]),
        ("/api/etiquetas", ["etiquetas"]),
        ("/api/plantillas", ["plantillas"]),
    )
    for prefix, tags in rutas:
        params = construir_parametros_router(prefix=prefix, tags=tags)
        assert set(params.keys()).issubset(set(firma_router.parameters.keys()))
        firma_router.bind(None, **params)
        router_real = fastapi.APIRouter(**params)
        assert router_real.prefix == prefix


def test_bordes_esquemas_recursos_errores_y_helpers_9() -> None:
    """Cubre bordes de serialización sin id, rechazo de bool/fechas y traducciones 422 (#9)."""
    gasto_sin_id = Gasto(
        fecha=date(2026, 12, 7),
        descripcion="Prueba",
        monto_cop=5000,
        categoria=Categoria.OTROS,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
    )
    with pytest.raises(ValueError, match="id"):
        GastoResponse.desde_entidad(gasto_sin_id)

    etiqueta_sin_id = Etiqueta.crear("Café")
    with pytest.raises(ValueError, match="id"):
        EtiquetaResponse.desde_entidad(etiqueta_sin_id)

    plantilla_sin_id = PlantillaRapida(
        nombre="Café",
        monto_sugerido_cop=5000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        metodo_pago=MetodoPago.EFECTIVO,
    )
    with pytest.raises(ValueError, match="id"):
        PlantillaResponse.desde_entidad(plantilla_sin_id)

    usuario_sin_id = Usuario(
        username="daniel",
        nombre_visible="Daniel",
        password_hash="hash-valido",
    )
    with pytest.raises(AutenticacionError):
        _requerir_usuario_id(usuario_sin_id)

    # Validadores de esquemas en bordes directos
    with pytest.raises(pydantic.ValidationError):
        GastoRequest(
            fecha=date(2026, 12, 7),
            descripcion="Café",
            monto_cop=True,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
        )

    with pytest.raises(pydantic.ValidationError):
        PlantillaRequest(
            nombre="Café",
            monto_sugerido_cop=False,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
        )

    with pytest.raises(pydantic.ValidationError):
        EtiquetaCrearRequest(nombre_visible="   ")

    with pytest.raises(pydantic.ValidationError):
        EtiquetaActualizarRequest(nombre_visible="   ")

    assert EtiquetaActualizarRequest(nombre_visible=None, color="#112233").nombre_visible is None

    # Traducciones en español de RequestValidationError para nuevos tipos Pydantic
    assert "catálogo" in _traducir_error_validacion({"type": "enum", "msg": "Input"}, "categoria")
    assert "mínimo" in _traducir_error_validacion(
        {"type": "greater_than_equal", "msg": "Input"}, "monto_cop"
    )
    assert "máximo" in _traducir_error_validacion(
        {"type": "less_than_equal", "msg": "Input"}, "monto_cop"
    )
    assert "cantidad máxima" in _traducir_error_validacion(
        {"type": "too_long", "msg": "List"}, "etiquetas"
    )
    assert "lista" in _traducir_error_validacion({"type": "list_type", "msg": "List"}, "etiquetas")
    assert "booleano" in _traducir_error_validacion(
        {"type": "bool_type", "msg": "Bool"}, "es_hormiga"
    )
    assert "YYYY-MM-DD" in _traducir_error_validacion(
        {"type": "date_from_datetime_parsing", "msg": "Date"}, "fecha"
    )


def test_contract_y_bordes_es_fijo_recursos_20() -> None:
    """Valida contrato Field/validator de es_fijo y rechazo 422 ante no booleanos (#20)."""
    assert "es_fijo" in ESPECIFICACIONES_FIELD_RECURSOS

    for invalido in ("si", 1, 0, None):
        with pytest.raises(pydantic.ValidationError):
            GastoRequest(
                fecha=date(2026, 12, 7),
                descripcion="Arriendo",
                monto_cop=100000,
                categoria=Categoria.HOGAR,
                beneficiario=Beneficiario.HOGAR,
                pagado_por=Pagador.COMPARTIDO,
                metodo_pago=MetodoPago.TRANSFERENCIA,
                es_fijo=invalido,  # type: ignore[arg-type]
            )
        with pytest.raises(pydantic.ValidationError):
            PlantillaRequest(
                nombre="Arriendo",
                monto_sugerido_cop=100000,
                categoria=Categoria.HOGAR,
                beneficiario=Beneficiario.HOGAR,
                metodo_pago=MetodoPago.TRANSFERENCIA,
                es_fijo=invalido,  # type: ignore[arg-type]
            )

    gasto = Gasto(
        id=10,
        fecha=date(2026, 12, 7),
        descripcion="Arriendo",
        monto_cop=100000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.TRANSFERENCIA,
        es_fijo=True,
    )
    assert GastoResponse.desde_entidad(gasto).es_fijo is True

    plantilla = PlantillaRapida(
        id=10,
        nombre="Arriendo",
        monto_sugerido_cop=100000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        metodo_pago=MetodoPago.TRANSFERENCIA,
        es_fijo=True,
    )
    assert PlantillaResponse.desde_entidad(plantilla).es_fijo is True


def test_contract_y_bordes_creado_por_nombre_gasto_response_21() -> None:
    """Valida contrato Field de creado_por_nombre en GastoResponse y su default None (#21)."""
    assert "creado_por_nombre" in ESPECIFICACIONES_FIELD_RECURSOS
    gasto = Gasto(
        id=15,
        fecha=date(2026, 12, 7),
        descripcion="Café",
        monto_cop=12000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        creado_por_id=1,
    )
    resp_con_nombre = GastoResponse.desde_entidad(gasto, creado_por_nombre="Daniel")
    assert resp_con_nombre.creado_por_nombre == "Daniel"

    resp_sin_nombre = GastoResponse.desde_entidad(gasto)
    assert resp_sin_nombre.creado_por_nombre is None

    usuario_daniel = Usuario(
        id=1,
        username="daniel",
        nombre_visible="Daniel",
        password_hash="hash-valido",
    )
    gasto_sin_creador = Gasto(
        id=16,
        fecha=date(2026, 12, 7),
        descripcion="Sin creador",
        monto_cop=5000,
        categoria=Categoria.OTROS,
        beneficiario=Beneficiario.OTRO,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        creado_por_id=None,
    )
    assert _resolver_nombre_autor(gasto_sin_creador, {1: "Daniel"}) is None
    assert _resolver_nombre_autor(gasto, {1: "Daniel"}) == "Daniel"
    assert _resolver_nombre_autor(gasto, {}, usuario_daniel) == "Daniel"
    assert _resolver_nombre_autor(gasto, {2: "Lina"}, None) is None
