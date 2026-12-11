# Arquitectura del Proyecto — finanzas_pwa

> Fuente de verdad arquitectónica derivada de `ARCHITECTURE_BRIEF.md`. Toda modificación a capas, Matriz de Dependencias Permitidas, restricciones de I/O o librerías estructurales requiere un ADR aprobado mediante la skill `spec-architecture`.

## 1. Estilo Arquitectónico

**Arquitectura Hexagonal (Monolito Modular)** bajo `src/finanzas_pwa/`, diseñada para un único proceso `uvicorn` y bajo consumo de memoria (objetivo `<= 128 MB` RAM en reposo/uso normal).

```text
src/finanzas_pwa/
├── domain/          # Núcleo puro: entidades, Enums, reglas de negocio y agregación analítica
├── application/     # Casos de uso y puertos (Protocol)
├── infrastructure/  # Adaptadores de salida: SQLite, migraciones, Argon2, cookies, exportadores, logging
│   └── migrations/  # Scripts SQL numerados NNN_<descripcion>.sql (PRAGMA user_version)
├── presentation/    # Adaptadores de entrada: API REST FastAPI, esquemas HTTP, middleware, PWA estática
│   └── static/      # HTML/CSS compilado (Tailwind standalone), JS vanilla, Chart.js vendorizado
├── main.py          # Raíz de composición HTTP (único wiring web)
└── cli.py           # Raíz de composición CLI local (usuarios y backups)
```

## 2. Capas y Responsabilidades

### `domain/` (Núcleo Puro — 0 dependencias externas)
- Entidades y proyecciones: `Usuario`, `Gasto`, `Etiqueta`, `PlantillaRapida`, `ResumenAnalitico`, `Presupuesto`, `EstadoPresupuesto`.
- Catálogos cerrados como `Enum`:
  - `Categoria`: `Alimentación`, `Transporte`, `Salud`, `Hogar`, `Oficina / Trabajo`, `Obligaciones / Deudas`, `Educación`, `Ocio / Familia`, `Cuidado Personal`, `Otros`.
  - `Beneficiario`: `Daniel`, `Lina`, `Hogar`, `Familia`, `Liam`, `Negocio`, `Otro`.
  - `Pagador`: `Daniel`, `Lina`, `Compartido`.
  - `MetodoPago`: `Efectivo`, `Débito`, `Crédito`, `Transferencia`.
  - `FasePresupuesto`: `programado`, `en_curso`, `cerrado` y `SemaforoPresupuesto`: `ok`, `en_riesgo`, `excedido`.
- Reglas de validación (montos COP `1..100_000_000`, normalización de `slug` `^[a-z0-9-]{1,40}$`, máximo 10 etiquetas por gasto, fechas de gasto `America/Bogota` con máximo `+1 día` futuro, presupuestos con 1 etiqueta normalizada y rango `desde <= hasta` de hasta `366 días` admitiendo fechas futuras, longitudes de descripción `1..160` y notas `<= 500`) y **toda** la lógica de agregación analítica (`ResumenAnalitico`) y cálculo de presupuestos (`EstadoPresupuesto`, siguiente periodo).
- **Prohibiciones:** prohibido importar `fastapi`, `sqlite3`, `pydantic` (en cualquier forma), leer variables de entorno, acceder a disco/red o depender del reloj del sistema sin inyección.
- **Cobertura obligatoria:** `100%` en `src/finanzas_pwa/domain/*`.

### `application/` (Casos de Uso y Puertos)
- Servicios de aplicación: `RegistrarGasto`, `ConsultarAnalitica`, `AutenticarUsuario`, `ExportarReporte`, `GestionarEtiquetas`, `GestionarPlantillas`, `GestionarPresupuestos`, `AdministrarUsuarios`, `RespaldarBaseDatos`.
- Puertos (`typing.Protocol`):
  - `GastoRepositoryPort`
  - `EtiquetaRepositoryPort`
  - `UsuarioRepositoryPort`
  - `PlantillaRepositoryPort`
  - `PresupuestoRepositoryPort`
  - `PasswordHasherPort`
  - `SessionTokenPort`
  - `LoginRateLimiterPort`
  - `ReportExporterPort`
  - `DatabaseBackupPort`
- **Prohibiciones:** prohibido importar `fastapi`, `sqlite3`, `argon2`, `itsdangerous` o ejecutar I/O directo.

### `infrastructure/` (Adaptadores de Salida)
- `SqliteGastoRepository`, `SqliteEtiquetaRepository`, `SqliteUsuarioRepository`, `SqlitePlantillaRepository`, `SqlitePresupuestoRepository`: persistencia transaccional SQLite (`PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`), migraciones idempotentes mediante `PRAGMA user_version` (`migrations/NNN_<descripcion>.sql`), sin agregaciones analíticas en SQL.
- `SqliteDatabaseBackup`: respaldo consistente en caliente vía `sqlite3.Connection.backup()` hacia `./data/backups/finanzas_YYYYMMDD_HHMMSS.db`.
- `Argon2PasswordHasher`: hashing y verificación con `argon2-cffi`.
- `SignedCookieSessionAdapter`: firma, validación y renovación deslizante de tokens de sesión con `itsdangerous`.
- `InMemoryLoginRateLimiter`: límite de 5 intentos fallidos en 15 minutos por `username`.
- `CsvReportExporter` (separador `;`, UTF-8 con BOM, etiquetas unidas con `|`) y `MarkdownReportExporter` (reporte determinista en 12 secciones para análisis con IA, incluyendo presupuestos del periodo).
- Logger estructurado JSON Lines hacia `stdout` (nunca registra contraseñas, hashes, `SECRET_KEY` ni cookies).

### `presentation/` (Adaptadores de Entrada — Web + API)
- Endpoints REST en `FastAPI`, esquemas HTTP de validación con `pydantic`, middleware de sesión (cookies `HttpOnly`, `SameSite=Lax`, `Secure` según `COOKIE_SECURE`, deslizante `SESSION_DAYS`), manejador único de errores (`{"error": ..., "detalle": ..., "campo": ...}` para `401`, `404`, `409`, `422`, `429`) y estáticos de la PWA (`static/`, `manifest.json`, Service Worker básico) sin CDNs externos.

### Raíces de Composición (`main.py` y `cli.py`)
- Únicos módulos autorizados a importar todas las capas para leer configuración (`SECRET_KEY`, `DATABASE_PATH`, `COOKIE_SECURE`, `SESSION_DAYS`, `LOG_LEVEL`), instanciar adaptadores de `infrastructure/` e inyectarlos en `application/` y `presentation/`.
- No contienen lógica de negocio.

## 3. Matriz de Dependencias Permitidas [CERRADO]

| Módulo origen | Capas destino permitidas | Restricción |
|---|---|---|
| `main.py`, `cli.py` | `presentation`, `application`, `infrastructure`, `domain` | Solo cableado y configuración; sin lógica de negocio |
| `presentation/` | `application`, `domain` | Solo lectura de tipos/excepciones de `domain`; nunca importa `infrastructure` |
| `infrastructure/` | `application`, `domain` | Implementa puertos de `application`; nunca importa `presentation` |
| `application/` | `domain` | Nunca importa `infrastructure` ni `presentation` |
| `domain/` | *(ninguna)* | Cero dependencias externas ni hacia otras capas |

## 4. Restricciones de I/O [CERRADO]

| Tipo de I/O | Capa autorizada exclusivamente |
|---|---|
| Disco (SQLite, migraciones, backups) | `infrastructure/` |
| Variables de entorno (`os.environ`) | Raíces de composición (`main.py`, `cli.py`) o módulo de configuración invocado exclusivamente desde ellas |
| Red / HTTP / Cookies | `presentation/` (y firma criptográfica en `infrastructure/`) |
| Stdout / Logging JSON Lines | `infrastructure/` |
| Entrada interactiva de terminal (`getpass`) | `cli.py` |

## 5. Dependencias Externas Autorizadas y Módulos Dueños

| Paquete (versión fijada) | Contrato | Capas / módulos autorizados |
|---|---|---|
| `fastapi==0.165.2` | `docs/deps/fastapi.md` | `presentation/`, `main.py` |
| `uvicorn==0.55.0` | `docs/deps/uvicorn.md` | `main.py` / arranque CLI |
| `pydantic==2.14.4` | `docs/deps/pydantic.md` | `presentation/` (esquemas HTTP; prohibido en `domain/`) |
| `argon2-cffi==25.1.0` | `docs/deps/argon2-cffi.md` | `infrastructure/` (`Argon2PasswordHasher`) |
| `itsdangerous==2.2.0` | `docs/deps/itsdangerous.md` | `infrastructure/` (`SignedCookieSessionAdapter`) |
| `python-multipart==0.0.34` | `docs/deps/python-multipart.md` | `presentation/` (soporte interno de formularios FastAPI) |
| `tzdata==2026.6` | *(datos IANA para `zoneinfo` en Windows)* | Estándar `zoneinfo.ZoneInfo("America/Bogota")` |

## 6. Reglas de Persistencia y Seguridad Clave [CERRADO]
- Un solo archivo SQLite (`DATABASE_PATH`, default `./data/finanzas.db`) con `PRAGMA foreign_keys = ON` y `PRAGMA journal_mode = WAL`.
- Índices obligatorios: `gastos(fecha)`, `gastos(categoria)`, `gastos(beneficiario)`, `gastos(es_hormiga)`, `gasto_etiquetas(etiqueta_id)`, `presupuestos(etiqueta_id)` y `presupuestos(desde, hasta)`.
- Transacción única por alta/edición de gasto + `gasto_etiquetas`; eliminación física con `ON DELETE CASCADE`; en `presupuestos`, integridad referencial `etiqueta_id -> etiquetas(id) ON DELETE RESTRICT` (sin almacenar saldos materializados).
- `SECRET_KEY` obligatoria (`>= 32` caracteres) al arrancar; sin `SEED_USERS` en texto plano ni registro público web.
