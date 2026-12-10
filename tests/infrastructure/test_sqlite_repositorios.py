"""Pruebas de integración sobre SQLite (tmp_path) para los 4 repositorios (#3)."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from finanzas_pwa.application import (
    EtiquetaRepositoryPort,
    FiltroGastos,
    GastoRepositoryPort,
    PlantillaRepositoryPort,
    UsuarioRepositoryPort,
)
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    ConflictoError,
    Etiqueta,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    PlantillaRapida,
    Usuario,
    ValidacionDominioError,
)
from finanzas_pwa.infrastructure import (
    SqliteEtiquetaRepository,
    SqliteGastoRepository,
    SqlitePlantillaRepository,
    SqliteUsuarioRepository,
    abrir_conexion,
    inicializar_base_datos,
)


def _preparar_entorno(
    tmp_path: Path,
) -> tuple[
    Path,
    SqliteUsuarioRepository,
    SqliteEtiquetaRepository,
    SqliteGastoRepository,
    SqlitePlantillaRepository,
    Usuario,
    Usuario,
]:
    ruta_db = tmp_path / "finanzas.db"
    inicializar_base_datos(ruta_db, cargar_semilla=True)

    reloj_base = datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC)
    contador = [0]

    def reloj_incremental() -> datetime:
        instante = reloj_base + timedelta(seconds=contador[0])
        contador[0] += 1
        return instante

    repo_usuarios = SqliteUsuarioRepository(ruta_db)
    repo_etiquetas = SqliteEtiquetaRepository(ruta_db)
    repo_gastos = SqliteGastoRepository(ruta_db, reloj_utc=reloj_incremental)
    repo_plantillas = SqlitePlantillaRepository(ruta_db)

    daniel = repo_usuarios.crear(
        Usuario(username="daniel", nombre_visible="Daniel", password_hash="$argon2id$hash_daniel")
    )
    lina = repo_usuarios.crear(
        Usuario(username="lina", nombre_visible="Lina", password_hash="$argon2id$hash_lina")
    )
    return ruta_db, repo_usuarios, repo_etiquetas, repo_gastos, repo_plantillas, daniel, lina


def test_repositorios_implementan_puertos_protocol_3(tmp_path: Path) -> None:
    """Verifica compatibilidad estructural de los 4 repositorios con sus puertos (#3)."""
    _db, repo_u, repo_e, repo_g, repo_p, _d, _l = _preparar_entorno(tmp_path)
    puerto_u: UsuarioRepositoryPort = repo_u
    puerto_e: EtiquetaRepositoryPort = repo_e
    puerto_g: GastoRepositoryPort = repo_g
    puerto_p: PlantillaRepositoryPort = repo_p
    assert puerto_u is repo_u
    assert puerto_e is repo_e
    assert puerto_g is repo_g
    assert puerto_p is repo_p


def test_sqlite_gasto_repository_transaccion_atomica_y_rollback_ante_error_3(
    tmp_path: Path,
) -> None:
    """Verifica alta atómica de gasto+etiquetas y ROLLBACK total si falla gasto_etiquetas (#3)."""
    ruta_db, _ru, _re, repo_gastos, _rp, daniel, _lina = _preparar_entorno(tmp_path)

    gasto_ok = Gasto(
        fecha=date(2026, 12, 7),
        descripcion="Café en la oficina",
        monto_cop=12000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        etiquetas=("oficina", "cafe"),
        es_hormiga=True,
        notas="Con pandebono",
        creado_por_id=daniel.id,
        actualizado_por_id=daniel.id,
    )
    guardado = repo_gastos.crear(gasto_ok)
    assert guardado.id is not None
    assert guardado.etiquetas == ("cafe", "oficina")
    assert guardado.created_at is not None
    assert guardado.updated_at is not None

    recuperado = repo_gastos.obtener_por_id(guardado.id)
    assert recuperado == guardado
    assert repo_gastos.obtener_por_id(9999) is None

    # Intento de crear gasto con etiqueta inexistente: debe hacer ROLLBACK sin dejar fila en gastos
    gasto_invalido = Gasto(
        fecha=date(2026, 12, 7),
        descripcion="Gasto que debe revertirse",
        monto_cop=25000,
        categoria=Categoria.OTROS,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.DEBITO,
        etiquetas=("oficina", "no-existe"),
        creado_por_id=daniel.id,
        actualizado_por_id=daniel.id,
    )
    with pytest.raises(NoEncontradoError):
        repo_gastos.crear(gasto_invalido)

    # Error SQLite directo al insertar en gasto_etiquetas: también revierte el INSERT de gastos
    conn = abrir_conexion(ruta_db)
    try:
        conn.execute(
            """
            CREATE TRIGGER trg_fallo_vinculo
            BEFORE INSERT ON gasto_etiquetas
            BEGIN
                SELECT RAISE(ABORT, 'fallo simulado en gasto_etiquetas');
            END;
            """
        )
    finally:
        conn.close()

    with pytest.raises(Exception, match="fallo simulado"):
        repo_gastos.crear(
            Gasto(
                fecha=date(2026, 12, 7),
                descripcion="Gasto con fallo en trigger",
                monto_cop=18000,
                categoria=Categoria.ALIMENTACION,
                beneficiario=Beneficiario.DANIEL,
                pagado_por=Pagador.COMPARTIDO,
                metodo_pago=MetodoPago.EFECTIVO,
                etiquetas=("oficina",),
                creado_por_id=daniel.id,
                actualizado_por_id=daniel.id,
            )
        )

    conn = abrir_conexion(ruta_db)
    try:
        conn.execute("DROP TRIGGER trg_fallo_vinculo;")
        total_gastos = conn.execute("SELECT COUNT(*) FROM gastos").fetchone()[0]
        total_vinculos = conn.execute("SELECT COUNT(*) FROM gasto_etiquetas").fetchone()[0]
        assert total_gastos == 1
        assert total_vinculos == 2
    finally:
        conn.close()

    # Rollback en actualizar si falla la vinculación de etiquetas: preserva estado anterior
    with pytest.raises(NoEncontradoError):
        repo_gastos.actualizar(
            Gasto(
                id=guardado.id,
                fecha=guardado.fecha,
                descripcion="Cambio que debe revertirse",
                monto_cop=99999,
                categoria=guardado.categoria,
                beneficiario=guardado.beneficiario,
                pagado_por=guardado.pagado_por,
                metodo_pago=guardado.metodo_pago,
                etiquetas=("inexistente",),
                es_hormiga=False,
                creado_por_id=guardado.creado_por_id,
                actualizado_por_id=daniel.id,
            )
        )
    tras_rollback = repo_gastos.obtener_por_id(guardado.id)
    assert tras_rollback == guardado


def test_sqlite_gasto_repository_edicion_filtros_ultimo_metodo_y_cascada_3(
    tmp_path: Path,
) -> None:
    """Verifica edición, filtros combinables, último metodo_pago y borrado con cascada (#3)."""
    ruta_db, _ru, _re, repo_gastos, _rp, daniel, lina = _preparar_entorno(tmp_path)
    assert daniel.id is not None and lina.id is not None
    assert repo_gastos.obtener_ultimo_metodo_pago(daniel.id) is None

    g1 = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 11, 15),
            descripcion="Mercado quincenal",
            monto_cop=350000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
            es_hormiga=False,
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    g2 = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 5),
            descripcion="Domicilio almuerzo",
            monto_cop=42000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.CREDITO,
            etiquetas=("oficina", "domicilio", "almuerzo"),
            es_hormiga=True,
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    g3 = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 6),
            descripcion="Pediatra Liam",
            monto_cop=180000,
            categoria=Categoria.SALUD,
            beneficiario=Beneficiario.LIAM,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            etiquetas=("medicina",),
            es_hormiga=False,
            creado_por_id=lina.id,
            actualizado_por_id=lina.id,
        )
    )

    assert repo_gastos.obtener_ultimo_metodo_pago(daniel.id) is MetodoPago.CREDITO
    assert repo_gastos.obtener_ultimo_metodo_pago(lina.id) is MetodoPago.TRANSFERENCIA

    # Filtros individuales, combinados y sin coincidencias
    assert len(repo_gastos.listar()) == 3
    assert repo_gastos.listar(FiltroGastos(etiqueta="servicios")) == ()
    por_rango = repo_gastos.listar(FiltroGastos(desde=date(2026, 12, 1), hasta=date(2026, 12, 31)))
    assert [g.id for g in por_rango] == [g3.id, g2.id]

    por_etiqueta = repo_gastos.listar(FiltroGastos(etiqueta="Oficina"))
    assert [g.id for g in por_etiqueta] == [g2.id]

    combinado = repo_gastos.listar(
        FiltroGastos(
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.CREDITO,
            es_hormiga=True,
        )
    )
    assert [g.id for g in combinado] == [g2.id]

    # Edición compartida: Lina edita gasto de Daniel y cambia etiquetas
    editado = repo_gastos.actualizar(
        Gasto(
            id=g2.id,
            fecha=g2.fecha,
            descripcion="Domicilio almuerzo oficina",
            monto_cop=45000,
            categoria=g2.categoria,
            beneficiario=g2.beneficiario,
            pagado_por=g2.pagado_por,
            metodo_pago=g2.metodo_pago,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
            notas="Actualizado por Lina",
            creado_por_id=g2.creado_por_id,
            actualizado_por_id=lina.id,
        )
    )
    assert editado.descripcion == "Domicilio almuerzo oficina"
    assert editado.etiquetas == ("cafe", "oficina")
    assert editado.creado_por_id == daniel.id
    assert editado.actualizado_por_id == lina.id

    # Errores de actualización
    with pytest.raises(ValidacionDominioError):
        repo_gastos.actualizar(
            Gasto(
                fecha=date(2026, 12, 7),
                descripcion="Sin ID",
                monto_cop=5000,
                categoria=Categoria.OTROS,
                beneficiario=Beneficiario.OTRO,
                pagado_por=Pagador.COMPARTIDO,
                metodo_pago=MetodoPago.EFECTIVO,
            )
        )
    with pytest.raises(NoEncontradoError):
        repo_gastos.actualizar(
            Gasto(
                id=9999,
                fecha=date(2026, 12, 7),
                descripcion="Inexistente",
                monto_cop=5000,
                categoria=Categoria.OTROS,
                beneficiario=Beneficiario.OTRO,
                pagado_por=Pagador.COMPARTIDO,
                metodo_pago=MetodoPago.EFECTIVO,
            )
        )

    # Eliminación física con cascada en gasto_etiquetas
    assert g2.id is not None
    repo_gastos.eliminar(g2.id)
    assert repo_gastos.obtener_por_id(g2.id) is None

    conn = abrir_conexion(ruta_db)
    try:
        vinculos_g2 = conn.execute(
            "SELECT COUNT(*) FROM gasto_etiquetas WHERE gasto_id = ?", (g2.id,)
        ).fetchone()[0]
        assert vinculos_g2 == 0
    finally:
        conn.close()

    with pytest.raises(NoEncontradoError):
        repo_gastos.eliminar(g2.id)

    assert g1.id is not None


def test_sqlite_etiqueta_repository_crud_conflictos_y_proteccion_uso_3(tmp_path: Path) -> None:
    """Verifica CRUD, resolución idempotente y ConflictoError por slug o uso activo (#3)."""
    _db, _ru, repo_etiquetas, repo_gastos, repo_plantillas, daniel, _lina = _preparar_entorno(
        tmp_path
    )

    # Alta normal y conflicto por duplicado
    nueva = repo_etiquetas.crear(Etiqueta.crear("Mascotas"))
    assert nueva.id is not None
    assert nueva.slug == "mascotas"
    assert repo_etiquetas.obtener_por_id(nueva.id) == nueva
    assert repo_etiquetas.obtener_por_slug("Mascotas") == nueva
    assert repo_etiquetas.obtener_por_slug("inexistente") is None
    assert repo_etiquetas.obtener_por_id(9999) is None

    with pytest.raises(ConflictoError):
        repo_etiquetas.crear(Etiqueta.crear("mascotas"))

    # Resolución idempotente por slug
    reutilizada = repo_etiquetas.obtener_o_crear(Etiqueta.crear("MASCOTAS", color="#000000"))
    assert reutilizada.id == nueva.id
    assert reutilizada.color == nueva.color

    creada_auto = repo_etiquetas.obtener_o_crear(Etiqueta.crear("Gimnasio"))
    assert creada_auto.id is not None
    assert creada_auto.slug == "gimnasio"

    # Renombrar sin colisión y con colisión
    renombrada = repo_etiquetas.actualizar(
        Etiqueta(id=nueva.id, slug="veterinaria", nombre_visible="Veterinaria", color="#DC2626")
    )
    assert renombrada.slug == "veterinaria"

    with pytest.raises(ConflictoError):
        repo_etiquetas.actualizar(
            Etiqueta(id=nueva.id, slug="oficina", nombre_visible="Oficina", color="#DC2626")
        )

    with pytest.raises(ValidacionDominioError):
        repo_etiquetas.actualizar(Etiqueta.crear("Sin id"))

    with pytest.raises(NoEncontradoError):
        repo_etiquetas.actualizar(
            Etiqueta(id=9999, slug="fantasma", nombre_visible="Fantasma", color="#DC2626")
        )

    # Etiqueta usada en un gasto -> ConflictoError al eliminar
    repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 7),
            descripcion="Vacuna",
            monto_cop=80000,
            categoria=Categoria.OTROS,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("veterinaria",),
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    with pytest.raises(ConflictoError):
        repo_etiquetas.eliminar(nueva.id)

    # Etiqueta usada en una plantilla -> ConflictoError al eliminar
    repo_plantillas.crear(
        PlantillaRapida(
            nombre="Mensualidad gym",
            monto_sugerido_cop=90000,
            categoria=Categoria.CUIDADO_PERSONAL,
            beneficiario=Beneficiario.DANIEL,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("gimnasio",),
        )
    )
    with pytest.raises(ConflictoError):
        repo_etiquetas.eliminar(creada_auto.id)

    # Etiqueta libre -> eliminación exitosa
    libre = repo_etiquetas.crear(Etiqueta.crear("Temporal"))
    assert libre.id is not None
    repo_etiquetas.eliminar(libre.id)
    assert repo_etiquetas.obtener_por_id(libre.id) is None

    with pytest.raises(NoEncontradoError):
        repo_etiquetas.eliminar(libre.id)

    assert len(repo_etiquetas.listar()) >= 10


def test_sqlite_usuario_y_plantilla_repositories_crud_completo_3(tmp_path: Path) -> None:
    """Verifica CRUD transaccional de SqliteUsuarioRepository y SqlitePlantillaRepository (#3)."""
    ruta_db, repo_usuarios, _re, _rg, repo_plantillas, daniel, _lina = _preparar_entorno(tmp_path)
    assert daniel.id is not None

    # Usuarios
    assert repo_usuarios.obtener_por_id(daniel.id) == daniel
    assert repo_usuarios.obtener_por_username("  DANIEL ") == daniel
    assert repo_usuarios.obtener_por_id(9999) is None
    assert repo_usuarios.obtener_por_username("nadie") is None
    assert len(repo_usuarios.listar()) == 2

    with pytest.raises(ConflictoError):
        repo_usuarios.crear(
            Usuario(username="daniel", nombre_visible="Otro Daniel", password_hash="$argon2id$dup")
        )

    actualizado = repo_usuarios.actualizar_password_hash(daniel.id, "$argon2id$nuevo_hash")
    assert actualizado.password_hash == "$argon2id$nuevo_hash"

    with pytest.raises(NoEncontradoError):
        repo_usuarios.actualizar_password_hash(9999, "$argon2id$no_existe")

    # Plantillas rápidas (listado inicialmente vacío)
    assert repo_plantillas.listar() == ()
    creada = repo_plantillas.crear(
        PlantillaRapida(
            nombre="Café mañana",
            monto_sugerido_cop=8000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
        )
    )
    assert creada.id is not None
    assert creada.etiquetas == ("cafe", "oficina")
    assert repo_plantillas.obtener_por_id(creada.id) == creada
    assert repo_plantillas.obtener_por_id(9999) is None
    assert repo_plantillas.listar() == (creada,)

    # Rollback si plantilla referencia etiqueta inexistente
    with pytest.raises(NoEncontradoError):
        repo_plantillas.crear(
            PlantillaRapida(
                nombre="Plantilla rota",
                monto_sugerido_cop=None,
                categoria=Categoria.OTROS,
                beneficiario=Beneficiario.OTRO,
                metodo_pago=MetodoPago.EFECTIVO,
                etiquetas=("no-existe",),
            )
        )
    assert len(repo_plantillas.listar()) == 1

    # Actualizar plantilla
    editada = repo_plantillas.actualizar(
        PlantillaRapida(
            id=creada.id,
            nombre="Café tarde",
            monto_sugerido_cop=10000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.LINA,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("cafe",),
            es_hormiga=True,
        )
    )
    assert editada.nombre == "Café tarde"
    assert editada.etiquetas == ("cafe",)

    with pytest.raises(ValidacionDominioError):
        repo_plantillas.actualizar(
            PlantillaRapida(
                nombre="Sin id",
                monto_sugerido_cop=None,
                categoria=Categoria.OTROS,
                beneficiario=Beneficiario.OTRO,
                metodo_pago=MetodoPago.EFECTIVO,
            )
        )
    with pytest.raises(NoEncontradoError):
        repo_plantillas.actualizar(
            PlantillaRapida(
                id=9999,
                nombre="Fantasma",
                monto_sugerido_cop=None,
                categoria=Categoria.OTROS,
                beneficiario=Beneficiario.OTRO,
                metodo_pago=MetodoPago.EFECTIVO,
            )
        )

    # Eliminar plantilla (y verificar cascada en plantilla_etiquetas)
    repo_plantillas.eliminar(creada.id)
    assert repo_plantillas.obtener_por_id(creada.id) is None

    conn = abrir_conexion(ruta_db)
    try:
        vinculos = conn.execute(
            "SELECT COUNT(*) FROM plantilla_etiquetas WHERE plantilla_id = ?", (creada.id,)
        ).fetchone()[0]
        assert vinculos == 0
    finally:
        conn.close()

    with pytest.raises(NoEncontradoError):
        repo_plantillas.eliminar(creada.id)


def test_sqlite_repositorios_gastos_y_plantillas_es_fijo_20(tmp_path: Path) -> None:
    """Persiste, actualiza y filtra es_fijo en repositorios de gastos y plantillas (#20)."""
    _db, _ru, _re, repo_gastos, repo_plantillas, daniel, _lina = _preparar_entorno(tmp_path)

    g_fijo = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 1),
            descripcion="Arriendo",
            monto_cop=1_800_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=True,
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    g_var = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 2),
            descripcion="Mercado",
            monto_cop=250_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            es_fijo=False,
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    assert g_fijo.id is not None and g_var.id is not None
    assert repo_gastos.obtener_por_id(g_fijo.id) == g_fijo
    assert repo_gastos.obtener_por_id(g_var.id) == g_var

    assert [g.id for g in repo_gastos.listar(FiltroGastos(es_fijo=True))] == [g_fijo.id]
    assert [g.id for g in repo_gastos.listar(FiltroGastos(es_fijo=False))] == [g_var.id]

    editado = repo_gastos.actualizar(
        Gasto(
            id=g_var.id,
            fecha=g_var.fecha,
            descripcion="Mercado fijo",
            monto_cop=300_000,
            categoria=g_var.categoria,
            beneficiario=g_var.beneficiario,
            pagado_por=g_var.pagado_por,
            metodo_pago=g_var.metodo_pago,
            es_fijo=True,
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    assert editado.es_fijo is True
    assert len(repo_gastos.listar(FiltroGastos(es_fijo=True))) == 2

    pl = repo_plantillas.crear(
        PlantillaRapida(
            nombre="Internet hogar",
            monto_sugerido_cop=120_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=True,
        )
    )
    assert pl.id is not None
    assert pl.es_fijo is True
    assert repo_plantillas.obtener_por_id(pl.id) == pl
    assert repo_plantillas.listar() == (pl,)

    pl_upd = repo_plantillas.actualizar(
        PlantillaRapida(
            id=pl.id,
            nombre="Internet hogar",
            monto_sugerido_cop=120_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=False,
        )
    )
    assert pl_upd.es_fijo is False
