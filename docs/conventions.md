# Convenciones del proyecto — finanzas_pwa

> Fuente de verdad para `implementer` y `reviewer`. Todo lo que pueda comprobar una herramienta (linter, formatter, type checker, cobertura) está configurado en `init.ps1` y `pyproject.toml`; aquí se documenta el criterio.

## Nombres
- Archivos y módulos: `snake_case` (p. ej. `registrar_gasto.py`, `sqlite_gasto_repository.py`)
- Clases / tipos / Protocols / Enums: `PascalCase` (p. ej. `GastoRepositoryPort`, `ResumenAnalitico`)
- Funciones, métodos y variables: `snake_case`
- Constantes: `UPPER_SNAKE_CASE`
- Slugs de etiquetas: `^[a-z0-9-]{1,40}$` (minúsculas, sin tildes, `ñ` -> `n`, espacios a `-`)

## Tipado y formato
- Versión objetivo: Python `3.13` (`requires-python = ">=3.12"`, `target-version = "py312"` en Ruff).
- Tipado: `mypy --strict src` obligatorio; todas las funciones y métodos llevan anotaciones completas de parámetros y retorno. Prohibido usar `Any` injustificado o `# type: ignore` sin explicación.
- Formatter: `ruff format` (verificado en modo `--check` sobre `src` y `tests`).
- Linter: `ruff check` con reglas `["E", "F", "I", "UP", "B", "SIM"]`.
- Longitud máxima de línea: `100` caracteres (`line-length = 100` en `pyproject.toml`).

## Tests
- Ubicación: `tests/` reflejando la estructura de `src/finanzas_pwa/` (`tests/domain/`, `tests/application/`, `tests/infrastructure/`, `tests/presentation/`).
- Nombre: `test_<unidad>_<escenario>_<resultado>` (en español o técnico consistente, descriptivo).
- Trazabilidad: al menos un test por criterio de `acceptance`; el nombre o docstring referencia el `#id` de la tarea en `feature_list.json`.
- Cobertura mínima global: `90%` (`COVERAGE_THRESHOLD`, con `branch = true`).
- Cobertura mínima de dominio (`src/finanzas_pwa/domain/*`): `100%` (con `branch = true`).
- Aislamiento de pruebas: tests de `domain/` y `application/` sin disco ni red (usando dobles en memoria para puertos); tests de `infrastructure/` con SQLite en `tmp_path`; tests de `presentation/` con `httpx` / `TestClient` de FastAPI.

## Comentarios y documentación
- Comentar el **por qué**, no el qué. Sin comentarios redundantes ni código muerto comentado.
- Docstrings en español en módulos, clases, puertos y funciones públicas (estilo breve imperativo de una línea o Google-style cuando haya parámetros complejos).
- Mensajes de error de cara al usuario y al contrato HTTP siempre en español claro.

## Errores y logging
- Excepciones de dominio tipadas en `domain/` (sin acoplar a códigos HTTP); `presentation/` las traduce en un manejador único al formato `{"error": "<codigo_snake_case>", "detalle": "<mensaje en español>", "campo": "<opcional>"}` para `401`, `404`, `409`, `422` y `429`.
- Prohibido `except:` desnudo o tragar excepciones silenciosamente.
- Logging estructurado en JSON Lines hacia `stdout` únicamente desde `infrastructure/`, con campos `timestamp` (UTC ISO-8601), `nivel`, `evento`, `usuario_id` y `gasto_id` (cuando aplique).
- **Seguridad en logs:** terminantemente prohibido registrar contraseñas, hashes Argon2, `SECRET_KEY` o cookies de sesión.

## Dependencias externas y Contract Tests
- **Versiones fijadas:** versiones exactas `==` en `pyproject.toml` para runtime y dev; prohibido modificar `pyproject.toml` fuera de tareas `chore` aprobadas por el usuario.
- **Contratos en `docs/deps/`:** toda librería externa gobernada por contrato se captura exclusivamente mediante la skill `spec-deps` (`capture-dep.ps1`), nunca redactada de memoria ni editada a mano en `docs/deps/raw/`.
- **Módulo constructor / adaptador aislado:** concentrar la invocación y mapeo de parámetros de cada dependencia externa (`argon2-cffi`, `itsdangerous`, `uvicorn`, `fastapi`/`pydantic`, etc.) en su adaptador o función constructora pura dedicada, separada de la lógica de negocio y del I/O cuando aplique.
- **Contract test obligatorio:** no basta con tests unitarios mockeados ni con ejecutar `--help` vacío. Cada dependencia con contrato en `docs/deps/` debe contar con contract tests en `tests/` que verifiquen firmas/parámetros/flags emitidos contra la salida real de `--help` o `inspect.signature` de la librería instalada en `.venv`.

## Frontend estático (PWA)
- Prohibido introducir toolchain Node (`package.json`, `node_modules`) o cargar librerías/fuentes desde CDNs externos.
- CSS compilado con Tailwind standalone CLI en `src/finanzas_pwa/presentation/static/css/app.css` y Chart.js vendorizado en `src/finanzas_pwa/presentation/static/vendor/`.

## Commits
- Conventional Commits con referencia a la tarea: `feat(#12): ...`, `fix(#13): ...`, `refactor(#14): ...`, `chore(#15): ...`.
