# finanzas_pwa

> Aplicación web móvil privada (PWA instalable) para registrar, etiquetar y analizar gastos personales y familiares en COP sobre SQLite, con exportación manual en CSV y Markdown para análisis con IA.

| | |
|---|---|
| **Estado** | Fase 1 completada (local, 12/12 features verificadas) |
| **Responsable** | Daniel y Lina (`dsalinas601`) |
| **Repositorio** | https://github.com/dsalinas601/finanzas-pwa.git |
| **Última actualización** | 2026-12-07 |

## 1. Propósito

`finanzas_pwa` resuelve el registro diario y el análisis financiero compartido del hogar en pesos colombianos (COP) mediante una interfaz móvil ligera sin dependencias de servicios externos ni suscripciones. Está diseñada para uso privado exclusivo de Daniel (Android) y Lina (iPhone) en red local (PC en `http://localhost` y teléfonos en LAN), con persistencia en un único archivo SQLite y descarga manual opcional en `.csv` y `.md` determinista para análisis con IA.

Quedan fuera de alcance de la Fase 1: despliegue en vivo en GCP/Caddy/DuckDNS, instalación PWA en móviles con HTTPS local o túneles, integración con ObsidianVault, notas `.md` por gasto, cola offline con IndexedDB, importación de CSV, conciliación de saldos entre personas, presupuestos o alertas push, adjuntos/OCR, registro público web, cambio de contraseña desde la web y pruebas automatizadas JS/E2E.

## 2. Casos de uso

| Actor | Objetivo | Resultado esperado | Feature |
|---|---|---|---|
| Administrador local | Crear usuarios y cambiar contraseñas por terminal sin exponer secretos | Alta o actualización con hash Argon2id vía `getpass` y código de salida verificado | `#7`, `#4` |
| Administrador local | Respaldar la base SQLite en caliente | Archivo consistente `finanzas_YYYYMMDD_HHMMSS.db` mediante `sqlite3.Connection.backup()` y evento JSON `backup_creado` | `#7`, `#3` |
| Daniel / Lina | Iniciar sesión y mantenerla activa 30 días | Cookie firmada `HttpOnly` deslizante, bloqueo HTTP 429 tras 5 fallos en 15 minutos y cierre de sesión limpio | `#8`, `#4`, `#5` |
| Daniel / Lina | Registrar, editar y eliminar gastos compartidos en COP | Validación de catálogos cerrados, montos `1..100000000`, fecha `America/Bogota`, auditoría `creado_por_id`/`actualizado_por_id` y borrado físico en cascada | `#1`, `#3`, `#5`, `#9` |
| Daniel / Lina | Gestionar etiquetas y plantillas rápidas reutilizables | Normalización de `slug`, 8 etiquetas semilla idempotentes, control de conflictos HTTP 409 y captura rápida con chips táctiles | `#1`, `#3`, `#5`, `#9`, `#11` |
| Daniel / Lina | Consultar el dashboard analítico por periodo y filtros | `ResumenAnalitico` determinista (totales, 5 desgloses, serie mensual, gastos hormiga, recurrentes y top 10) con gráficos Chart.js locales | `#2`, `#5`, `#10`, `#11` |
| Daniel / Lina | Descargar reportes manuales para Excel o IA | Descarga en memoria de `.csv` (UTF-8 BOM, separador `;`, etiquetas con `|`) y `.md` determinista de 11 secciones sin escribir archivos temporales | `#6`, `#5`, `#10`, `#11` |
| Daniel / Lina | Instalar y usar la app desde PC o celular en LAN | PWA estática sin CDNs ni Node (`manifest.json`, `sw.js` de shell visual y assets locales) y empaquetado Docker local listo para ejecución | `#11`, `#12` |

## 3. Flujo principal

```mermaid
sequenceDiagram
  autonumber
  actor U as Usuario PWA
  participant API as API FastAPI
  participant APP as Servicios Aplicación
  participant DOM as Dominio Puro
  participant DB as SQLite WAL

  U->>API: Inicia sesión y registra gasto
  API->>APP: Valida sesión y delega
  APP->>DOM: Valida reglas COP y fecha
  alt Sesión y datos válidos
    DOM-->>APP: Gasto validado
    APP->>DB: Guarda gasto y etiquetas
    DB-->>APP: Transacción confirmada
    APP-->>API: Gasto persistido
    API-->>U: 201 + cookie renovada
  else Error de sesión o validación
    DOM-->>APP: Excepción de dominio
    APP-->>API: Error tipado
    API-->>U: 401 o 422 JSON único
  end
```

En los pasos 1 a 3 la PWA envía credenciales o un movimiento en COP a la API FastAPI, que valida la cookie firmada y delega en la capa de aplicación y el dominio puro. En los pasos 4 a 8 los datos válidos se persisten en una única transacción SQLite WAL devolviendo HTTP 201 con renovación deslizante de sesión; en los pasos 9 a 11 cualquier fallo de autenticación o regla de negocio devuelve el formato JSON único en español.

## 4. Arquitectura

```mermaid
flowchart TB
  U([Daniel y Lina]):::actor
  ADM([Admin Local]):::actor

  subgraph COMP[Raíces de Composición]
    MAIN[main.py HTTP]:::servicio
    CLI[cli.py Terminal]:::servicio
  end

  subgraph HEX[Hexágono src/finanzas_pwa]
    PRES[presentation FastAPI y PWA]:::servicio
    APP[application 8 servicios y 9 puertos]:::servicio
    DOM[domain Entidades y ResumenAnalitico]:::servicio
    INFRA[infrastructure SQLite Argon2 Export]:::servicio
  end

  subgraph PERS[Almacenamiento Local]
    DB[(SQLite WAL)]:::dato
    BKP[(Backups .db)]:::dato
  end

  U -->|HTTP y cookie| PRES
  ADM -->|getpass| CLI
  MAIN -->|cablea| PRES
  MAIN -->|cablea| INFRA
  CLI -->|cablea| APP
  CLI -->|cablea| INFRA
  PRES -->|delega| APP
  APP -->|reglas| DOM
  INFRA -->|implementa puertos| APP
  INFRA -->|lee y escribe| DB
  INFRA -.->|backup en caliente| BKP

  classDef actor fill:#E0F2FE,stroke:#0369A1,color:#0C4A6E,stroke-width:2px
  classDef servicio fill:#EDE9FE,stroke:#6D28D9,color:#2E1065,stroke-width:2px
  classDef dato fill:#DCFCE7,stroke:#15803D,color:#14532D,stroke-width:2px
```

El proyecto implementa una **Arquitectura Hexagonal (Monolito Modular)** pensada para un único proceso `uvicorn` y bajo consumo de memoria (objetivo de diseño menor o igual a 128 MB RAM). Todas las reglas de negocio y el motor de agregación analítica residen en el núcleo puro de dominio, mientras que disco, entorno, terminal y criptografía quedan aislados en adaptadores específicos.

| Capa o módulo | Responsabilidad | Puede depender de |
|---|---|---|
| `src/finanzas_pwa/domain/` | Entidades, 4 Enums cerrados, validaciones COP/fecha y `ResumenAnalitico` | Ninguna (0 librerías externas) |
| `src/finanzas_pwa/application/` | 8 servicios de aplicación y 9 puertos `typing.Protocol` | `domain/` y librería estándar |
| `src/finanzas_pwa/infrastructure/` | Repositorios SQLite WAL, migraciones, backup, Argon2, cookies, exportadores y logger JSON | `application/`, `domain/` |
| `src/finanzas_pwa/presentation/` | API REST FastAPI, esquemas Pydantic, sesión HTTP, errores y PWA estática sin CDNs | `application/`, `domain/` (solo tipos/excepciones) |
| `src/finanzas_pwa/main.py` y `cli.py` | Raíces de composición HTTP y CLI; lectura de entorno y cableado sin lógica de negocio | Todas las capas |

## 5. Modelo de datos

```mermaid
erDiagram
  USUARIOS ||--o{ GASTOS : crea_o_edita
  GASTOS ||--o{ GASTO_ETIQUETAS : tiene
  ETIQUETAS ||--o{ GASTO_ETIQUETAS : clasifica
  PLANTILLAS_RAPIDAS ||--o{ PLANTILLA_ETIQUETAS : incluye
  ETIQUETAS ||--o{ PLANTILLA_ETIQUETAS : agrupa

  USUARIOS {
    int id PK
    string username UK
    string nombre_visible
    int activo
  }
  GASTOS {
    int id PK
    string fecha
    string descripcion
    int monto_cop
    string categoria
    string beneficiario
    string pagado_por
    string metodo_pago
    int es_hormiga
  }
  ETIQUETAS {
    int id PK
    string slug UK
    string nombre_visible
    string color
  }
  PLANTILLAS_RAPIDAS {
    int id PK
    string nombre
    int monto_sugerido_cop
    string categoria
  }
```

La persistencia usa un único archivo SQLite con `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, restricciones `CHECK` en los 4 catálogos cerrados, migraciones idempotentes mediante `PRAGMA user_version` (`src/finanzas_pwa/infrastructure/migrations/001_esquema_inicial.sql`) y 5 índices sobre `gastos(fecha)`, `gastos(categoria)`, `gastos(beneficiario)`, `gastos(es_hormiga)` y `gasto_etiquetas(etiqueta_id)`.

## 6. Requisitos previos

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.12+ (verificado en 3.13.17) | Ejecutar la API FastAPI, la CLI local y la suite de pruebas en `.venv` |
| PowerShell (Windows) | 5.1+ | Ejecutar el gatekeeper `init.ps1` y `.harness/harness-check.ps1` |
| Git | 2.x | Clonar el repositorio y gestionar versiones |
| Docker / Docker Compose | Opcional (Fase 1 local) | Construir y levantar el contenedor `finanzas-pwa` mediante `Dockerfile` y `docker-compose.yml` |

**Dependencias Python fijadas en `pyproject.toml`**

| Paquete | Versión fijada | Uso |
|---|---|---|
| `fastapi` / `uvicorn` | `0.165.2` / `0.55.0` | Framework API REST y servidor ASGI en proceso único (`--workers 1`) |
| `pydantic` / `python-multipart` | `2.14.4` / `0.0.34` | Validación de esquemas HTTP y soporte interno de formularios |
| `argon2-cffi` / `itsdangerous` | `25.1.0` / `2.2.0` | Hashing de contraseñas Argon2id y firma criptográfica de cookies |
| `tzdata` | `2026.6` | Datos de zona horaria IANA (`America/Bogota`) para `zoneinfo` en Windows |
| `pytest`, `pytest-cov`, `httpx`, `ruff`, `mypy` | `9.2.0`, `7.1.0`, `0.29.0`, `0.17.6`, `2.4.1` | Pruebas, cobertura de ramas, formato, lint y tipado estricto |

## 7. Instalación y ejecución

**1. Clonar el repositorio y validar el entorno completo**

```powershell
git clone https://github.com/dsalinas601/finanzas-pwa.git
cd finanzas-pwa
python -m venv .venv
.venv\Scripts\pip.exe install -e ".[dev]"
powershell -NoProfile -ExecutionPolicy Bypass -File .\init.ps1
```

Resultado esperado: finaliza con `init.ps1: TODO OK` y código de salida `0`.

**2. Crear usuarios locales y respaldos mediante la CLI**

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe -m finanzas_pwa.cli --help
.venv\Scripts\python.exe -m finanzas_pwa.cli crear-usuario daniel --nombre Daniel
.venv\Scripts\python.exe -m finanzas_pwa.cli cambiar-password daniel
.venv\Scripts\python.exe -m finanzas_pwa.cli backup
```

Resultado esperado: `crear-usuario` y `cambiar-password` solicitan la contraseña oculta por terminal (`getpass`) sin imprimir secretos; `backup` crea un archivo consistente en `data/backups/` y emite el evento JSON `backup_creado`.

**3. Arrancar el servidor local (FastAPI + PWA)**

Copiar `.env.example` a `.env` y definir una `SECRET_KEY` aleatoria de al menos 32 caracteres. Para iniciar el servidor en PowerShell:

```powershell
$env:SECRET_KEY = .venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.venv\Scripts\uvicorn.exe --host 0.0.0.0 --port 8000 --workers 1 --log-level info --app-dir src --no-proxy-headers finanzas_pwa.main:app
```

Resultado esperado: la PWA responde en `http://127.0.0.1:8000/` y el endpoint de salud `GET http://127.0.0.1:8000/api/health` responde HTTP `200` con `{"status":"ok"}`.

**4. Alternativa con Docker Compose (opcional)**

```powershell
docker compose up --build -d
```

Resultado esperado: contenedor `finanzas-pwa` escuchando en el puerto `8000`, con `./data` montado en `/app/data` y healthcheck automático sobre `/api/health`.

## 8. Configuración

Todas las variables se documentan en `.env.example` y se validan al iniciar la aplicación desde `src/finanzas_pwa/config.py`. Nunca se deben commitear valores reales ni el archivo `.env`.

| Variable | Obligatoria | Descripción |
|---|---|---|
| `SECRET_KEY` | Sí (HTTP) | Clave de firma criptográfica para cookies de sesión; requiere al menos 32 caracteres |
| `DATABASE_PATH` | No | Ruta al archivo SQLite (por defecto `./data/finanzas.db`; en Docker `/app/data/finanzas.db`) |
| `COOKIE_SECURE` | No | Flag `Secure` de la cookie de sesión (`false` por defecto en HTTP local; `true` en HTTPS Fase 2) |
| `SESSION_DAYS` | No | Duración deslizante de la sesión en días, entero mayor o igual a 1 (por defecto `30`) |
| `LOG_LEVEL` | No | Nivel mínimo de logging JSON Lines (`DEBUG`, `INFO`, `WARNING`, `ERROR`; por defecto `INFO`) |

## 9. Pruebas

**Gatekeeper completo (estado del arnés, formato, lint, mypy, pytest y cobertura)**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\init.ps1
```

**Suite de pruebas unitarias, integración y contratos directamente**

```powershell
.venv\Scripts\pytest.exe --cov=src --cov-report=term-missing --cov-fail-under=90
```

Qué cubren: 157 pruebas automatizadas que verifican 100% de ramas en `src/finanzas_pwa/domain/*`, 99.56% de cobertura global de ramas (umbral mínimo 90%), casos de uso en memoria, persistencia transaccional y migraciones SQLite WAL, adaptadores Argon2/cookies/rate-limiter, exportadores CSV/Markdown, CLI local, API REST completa, entrega de PWA estática sin CDNs y contract tests sin mocks contra `docs/deps/raw/` y `.venv`.

Qué no cubren en Fase 1 (validación manual según `docs/verification.md`): build/ejecución en vivo de Docker Desktop, medición RSS de memoria menor o igual a 128 MB, pruebas automatizadas JavaScript/UI/E2E e instalación PWA sobre HTTPS en teléfonos reales (Fase 2).

## 10. Estructura del repositorio

```text
finanzas-pwa/
├── .env.example                 # Plantilla de las 5 variables de entorno sin secretos
├── .dockerignore                # Exclusiones de contexto Docker
├── Dockerfile                   # Imagen python:3.13-slim con uvicorn (--workers 1)
├── docker-compose.yml           # Orquestación local con volumen ./data y healthcheck
├── pyproject.toml               # Metadatos, dependencias fijadas y config de ruff/mypy/pytest
├── init.ps1                     # Gatekeeper ejecutable del proyecto (Windows PowerShell)
├── PROJECT.md                   # Identidad, stack y alcance Fase 1
├── feature_list.json            # Backlog gobernado por el arnés (12/12 done)
├── docs/
│   ├── architecture.md          # Capas, matriz de dependencias y restricciones de I/O
│   ├── conventions.md           # Convenciones de código, errores y pruebas
│   ├── verification.md          # Pasos del gatekeeper y exclusiones justificadas
│   ├── deps/                    # Contratos y capturas SHA-256 de librerías externas
│   ├── diagrams/src/            # Fuentes editables Mermaid (.mmd)
│   └── wiki/                    # Bloques generados para publicar en SharePoint
├── progress/                    # Evidencias impl_*.md, review_*.md e history.md
├── src/finanzas_pwa/
│   ├── config.py                # Carga y validación estricta de variables de entorno
│   ├── main.py                  # Raíz de composición HTTP (finanzas_pwa.main:app)
│   ├── cli.py                   # Raíz de composición CLI local (usuarios y backups)
│   ├── domain/                  # Núcleo puro: entidades, Enums, validaciones y analítica
│   ├── application/             # 9 puertos Protocol y 8 servicios de aplicación
│   ├── infrastructure/          # SQLite WAL, migraciones, Argon2, cookies, export y logs
│   └── presentation/            # Routers FastAPI, esquemas Pydantic y static/ de la PWA
└── tests/                       # Pruebas por capa (domain, application, infrastructure, presentation)
```

## 11. Decisiones y limitaciones conocidas

| Tipo | Detalle | Origen |
|---|---|---|
| Decisión | Etiquetas semilla iniciales idempotentes (`oficina`, `mercado`, `medicina`, `cafe`, `almuerzo`, `domicilio`, `transporte`, `servicios`) en paleta fija (`@supuesto §8.1`). | `progress/analysis_proyecto_completo.md` |
| Decisión | Filtro rápido del dashboard soporta `mes_actual`, `mes_anterior`, `ultimos_30_dias` y rango manual `desde`/`hasta` en `America/Bogota` (`@supuesto §8.2`). | `progress/analysis_proyecto_completo.md` |
| Decisión | Frontend 100% estático sin toolchain Node ni CDNs: CSS compilado local, JS vanilla y Chart.js v4.4.7 vendorizado en `presentation/static/vendor/chart.umd.min.js`. | `progress/impl_11.md` |
| Decisión | `Dockerfile` instala el paquete con `pip install --no-cache-dir --editable .` para conservar migraciones SQL y assets estáticos en `/app/src` sin alterar `pyproject.toml`. | `progress/impl_12.md` |
| Limitación | El rate limiter de login (`5 intentos / 15 min`) reside en memoria y se reinicia al reiniciar el proceso `uvicorn` (diseñado para proceso único `--workers 1`). | `docs/architecture.md` |
| Limitación | La instalación PWA en Android/iPhone requiere HTTPS (Fase 2 en GCP + Caddy + DuckDNS); en Fase 1 la instalación PWA se valida en `http://localhost` y en celulares se usa vía navegador en LAN. | `docs/verification.md` |
| Limitación | La validación de `Dockerfile` y `docker-compose.yml` en `init.ps1` es estática/contractual contra `uvicorn --help`; el build real con Docker Desktop se valida manualmente. | `docs/verification.md` |

## 12. Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| La app falla al arrancar indicando error de `SECRET_KEY` | Falta la variable de entorno `SECRET_KEY` o tiene menos de 32 caracteres | Definir `SECRET_KEY` en `.env` o en la sesión de PowerShell usando `secrets.token_urlsafe(48)` |
| `POST /api/auth/login` responde HTTP `429` | Se acumularon 5 intentos fallidos en 15 minutos para el mismo usuario | Esperar a que venza la ventana de 15 minutos o verificar la contraseña mediante la CLI `cambiar-password` |
| `DELETE /api/etiquetas/{id}` responde HTTP `409` | La etiqueta está referenciada por al menos un gasto o plantilla rápida | Quitar la etiqueta de los gastos y plantillas asociadas antes de eliminarla |
| `init.ps1` falla por herramienta faltante en `.venv\Scripts\` | Entorno virtual no creado o dependencias `dev` sin instalar | Crear `.venv` y ejecutar `.venv\Scripts\pip.exe install -e ".[dev]"` |
| En el celular la PWA no ofrece instalar como app en LAN | El navegador móvil exige HTTPS para instalar PWA en direcciones que no son `localhost` | Usar la app desde el navegador en Fase 1 local; la instalación móvil queda habilitada en Fase 2 con HTTPS |

## 13. Mantenimiento

Regenerar los bloques de wiki para SharePoint tras actualizar este documento:

```powershell
.venv\Scripts\python.exe C:\Users\Lina\.gemini\config\plugins\harness-core\skills\documenter\scripts\split_wiki.py --strict
```

Fuentes editables de los diagramas Mermaid: `docs/diagrams/src/` (`flujo-principal.mmd`, `arquitectura.mmd` y `modelo-datos.mmd`).

> ⚠️ NO DOCUMENTADO: canal formal de contacto o soporte operativo fuera del repositorio.
