# Contrato de Dependencia: uvicorn

- **Paquete:** `uvicorn`
- **Versión fijada:** `0.55.0`
- **Ecosistema:** `python`
- **Manifiesto:** `pyproject.toml`
- **Entorno:** `.venv`
- **Modo de verificación:** `python-cli-version`
- **Binario CLI:** `uvicorn`
- **Archivo de captura íntegra:** `docs/deps/raw/uvicorn.txt`
- **SHA256 de captura:** `514d0cd39219e8773db8c66b946f96463a3e19ba8c0cd1e1d0cb0fe356a19e97`
- **Capturado:** `2026-12-06`

## Propósito y Módulos Autorizados
- **Módulos autorizados (`docs/architecture.md`):** raíz de composición `src/finanzas_pwa/main.py` y comando de arranque ASGI del servidor HTTP local/Docker. Prohibido importarlo en `domain/`, `application/` o `infrastructure/`.
- **Propósito:** servir la aplicación ASGI FastAPI (`src/finanzas_pwa/main.py:app`) en un único proceso (`--workers 1`) compatible con el objetivo de memoria `<= 128 MB` RAM en Fase 1 local y futuro despliegue en GCP `e2-micro`.

## Notas de Integración y Restricciones Verificadas
- Fuente de verdad de flags, opciones `{a,b}` y firmas: consultar el volcado íntegro en `docs/deps/raw/uvicorn.txt` (prohibido editar ese archivo a mano).
- Flags verificadas en `0.55.0`: `--host`, `--port`, `--workers`, `--log-level [critical|error|warning|info|debug|trace]`, `--proxy-headers / --no-proxy-headers`, `--app-dir`, `--factory`.
- Flags o firmas descartadas tras pruebas reales en este proyecto: ninguna registrada.

## Requisito de Contract Test
- Concentrar el armado de flags/argumentos en una función pura constructora y verificar en `tests/` cada flag y valor emitido contra la salida real de `--help` o `inspect.signature` del entorno local (prohibido aprobar solo con mocks o con un `--help` vacío).
