"""Pruebas HTTP de integración para analítica y exportación CSV/Markdown (#10)."""

import csv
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
UTF8_BOM = b"\xef\xbb\xbf"


class RelojFijoUtc:
    """Reloj UTC determinista para fijar America/Bogota en pruebas HTTP."""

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
    """Inicia sesión en el TestClient verificando HTTP 200."""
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


def _registrar_gastos_escenario(client_daniel: TestClient, client_lina: TestClient) -> None:
    """Inserta gastos en octubre, noviembre y diciembre 2026 para pruebas analíticas y export."""
    gastos_daniel = [
        {
            "fecha": "2026-12-01",
            "descripcion": "Café oficina",
            "monto_cop": 10000,
            "categoria": "Alimentación",
            "etiquetas": ["Oficina", "Café"],
            "beneficiario": "Daniel",
            "pagado_por": "Compartido",
            "metodo_pago": "Efectivo",
            "es_hormiga": True,
            "notas": "Tinto mañana",
        },
        {
            "fecha": "2026-12-03",
            "descripcion": "cafe oficina",
            "monto_cop": 12000,
            "categoria": "Alimentación",
            "etiquetas": ["oficina", "cafe"],
            "beneficiario": "Daniel",
            "pagado_por": "Daniel",
            "metodo_pago": "Débito",
            "es_hormiga": True,
        },
        {
            "fecha": "2026-12-06",
            "descripcion": "Café oficina",
            "monto_cop": 8000,
            "categoria": "Alimentación",
            "etiquetas": ["oficina", "cafe"],
            "beneficiario": "Daniel",
            "pagado_por": "Compartido",
            "metodo_pago": "Efectivo",
            "es_hormiga": True,
        },
        {
            "fecha": "2026-11-20",
            "descripcion": "Mercado mensual",
            "monto_cop": 300000,
            "categoria": "Alimentación",
            "etiquetas": ["mercado"],
            "beneficiario": "Hogar",
            "pagado_por": "Compartido",
            "metodo_pago": "Crédito",
            "es_hormiga": False,
        },
        {
            "fecha": "2026-10-15",
            "descripcion": "Servicio internet",
            "monto_cop": 95000,
            "categoria": "Hogar",
            "etiquetas": ["servicios"],
            "beneficiario": "Hogar",
            "pagado_por": "Compartido",
            "metodo_pago": "Transferencia",
            "es_hormiga": False,
        },
    ]
    for payload in gastos_daniel:
        resp = client_daniel.post("/api/gastos", json=payload)
        assert resp.status_code == 201, resp.text

    gastos_lina = [
        {
            "fecha": "2026-12-05",
            "descripcion": "Pediatra Liam",
            "monto_cop": 170000,
            "categoria": "Salud",
            "etiquetas": ["medicina"],
            "beneficiario": "Liam",
            "pagado_por": "Lina",
            "metodo_pago": "Transferencia",
            "es_hormiga": False,
        },
        {
            "fecha": "2026-11-10",
            "descripcion": "Taxi aeropuerto",
            "monto_cop": 50000,
            "categoria": "Transporte",
            "etiquetas": ["transporte"],
            "beneficiario": "Lina",
            "pagado_por": "Lina",
            "metodo_pago": "Efectivo",
            "es_hormiga": False,
        },
    ]
    for payload in gastos_lina:
        resp = client_lina.post("/api/gastos", json=payload)
        assert resp.status_code == 201, resp.text


def test_analitica_rangos_rapidos_filtros_combinables_y_bogota_10(tmp_path: Path) -> None:
    """GET /api/analitica soporta rango_rapido (@supuesto §8.2), mes, manual y filtros (#10)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    # 2026-12-07 15:00 UTC -> 2026-12-07 10:00 America/Bogota
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        # 1. Sin cookie -> 401 con formato único
        resp_unauth = client_daniel.get("/api/analitica")
        assert resp_unauth.status_code == 401
        _verificar_error_unico(resp_unauth.json(), error_esperado="no_autenticado")

        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")
        _registrar_gastos_escenario(client_daniel, client_lina)

        # 2. Sin parámetros -> default mes_actual en America/Bogota (2026-12-01..2026-12-31)
        # Aunque los gastos de nov/oct se crearon con created_at en dic, no entran en dic!
        resp_default = client_daniel.get("/api/analitica")
        assert resp_default.status_code == 200
        assert "set-cookie" in resp_default.headers
        datos_dic = resp_default.json()
        assert datos_dic["periodo_desde"] == "2026-12-01"
        assert datos_dic["periodo_hasta"] == "2026-12-31"
        assert datos_dic["dias_periodo"] == 31
        assert datos_dic["total_cop"] == 200000
        assert datos_dic["conteo"] == 4
        assert datos_dic["ticket_promedio_cop"] == 50000.0
        assert datos_dic["total_hormiga_cop"] == 30000
        assert datos_dic["conteo_hormiga"] == 3
        assert datos_dic["porcentaje_hormiga"] == 15.0
        # Un gasto con ["cafe", "oficina"] suma en ambas etiquetas sin duplicar total_cop
        etiquetas_map = {item["clave"]: item for item in datos_dic["por_etiqueta"]}
        assert etiquetas_map["medicina"]["total_cop"] == 170000
        assert etiquetas_map["cafe"]["total_cop"] == 30000
        assert etiquetas_map["oficina"]["total_cop"] == 30000
        # Recurrentes (>= 3 apariciones normalizadas)
        assert datos_dic["gastos_recurrentes"] == [
            {
                "descripcion_normalizada": "cafe oficina",
                "frecuencia": 3,
                "monto_acumulado_cop": 30000,
                "promedio_cop": 10000.0,
            }
        ]
        # Top hormiga
        assert len(datos_dic["top_hormiga"]) == 1
        assert datos_dic["top_hormiga"][0]["monto_acumulado_cop"] == 30000
        assert datos_dic["top_hormiga"][0]["conteo"] == 3
        # Top individuales ordenados descendentemente
        assert [g["monto_cop"] for g in datos_dic["top_gastos_individuales"]] == [
            170000,
            12000,
            10000,
            8000,
        ]

        # 3. rango_rapido=mes_actual coincide exactamente con el default
        resp_mes_actual = client_lina.get("/api/analitica", params={"rango_rapido": "mes_actual"})
        assert resp_mes_actual.status_code == 200
        assert resp_mes_actual.json() == datos_dic

        # 4. rango_rapido=mes_anterior (2026-11-01..2026-11-30)
        resp_mes_ant = client_lina.get("/api/analitica", params={"rango_rapido": "mes_anterior"})
        assert resp_mes_ant.status_code == 200
        datos_nov = resp_mes_ant.json()
        assert datos_nov["periodo_desde"] == "2026-11-01"
        assert datos_nov["periodo_hasta"] == "2026-11-30"
        assert datos_nov["total_cop"] == 350000
        assert datos_nov["conteo"] == 2
        assert datos_nov["gastos_recurrentes"] == []

        # 5. rango_rapido=ultimos_30_dias (2026-11-08..2026-12-07)
        resp_30d = client_daniel.get("/api/analitica", params={"rango_rapido": "ultimos_30_dias"})
        assert resp_30d.status_code == 200
        datos_30d = resp_30d.json()
        assert datos_30d["periodo_desde"] == "2026-11-08"
        assert datos_30d["periodo_hasta"] == "2026-12-07"
        assert datos_30d["dias_periodo"] == 30
        assert datos_30d["total_cop"] == 550000
        assert datos_30d["conteo"] == 6
        assert [s["mes"] for s in datos_30d["serie_mensual"]] == ["2026-11", "2026-12"]
        assert datos_30d["serie_mensual"][0]["variacion_pct"] is None
        assert datos_30d["serie_mensual"][1]["variacion_pct"] == -42.86

        # 6. Filtro por mes=2026-10
        resp_oct = client_daniel.get("/api/analitica", params={"mes": "2026-10"})
        assert resp_oct.status_code == 200
        assert resp_oct.json()["periodo_desde"] == "2026-10-01"
        assert resp_oct.json()["periodo_hasta"] == "2026-10-31"
        assert resp_oct.json()["total_cop"] == 95000
        assert resp_oct.json()["conteo"] == 1

        # 7. Rango manual desde/hasta + todos los filtros combinables
        resp_comb = client_lina.get(
            "/api/analitica",
            params={
                "desde": "2026-10-01",
                "hasta": "2026-12-31",
                "categoria": "Alimentación",
                "etiqueta": "Oficina",
                "beneficiario": "Daniel",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_hormiga": "true",
            },
        )
        assert resp_comb.status_code == 200
        datos_comb = resp_comb.json()
        assert datos_comb["periodo_desde"] == "2026-10-01"
        assert datos_comb["periodo_hasta"] == "2026-12-31"
        assert datos_comb["total_cop"] == 18000
        assert datos_comb["conteo"] == 2
        assert datos_comb["porcentaje_hormiga"] == 100.0
        assert [item["clave"] for item in datos_comb["por_categoria"]] == ["Alimentación"]
        assert [item["clave"] for item in datos_comb["por_beneficiario"]] == ["Daniel"]
        assert [item["clave"] for item in datos_comb["por_pagador"]] == ["Compartido"]
        assert [item["clave"] for item in datos_comb["por_metodo_pago"]] == ["Efectivo"]

        # 8. Rango sin movimientos -> totales en cero sin error de división por cero
        resp_vacio = client_daniel.get(
            "/api/analitica",
            params={"desde": "2026-01-01", "hasta": "2026-02-28"},
        )
        assert resp_vacio.status_code == 200
        datos_vacio = resp_vacio.json()
        assert datos_vacio["total_cop"] == 0
        assert datos_vacio["conteo"] == 0
        assert datos_vacio["ticket_promedio_cop"] == 0.0
        assert datos_vacio["gasto_diario_promedio_cop"] == 0.0
        assert datos_vacio["porcentaje_hormiga"] == 0.0
        assert datos_vacio["por_categoria"] == []
        assert datos_vacio["top_gastos_individuales"] == []
        assert datos_vacio["serie_mensual"] == [
            {
                "mes": "2026-01",
                "total_cop": 0,
                "conteo": 0,
                "total_hormiga_cop": 0,
                "variacion_pct": None,
            },
            {
                "mes": "2026-02",
                "total_cop": 0,
                "conteo": 0,
                "total_hormiga_cop": 0,
                "variacion_pct": None,
            },
        ]


def test_analitica_usa_zona_horaria_america_bogota_no_utc_10(tmp_path: Path) -> None:
    """En 2026-12-01T03:00:00Z (2026-11-30 22:00 Bogotá), mes_actual es noviembre (#10)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 1, 3, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    with TestClient(app) as client:
        _autenticar(client, "daniel", "clave-daniel-2026")
        resp_gasto = client.post(
            "/api/gastos",
            json={
                "fecha": "2026-11-30",
                "descripcion": "Cena fin de mes",
                "monto_cop": 45000,
                "categoria": "Alimentación",
                "etiquetas": ["almuerzo"],
                "beneficiario": "Hogar",
                "pagado_por": "Compartido",
                "metodo_pago": "Efectivo",
                "es_hormiga": False,
            },
        )
        assert resp_gasto.status_code == 201

        resp = client.get("/api/analitica", params={"rango_rapido": "mes_actual"})
        assert resp.status_code == 200
        cuerpo = resp.json()
        assert cuerpo["periodo_desde"] == "2026-11-01"
        assert cuerpo["periodo_hasta"] == "2026-11-30"
        assert cuerpo["total_cop"] == 45000
        assert cuerpo["conteo"] == 1


def test_analitica_y_exportacion_filtros_invalidos_422_10(tmp_path: Path) -> None:
    """Combinaciones contradictorias o valores fuera de catálogo responden 422 único (#10)."""
    ruta_db = tmp_path / "finanzas.db"
    _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=io.StringIO(),
    )

    casos_422: list[tuple[dict[str, str], str]] = [
        ({"rango_rapido": "anio_actual"}, "rango_rapido"),
        ({"rango_rapido": "mes_actual", "mes": "2026-12"}, "rango_rapido"),
        ({"rango_rapido": "mes_actual", "desde": "2026-12-01"}, "rango_rapido"),
        ({"mes": "2026-12", "hasta": "2026-12-31"}, "mes"),
        ({"mes": "2026-13"}, "mes"),
        ({"desde": "2026-12-10", "hasta": "2026-12-01"}, "desde"),
        ({"desde": "no-es-fecha"}, "desde"),
        ({"hasta": "2026-99-99"}, "hasta"),
        ({"categoria": "CategoriaInexistente"}, "categoria"),
        ({"beneficiario": "Mascota"}, "beneficiario"),
        ({"pagado_por": "Vecino"}, "pagado_por"),
        ({"metodo_pago": "Cripto"}, "metodo_pago"),
        ({"etiqueta": "!!!"}, "etiqueta"),
        ({"es_hormiga": "quiza"}, "es_hormiga"),
    ]

    with TestClient(app) as client:
        _autenticar(client, "daniel", "clave-daniel-2026")
        for endpoint in ("/api/analitica", "/api/exportar/csv", "/api/exportar/markdown"):
            for params, campo in casos_422:
                resp = client.get(endpoint, params=params)
                assert resp.status_code == 422, f"{endpoint} {params}: {resp.text}"
                _verificar_error_unico(
                    resp.json(),
                    error_esperado="error_validacion",
                    campo_esperado=campo,
                )


def test_exportar_csv_bom_separador_filtros_evento_y_cero_disco_10(tmp_path: Path) -> None:
    """GET /api/exportar/csv devuelve BOM UTF-8, ';', '|', enteros, log JSON y 0 disco (#10)."""
    ruta_db = tmp_path / "finanzas.db"
    daniel_id, _lina_id = _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        # Sin cookie -> 401
        resp_unauth = client_daniel.get("/api/exportar/csv")
        assert resp_unauth.status_code == 401
        _verificar_error_unico(resp_unauth.json(), error_esperado="no_autenticado")

        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")
        _registrar_gastos_escenario(client_daniel, client_lina)

        archivos_antes = {p.name for p in tmp_path.iterdir()}

        resp = client_daniel.get(
            "/api/exportar/csv",
            params={
                "rango_rapido": "mes_actual",
                "categoria": "Alimentación",
                "etiqueta": "Oficina",
                "es_hormiga": "true",
            },
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "text/csv; charset=utf-8"
        assert (
            resp.headers["content-disposition"]
            == 'attachment; filename="gastos_2026-12-01_2026-12-31.csv"'
        )
        assert resp.content.startswith(UTF8_BOM)

        texto = resp.content[len(UTF8_BOM) :].decode("utf-8")
        filas = list(csv.reader(io.StringIO(texto), delimiter=";"))
        assert filas[0] == [
            "id",
            "fecha",
            "descripcion",
            "monto_cop",
            "categoria",
            "etiquetas",
            "beneficiario",
            "pagado_por",
            "metodo_pago",
            "es_hormiga",
            "notas",
            "creado_por_id",
            "actualizado_por_id",
            "created_at",
            "updated_at",
        ]
        # 3 gastos de café oficina en diciembre
        assert len(filas) == 4
        montos = [fila[3] for fila in filas[1:]]
        assert sorted(montos) == ["10000", "12000", "8000"]
        for fila in filas[1:]:
            assert fila[5] == "cafe|oficina"
            assert fila[9] == "true"
            assert "." not in fila[3] and "," not in fila[3]

        # Sin archivos CSV nuevos en disco
        archivos_despues = {p.name for p in tmp_path.iterdir()}
        assert not any(nombre.endswith(".csv") for nombre in archivos_despues)
        assert archivos_despues - archivos_antes == set()

    eventos = _leer_eventos_json(buffer_logs)
    exportaciones = [e for e in eventos if e["evento"] == "export_descargado"]
    assert len(exportaciones) == 1
    assert exportaciones[0]["usuario_id"] == daniel_id
    assert exportaciones[0]["gasto_id"] is None
    assert exportaciones[0]["detalles"] == {
        "formato": "csv",
        "total_registros": 3,
        "periodo_desde": "2026-12-01",
        "periodo_hasta": "2026-12-31",
    }


def test_exportar_markdown_11_secciones_determinismo_evento_y_cero_disco_10(
    tmp_path: Path,
) -> None:
    """GET /api/exportar/markdown entrega 11 secciones deterministas, log JSON y 0 disco (#10)."""
    ruta_db = tmp_path / "finanzas.db"
    _daniel_id, lina_id = _crear_usuarios_hogar(ruta_db)
    reloj = RelojFijoUtc(datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC))
    buffer_logs = io.StringIO()
    app = crear_app_desde_entorno(
        {"SECRET_KEY": SECRET_KEY_VALIDA, "DATABASE_PATH": str(ruta_db)},
        reloj_utc=reloj,
        stream_logs=buffer_logs,
    )

    with TestClient(app) as client_daniel, TestClient(app) as client_lina:
        # Sin cookie -> 401
        resp_unauth = client_lina.get("/api/exportar/markdown")
        assert resp_unauth.status_code == 401
        _verificar_error_unico(resp_unauth.json(), error_esperado="no_autenticado")

        _autenticar(client_daniel, "daniel", "clave-daniel-2026")
        _autenticar(client_lina, "lina", "clave-lina-2026")
        _registrar_gastos_escenario(client_daniel, client_lina)

        archivos_antes = {p.name for p in tmp_path.iterdir()}

        params = {"desde": "2026-11-01", "hasta": "2026-12-31"}
        resp_1 = client_lina.get("/api/exportar/markdown", params=params)
        resp_2 = client_lina.get("/api/exportar/markdown", params=params)

        assert resp_1.status_code == 200
        assert resp_2.status_code == 200
        assert resp_1.headers["content-type"] == "text/markdown; charset=utf-8"
        assert (
            resp_1.headers["content-disposition"]
            == 'attachment; filename="gastos_2026-11-01_2026-12-31.md"'
        )
        # Determinismo byte a byte con reloj fijo
        assert resp_1.content == resp_2.content

        texto = resp_1.content.decode("utf-8")
        marcadores_orden = [
            "---\ntipo: reporte_gastos_finanzas_pwa",
            "## Contexto y diccionario de datos",
            "## Resumen general",
            "## Desglose por categoría",
            "## Desglose por etiqueta",
            "## Desglose por beneficiario, pagador y método de pago",
            "## Serie mensual",
            "## Gastos hormiga",
            "## Gastos recurrentes",
            "## Top 10 gastos individuales más altos",
            "## Detalle completo de movimientos",
        ]
        posiciones = [texto.index(marcador) for marcador in marcadores_orden]
        assert posiciones == sorted(posiciones)
        assert 'generado_en: "2026-12-07T15:00:00Z"' in texto
        assert "total_registros: 6" in texto
        assert "cafe oficina" in texto
        assert "Pediatra Liam" in texto

        # Sin archivos .md escritos en disco
        archivos_despues = {p.name for p in tmp_path.iterdir()}
        assert not any(nombre.endswith(".md") for nombre in archivos_despues)
        assert archivos_despues - archivos_antes == set()

    eventos = _leer_eventos_json(buffer_logs)
    exportaciones = [e for e in eventos if e["evento"] == "export_descargado"]
    assert len(exportaciones) == 2
    for evento in exportaciones:
        assert evento["usuario_id"] == lina_id
        assert evento["gasto_id"] is None
        assert evento["detalles"] == {
            "formato": "markdown",
            "total_registros": 6,
            "periodo_desde": "2026-11-01",
            "periodo_hasta": "2026-12-31",
        }
