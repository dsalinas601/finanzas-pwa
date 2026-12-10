"""Pruebas HTTP de integración para catalogos, gastos, etiquetas y plantillas (#9)."""

import contextlib
import io
import json
import sqlite3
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


class RelojFijoUtc:
    """Reloj UTC determinista para fijar America/Bogota en 2026-12-07."""

    def __init__(self, instante: datetime) -> None:
        self.actual = instante

    def __call__(self) -> datetime:
        return self.actual


def _crear_usuarios_hogar(ruta_db: Path) -> tuple[int, int]:
    """Inicializa la BD SQLite y registra a Daniel y Lina con hashes Argon2id reales."""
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
    lina = repo.crear(
        Usuario(
            username="lina",
            nombre_visible="Lina",
            password_hash=hasher.hashear("clave-lina-2026"),
            activo=True,
        )
    )
    assert daniel.id is not None and lina.id is not None
    return daniel.id, lina.id


def _autenticar(client: TestClient, username: str, password: str) -> None:
    """Inicia sesión sobre un TestClient independiente verificando HTTP 200."""
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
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
    """Comprueba el formato JSON único {"error", "detalle", "campo"} en español."""
    assert set(cuerpo.keys()) == {"error", "detalle", "campo"}
    assert cuerpo["error"] == error_esperado
    assert isinstance(cuerpo["detalle"], str) and cuerpo["detalle"].strip()
    if campo_esperado is not None:
        assert cuerpo["campo"] == campo_esperado


def test_catalogos_cerrados_y_defaults_por_usuario_9(tmp_path: Path) -> None:
    """GET /api/catalogos devuelve 4 catálogos cerrados y defaults dinámicos por usuario (#9)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        resp_unauth = client_daniel.get("/api/catalogos")
        assert resp_unauth.status_code == 401
        _verificar_error_unico(resp_unauth.json(), error_esperado="no_autenticado")

        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")

        resp_inicial = client_daniel.get("/api/catalogos")
        assert resp_inicial.status_code == 200
        cuerpo = resp_inicial.json()
        assert cuerpo["categorias"] == [
            "Alimentación",
            "Transporte",
            "Salud",
            "Hogar",
            "Oficina / Trabajo",
            "Obligaciones / Deudas",
            "Educación",
            "Ocio / Familia",
            "Cuidado Personal",
            "Otros",
        ]
        assert cuerpo["beneficiarios"] == [
            "Daniel",
            "Lina",
            "Hogar",
            "Familia",
            "Liam",
            "Negocio",
            "Otro",
        ]
        assert cuerpo["pagadores"] == ["Daniel", "Lina", "Compartido"]
        assert cuerpo["metodos_pago"] == ["Efectivo", "Débito", "Crédito", "Transferencia"]
        assert cuerpo["defaults"] == {
            "fecha": "2026-12-07",
            "pagado_por": "Compartido",
            "metodo_pago": "Efectivo",
            "es_hormiga": False,
        }

        resp_gasto = client_daniel.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Mercado semanal",
                "monto_cop": 185000,
                "categoria": "Alimentación",
                "etiquetas": ["Mercado"],
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Crédito",
                "es_hormiga": False,
            },
        )
        assert resp_gasto.status_code == 201

        resp_actualizado = client_daniel.get("/api/catalogos")
        assert resp_actualizado.status_code == 200
        assert resp_actualizado.json()["defaults"]["metodo_pago"] == "Crédito"

        # Lina aún no registra gastos propios -> mantiene Efectivo
        resp_lina = client_lina.get("/api/catalogos")
        assert resp_lina.status_code == 200
        assert resp_lina.json()["defaults"]["metodo_pago"] == "Efectivo"


def test_crud_compartido_gastos_filtros_cascada_y_eventos_json_9(tmp_path: Path) -> None:
    """CRUD compartido de gastos entre Daniel y Lina, filtros combinables, cascada y logs (#9)."""
    ruta_db = tmp_path / "finanzas.db"
    daniel_id, lina_id = _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 16, 30, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")

        resp_creado = client_daniel.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "  Café en oficina  ",
                "monto_cop": 12000,
                "categoria": "Alimentación",
                "etiquetas": ["Oficina", "Café"],
                "beneficiario": "Daniel",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_hormiga": True,
                "notas": "  Con pandebono  ",
            },
        )
        assert resp_creado.status_code == 201
        gasto_1 = resp_creado.json()
        gasto_id = gasto_1["id"]
        assert gasto_1["fecha"] == "2026-12-07"
        assert gasto_1["descripcion"] == "Café en oficina"
        assert gasto_1["monto_cop"] == 12000
        assert gasto_1["categoria"] == "Alimentación"
        assert gasto_1["etiquetas"] == ["cafe", "oficina"]
        assert gasto_1["beneficiario"] == "Daniel"
        assert gasto_1["pagado_por"] == "Compartido"
        assert gasto_1["metodo_pago"] == "Efectivo"
        assert gasto_1["es_hormiga"] is True
        assert gasto_1["notas"] == "Con pandebono"
        assert gasto_1["creado_por_id"] == daniel_id
        assert gasto_1["actualizado_por_id"] == daniel_id
        assert gasto_1["created_at"] is not None
        assert gasto_1["updated_at"] is not None

        # Segundo gasto en otro mes para probar filtros combinables
        resp_gasto_2 = client_lina.post(
            "/api/gastos",
            json={
                "fecha": "2026-11-15",
                "descripcion": "Pediatra Liam",
                "monto_cop": 150000,
                "categoria": "Salud",
                "etiquetas": ["Medicina"],
                "beneficiario": "Liam",
                "pagado_por": "Lina",
                "metodo_pago": "Transferencia",
                "es_hormiga": False,
            },
        )
        assert resp_gasto_2.status_code == 201
        gasto_2_id = resp_gasto_2.json()["id"]

        # Lina consulta listado completo (visibilidad compartida)
        resp_todos = client_lina.get("/api/gastos")
        assert resp_todos.status_code == 200
        assert [g["id"] for g in resp_todos.json()] == [gasto_id, gasto_2_id]

        # Filtros combinables por mes, etiqueta, categoría, beneficiario, pagador, método y hormiga
        resp_filtrado = client_lina.get(
            "/api/gastos",
            params={
                "mes": "2026-12",
                "etiqueta": "Oficina",
                "categoria": "Alimentación",
                "beneficiario": "Daniel",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_hormiga": "true",
            },
        )
        assert resp_filtrado.status_code == 200
        assert [g["id"] for g in resp_filtrado.json()] == [gasto_id]

        # Filtro por rango desde/hasta y es_hormiga=false
        resp_rango = client_daniel.get(
            "/api/gastos",
            params={
                "desde": "2026-11-01",
                "hasta": "2026-11-30",
                "es_hormiga": "false",
            },
        )
        assert resp_rango.status_code == 200
        assert [g["id"] for g in resp_rango.json()] == [gasto_2_id]

        # Consulta puntual GET /api/gastos/{id}
        resp_detalle = client_lina.get(f"/api/gastos/{gasto_id}")
        assert resp_detalle.status_code == 200
        assert resp_detalle.json()["id"] == gasto_id

        # Lina edita el gasto de Daniel: preserva creado_por_id y actualiza actualizado_por_id
        resp_editado = client_lina.put(
            f"/api/gastos/{gasto_id}",
            json={
                "fecha": "2026-12-08",
                "descripcion": "Café y almuerzo oficina",
                "monto_cop": 28000,
                "categoria": "Alimentación",
                "etiquetas": ["Oficina", "Almuerzo", "Nueva Tag"],
                "beneficiario": "Daniel",
                "pagado_por": "Daniel",
                "metodo_pago": "Débito",
                "es_hormiga": False,
                "notas": "Editado por Lina",
            },
        )
        assert resp_editado.status_code == 200
        editado = resp_editado.json()
        assert editado["id"] == gasto_id
        assert editado["monto_cop"] == 28000
        assert editado["etiquetas"] == ["almuerzo", "nueva-tag", "oficina"]
        assert editado["creado_por_id"] == daniel_id
        assert editado["actualizado_por_id"] == lina_id

        # Daniel elimina físicamente el gasto -> 204 y cascada en gasto_etiquetas
        resp_eliminado = client_daniel.delete(f"/api/gastos/{gasto_id}")
        assert resp_eliminado.status_code == 204
        assert resp_eliminado.content == b""

        with contextlib.closing(sqlite3.connect(ruta_db)) as conn:
            vinculos = conn.execute(
                "SELECT COUNT(*) FROM gasto_etiquetas WHERE gasto_id = ?",
                (gasto_id,),
            ).fetchone()[0]
            assert vinculos == 0

        # Consultar, editar o eliminar tras borrado -> 404 con formato JSON único
        resp_get_404 = client_lina.get(f"/api/gastos/{gasto_id}")
        assert resp_get_404.status_code == 404
        _verificar_error_unico(resp_get_404.json(), error_esperado="no_encontrado")

        resp_put_404 = client_lina.put(
            f"/api/gastos/{gasto_id}",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Inexistente",
                "monto_cop": 1000,
                "categoria": "Otros",
                "etiquetas": [],
                "beneficiario": "Otro",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_hormiga": False,
            },
        )
        assert resp_put_404.status_code == 404
        _verificar_error_unico(resp_put_404.json(), error_esperado="no_encontrado")

        resp_del_404 = client_daniel.delete(f"/api/gastos/{gasto_id}")
        assert resp_del_404.status_code == 404
        _verificar_error_unico(resp_del_404.json(), error_esperado="no_encontrado")

    eventos = _leer_eventos_json(buffer_logs)
    creados = [e for e in eventos if e["evento"] == "gasto_creado"]
    editados = [e for e in eventos if e["evento"] == "gasto_editado"]
    eliminados = [e for e in eventos if e["evento"] == "gasto_eliminado"]
    assert len(creados) == 2
    assert creados[0]["usuario_id"] == daniel_id
    assert creados[0]["gasto_id"] == gasto_id
    assert len(editados) == 1
    assert editados[0]["usuario_id"] == lina_id
    assert editados[0]["gasto_id"] == gasto_id
    assert len(eliminados) == 1
    assert eliminados[0]["usuario_id"] == daniel_id
    assert eliminados[0]["gasto_id"] == gasto_id


def test_gastos_validaciones_422_y_rechazo_bool_en_monto_9(tmp_path: Path) -> None:
    """Valida HTTP 422 en español para violaciones de dominio, catálogo y bool en monto (#9)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 14, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    payload_base: dict[str, object] = {
        "fecha": "2026-12-07",
        "descripcion": "Almuerzo",
        "monto_cop": 20000,
        "categoria": "Alimentación",
        "etiquetas": ["almuerzo"],
        "beneficiario": "Daniel",
        "pagado_por": "Compartido",
        "metodo_pago": "Efectivo",
        "es_hormiga": False,
    }

    with TestClient(app) as client:
        _autenticar(client, "daniel", "clave-daniel-2026")

        casos_422: list[tuple[dict[str, object], str]] = [
            ({**payload_base, "monto_cop": True}, "monto_cop"),
            ({**payload_base, "monto_cop": False}, "monto_cop"),
            ({**payload_base, "monto_cop": "20000"}, "monto_cop"),
            ({**payload_base, "monto_cop": 0}, "monto_cop"),
            ({**payload_base, "monto_cop": 100_000_001}, "monto_cop"),
            ({**payload_base, "categoria": "CategoriaInvalida"}, "categoria"),
            ({**payload_base, "beneficiario": "Desconocido"}, "beneficiario"),
            ({**payload_base, "pagado_por": "Nadie"}, "pagado_por"),
            ({**payload_base, "metodo_pago": "Cripto"}, "metodo_pago"),
            ({**payload_base, "fecha": "2026-12-09"}, "fecha"),
            ({**payload_base, "fecha": "2026-12-07T10:00:00Z"}, "fecha"),
            ({**payload_base, "fecha": "2026-02-30"}, "fecha"),
            ({**payload_base, "fecha": 123456}, "fecha"),
            ({**payload_base, "descripcion": "   "}, "descripcion"),
            ({**payload_base, "etiquetas": [f"tag-{i}" for i in range(11)]}, "etiquetas"),
            ({**payload_base, "etiquetas": ["!!!"]}, "etiquetas"),
            ({**payload_base, "notas": "x" * 501}, "notas"),
            ({**payload_base, "es_hormiga": "si"}, "es_hormiga"),
            ({**payload_base, "campo_desconocido": 1}, "campo_desconocido"),
        ]
        for payload, campo in casos_422:
            resp = client.post("/api/gastos", json=payload)
            assert resp.status_code == 422, f"Falló caso {campo}: {resp.text}"
            _verificar_error_unico(
                resp.json(),
                error_esperado="error_validacion",
                campo_esperado=campo,
            )

        # Filtros inválidos en GET /api/gastos
        resp_mes_y_desde = client.get(
            "/api/gastos",
            params={"mes": "2026-12", "desde": "2026-12-01"},
        )
        assert resp_mes_y_desde.status_code == 422
        _verificar_error_unico(
            resp_mes_y_desde.json(),
            error_esperado="error_validacion",
            campo_esperado="mes",
        )

        resp_rango_invertido = client.get(
            "/api/gastos",
            params={"desde": "2026-12-10", "hasta": "2026-12-01"},
        )
        assert resp_rango_invertido.status_code == 422
        _verificar_error_unico(
            resp_rango_invertido.json(),
            error_esperado="error_validacion",
            campo_esperado="desde",
        )

        resp_cat_invalida = client.get("/api/gastos", params={"categoria": "NoExiste"})
        assert resp_cat_invalida.status_code == 422
        _verificar_error_unico(
            resp_cat_invalida.json(),
            error_esperado="error_validacion",
            campo_esperado="categoria",
        )


def test_etiquetas_semilla_idempotencia_colision_409_y_proteccion_uso_9(tmp_path: Path) -> None:
    """Gestiona etiquetas semilla (@supuesto §8.1), reutilización, 409 y uso activo (#9)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client:
        _autenticar(client, "daniel", "clave-daniel-2026")

        # 1. Semilla inicial (@supuesto §8.1)
        resp_lista = client.get("/api/etiquetas")
        assert resp_lista.status_code == 200
        semillas = resp_lista.json()
        slugs_semilla = [item["slug"] for item in semillas]
        assert slugs_semilla == [
            "almuerzo",
            "cafe",
            "domicilio",
            "medicina",
            "mercado",
            "oficina",
            "servicios",
            "transporte",
        ]
        cafe_original = next(item for item in semillas if item["slug"] == "cafe")

        # 2. Reutilización idempotente por slug sin duplicar
        resp_reutilizada = client.post("/api/etiquetas", json={"nombre_visible": "  Café  "})
        assert resp_reutilizada.status_code == 201
        assert resp_reutilizada.json() == cafe_original
        assert len(client.get("/api/etiquetas").json()) == 8

        # 3. Creación de nueva etiqueta libre
        resp_nueva = client.post(
            "/api/etiquetas",
            json={"nombre_visible": "Mascotas & Vet", "color": "#123456"},
        )
        assert resp_nueva.status_code == 201
        nueva = resp_nueva.json()
        assert nueva["slug"] == "mascotas-vet"
        assert nueva["nombre_visible"] == "Mascotas & Vet"
        assert nueva["color"] == "#123456"

        # 4. Renombrado válido y cambio de color
        resp_edit = client.put(
            f"/api/etiquetas/{nueva['id']}",
            json={"nombre_visible": "Veterinaria", "color": "#654321"},
        )
        assert resp_edit.status_code == 200
        assert resp_edit.json()["slug"] == "veterinaria"
        assert resp_edit.json()["color"] == "#654321"

        # 5. Colisión de slug al renombrar -> 409
        resp_colision = client.put(
            f"/api/etiquetas/{nueva['id']}",
            json={"nombre_visible": "Mercado"},
        )
        assert resp_colision.status_code == 409
        _verificar_error_unico(
            resp_colision.json(),
            error_esperado="conflicto",
            campo_esperado="slug",
        )

        # 6. Eliminación bloqueada por uso en gasto -> 409
        resp_gasto = client.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Vacuna",
                "monto_cop": 50000,
                "categoria": "Otros",
                "etiquetas": ["veterinaria"],
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_hormiga": False,
            },
        )
        assert resp_gasto.status_code == 201

        resp_del_en_gasto = client.delete(f"/api/etiquetas/{nueva['id']}")
        assert resp_del_en_gasto.status_code == 409
        _verificar_error_unico(resp_del_en_gasto.json(), error_esperado="conflicto")

        # 7. Eliminación bloqueada por uso en plantilla rápida -> 409
        resp_tag_plantilla = client.post("/api/etiquetas", json={"nombre_visible": "Desayuno"})
        assert resp_tag_plantilla.status_code == 201
        tag_plantilla_id = resp_tag_plantilla.json()["id"]

        resp_plantilla = client.post(
            "/api/plantillas",
            json={
                "nombre": "Desayuno rápido",
                "monto_sugerido_cop": 10000,
                "categoria": "Alimentación",
                "etiquetas": ["desayuno"],
                "beneficiario": "Daniel",
                "metodo_pago": "Efectivo",
                "es_hormiga": True,
            },
        )
        assert resp_plantilla.status_code == 201

        resp_del_en_plantilla = client.delete(f"/api/etiquetas/{tag_plantilla_id}")
        assert resp_del_en_plantilla.status_code == 409
        _verificar_error_unico(resp_del_en_plantilla.json(), error_esperado="conflicto")

        # 8. Eliminación de etiqueta libre -> 204
        resp_libre = client.post("/api/etiquetas", json={"nombre_visible": "Temporal"})
        assert resp_libre.status_code == 201
        libre_id = resp_libre.json()["id"]

        resp_del_ok = client.delete(f"/api/etiquetas/{libre_id}")
        assert resp_del_ok.status_code == 204
        assert resp_del_ok.content == b""

        # 9. Errores 404 y 422 en etiquetas
        assert client.delete(f"/api/etiquetas/{libre_id}").status_code == 404
        assert client.put("/api/etiquetas/9999", json={"color": "#ABCDEF"}).status_code == 404

        resp_vacio = client.put(f"/api/etiquetas/{nueva['id']}", json={})
        assert resp_vacio.status_code == 422
        _verificar_error_unico(resp_vacio.json(), error_esperado="error_validacion")

        resp_color_malo = client.post(
            "/api/etiquetas",
            json={"nombre_visible": "Color Malo", "color": "rojo"},
        )
        assert resp_color_malo.status_code == 422
        _verificar_error_unico(
            resp_color_malo.json(),
            error_esperado="error_validacion",
            campo_esperado="color",
        )


def test_crud_compartido_plantillas_y_validaciones_422_9(tmp_path: Path) -> None:
    """CRUD compartido de plantillas rápidas entre Daniel y Lina y rechazos 422 (#9)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")

        # Daniel crea plantilla con monto sugerido y etiquetas
        resp_creada = client_daniel.post(
            "/api/plantillas",
            json={
                "nombre": "  Café oficina  ",
                "monto_sugerido_cop": 8500,
                "categoria": "Alimentación",
                "etiquetas": ["Oficina", "Café"],
                "beneficiario": "Daniel",
                "metodo_pago": "Efectivo",
                "es_hormiga": True,
            },
        )
        assert resp_creada.status_code == 201
        plantilla = resp_creada.json()
        plantilla_id = plantilla["id"]
        assert plantilla == {
            "id": plantilla_id,
            "nombre": "Café oficina",
            "monto_sugerido_cop": 8500,
            "categoria": "Alimentación",
            "etiquetas": ["cafe", "oficina"],
            "beneficiario": "Daniel",
            "metodo_pago": "Efectivo",
            "es_hormiga": True,
            "es_fijo": False,
        }

        # Plantilla sin monto sugerido (None)
        resp_sin_monto = client_daniel.post(
            "/api/plantillas",
            json={
                "nombre": "Mercado variable",
                "monto_sugerido_cop": None,
                "categoria": "Alimentación",
                "etiquetas": ["mercado"],
                "beneficiario": "Hogar",
                "metodo_pago": "Débito",
                "es_hormiga": False,
            },
        )
        assert resp_sin_monto.status_code == 201
        assert resp_sin_monto.json()["monto_sugerido_cop"] is None

        # Lina lista y ve ambas plantillas
        resp_lista = client_lina.get("/api/plantillas")
        assert resp_lista.status_code == 200
        assert len(resp_lista.json()) == 2

        # Lina edita la plantilla creada por Daniel
        resp_editada = client_lina.put(
            f"/api/plantillas/{plantilla_id}",
            json={
                "nombre": "Café y pan oficina",
                "monto_sugerido_cop": 12000,
                "categoria": "Alimentación",
                "etiquetas": ["oficina", "cafe", "panaderia"],
                "beneficiario": "Hogar",
                "metodo_pago": "Crédito",
                "es_hormiga": True,
            },
        )
        assert resp_editada.status_code == 200
        assert resp_editada.json()["nombre"] == "Café y pan oficina"
        assert resp_editada.json()["monto_sugerido_cop"] == 12000
        assert resp_editada.json()["etiquetas"] == ["cafe", "oficina", "panaderia"]

        # Lina elimina la plantilla -> 204 y luego 404
        resp_eliminada = client_lina.delete(f"/api/plantillas/{plantilla_id}")
        assert resp_eliminada.status_code == 204
        assert resp_eliminada.content == b""

        resp_del_404 = client_daniel.delete(f"/api/plantillas/{plantilla_id}")
        assert resp_del_404.status_code == 404
        _verificar_error_unico(resp_del_404.json(), error_esperado="no_encontrado")

        resp_put_404 = client_daniel.put(
            f"/api/plantillas/{plantilla_id}",
            json={
                "nombre": "No existe",
                "monto_sugerido_cop": 5000,
                "categoria": "Otros",
                "etiquetas": [],
                "beneficiario": "Otro",
                "metodo_pago": "Efectivo",
                "es_hormiga": False,
            },
        )
        assert resp_put_404.status_code == 404
        _verificar_error_unico(resp_put_404.json(), error_esperado="no_encontrado")

        # Validaciones 422 incluyendo bool en monto_sugerido_cop
        base_plantilla: dict[str, object] = {
            "nombre": "Prueba",
            "monto_sugerido_cop": 5000,
            "categoria": "Alimentación",
            "etiquetas": ["cafe"],
            "beneficiario": "Daniel",
            "metodo_pago": "Efectivo",
            "es_hormiga": False,
        }
        casos_422: list[tuple[dict[str, object], str]] = [
            ({**base_plantilla, "monto_sugerido_cop": True}, "monto_sugerido_cop"),
            ({**base_plantilla, "monto_sugerido_cop": False}, "monto_sugerido_cop"),
            ({**base_plantilla, "monto_sugerido_cop": "5000"}, "monto_sugerido_cop"),
            ({**base_plantilla, "monto_sugerido_cop": 0}, "monto_sugerido_cop"),
            ({**base_plantilla, "categoria": "NoExiste"}, "categoria"),
            ({**base_plantilla, "beneficiario": "Nadie"}, "beneficiario"),
            ({**base_plantilla, "metodo_pago": "Cheque"}, "metodo_pago"),
            ({**base_plantilla, "nombre": "   "}, "nombre"),
            ({**base_plantilla, "etiquetas": [f"e{i}" for i in range(11)]}, "etiquetas"),
            ({**base_plantilla, "extra": "prohibido"}, "extra"),
        ]
        for payload, campo in casos_422:
            resp = client_daniel.post("/api/plantillas", json=payload)
            assert resp.status_code == 422, f"Falló caso {campo}: {resp.text}"
            _verificar_error_unico(
                resp.json(),
                error_esperado="error_validacion",
                campo_esperado=campo,
            )


def test_listar_gastos_filtro_metodo_pago_credito_13(tmp_path: Path) -> None:
    """GET /api/gastos?metodo_pago=Crédito filtra exactamente por método de pago (#13)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")

        gastos_semilla = [
            ("Efectivo", "Café tienda", 7000),
            ("Crédito", "Mercado quincenal", 240000),
            ("Débito", "Pasaje bus", 3500),
            ("Crédito", "Suscripción nube", 45000),
            ("Transferencia", "Arriendo hogar", 1200000),
        ]
        ids_credito: list[int] = []
        for metodo, descripcion, monto in gastos_semilla:
            resp = client_daniel.post(
                "/api/gastos",
                json={
                    "fecha": "2026-12-07",
                    "descripcion": descripcion,
                    "monto_cop": monto,
                    "categoria": "Hogar",
                    "etiquetas": [],
                    "beneficiario": "Hogar",
                    "pagado_por": "Compartido",
                    "metodo_pago": metodo,
                    "es_hormiga": False,
                },
            )
            assert resp.status_code == 201, resp.text
            if metodo == "Crédito":
                ids_credito.append(resp.json()["id"])

        resp_credito = client_lina.get("/api/gastos", params={"metodo_pago": "Crédito"})
        assert resp_credito.status_code == 200
        filtrados = resp_credito.json()
        assert len(filtrados) == 2
        assert {item["id"] for item in filtrados} == set(ids_credito)
        assert all(item["metodo_pago"] == "Crédito" for item in filtrados)


def test_gastos_y_plantillas_es_fijo_filtro_y_validacion_422_20(tmp_path: Path) -> None:
    """Endpoints /api/gastos y /api/plantillas aceptan, filtran y validan es_fijo (#20)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")

        resp_fijo = client_daniel.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Arriendo hogar",
                "monto_cop": 1_800_000,
                "categoria": "Hogar",
                "etiquetas": [],
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Transferencia",
                "es_hormiga": False,
                "es_fijo": True,
            },
        )
        assert resp_fijo.status_code == 201
        assert resp_fijo.json()["es_fijo"] is True
        id_fijo = resp_fijo.json()["id"]

        resp_var = client_lina.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Café",
                "monto_cop": 10_000,
                "categoria": "Alimentación",
                "etiquetas": [],
                "beneficiario": "Lina",
                "pagado_por": "Lina",
                "metodo_pago": "Efectivo",
            },
        )
        assert resp_var.status_code == 201
        assert resp_var.json()["es_fijo"] is False
        id_var = resp_var.json()["id"]

        solo_fijos = client_lina.get("/api/gastos", params={"es_fijo": "true"})
        assert solo_fijos.status_code == 200
        assert [g["id"] for g in solo_fijos.json()] == [id_fijo]

        solo_vars = client_daniel.get("/api/gastos", params={"es_fijo": "false"})
        assert solo_vars.status_code == 200
        assert [g["id"] for g in solo_vars.json()] == [id_var]

        resp_422_gasto = client_daniel.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Inválido",
                "monto_cop": 10_000,
                "categoria": "Hogar",
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_fijo": "si",
            },
        )
        assert resp_422_gasto.status_code == 422
        _verificar_error_unico(
            resp_422_gasto.json(),
            error_esperado="error_validacion",
            campo_esperado="es_fijo",
        )

        resp_pl = client_daniel.post(
            "/api/plantillas",
            json={
                "nombre": "Colegio",
                "monto_sugerido_cop": 700_000,
                "categoria": "Educación",
                "beneficiario": "Liam",
                "metodo_pago": "Transferencia",
                "es_hormiga": False,
                "es_fijo": True,
            },
        )
        assert resp_pl.status_code == 201
        assert resp_pl.json()["es_fijo"] is True
        pl_id = resp_pl.json()["id"]

        resp_pl_put = client_lina.put(
            f"/api/plantillas/{pl_id}",
            json={
                "nombre": "Colegio",
                "monto_sugerido_cop": 700_000,
                "categoria": "Educación",
                "beneficiario": "Liam",
                "metodo_pago": "Transferencia",
                "es_hormiga": False,
                "es_fijo": False,
            },
        )
        assert resp_pl_put.status_code == 200
        assert resp_pl_put.json()["es_fijo"] is False

        resp_422_pl = client_daniel.post(
            "/api/plantillas",
            json={
                "nombre": "Colegio",
                "monto_sugerido_cop": 700_000,
                "categoria": "Educación",
                "beneficiario": "Liam",
                "metodo_pago": "Transferencia",
                "es_fijo": 1,
            },
        )
        assert resp_422_pl.status_code == 422
        _verificar_error_unico(
            resp_422_pl.json(),
            error_esperado="error_validacion",
            campo_esperado="es_fijo",
        )


def test_api_gastos_incluye_creado_por_nombre_21(tmp_path: Path) -> None:
    """GET/POST/PUT /api/gastos exponen creado_por_nombre del usuario creador (#21)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")

        resp_d = client_daniel.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Café Daniel",
                "monto_cop": 10_000,
                "categoria": "Alimentación",
                "beneficiario": "Daniel",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
            },
        )
        assert resp_d.status_code == 201
        assert resp_d.json()["creado_por_nombre"] == "Daniel"
        gasto_daniel_id = resp_d.json()["id"]

        resp_l = client_lina.post(
            "/api/gastos",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Taxi Lina",
                "monto_cop": 22_000,
                "categoria": "Transporte",
                "beneficiario": "Lina",
                "pagado_por": "Lina",
                "metodo_pago": "Transferencia",
            },
        )
        assert resp_l.status_code == 201
        assert resp_l.json()["creado_por_nombre"] == "Lina"
        gasto_lina_id = resp_l.json()["id"]

        # Lina edita gasto de Daniel -> creado_por_nombre sigue siendo "Daniel"
        resp_put = client_lina.put(
            f"/api/gastos/{gasto_daniel_id}",
            json={
                "fecha": "2026-12-07",
                "descripcion": "Café Daniel editado",
                "monto_cop": 12_000,
                "categoria": "Alimentación",
                "beneficiario": "Daniel",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
            },
        )
        assert resp_put.status_code == 200
        assert resp_put.json()["creado_por_nombre"] == "Daniel"

        # GET /api/gastos/{id}
        resp_uno = client_lina.get(f"/api/gastos/{gasto_daniel_id}")
        assert resp_uno.status_code == 200
        assert resp_uno.json()["creado_por_nombre"] == "Daniel"

        # GET /api/gastos
        resp_lista = client_daniel.get("/api/gastos")
        assert resp_lista.status_code == 200
        por_id = {g["id"]: g["creado_por_nombre"] for g in resp_lista.json()}
        assert por_id[gasto_daniel_id] == "Daniel"
        assert por_id[gasto_lina_id] == "Lina"
