"""Pruebas unitarias en memoria de RegistrarGasto (#5)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from finanzas_pwa.application import DatosGasto, FiltroGastos, RegistrarGasto
from finanzas_pwa.domain import (
    PALETA_COLORES_ETIQUETAS,
    Beneficiario,
    Categoria,
    Etiqueta,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    Usuario,
    ValidacionDominioError,
)
from tests.application.dobles import (
    InMemoryEtiquetaRepository,
    InMemoryGastoRepository,
    InMemoryUsuarioRepository,
    RelojControlado,
)


def _crear_entorno() -> tuple[
    RegistrarGasto,
    InMemoryGastoRepository,
    InMemoryEtiquetaRepository,
    RelojControlado,
]:
    etiqueta_repo = InMemoryEtiquetaRepository((Etiqueta.crear("Oficina", color="#2563EB"),))
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    # 2026-12-07 15:00 UTC == 2026-12-07 10:00 America/Bogota
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    servicio = RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj)
    return servicio, gasto_repo, etiqueta_repo, reloj


def test_registrar_gasto_crea_resuelve_etiquetas_y_registra_auditoria_5() -> None:
    """Valida dominio, normaliza/reutiliza etiquetas, crea nuevas con paleta y audita (#5)."""
    servicio, _, etiqueta_repo, reloj = _crear_entorno()

    datos = DatosGasto(
        fecha=date(2026, 12, 8),  # +1 día permitido respecto a America/Bogota 2026-12-07
        descripcion="  Café en oficina  ",
        monto_cop=15_000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.CREDITO,
        etiquetas=("Oficina", "Café & Niños", "oficina"),
        es_hormiga=True,
        notas="  Con pan  ",
    )

    creado = servicio.crear(datos, usuario_id=1)

    assert creado.id == 1
    assert creado.descripcion == "Café en oficina"
    assert creado.notas == "Con pan"
    assert creado.etiquetas == ("cafe-ninos", "oficina")
    assert creado.creado_por_id == 1
    assert creado.actualizado_por_id == 1
    assert creado.created_at == reloj()
    assert creado.updated_at == reloj()

    # Etiqueta existente se reutilizó sin duplicar; la nueva se creó con color de paleta fija.
    etiquetas = {item.slug: item for item in etiqueta_repo.listar()}
    assert set(etiquetas) == {"oficina", "cafe-ninos"}
    assert etiquetas["oficina"].color == "#2563EB"
    assert etiquetas["cafe-ninos"].nombre_visible == "Café & Niños"
    assert etiquetas["cafe-ninos"].color in PALETA_COLORES_ETIQUETAS


def test_registrar_gasto_invalido_no_crea_etiquetas_huerfanas_5() -> None:
    """Rechaza gasto inválido por fecha > +1 día en Bogotá sin persistir etiquetas nuevas (#5)."""
    servicio, gasto_repo, etiqueta_repo, _ = _crear_entorno()

    datos_invalidos = DatosGasto(
        fecha=date(2026, 12, 9),  # +2 días en America/Bogota -> inválido
        descripcion="Compra futura",
        monto_cop=50_000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.DEBITO,
        etiquetas=("nueva-huerfana",),
    )

    with pytest.raises(ValidacionDominioError) as exc_info:
        servicio.crear(datos_invalidos, usuario_id=1)

    assert exc_info.value.campo == "fecha"
    assert etiqueta_repo.obtener_por_slug("nueva-huerfana") is None
    assert gasto_repo.listar() == ()


def test_registrar_gasto_visibilidad_edicion_y_eliminacion_compartida_daniel_y_lina_5() -> None:
    """Daniel crea, Lina visualiza y edita (actualizado_por_id=2) y Daniel elimina (#5)."""
    servicio, _, etiqueta_repo, reloj = _crear_entorno()

    gasto = servicio.crear(
        DatosGasto(
            fecha=date(2026, 12, 7),
            descripcion="Mercado semanal",
            monto_cop=180_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
        ),
        usuario_id=1,  # Daniel
    )
    assert gasto.id is not None

    # Lina consulta y visualiza todos los gastos sin restricción entre usuarios.
    assert servicio.obtener(gasto.id).creado_por_id == 1
    assert len(servicio.listar()) == 1

    # Lina edita 2 horas después preservando creado_por_id=1 y actualizando actualizado_por_id=2.
    reloj.avanzar(timedelta(hours=2))
    editado = servicio.editar(
        gasto.id,
        DatosGasto(
            fecha=date(2026, 12, 7),
            descripcion="Mercado semanal ajustado",
            monto_cop=195_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.FAMILIA,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            etiquetas=("mercado", "Despensa"),
            es_hormiga=False,
            notas="Incluye frutas",
        ),
        usuario_id=2,  # Lina
    )

    assert editado.creado_por_id == 1
    assert editado.actualizado_por_id == 2
    assert editado.created_at == gasto.created_at
    assert editado.updated_at == reloj()
    assert editado.monto_cop == 195_000
    assert etiqueta_repo.obtener_por_slug("despensa") is not None

    # Daniel elimina físicamente el gasto.
    servicio.eliminar(gasto.id)
    assert servicio.listar() == ()
    with pytest.raises(NoEncontradoError):
        servicio.obtener(gasto.id)


def test_registrar_gasto_listar_con_filtros_combinados_y_mes_5() -> None:
    """Soporta filtros combinables y parámetro mes YYYY-MM rechazando rangos inválidos (#5)."""
    servicio, _, _, _ = _crear_entorno()

    servicio.crear(
        DatosGasto(
            fecha=date(2026, 11, 20),
            descripcion="Almuerzo nov",
            monto_cop=25_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("Oficina",),
            es_hormiga=True,
        ),
        usuario_id=1,
    )
    servicio.crear(
        DatosGasto(
            fecha=date(2026, 12, 5),
            descripcion="Café dic",
            monto_cop=12_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.LINA,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.CREDITO,
            etiquetas=("Oficina", "Café"),
            es_hormiga=True,
        ),
        usuario_id=2,
    )

    en_noviembre = servicio.listar(mes="2026-11")
    assert [g.descripcion for g in en_noviembre] == ["Almuerzo nov"]

    filtrados = servicio.listar(
        FiltroGastos(etiqueta="Café", es_hormiga=True, pagado_por=Pagador.COMPARTIDO),
        mes="2026-12",
    )
    assert [g.descripcion for g in filtrados] == ["Café dic"]

    with pytest.raises(ValidacionDominioError) as exc_mix:
        servicio.listar(FiltroGastos(desde=date(2026, 12, 1)), mes="2026-12")
    assert exc_mix.value.campo == "mes"

    with pytest.raises(ValidacionDominioError) as exc_rango:
        servicio.listar(FiltroGastos(desde=date(2026, 12, 10), hasta=date(2026, 12, 1)))
    assert exc_rango.value.campo == "desde"


def test_registrar_gasto_defaults_formulario_efectivo_y_ultimo_metodo_usado_5() -> None:
    """Retorna Compartido, es_hormiga=False y último método usado o Efectivo sin historial (#5)."""
    servicio, _, _, reloj = _crear_entorno()

    # Lina sin historial previo -> Efectivo por defecto.
    defaults_lina_inicial = servicio.obtener_defaults_formulario(usuario_id=2)
    assert defaults_lina_inicial.fecha == date(2026, 12, 7)
    assert defaults_lina_inicial.pagado_por is Pagador.COMPARTIDO
    assert defaults_lina_inicial.metodo_pago is MetodoPago.EFECTIVO
    assert defaults_lina_inicial.es_hormiga is False

    # Lina registra primero en Débito y luego en Crédito -> debe devolver Crédito.
    servicio.crear(
        DatosGasto(
            fecha=date(2026, 12, 6),
            descripcion="Farmacia",
            monto_cop=40_000,
            categoria=Categoria.SALUD,
            beneficiario=Beneficiario.LIAM,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
        ),
        usuario_id=2,
    )
    reloj.avanzar(timedelta(minutes=5))
    servicio.crear(
        DatosGasto(
            fecha=date(2026, 12, 7),
            descripcion="Transporte",
            monto_cop=18_000,
            categoria=Categoria.TRANSPORTE,
            beneficiario=Beneficiario.LINA,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.CREDITO,
        ),
        usuario_id=2,
    )

    defaults_lina = servicio.obtener_defaults_formulario(usuario_id=2)
    assert defaults_lina.pagado_por is Pagador.COMPARTIDO
    assert defaults_lina.metodo_pago is MetodoPago.CREDITO
    assert defaults_lina.es_hormiga is False

    # Daniel sigue sin historial propio -> Efectivo.
    defaults_daniel = servicio.obtener_defaults_formulario(usuario_id=1)
    assert defaults_daniel.metodo_pago is MetodoPago.EFECTIVO


def test_registrar_gasto_errores_no_encontrado_en_editar_y_eliminar_5() -> None:
    """Lanza NoEncontradoError al editar o eliminar un gasto inexistente (#5)."""
    servicio, _, _, _ = _crear_entorno()
    datos = DatosGasto(
        fecha=date(2026, 12, 7),
        descripcion="Inexistente",
        monto_cop=10_000,
        categoria=Categoria.OTROS,
        beneficiario=Beneficiario.OTRO,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
    )

    with pytest.raises(NoEncontradoError):
        servicio.editar(999, datos, usuario_id=1)

    with pytest.raises(NoEncontradoError):
        servicio.eliminar(999)


def test_registrar_gasto_soporta_y_filtra_es_fijo_20() -> None:
    """RegistrarGasto persiste, edita y filtra es_fijo validando booleano estricto (#20)."""
    servicio, _, _, _ = _crear_entorno()

    fijo = servicio.crear(
        DatosGasto(
            fecha=date(2026, 12, 7),
            descripcion="Arriendo",
            monto_cop=1_800_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=True,
        ),
        usuario_id=1,
    )
    variable = servicio.crear(
        DatosGasto(
            fecha=date(2026, 12, 7),
            descripcion="Café",
            monto_cop=10_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            es_fijo=False,
        ),
        usuario_id=1,
    )
    assert fijo.es_fijo is True
    assert variable.es_fijo is False

    solo_fijos = servicio.listar(FiltroGastos(es_fijo=True))
    assert [g.id for g in solo_fijos] == [fijo.id]

    solo_variables = servicio.listar(FiltroGastos(es_fijo=False))
    assert [g.id for g in solo_variables] == [variable.id]

    assert variable.id is not None
    actualizado = servicio.editar(
        variable.id,
        DatosGasto(
            fecha=variable.fecha,
            descripcion="Suscripción café",
            monto_cop=50_000,
            categoria=variable.categoria,
            beneficiario=variable.beneficiario,
            pagado_por=variable.pagado_por,
            metodo_pago=variable.metodo_pago,
            es_fijo=True,
        ),
        usuario_id=2,
    )
    assert actualizado.es_fijo is True

    with pytest.raises(ValidacionDominioError) as exc_fijo:
        servicio.listar(FiltroGastos(es_fijo="si"))  # type: ignore[arg-type]
    assert exc_fijo.value.campo == "es_fijo"


def test_registrar_gasto_obtener_nombres_usuarios_21() -> None:
    """Retorna diccionario id->nombre_visible con usuario_repo o {} si no se inyecta (#21)."""
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    usuario_repo = InMemoryUsuarioRepository(
        (
            Usuario(
                username="daniel",
                nombre_visible="Daniel",
                password_hash="hash-1",
                activo=True,
            ),
            Usuario(
                username="lina",
                nombre_visible="Lina",
                password_hash="hash-2",
                activo=True,
            ),
        )
    )

    servicio_con_repo = RegistrarGasto(
        gasto_repo,
        etiqueta_repo,
        usuario_repo=usuario_repo,
    )
    assert servicio_con_repo.obtener_nombres_usuarios() == {1: "Daniel", 2: "Lina"}

    servicio_sin_repo = RegistrarGasto(gasto_repo, etiqueta_repo)
    assert servicio_sin_repo.obtener_nombres_usuarios() == {}
