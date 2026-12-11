"""Pruebas unitarias en memoria para el caso de uso GestionarPresupuestos (#23)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from finanzas_pwa.application import (
    DatosPresupuesto,
    DatosRepeticionPresupuesto,
    FiltroEstadoPresupuesto,
    GestionarPresupuestos,
)
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    Etiqueta,
    FasePresupuesto,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    SemaforoPresupuesto,
    ValidacionDominioError,
    calcular_estado_presupuesto,
)
from tests.application.dobles import (
    InMemoryEtiquetaRepository,
    InMemoryGastoRepository,
    InMemoryPresupuestoRepository,
    RelojControlado,
)


def _crear_entorno(
    instante_utc: datetime | None = None,
) -> tuple[
    GestionarPresupuestos,
    InMemoryPresupuestoRepository,
    InMemoryGastoRepository,
    InMemoryEtiquetaRepository,
    RelojControlado,
]:
    reloj = RelojControlado(instante_utc or datetime(2026, 12, 10, 15, 0, tzinfo=UTC))
    etiqueta_repo = InMemoryEtiquetaRepository(
        iniciales=(
            Etiqueta.crear("Mercado"),
            Etiqueta.crear("Café"),
            Etiqueta.crear("Transporte"),
        )
    )
    gasto_repo = InMemoryGastoRepository(etiqueta_repo=etiqueta_repo)
    presupuesto_repo = InMemoryPresupuestoRepository(etiqueta_repo=etiqueta_repo)
    servicio = GestionarPresupuestos(
        presupuesto_repo=presupuesto_repo,
        gasto_repo=gasto_repo,
        etiqueta_repo=etiqueta_repo,
        reloj_utc=reloj,
    )
    return servicio, presupuesto_repo, gasto_repo, etiqueta_repo, reloj


def test_gestionar_presupuestos_crear_editar_y_eliminar_sin_tocar_gastos_23() -> None:
    """Crea, edita (resolviendo etiquetas) y elimina sin afectar los gastos asociados (#23)."""
    servicio, _p_repo, gasto_repo, etiqueta_repo, reloj = _crear_entorno()

    creado = servicio.crear(
        DatosPresupuesto(
            nombre="  Mercado Hogar  ",
            etiqueta="Mercado Hogar",
            monto_cop=700_000,
            desde=date(2026, 12, 5),
            hasta=date(2026, 12, 20),
        )
    )
    assert creado.id is not None
    assert creado.nombre == "Mercado Hogar"
    assert creado.etiqueta == "mercado-hogar"
    assert creado.created_at == reloj()
    assert creado.updated_at == reloj()
    etiqueta_creada = etiqueta_repo.obtener_por_slug("mercado-hogar")
    assert etiqueta_creada is not None
    assert etiqueta_creada.nombre_visible == "Mercado Hogar"

    assert servicio.obtener(creado.id) == creado
    estado = servicio.obtener_estado(creado.id)
    assert estado.presupuesto == creado
    assert estado.gastado_cop == 0

    gasto = gasto_repo.crear(
        Gasto(
            fecha=date(2026, 12, 10),
            descripcion="Compra semanal",
            monto_cop=180_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado-hogar",),
        )
    )
    assert gasto.id is not None

    reloj.avanzar(timedelta(minutes=15))
    editado = servicio.editar(
        creado.id,
        DatosPresupuesto(
            nombre="Mercado y Aseo",
            etiqueta="Aseo Casa",
            monto_cop=850_000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        ),
    )
    assert editado.id == creado.id
    assert editado.nombre == "Mercado y Aseo"
    assert editado.etiqueta == "aseo-casa"
    assert editado.monto_cop == 850_000
    assert editado.created_at == creado.created_at
    assert editado.updated_at == reloj()
    assert etiqueta_repo.obtener_por_slug("aseo-casa") is not None

    # Eliminar borra solo el presupuesto y deja intactos los gastos
    servicio.eliminar(creado.id)
    assert gasto_repo.obtener_por_id(gasto.id) == gasto

    with pytest.raises(NoEncontradoError):
        servicio.obtener(creado.id)
    with pytest.raises(NoEncontradoError):
        servicio.obtener_estado(creado.id)
    with pytest.raises(NoEncontradoError):
        servicio.editar(
            999,
            DatosPresupuesto(
                nombre="No existe",
                etiqueta="mercado",
                monto_cop=100_000,
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
            ),
        )
    with pytest.raises(NoEncontradoError):
        servicio.eliminar(creado.id)


def test_gestionar_presupuestos_consultar_estados_filtros_y_orden_determinista_23() -> None:
    """Evalúa estados con fecha_actual_bogota, filtra vigentes/etiqueta/en_fecha y ordena (#23)."""
    # 2026-12-11 02:00 UTC equivale a 2026-12-10 21:00 en America/Bogota
    servicio, _p_repo, gasto_repo, _e_repo, _reloj = _crear_entorno(
        datetime(2026, 12, 11, 2, 0, tzinfo=UTC)
    )
    hoy_bogota = date(2026, 12, 10)

    # Cerrados (orden esperado: hasta DESC)
    p_cerrado_antiguo = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado oct",
            etiqueta="mercado",
            monto_cop=600_000,
            desde=date(2026, 10, 1),
            hasta=date(2026, 10, 31),
        )
    )
    p_cerrado_reciente = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado nov",
            etiqueta="mercado",
            monto_cop=650_000,
            desde=date(2026, 11, 1),
            hasta=date(2026, 11, 30),
        )
    )

    # Programados (orden esperado: desde ASC)
    p_prog_tardio = servicio.crear(
        DatosPresupuesto(
            nombre="Café feb",
            etiqueta="cafe",
            monto_cop=120_000,
            desde=date(2027, 2, 1),
            hasta=date(2027, 2, 28),
        )
    )
    p_prog_proximo = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado ene",
            etiqueta="mercado",
            monto_cop=800_000,
            desde=date(2027, 1, 1),
            hasta=date(2027, 1, 31),
        )
    )

    # En curso (solapados sobre mercado; orden esperado: hasta ASC)
    p_curso_largo = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado diciembre",
            etiqueta="mercado",
            monto_cop=1_400_000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )
    )
    p_curso_corto = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado 5-20 dic",
            etiqueta="mercado",
            monto_cop=500_000,
            desde=date(2026, 12, 5),
            hasta=date(2026, 12, 20),
        )
    )

    # Gastos: uno dentro de ambos, uno solo dentro del mensual, uno de otra etiqueta
    g1 = gasto_repo.crear(
        Gasto(
            fecha=date(2026, 12, 8),
            descripcion="Supermercado + café",
            monto_cop=300_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado", "cafe"),
        )
    )
    g2 = gasto_repo.crear(
        Gasto(
            fecha=date(2026, 12, 2),
            descripcion="Frutas inicio mes",
            monto_cop=100_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("mercado",),
        )
    )
    gasto_repo.crear(
        Gasto(
            fecha=date(2026, 12, 9),
            descripcion="Uber",
            monto_cop=35_000,
            categoria=Categoria.TRANSPORTE,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.CREDITO,
            etiquetas=("transporte",),
        )
    )

    # Default estado="vigentes": solo en_curso y programado en orden determinista
    vigentes = servicio.consultar_estados()
    assert [e.presupuesto.id for e in vigentes] == [
        p_curso_corto.id,
        p_curso_largo.id,
        p_prog_proximo.id,
        p_prog_tardio.id,
    ]
    assert all(e.fase in (FasePresupuesto.EN_CURSO, FasePresupuesto.PROGRAMADO) for e in vigentes)

    # Verificar delegación exacta al dominio
    estado_corto = vigentes[0]
    esperado_corto = calcular_estado_presupuesto(
        p_curso_corto,
        (g1,),
        fecha_referencia=hoy_bogota,
    )
    assert estado_corto == esperado_corto
    assert estado_corto.gastado_cop == 300_000
    assert estado_corto.restante_cop == 200_000
    assert estado_corto.semaforo is SemaforoPresupuesto.EN_RIESGO

    estado_largo = vigentes[1]
    assert estado_largo == calcular_estado_presupuesto(
        p_curso_largo,
        (g1, g2),
        fecha_referencia=hoy_bogota,
    )
    assert estado_largo.gastado_cop == 400_000
    assert estado_largo.conteo_gastos == 2

    # estado="todos": en_curso (hasta ASC) -> programado (desde ASC) -> cerrado (hasta DESC)
    todos = servicio.consultar_estados(estado=FiltroEstadoPresupuesto.TODOS)
    assert [e.presupuesto.id for e in todos] == [
        p_curso_corto.id,
        p_curso_largo.id,
        p_prog_proximo.id,
        p_prog_tardio.id,
        p_cerrado_reciente.id,
        p_cerrado_antiguo.id,
    ]

    # Filtro por etiqueta (normalizado) y en_fecha
    solo_cafe = servicio.consultar_estados(estado="todos", etiqueta="Café")
    assert [e.presupuesto.id for e in solo_cafe] == [p_prog_tardio.id]

    en_10_dic = servicio.consultar_estados(estado="todos", en_fecha=date(2026, 12, 10))
    assert [e.presupuesto.id for e in en_10_dic] == [p_curso_corto.id, p_curso_largo.id]

    en_nov = servicio.consultar_estados(estado="todos", en_fecha=date(2026, 11, 15))
    assert [e.presupuesto.id for e in en_nov] == [p_cerrado_reciente.id]

    # Validaciones de filtros
    with pytest.raises(ValidacionDominioError) as exc_estado:
        servicio.consultar_estados(estado="invalido")
    assert exc_estado.value.campo == "estado"

    with pytest.raises(ValidacionDominioError) as exc_fecha:
        servicio.consultar_estados(
            en_fecha=datetime(2026, 12, 10, 12, 0, tzinfo=UTC)  # type: ignore[arg-type]
        )
    assert exc_fecha.value.campo == "en_fecha"


def test_gestionar_presupuestos_repetir_siguiente_periodo_y_sobrescrituras_23() -> None:
    """Repite presupuestos anual, mensual y quincenal con sobrescritura opcional (#23)."""
    servicio, _p_repo, _g_repo, _e_repo, _reloj = _crear_entorno()

    mensual = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado dic",
            etiqueta="mercado",
            monto_cop=700_000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )
    )
    assert mensual.id is not None

    # Repetición sin ajustes: conserva nombre, etiqueta y monto, avanza a ene 2027
    repetido_mensual = servicio.repetir_siguiente_periodo(mensual.id)
    assert repetido_mensual.id is not None and repetido_mensual.id != mensual.id
    assert repetido_mensual.nombre == "Mercado dic"
    assert repetido_mensual.etiqueta == "mercado"
    assert repetido_mensual.monto_cop == 700_000
    assert repetido_mensual.desde == date(2027, 1, 1)
    assert repetido_mensual.hasta == date(2027, 1, 31)

    # Repetición quincenal con sobrescrituras opcionales
    quincenal = servicio.crear(
        DatosPresupuesto(
            nombre="Mercado Q1",
            etiqueta="mercado",
            monto_cop=350_000,
            desde=date(2026, 12, 5),
            hasta=date(2026, 12, 20),
        )
    )
    assert quincenal.id is not None
    repetido_ajustado = servicio.repetir_siguiente_periodo(
        quincenal.id,
        DatosRepeticionPresupuesto(
            nombre="Mercado Q2",
            monto_cop=400_000,
            desde=date(2026, 12, 21),
            hasta=date(2027, 1, 4),
        ),
    )
    assert repetido_ajustado.nombre == "Mercado Q2"
    assert repetido_ajustado.etiqueta == "mercado"
    assert repetido_ajustado.monto_cop == 400_000
    assert repetido_ajustado.desde == date(2026, 12, 21)
    assert repetido_ajustado.hasta == date(2027, 1, 4)

    # Repetición anual
    anual = servicio.crear(
        DatosPresupuesto(
            nombre="Salud anual",
            etiqueta="salud",
            monto_cop=2_000_000,
            desde=date(2026, 1, 1),
            hasta=date(2026, 12, 31),
        )
    )
    assert anual.id is not None
    repetido_anual = servicio.repetir_siguiente_periodo(anual.id)
    assert repetido_anual.desde == date(2027, 1, 1)
    assert repetido_anual.hasta == date(2027, 12, 31)

    with pytest.raises(NoEncontradoError):
        servicio.repetir_siguiente_periodo(9999)
