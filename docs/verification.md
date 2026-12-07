# Verificación y Gatekeeper — finanzas_pwa

> Referencia ejecutable para `implementer`, `reviewer` y `documenter`. La única fuente de verdad técnica es la ejecución con código de salida `0` de:
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\init.ps1`

## 1. Pasos ejecutados por `init.ps1` (en orden)

Todos los comandos Python se ejecutan estrictamente con los binarios del entorno virtual local `.venv\Scripts\` (prohibido usar Python global).

| Orden | Paso | Comando exacto | Condición de éxito |
|---|---|---|---|
| 1 | Estado del arnés y contratos | `.harness\harness-check.ps1 -Root $Root -VerifyInstalled` | `exit 0` (JSON válido, `<= 1` tarea `in_progress`, archivos obligatorios, SHA-256 de `docs/deps/raw/`, coherencia con `pyproject.toml` y versiones instaladas en `.venv`) |
| 2 | Formateo (check) | `.venv\Scripts\ruff.exe format --check src tests` | `exit 0` (sin diffs de formato) |
| 3 | Linter | `.venv\Scripts\ruff.exe check src tests` | `exit 0` (reglas `E, F, I, UP, B, SIM`, `line-length = 100`) |
| 4 | Tipado estricto | `.venv\Scripts\mypy.exe --strict src` | `exit 0` (0 errores de tipo en `src/`) |
| 5 | Pruebas + cobertura global | `.venv\Scripts\pytest.exe --cov=src --cov-report=term-missing --cov-fail-under=$CoverageThreshold` | `exit 0` (todas las pruebas en verde y cobertura de ramas global `>= 90%`, sobreescribible con `COVERAGE_THRESHOLD`) |
| 6 | Cobertura de dominio | `.venv\Scripts\coverage.exe report --include="src/finanzas_pwa/domain/*" --fail-under=100` | `exit 0` (`100%` de cobertura de ramas en `src/finanzas_pwa/domain/*`) |

## 2. Umbrales de Cobertura
- **Global (`COVERAGE_THRESHOLD`):** `90%` (branch coverage activado en `pyproject.toml`: `branch = true`).
- **Dominio (`src/finanzas_pwa/domain/*`):** `100%` estricto.

## 3. Exclusiones Justificadas (Validación Manual fuera del Gatekeeper)
Según `ARCHITECTURE_BRIEF.md` §0 y §9, los siguientes aspectos **NO** son verificados automáticamente por `init.ps1` en Fase 1 y se validan manualmente cuando corresponda:
1. **Construcción y ejecución de `Dockerfile` y `docker-compose.yml`:** excluido del gatekeeper para no exigir Docker Desktop en cada corrida de `init.ps1`.
2. **Objetivo de memoria `<= 128 MB` RAM en ejecución:** objetivo de diseño arquitectónico sin test RSS automatizado.
3. **Pruebas automatizadas de frontend (JavaScript / UI / E2E):** fuera de alcance en Fase 1 (los endpoints API y la lógica de negocio quedan cubiertos por `pytest` + `httpx`).
4. **Instalación PWA real en dispositivos móviles (Android Chrome / iOS Safari):** requiere HTTPS (Fase 2 en GCP + Caddy + DuckDNS); en Fase 1 solo se valida instalación PWA en PC (`http://localhost`) y uso web normal en LAN.
