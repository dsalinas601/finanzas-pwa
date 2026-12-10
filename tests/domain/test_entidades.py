"""Pruebas de entidades puras de dominio: Usuario, Etiqueta, Gasto y PlantillaRapida (#1)."""

from datetime import UTC, date, datetime

import pytest

from finanzas_pwa.domain import (
    PALETA_COLORES_ETIQUETAS,
    Beneficiario,
    Categoria,
    Etiqueta,
    Gasto,
    MetodoPago,
    Pagador,
    PlantillaRapida,
    Usuario,
    ValidacionDominioError,
    fecha_actual_bogota,
)


def test_gasto_creacion_valida_recorta_descripcion_y_conserva_es_hormiga_1() -> None:
    """Construye un Gasto válido recortando descripción y conservando es_hormiga (#1)."""
    ahora_utc = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
    gasto = Gasto(
        fecha=date(2026, 12, 8),
        descripcion="  Café en oficina  ",
        monto_cop=15_000,
        categoria=Categoria.ALIMENTACION,
        etiquetas=("Oficina", "Café"),
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        es_hormiga=True,
        notas="  Con pan  ",
        id=1,
        creado_por_id=1,
        actualizado_por_id=2,
        created_at=ahora_utc,
        updated_at=ahora_utc,
        fecha_referencia=date(2026, 12, 7),
    )

    assert gasto.descripcion == "Café en oficina"
    assert gasto.monto_cop == 15_000
    assert gasto.etiquetas == ("oficina", "cafe")
    assert gasto.es_hormiga is True
    assert gasto.notas == "Con pan"
    assert gasto.fecha == date(2026, 12, 8)
    assert gasto.creado_por_id == 1
    assert gasto.actualizado_por_id == 2


def test_gasto_sin_fecha_referencia_y_campos_opcionales_nulos_1() -> None:
    """Permite hidratar un Gasto histórico sin fecha_referencia ni opcionales (#1)."""
    gasto = Gasto(
        fecha=date(2025, 1, 15),
        descripcion="Mercado mensual",
        monto_cop=350_000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.DEBITO,
    )

    assert gasto.id is None
    assert gasto.etiquetas == ()
    assert gasto.es_hormiga is False
    assert gasto.notas is None
    assert gasto.creado_por_id is None
    assert gasto.actualizado_por_id is None
    assert gasto.created_at is None
    assert gasto.updated_at is None


def test_gasto_limites_y_reloj_inyectado_america_bogota_1() -> None:
    """Verifica límites de Gasto (1..100M, 160/500 chars, 10 etiquetas y +1 día Bogotá) (#1)."""
    hoy_bogota = fecha_actual_bogota(datetime(2026, 12, 8, 2, 30, tzinfo=UTC))
    assert hoy_bogota == date(2026, 12, 7)

    gasto_max = Gasto(
        fecha=date(2026, 12, 8),
        descripcion="d" * 160,
        monto_cop=100_000_000,
        categoria=Categoria.OFICINA_TRABAJO,
        etiquetas=[f"etq-{i}" for i in range(10)],
        beneficiario=Beneficiario.NEGOCIO,
        pagado_por=Pagador.DANIEL,
        metodo_pago=MetodoPago.TRANSFERENCIA,
        es_hormiga=True,
        notas="n" * 500,
        fecha_referencia=hoy_bogota,
    )
    assert gasto_max.monto_cop == 100_000_000
    assert len(gasto_max.descripcion) == 160
    assert len(gasto_max.notas or "") == 500
    assert len(gasto_max.etiquetas) == 10
    assert gasto_max.es_hormiga is True

    gasto_min = Gasto(
        fecha=date(2026, 12, 7),
        descripcion="a",
        monto_cop=1,
        categoria=Categoria.OTROS,
        beneficiario=Beneficiario.OTRO,
        pagado_por=Pagador.LINA,
        metodo_pago=MetodoPago.CREDITO,
        es_hormiga=False,
        fecha_referencia=hoy_bogota,
    )
    assert gasto_min.monto_cop == 1
    assert gasto_min.es_hormiga is False


def test_gasto_rechaza_violaciones_de_reglas_con_campo_asociado_1() -> None:
    """Lanza ValidacionDominioError con campo asociado ante violaciones en Gasto (#1)."""
    base: dict[str, object] = {
        "fecha": date(2026, 12, 7),
        "descripcion": "Almuerzo",
        "monto_cop": 25_000,
        "categoria": Categoria.ALIMENTACION,
        "etiquetas": ("almuerzo",),
        "beneficiario": Beneficiario.DANIEL,
        "pagado_por": Pagador.DANIEL,
        "metodo_pago": MetodoPago.EFECTIVO,
        "es_hormiga": False,
        "notas": "Corrientazo",
        "fecha_referencia": date(2026, 12, 7),
    }

    casos_invalidos: list[tuple[dict[str, object], str]] = [
        ({"monto_cop": 0}, "monto_cop"),
        ({"monto_cop": 100_000_001}, "monto_cop"),
        ({"monto_cop": True}, "monto_cop"),
        ({"monto_cop": 12.5}, "monto_cop"),
        ({"descripcion": "   "}, "descripcion"),
        ({"descripcion": "a" * 161}, "descripcion"),
        ({"notas": "n" * 501}, "notas"),
        ({"fecha": date(2026, 12, 9)}, "fecha"),
        ({"fecha": datetime(2026, 12, 7, 9, 0)}, "fecha"),
        ({"etiquetas": tuple(f"e{i}" for i in range(11))}, "etiquetas"),
        ({"categoria": "Invalida"}, "categoria"),
        ({"beneficiario": "Desconocido"}, "beneficiario"),
        ({"pagado_por": "Nadie"}, "pagado_por"),
        ({"metodo_pago": "Cripto"}, "metodo_pago"),
        ({"es_hormiga": "si"}, "es_hormiga"),
        ({"id": 0}, "id"),
        ({"creado_por_id": -1}, "creado_por_id"),
        ({"actualizado_por_id": False}, "actualizado_por_id"),
        ({"created_at": datetime(2026, 12, 7, 9, 0)}, "created_at"),
        ({"updated_at": datetime(2026, 12, 7, 9, 0)}, "updated_at"),
    ]

    for override, campo_esperado in casos_invalidos:
        datos = {**base, **override}
        with pytest.raises(ValidacionDominioError) as exc_info:
            Gasto(**datos)
        assert exc_info.value.campo == campo_esperado


def test_etiqueta_creacion_valida_y_color_automatico_1() -> None:
    """Valida creación de Etiqueta, normalización de slug y color de paleta fija (#1)."""
    etiqueta = Etiqueta.crear("  Café & Niños!  ", id=3)
    assert etiqueta.id == 3
    assert etiqueta.nombre_visible == "Café & Niños!"
    assert etiqueta.slug == "cafe-ninos"
    assert etiqueta.color in PALETA_COLORES_ETIQUETAS

    etiqueta_color = Etiqueta.crear("Mercado", color="#059669")
    assert etiqueta_color.id is None
    assert etiqueta_color.slug == "mercado"
    assert etiqueta_color.color == "#059669"

    with pytest.raises(ValidacionDominioError) as exc_nombre:
        Etiqueta.crear("   ")
    assert exc_nombre.value.campo == "nombre_visible"

    with pytest.raises(ValidacionDominioError) as exc_slug:
        Etiqueta.crear("!!!")
    assert exc_slug.value.campo == "slug"

    with pytest.raises(ValidacionDominioError) as exc_color:
        Etiqueta(id=1, slug="mercado", nombre_visible="Mercado", color="azul")
    assert exc_color.value.campo == "color"

    with pytest.raises(ValidacionDominioError) as exc_id:
        Etiqueta(id=0, slug="mercado", nombre_visible="Mercado", color="#2563EB")
    assert exc_id.value.campo == "id"


def test_usuario_creacion_valida_e_invariantes_1() -> None:
    """Valida creación e invariantes de dominio de Usuario (#1)."""
    usuario = Usuario(
        id=1,
        username="  Daniel ",
        nombre_visible="  Daniel Pérez  ",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$hash",
        activo=True,
    )
    assert usuario.id == 1
    assert usuario.username == "daniel"
    assert usuario.nombre_visible == "Daniel Pérez"
    assert usuario.activo is True

    usuario_sin_id = Usuario(
        username="lina",
        nombre_visible="Lina",
        password_hash="$argon2id$hash",
    )
    assert usuario_sin_id.id is None
    assert usuario_sin_id.activo is True

    with pytest.raises(ValidacionDominioError) as exc_user:
        Usuario(username=" ", nombre_visible="Daniel", password_hash="hash")
    assert exc_user.value.campo == "username"

    with pytest.raises(ValidacionDominioError) as exc_hash:
        Usuario(username="daniel", nombre_visible="Daniel", password_hash="   ")
    assert exc_hash.value.campo == "password_hash"

    with pytest.raises(ValidacionDominioError) as exc_activo:
        Usuario(
            username="daniel",
            nombre_visible="Daniel",
            password_hash="hash",
            activo="si",
        )
    assert exc_activo.value.campo == "activo"

    with pytest.raises(ValidacionDominioError) as exc_id:
        Usuario(id=0, username="daniel", nombre_visible="Daniel", password_hash="hash")
    assert exc_id.value.campo == "id"

    with pytest.raises(ValidacionDominioError) as exc_nombre:
        Usuario(username="daniel", nombre_visible="   ", password_hash="hash")
    assert exc_nombre.value.campo == "nombre_visible"


def test_plantilla_rapida_creacion_valida_e_invariantes_1() -> None:
    """Valida invariantes de PlantillaRapida (nombre, monto, catálogos, etiquetas) (#1)."""
    plantilla = PlantillaRapida(
        id=2,
        nombre="  Café de oficina  ",
        monto_sugerido_cop=8_000,
        categoria=Categoria.ALIMENTACION,
        etiquetas=("Oficina", "Café"),
        beneficiario=Beneficiario.DANIEL,
        metodo_pago=MetodoPago.EFECTIVO,
        es_hormiga=True,
    )
    assert plantilla.id == 2
    assert plantilla.nombre == "Café de oficina"
    assert plantilla.monto_sugerido_cop == 8_000
    assert plantilla.etiquetas == ("oficina", "cafe")
    assert plantilla.es_hormiga is True

    plantilla_sin_monto = PlantillaRapida(
        nombre="Mercado",
        monto_sugerido_cop=None,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        metodo_pago=MetodoPago.DEBITO,
    )
    assert plantilla_sin_monto.id is None
    assert plantilla_sin_monto.monto_sugerido_cop is None
    assert plantilla_sin_monto.etiquetas == ()
    assert plantilla_sin_monto.es_hormiga is False

    casos_invalidos: list[tuple[dict[str, object], str]] = [
        ({"nombre": "   "}, "nombre"),
        ({"monto_sugerido_cop": 0}, "monto_sugerido_cop"),
        ({"monto_sugerido_cop": True}, "monto_sugerido_cop"),
        ({"monto_sugerido_cop": 100_000_001}, "monto_sugerido_cop"),
        ({"categoria": "Invalida"}, "categoria"),
        ({"beneficiario": "OtroInvalido"}, "beneficiario"),
        ({"metodo_pago": "Trueque"}, "metodo_pago"),
        ({"etiquetas": tuple(f"t{i}" for i in range(11))}, "etiquetas"),
        ({"es_hormiga": 1}, "es_hormiga"),
        ({"id": 0}, "id"),
    ]
    base_plantilla: dict[str, object] = {
        "nombre": "Café",
        "monto_sugerido_cop": 5_000,
        "categoria": Categoria.ALIMENTACION,
        "etiquetas": ("cafe",),
        "beneficiario": Beneficiario.DANIEL,
        "metodo_pago": MetodoPago.EFECTIVO,
        "es_hormiga": False,
    }
    for override, campo_esperado in casos_invalidos:
        with pytest.raises(ValidacionDominioError) as exc_info:
            PlantillaRapida(**{**base_plantilla, **override})
        assert exc_info.value.campo == campo_esperado


def test_gasto_y_plantilla_soportan_es_fijo_validado_booleano_20() -> None:
    """Valida es_fijo booleano estricto y default False en Gasto y PlantillaRapida (#20)."""
    gasto_default = Gasto(
        fecha=date(2026, 12, 7),
        descripcion="Café",
        monto_cop=8_000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
    )
    assert gasto_default.es_fijo is False

    gasto_fijo = Gasto(
        fecha=date(2026, 12, 7),
        descripcion="Arriendo",
        monto_cop=1_800_000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.TRANSFERENCIA,
        es_fijo=True,
    )
    assert gasto_fijo.es_fijo is True

    plantilla_default = PlantillaRapida(
        nombre="Café",
        monto_sugerido_cop=8_000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        metodo_pago=MetodoPago.EFECTIVO,
    )
    assert plantilla_default.es_fijo is False

    plantilla_fija = PlantillaRapida(
        nombre="Arriendo",
        monto_sugerido_cop=1_800_000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        metodo_pago=MetodoPago.TRANSFERENCIA,
        es_fijo=True,
    )
    assert plantilla_fija.es_fijo is True

    for valor_invalido in ("si", 1, None):
        with pytest.raises(ValidacionDominioError) as exc_gasto:
            Gasto(
                fecha=date(2026, 12, 7),
                descripcion="Arriendo",
                monto_cop=100_000,
                categoria=Categoria.HOGAR,
                beneficiario=Beneficiario.HOGAR,
                pagado_por=Pagador.COMPARTIDO,
                metodo_pago=MetodoPago.TRANSFERENCIA,
                es_fijo=valor_invalido,  # type: ignore[arg-type]
            )
        assert exc_gasto.value.campo == "es_fijo"

        with pytest.raises(ValidacionDominioError) as exc_plantilla:
            PlantillaRapida(
                nombre="Arriendo",
                monto_sugerido_cop=100_000,
                categoria=Categoria.HOGAR,
                beneficiario=Beneficiario.HOGAR,
                metodo_pago=MetodoPago.TRANSFERENCIA,
                es_fijo=valor_invalido,  # type: ignore[arg-type]
            )
        assert exc_plantilla.value.campo == "es_fijo"
