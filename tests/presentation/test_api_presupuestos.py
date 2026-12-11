"""Pruebas HTTP de integración para la API REST /api/presupuestos (#24)."""

import io
import json
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from finanzas_pwa.domain import Usuario
from finanzas_pwa.infrastructure import (
    Argon2PasswordHasher,
    SqliteUsuarioRepository,
    inicializar_base_datos,
)
from finanzas_pwa.main import crear_app_desde_entorno

SECRET_KEY_VALIDA = "clave-secreta-super-segura-de-al-menos-32-caracteres"

CLAVES_ESTADO_PRESUPUESTO = {
    "id",
    "nombre",
    "etiqueta",
    "etiqueta_nombre_visible",
    "monto_cop",
    "desde",
    "hasta",
    "gastado_cop",
    "restante_cop",
    "porcentaje_consumido",
    "dias_totales",
    "dias_transcurridos",
    "dias_restantes",
    "porcentaje_tiempo",
    "proyeccion_cierre_cop",
    "fase",
    "semaforo",
    "conteo_gastos",
}


class RelojFijoUtc:
    """Reloj UTC determinista para controlar America/Bogota en pruebas HTTP."""

    def __init__(self, instante: datetime) -> None:
        self.actual = instante

    def __call__(self) -> datetime:
        return self.actual


def _crear_usuario_daniel(ruta_db: Path) -> int:
    """Inicializa la BD SQLite y registra al usuario daniel con hash Argon2id real."""
    inicializar_base_datos(ruta_db)
    hasher = Argon2PasswordHasher()
    repo = SqliteUsuarioRepository(ruta_db)
    daniel = repo.crear(
        Usuario(
            username="daniel",
            nombre_visible="Daniel",
            password_hash=hasher.hashear("clave-daniel-2026"),
            activo=True,
        )
    )
    assert daniel.id is not None
    return daniel.id


def _autenticar(client: TestClient) -> None:
    """Inicia sesión con el usuario daniel verificando HTTP 200."""
    resp = client.post(
        "/api/auth/login",
        json={"username": "daniel", "password": "clave-daniel-2026"},
    )
    assert resp.status_code == 200


def _leer_eventos_json(buffer: io.StringIO) -> list[dict[str, object]]:
    """Parsea las líneas JSON Lines emitidas por el logger estructurado."""
    return [json.loads(linea) for linea in buffer.getvalue().splitlines() if linea.strip()]


def _verificar_error_unico(
    cuerpo: dict[str, object],
    *,
    error_esperado: str,
    campo_esperado: str | None = None,
) -> None:
    """Comprueba el formato JSON único {'error', 'detalle', 'campo'} en español."""
    assert set(cuerpo.keys()) == {"error", "detalle", "campo"}
    assert cuerpo["error"] == error_esperado
    assert isinstance(cuerpo["detalle"], str) and cuerpo["detalle"].strip()
    if campo_esperado is not None:
        assert cuerpo["campo"] == campo_esperado


def test_api_presupuestos_requiere_sesion_401_en_todas_las_rutas_24(tmp_path: Path) -> None:
    """Todas las rutas de /api/presupuestos exigen cookie de sesión válida (401) (#24)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuario_daniel(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 10, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    payload_valido = {
        "nombre": "Mercado dic",
        "etiqueta": "Mercado",
        "monto_cop": 700000,
        "desde": "2026-12-01",
        "hasta": "2026-12-31",
    }

    with TestClient(app) as client:
        for resp in (
            client.get("/api/presupuestos"),
            client.post("/api/presupuestos", json=payload_valido),
            client.put("/api/presupuestos/1", json=payload_valido),
            client.delete("/api/presupuestos/1"),
            client.post("/api/presupuestos/1/repetir"),
        ):
            assert resp.status_code == 401
            _verificar_error_unico(resp.json(), error_esperado="no_autenticado")


def test_api_presupuestos_crud_completo_y_reflejo_en_tiempo_real_de_gastos_24(
    tmp_path: Path,
) -> None:
    """CRUD completo de /api/presupuestos con EstadoPresupuestoResponse y eventos JSON (#24)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuario_daniel(ruta_db)
    # 2026-12-10 en America/Bogota (UTC-5)
    reloj = RelojFijoUtc(datetime(2026, 12, 10, 15, 0, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client:
        _autenticar(client)

        # Crear etiqueta visible "Mercado Hogar" para verificar etiqueta_nombre_visible
        resp_etiq = client.post("/api/etiquetas", json={"nombre_visible": "Mercado Hogar"})
        assert resp_etiq.status_code == 201

        # 1. Crear presupuesto (201)
        resp_crear = client.post(
            "/api/presupuestos",
            json={
                "nombre": "  Mercado 5-20 dic  ",
                "etiqueta": "Mercado Hogar",
                "monto_cop": 700000,
                "desde": "2026-12-05",
                "hasta": "2026-12-20",
            },
        )
        assert resp_crear.status_code == 201
        creado = resp_crear.json()
        assert set(creado.keys()) == CLAVES_ESTADO_PRESUPUESTO
        presupuesto_id = creado["id"]
        assert creado["nombre"] == "Mercado 5-20 dic"
        assert creado["etiqueta"] == "mercado-hogar"
        assert creado["etiqueta_nombre_visible"] == "Mercado Hogar"
        assert creado["monto_cop"] == 700000
        assert creado["desde"] == "2026-12-05"
        assert creado["hasta"] == "2026-12-20"
        assert creado["gastado_cop"] == 0
        assert creado["restante_cop"] == 700000
        assert creado["porcentaje_consumido"] == 0.0
        assert creado["dias_totales"] == 16
        assert creado["dias_transcurridos"] == 6
        assert creado["dias_restantes"] == 10
        assert creado["porcentaje_tiempo"] == 37.5
        assert creado["proyeccion_cierre_cop"] == 0
        assert creado["fase"] == "en_curso"
        assert creado["semaforo"] == "ok"
        assert creado["conteo_gastos"] == 0

        # 2. Registrar gasto coincidente y verificar reflejo inmediato
        resp_gasto = client.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-10",
                "descripcion": "Compra frutas y verduras",
                "monto_cop": 350000,
                "categoria": "Alimentación",
                "etiquetas": ["mercado-hogar", "aseo"],
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Débito",
                "es_hormiga": False,
            },
        )
        assert resp_gasto.status_code == 201
        gasto_id = resp_gasto.json()["id"]

        resp_lista = client.get("/api/presupuestos")
        assert resp_lista.status_code == 200
        lista = resp_lista.json()
        assert len(lista) == 1
        assert lista[0]["gastado_cop"] == 350000
        assert lista[0]["restante_cop"] == 350000
        assert lista[0]["porcentaje_consumido"] == 50.0
        assert lista[0]["semaforo"] == "en_riesgo"
        assert lista[0]["conteo_gastos"] == 1

        # 3. Editar gasto (supera presupuesto) -> semaforo excedido al instante
        resp_edit_gasto = client.put(
            f"/api/gastos/{gasto_id}",
            json={
                "fecha": "2026-12-10",
                "descripcion": "Compra grande mercado",
                "monto_cop": 750000,
                "categoria": "Alimentación",
                "etiquetas": ["mercado-hogar"],
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Débito",
                "es_hormiga": False,
            },
        )
        assert resp_edit_gasto.status_code == 200
        lista_excedido = client.get("/api/presupuestos").json()
        assert lista_excedido[0]["gastado_cop"] == 750000
        assert lista_excedido[0]["restante_cop"] == -50000
        assert lista_excedido[0]["semaforo"] == "excedido"

        # 4. Editar presupuesto vía PUT aumentando el tope -> vuelve a ok/en_riesgo
        resp_put = client.put(
            f"/api/presupuestos/{presupuesto_id}",
            json={
                "nombre": "Mercado 5-20 dic ampliado",
                "etiqueta": "mercado-hogar",
                "monto_cop": 2500000,
                "desde": "2026-12-05",
                "hasta": "2026-12-20",
            },
        )
        assert resp_put.status_code == 200
        editado = resp_put.json()
        assert editado["nombre"] == "Mercado 5-20 dic ampliado"
        assert editado["monto_cop"] == 2500000
        assert editado["gastado_cop"] == 750000
        assert editado["restante_cop"] == 1750000
        assert editado["semaforo"] == "ok"

        # 5. Eliminar presupuesto vía DELETE -> 204 y el gasto sigue intacto
        resp_del = client.delete(f"/api/presupuestos/{presupuesto_id}")
        assert resp_del.status_code == 204
        assert resp_del.content == b""

        assert client.get("/api/presupuestos?estado=todos").json() == []
        resp_gasto_vivo = client.get(f"/api/gastos/{gasto_id}")
        assert resp_gasto_vivo.status_code == 200
        assert resp_gasto_vivo.json()["monto_cop"] == 750000

        # 6. Eliminar gasto y verificar que no afecta nada
        assert client.delete(f"/api/gastos/{gasto_id}").status_code == 204

    eventos = [ev["evento"] for ev in _leer_eventos_json(buffer_logs)]
    assert "presupuesto_creado" in eventos
    assert "presupuesto_editado" in eventos
    assert "presupuesto_eliminado" in eventos


def test_api_presupuestos_filtros_get_y_repetir_periodo_24(tmp_path: Path) -> None:
    """GET /api/presupuestos filtra estado/etiqueta/en_fecha y POST /repetir crea periodo (#24)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuario_daniel(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 10, 15, 0, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client:
        _autenticar(client)

        # Presupuesto cerrado (noviembre 2026)
        resp_cerrado = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Mercado nov",
                "etiqueta": "mercado",
                "monto_cop": 600000,
                "desde": "2026-11-01",
                "hasta": "2026-11-30",
            },
        )
        assert resp_cerrado.status_code == 201
        assert resp_cerrado.json()["fase"] == "cerrado"
        assert resp_cerrado.json()["proyeccion_cierre_cop"] is None

        # Presupuesto en curso (diciembre 2026)
        resp_en_curso = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Mercado dic",
                "etiqueta": "mercado",
                "monto_cop": 700000,
                "desde": "2026-12-01",
                "hasta": "2026-12-31",
            },
        )
        assert resp_en_curso.status_code == 201
        id_en_curso = resp_en_curso.json()["id"]

        # Presupuesto programado (enero 2027, otra etiqueta)
        resp_programado = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Gasolina ene",
                "etiqueta": "gasolina",
                "monto_cop": 300000,
                "desde": "2027-01-01",
                "hasta": "2027-01-31",
            },
        )
        assert resp_programado.status_code == 201
        assert resp_programado.json()["fase"] == "programado"
        assert resp_programado.json()["proyeccion_cierre_cop"] is None

        # Default estado=vigentes excluye cerrado
        vigentes = client.get("/api/presupuestos").json()
        assert [item["nombre"] for item in vigentes] == ["Mercado dic", "Gasolina ene"]

        # estado=todos incluye cerrado al final
        todos = client.get("/api/presupuestos", params={"estado": "todos"}).json()
        assert [item["nombre"] for item in todos] == [
            "Mercado dic",
            "Gasolina ene",
            "Mercado nov",
        ]

        # Filtro por etiqueta
        solo_mercado = client.get(
            "/api/presupuestos",
            params={"estado": "todos", "etiqueta": "Mercado"},
        ).json()
        assert [item["nombre"] for item in solo_mercado] == ["Mercado dic", "Mercado nov"]

        # Filtro por en_fecha
        en_nov = client.get(
            "/api/presupuestos",
            params={"estado": "todos", "en_fecha": "2026-11-15"},
        ).json()
        assert [item["nombre"] for item in en_nov] == ["Mercado nov"]

        # POST /repetir con body vacío (sin body ni Content-Type) -> 201 mes siguiente (enero 2027)
        resp_rep_vacio = client.post(f"/api/presupuestos/{id_en_curso}/repetir")
        assert resp_rep_vacio.status_code == 201
        rep_vacio = resp_rep_vacio.json()
        assert set(rep_vacio.keys()) == CLAVES_ESTADO_PRESUPUESTO
        assert rep_vacio["nombre"] == "Mercado dic"
        assert rep_vacio["etiqueta"] == "mercado"
        assert rep_vacio["monto_cop"] == 700000
        assert rep_vacio["desde"] == "2027-01-01"
        assert rep_vacio["hasta"] == "2027-01-31"
        assert rep_vacio["fase"] == "programado"

        # POST /repetir con body {} -> 201
        resp_rep_dict_vacio = client.post(f"/api/presupuestos/{id_en_curso}/repetir", json={})
        assert resp_rep_dict_vacio.status_code == 201
        assert resp_rep_dict_vacio.json()["desde"] == "2027-01-01"

        # POST /repetir con ajustes opcionales -> 201
        resp_rep_ajustes = client.post(
            f"/api/presupuestos/{id_en_curso}/repetir",
            json={
                "nombre": "Mercado ene ajustado",
                "monto_cop": 850000,
                "desde": "2027-01-05",
                "hasta": "2027-01-20",
            },
        )
        assert resp_rep_ajustes.status_code == 201
        rep_ajustes = resp_rep_ajustes.json()
        assert rep_ajustes["nombre"] == "Mercado ene ajustado"
        assert rep_ajustes["monto_cop"] == 850000
        assert rep_ajustes["desde"] == "2027-01-05"
        assert rep_ajustes["hasta"] == "2027-01-20"

    eventos = [ev["evento"] for ev in _leer_eventos_json(buffer_logs)]
    assert "presupuesto_repetido" in eventos


def test_api_presupuestos_errores_422_404_y_409_eliminar_etiqueta_24(tmp_path: Path) -> None:
    """Errores 422, 404 y 409 al borrar etiqueta en uso respetan {error, detalle, campo} (#24)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuario_daniel(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 10, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client:
        _autenticar(client)

        # 422 por monto bool
        resp_bool = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Mercado",
                "etiqueta": "mercado",
                "monto_cop": True,
                "desde": "2026-12-01",
                "hasta": "2026-12-31",
            },
        )
        assert resp_bool.status_code == 422
        _verificar_error_unico(
            resp_bool.json(),
            error_esperado="error_validacion",
            campo_esperado="monto_cop",
        )

        # 422 por monto fuera de rango
        resp_cero = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Mercado",
                "etiqueta": "mercado",
                "monto_cop": 0,
                "desde": "2026-12-01",
                "hasta": "2026-12-31",
            },
        )
        assert resp_cero.status_code == 422
        _verificar_error_unico(
            resp_cero.json(),
            error_esperado="error_validacion",
            campo_esperado="monto_cop",
        )

        # 422 por hasta < desde
        resp_rango_inv = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Mercado",
                "etiqueta": "mercado",
                "monto_cop": 500000,
                "desde": "2026-12-20",
                "hasta": "2026-12-05",
            },
        )
        assert resp_rango_inv.status_code == 422
        _verificar_error_unico(
            resp_rango_inv.json(),
            error_esperado="error_validacion",
            campo_esperado="hasta",
        )

        # 422 por rango > 366 días
        resp_largo = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Muy largo",
                "etiqueta": "mercado",
                "monto_cop": 500000,
                "desde": "2026-01-01",
                "hasta": "2027-01-02",
            },
        )
        assert resp_largo.status_code == 422
        _verificar_error_unico(
            resp_largo.json(),
            error_esperado="error_validacion",
            campo_esperado="hasta",
        )

        # 422 por campo extra prohibido
        resp_extra = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Mercado",
                "etiqueta": "mercado",
                "monto_cop": 500000,
                "desde": "2026-12-01",
                "hasta": "2026-12-31",
                "inexistente": 123,
            },
        )
        assert resp_extra.status_code == 422
        _verificar_error_unico(
            resp_extra.json(),
            error_esperado="error_validacion",
            campo_esperado="inexistente",
        )

        # 422 por query param estado inválido
        resp_estado_inv = client.get("/api/presupuestos", params={"estado": "invalido"})
        assert resp_estado_inv.status_code == 422
        _verificar_error_unico(
            resp_estado_inv.json(),
            error_esperado="error_validacion",
            campo_esperado="estado",
        )

        # 404 por presupuesto inexistente en PUT, DELETE y POST /repetir
        payload_ok = {
            "nombre": "Mercado",
            "etiqueta": "mercado",
            "monto_cop": 500000,
            "desde": "2026-12-01",
            "hasta": "2026-12-31",
        }
        for resp_404 in (
            client.put("/api/presupuestos/999", json=payload_ok),
            client.delete("/api/presupuestos/999"),
            client.post("/api/presupuestos/999/repetir"),
        ):
            assert resp_404.status_code == 404
            _verificar_error_unico(
                resp_404.json(),
                error_esperado="no_encontrado",
                campo_esperado="id",
            )

        # 409 al intentar eliminar etiqueta usada en un presupuesto vía DELETE /api/etiquetas/{id}
        resp_etiq = client.post("/api/etiquetas", json={"nombre_visible": "Vacaciones"})
        assert resp_etiq.status_code == 201
        etiqueta_id = resp_etiq.json()["id"]

        resp_pres = client.post(
            "/api/presupuestos",
            json={
                "nombre": "Ahorro vacaciones",
                "etiqueta": "Vacaciones",
                "monto_cop": 1500000,
                "desde": "2026-12-01",
                "hasta": "2026-12-31",
            },
        )
        assert resp_pres.status_code == 201

        resp_409 = client.delete(f"/api/etiquetas/{etiqueta_id}")
        assert resp_409.status_code == 409
        _verificar_error_unico(resp_409.json(), error_esperado="conflicto")
        assert "presupuestos" in resp_409.json()["detalle"].lower()
