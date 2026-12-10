"""Pruebas unitarias en memoria de GestionarEtiquetas y GestionarPlantillas (#5)."""

from datetime import UTC, date, datetime

import pytest

from finanzas_pwa.application import (
    DatosGasto,
    DatosPlantilla,
    GestionarEtiquetas,
    GestionarPlantillas,
    RegistrarGasto,
)
from finanzas_pwa.domain import (
    PALETA_COLORES_ETIQUETAS,
    Beneficiario,
    Categoria,
    ConflictoError,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    ValidacionDominioError,
)
from tests.application.dobles import (
    InMemoryEtiquetaRepository,
    InMemoryGastoRepository,
    InMemoryPlantillaRepository,
    RelojControlado,
)


def _crear_entorno() -> tuple[
    GestionarEtiquetas,
    GestionarPlantillas,
    RegistrarGasto,
    InMemoryEtiquetaRepository,
]:
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    plantilla_repo = InMemoryPlantillaRepository(etiqueta_repo)
    etiqueta_repo.configurar_verificador_en_uso(
        lambda slug: gasto_repo.usa_etiqueta(slug) or plantilla_repo.usa_etiqueta(slug)
    )
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    return (
        GestionarEtiquetas(etiqueta_repo),
        GestionarPlantillas(plantilla_repo, etiqueta_repo),
        RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj),
        etiqueta_repo,
    )


def test_gestionar_etiquetas_obtener_o_crear_idempotente_y_listar_5() -> None:
    """Crea etiquetas con color de paleta fija y reutiliza slugs existentes sin duplicar (#5)."""
    servicio, _, _, _ = _crear_entorno()

    primera = servicio.obtener_o_crear("  Café Especial ")
    segunda = servicio.obtener_o_crear("cafe-especial", color="#111111")

    assert primera.id is not None
    assert primera.slug == "cafe-especial"
    assert primera.color in PALETA_COLORES_ETIQUETAS
    assert segunda == primera
    assert servicio.obtener(primera.id) == primera
    assert servicio.listar() == (primera,)


def test_gestionar_etiquetas_renombrar_cambiar_color_y_colision_slug_5() -> None:
    """Renombra/cambia color, rechaza colisión con ConflictoError y valida errores (#5)."""
    servicio, _, _, _ = _crear_entorno()

    oficina = servicio.obtener_o_crear("Oficina")
    mercado = servicio.obtener_o_crear("Mercado")
    assert oficina.id is not None and mercado.id is not None

    # Cambiar solo color conserva slug y nombre visible.
    con_color = servicio.actualizar(oficina.id, color="#059669")
    assert con_color.slug == "oficina"
    assert con_color.color == "#059669"

    # Renombrar a un slug libre actualiza slug y nombre visible.
    renombrada = servicio.actualizar(oficina.id, nombre_visible="Trabajo Remoto")
    assert renombrada.slug == "trabajo-remoto"
    assert renombrada.nombre_visible == "Trabajo Remoto"
    assert renombrada.color == "#059669"

    # Renombrar al mismo slug (cambio solo de mayúsculas/tildes) es válido.
    mismo_slug = servicio.actualizar(mercado.id, nombre_visible="MERCADO")
    assert mismo_slug.slug == "mercado"
    assert mismo_slug.nombre_visible == "MERCADO"

    # Colisión con otro slug existente lanza ConflictoError.
    with pytest.raises(ConflictoError) as exc_colision:
        servicio.actualizar(mercado.id, nombre_visible="Trabajo Remoto")
    assert exc_colision.value.campo == "slug"

    # Sin campos para actualizar lanza ValidacionDominioError.
    with pytest.raises(ValidacionDominioError):
        servicio.actualizar(mercado.id)

    # Etiqueta inexistente lanza NoEncontradoError.
    with pytest.raises(NoEncontradoError):
        servicio.obtener(999)
    with pytest.raises(NoEncontradoError):
        servicio.actualizar(999, color="#123456")


def test_gestionar_etiquetas_eliminar_bloquea_en_uso_por_gasto_o_plantilla_5() -> None:
    """Impide eliminar etiquetas en uso por gastos o plantillas lanzando ConflictoError (#5)."""
    gestion_etiquetas, gestion_plantillas, registrar_gasto, _ = _crear_entorno()

    libre = gestion_etiquetas.obtener_o_crear("Libre")
    en_gasto = gestion_etiquetas.obtener_o_crear("Oficina")
    en_plantilla = gestion_etiquetas.obtener_o_crear("Café")
    assert libre.id is not None and en_gasto.id is not None and en_plantilla.id is not None

    registrar_gasto.crear(
        DatosGasto(
            fecha=date(2026, 12, 7),
            descripcion="Almuerzo oficina",
            monto_cop=22_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina",),
        ),
        usuario_id=1,
    )
    gestion_plantillas.crear(
        DatosPlantilla(
            nombre="Café diario",
            monto_sugerido_cop=8_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("cafe",),
            es_hormiga=True,
        )
    )

    with pytest.raises(ConflictoError):
        gestion_etiquetas.eliminar(en_gasto.id)

    with pytest.raises(ConflictoError):
        gestion_etiquetas.eliminar(en_plantilla.id)

    with pytest.raises(NoEncontradoError):
        gestion_etiquetas.eliminar(999)

    gestion_etiquetas.eliminar(libre.id)
    assert [item.slug for item in gestion_etiquetas.listar()] == ["cafe", "oficina"]


def test_gestionar_plantillas_crud_compartido_validacion_y_slugs_5() -> None:
    """Ejecuta CRUD completo de plantillas rápidas validando dominio y slugs idempotentes (#5)."""
    _, gestion_plantillas, _, etiqueta_repo = _crear_entorno()

    creada = gestion_plantillas.crear(
        DatosPlantilla(
            nombre="  Café de oficina  ",
            monto_sugerido_cop=9_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("Oficina", "Café", "oficina"),
            es_hormiga=True,
        )
    )
    assert creada.id == 1
    assert creada.nombre == "Café de oficina"
    assert creada.etiquetas == ("cafe", "oficina")
    assert {item.slug for item in etiqueta_repo.listar()} == {"cafe", "oficina"}
    assert gestion_plantillas.obtener(1) == creada
    assert gestion_plantillas.listar() == (creada,)

    actualizada = gestion_plantillas.actualizar(
        1,
        DatosPlantilla(
            nombre="Café grande",
            monto_sugerido_cop=None,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.LINA,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("Café", "Tarde"),
            es_hormiga=True,
        ),
    )
    assert actualizada.monto_sugerido_cop is None
    assert actualizada.etiquetas == ("cafe", "tarde")
    assert etiqueta_repo.obtener_por_slug("tarde") is not None

    # Violación de dominio no deja etiquetas huérfanas.
    with pytest.raises(ValidacionDominioError) as exc_monto:
        gestion_plantillas.crear(
            DatosPlantilla(
                nombre="Inválida",
                monto_sugerido_cop=0,
                categoria=Categoria.HOGAR,
                beneficiario=Beneficiario.HOGAR,
                metodo_pago=MetodoPago.EFECTIVO,
                etiquetas=("no-debe-crearse",),
            )
        )
    assert exc_monto.value.campo == "monto_sugerido_cop"
    assert etiqueta_repo.obtener_por_slug("no-debe-crearse") is None

    gestion_plantillas.eliminar(1)
    assert gestion_plantillas.listar() == ()

    with pytest.raises(NoEncontradoError):
        gestion_plantillas.obtener(1)
    with pytest.raises(NoEncontradoError):
        gestion_plantillas.actualizar(
            1,
            DatosPlantilla(
                nombre="Fantasma",
                monto_sugerido_cop=5_000,
                categoria=Categoria.OTROS,
                beneficiario=Beneficiario.OTRO,
                metodo_pago=MetodoPago.EFECTIVO,
            ),
        )
    with pytest.raises(NoEncontradoError):
        gestion_plantillas.eliminar(1)


def test_gestionar_plantillas_es_fijo_20() -> None:
    """GestionarPlantillas crea y actualiza plantillas rápidas con es_fijo (#20)."""
    _, gestion_plantillas, _, _ = _crear_entorno()

    creada = gestion_plantillas.crear(
        DatosPlantilla(
            nombre="Arriendo mensual",
            monto_sugerido_cop=1_800_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=True,
        )
    )
    assert creada.id == 1
    assert creada.es_fijo is True

    actualizada = gestion_plantillas.actualizar(
        1,
        DatosPlantilla(
            nombre="Arriendo mensual",
            monto_sugerido_cop=1_850_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=False,
        ),
    )
    assert actualizada.es_fijo is False
