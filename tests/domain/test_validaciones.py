"""Pruebas de validaciones puras, normalización de slugs, paleta y excepciones (#1)."""

import re
from datetime import UTC, date, datetime

import pytest

from finanzas_pwa.domain import (
    MAX_ETIQUETAS_POR_GASTO,
    MAX_LONGITUD_DESCRIPCION,
    MAX_LONGITUD_NOTAS,
    MAX_LONGITUD_SLUG,
    MONTO_MAX_COP,
    MONTO_MIN_COP,
    PALETA_COLORES_ETIQUETAS,
    AutenticacionError,
    Categoria,
    ConflictoError,
    DominioError,
    NoEncontradoError,
    RateLimitError,
    ValidacionDominioError,
    asignar_color_etiqueta,
    fecha_actual_bogota,
    normalizar_slug,
    validar_booleano,
    validar_catalogo,
    validar_color_hex,
    validar_datetime_utc,
    validar_etiquetas_slugs,
    validar_fecha_gasto,
    validar_id_positivo,
    validar_monto_cop,
    validar_notas,
    validar_texto_requerido,
    validar_username,
)

SLUG_REGEX = re.compile(r"^[a-z0-9-]{1,40}$")
HEX_REGEX = re.compile(r"^#[0-9A-F]{6}$")


def test_excepciones_dominio_tipadas_sin_acoplamiento_http_1() -> None:
    """Verifica la jerarquía de excepciones de dominio con código, detalle y campo (#1)."""
    err_validacion = ValidacionDominioError("Monto inválido.", campo="monto_cop")
    assert isinstance(err_validacion, DominioError)
    assert err_validacion.codigo == "error_validacion"
    assert err_validacion.detalle == "Monto inválido."
    assert err_validacion.campo == "monto_cop"
    assert str(err_validacion) == "Monto inválido."

    err_auth = AutenticacionError("Credenciales inválidas.")
    assert isinstance(err_auth, DominioError)
    assert err_auth.codigo == "no_autenticado"
    assert err_auth.campo is None

    err_not_found = NoEncontradoError("Gasto no encontrado.")
    assert isinstance(err_not_found, DominioError)
    assert err_not_found.codigo == "no_encontrado"

    err_conflict = ConflictoError("La etiqueta está en uso.", campo="slug")
    assert isinstance(err_conflict, DominioError)
    assert err_conflict.codigo == "conflicto"
    assert err_conflict.campo == "slug"

    err_rate = RateLimitError("Demasiados intentos fallidos.")
    assert isinstance(err_rate, DominioError)
    assert err_rate.codigo == "demasiados_intentos"


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("  Café & Niños!  ", "cafe-ninos"),
        ("Mercado  Mensual", "mercado-mensual"),
        ("Ñandú ÁÉÍÓÚ Ü", "nandu-aeiou-u"),
        ("Oficina 2026", "oficina-2026"),
        ("  --Pago_Luz--  ", "pagoluz"),
        ("a" * MAX_LONGITUD_SLUG, "a" * MAX_LONGITUD_SLUG),
    ],
)
def test_normalizar_slug_casos_validos_y_patron_estricto_1(entrada: str, esperado: str) -> None:
    """Verifica normalización de slugs al patrón ^[a-z0-9-]{1,40}$ (#1)."""
    resultado = normalizar_slug(entrada)
    assert resultado == esperado
    assert SLUG_REGEX.fullmatch(resultado) is not None


@pytest.mark.parametrize("entrada", ["", "   ", "!@#$%^&*()", "---", "a" * 41, 123])
def test_normalizar_slug_rechaza_vacio_largo_o_no_texto_1(entrada: object) -> None:
    """Rechaza slugs vacíos tras normalización, > 40 caracteres o no textuales (#1)."""
    with pytest.raises(ValidacionDominioError) as exc_info:
        normalizar_slug(entrada, campo="etiquetas")
    assert exc_info.value.campo == "etiquetas"
    assert exc_info.value.detalle


def test_asignar_color_etiqueta_paleta_fija_determinista_1() -> None:
    """Asigna colores deterministas en formato hex desde una paleta fija (#1)."""
    assert len(PALETA_COLORES_ETIQUETAS) >= 8
    for color in PALETA_COLORES_ETIQUETAS:
        assert HEX_REGEX.fullmatch(color) is not None

    color_slug_1 = asignar_color_etiqueta("oficina")
    color_slug_2 = asignar_color_etiqueta("  Oficina!  ")
    assert color_slug_1 == color_slug_2
    assert color_slug_1 in PALETA_COLORES_ETIQUETAS

    color_idx = asignar_color_etiqueta(0)
    assert color_idx == PALETA_COLORES_ETIQUETAS[0]
    assert asignar_color_etiqueta(len(PALETA_COLORES_ETIQUETAS)) == PALETA_COLORES_ETIQUETAS[0]

    with pytest.raises(ValidacionDominioError) as exc_info:
        asignar_color_etiqueta(True)
    assert exc_info.value.campo == "slug"


def test_validar_color_hex_valido_e_invalido_1() -> None:
    """Valida formato de color hexadecimal #RRGGBB normalizado a mayúsculas (#1)."""
    assert validar_color_hex(" #2563eb ") == "#2563EB"

    for invalido in ("2563EB", "#FFF", "#GGGGGG", "", 123):
        with pytest.raises(ValidacionDominioError) as exc_info:
            validar_color_hex(invalido)
        assert exc_info.value.campo == "color"


def test_validar_monto_cop_limites_y_rechazos_1() -> None:
    """Valida enteros COP entre 1 y 100.000.000 rechazando bool y no enteros (#1)."""
    assert validar_monto_cop(MONTO_MIN_COP) == 1
    assert validar_monto_cop(MONTO_MAX_COP) == 100_000_000

    for invalido in (0, -1, 100_000_001, True, False, 1500.5, "15000", None):
        with pytest.raises(ValidacionDominioError) as exc_info:
            validar_monto_cop(invalido)
        assert exc_info.value.campo == "monto_cop"


def test_fecha_actual_bogota_y_validar_fecha_gasto_1() -> None:
    """Convierte reloj inyectado UTC a America/Bogota y valida límite +1 día (#1)."""
    # 2026-12-08 02:30 UTC corresponde a 2026-12-07 21:30 en America/Bogota (UTC-5)
    ahora_utc = datetime(2026, 12, 8, 2, 30, tzinfo=UTC)
    hoy_bogota = fecha_actual_bogota(ahora_utc)
    assert hoy_bogota == date(2026, 12, 7)

    assert validar_fecha_gasto(date(2026, 12, 7), fecha_referencia=hoy_bogota) == date(2026, 12, 7)
    assert validar_fecha_gasto(date(2026, 12, 8), fecha_referencia=hoy_bogota) == date(2026, 12, 8)

    with pytest.raises(ValidacionDominioError) as exc_futura:
        validar_fecha_gasto(date(2026, 12, 9), fecha_referencia=hoy_bogota)
    assert exc_futura.value.campo == "fecha"

    with pytest.raises(ValidacionDominioError) as exc_dt:
        validar_fecha_gasto(datetime(2026, 12, 7, 10, 0), fecha_referencia=hoy_bogota)
    assert exc_dt.value.campo == "fecha"

    with pytest.raises(ValidacionDominioError) as exc_ref:
        validar_fecha_gasto(date(2026, 12, 7), fecha_referencia=datetime(2026, 12, 7, 10, 0))
    assert exc_ref.value.campo == "fecha_referencia"

    with pytest.raises(ValidacionDominioError) as exc_naive:
        fecha_actual_bogota(datetime(2026, 12, 7, 10, 0))
    assert exc_naive.value.campo == "fecha_referencia"

    with pytest.raises(ValidacionDominioError) as exc_not_dt:
        fecha_actual_bogota("2026-12-07")
    assert exc_not_dt.value.campo == "fecha_referencia"


def test_validar_texto_notas_etiquetas_y_auxiliares_1() -> None:
    """Valida texto requerido, notas opcionales, etiquetas, catálogos, bool, id y datetime (#1)."""
    assert validar_texto_requerido("  Café  ", campo="descripcion", max_longitud=160) == "Café"
    assert (
        len(
            validar_texto_requerido(
                "x" * MAX_LONGITUD_DESCRIPCION, campo="descripcion", max_longitud=160
            )
        )
        == 160
    )

    for invalido in ("", "   ", "x" * 161, 42):
        with pytest.raises(ValidacionDominioError) as exc_info:
            validar_texto_requerido(invalido, campo="descripcion", max_longitud=160)
        assert exc_info.value.campo == "descripcion"

    assert validar_notas(None) is None
    assert validar_notas("   ") is None
    assert validar_notas("  Con pan  ") == "Con pan"
    assert len(validar_notas("n" * MAX_LONGITUD_NOTAS) or "") == 500
    for invalido in ("n" * 501, 123):
        with pytest.raises(ValidacionDominioError) as exc_info:
            validar_notas(invalido)
        assert exc_info.value.campo == "notas"

    assert validar_etiquetas_slugs(["Oficina", "Café", "cafe"]) == ("oficina", "cafe")
    diez = [f"tag-{i}" for i in range(MAX_ETIQUETAS_POR_GASTO)]
    assert len(validar_etiquetas_slugs(diez)) == 10
    with pytest.raises(ValidacionDominioError) as exc_etq_len:
        validar_etiquetas_slugs([f"tag-{i}" for i in range(11)])
    assert exc_etq_len.value.campo == "etiquetas"

    for invalido in ("cafe", b"cafe", 123):
        with pytest.raises(ValidacionDominioError) as exc_etq_tipo:
            validar_etiquetas_slugs(invalido)
        assert exc_etq_tipo.value.campo == "etiquetas"

    assert validar_catalogo(Categoria.HOGAR, Categoria, campo="categoria") is Categoria.HOGAR
    assert validar_catalogo("Hogar", Categoria, campo="categoria") is Categoria.HOGAR
    for invalido in ("Inexistente", 99):
        with pytest.raises(ValidacionDominioError) as exc_cat:
            validar_catalogo(invalido, Categoria, campo="categoria")
        assert exc_cat.value.campo == "categoria"

    assert validar_booleano(True, campo="es_hormiga") is True
    with pytest.raises(ValidacionDominioError) as exc_bool:
        validar_booleano(1, campo="es_hormiga")
    assert exc_bool.value.campo == "es_hormiga"

    assert validar_id_positivo(1, campo="id") == 1
    for invalido in (0, -5, True, "1"):
        with pytest.raises(ValidacionDominioError) as exc_id:
            validar_id_positivo(invalido, campo="id")
        assert exc_id.value.campo == "id"

    dt_ok = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    assert validar_datetime_utc(dt_ok, campo="created_at") == dt_ok
    for invalido in (datetime(2026, 12, 7, 12, 0), "2026-12-07T12:00:00Z"):
        with pytest.raises(ValidacionDominioError) as exc_dt_utc:
            validar_datetime_utc(invalido, campo="created_at")
        assert exc_dt_utc.value.campo == "created_at"

    assert validar_username("  Daniel.1 ") == "daniel.1"
    for invalido in ("", "a", "con espacio", "u" * 51, 99):
        with pytest.raises(ValidacionDominioError) as exc_user:
            validar_username(invalido)
        assert exc_user.value.campo == "username"
