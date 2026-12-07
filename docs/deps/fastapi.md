# Contrato de Dependencia: fastapi

- **Paquete:** `fastapi`
- **Versión fijada:** `0.165.2`
- **Ecosistema:** `python`
- **Manifiesto:** `pyproject.toml`
- **Entorno:** `.venv`
- **Modo de verificación:** `python-metadata`
- **Binario CLI:** `<<NO_APLICA>>`
- **Archivo de captura íntegra:** `docs/deps/raw/fastapi.txt`
- **SHA256 de captura:** `5e8aefaf00d23bfe7c7a4dac8e9a73f54a9e5eee9702a0fa3779db034d4375bc`
- **Capturado:** `2026-12-06`

## Propósito y Módulos Autorizados
- **Módulos autorizados (`docs/architecture.md`):** `src/finanzas_pwa/presentation/` y raíz de composición `src/finanzas_pwa/main.py`. Prohibido importarlo en `domain/`, `application/` o `infrastructure/`.
- **Propósito:** exponer los endpoints REST de la API, el middleware de sesión basado en cookies, el manejador único de errores HTTP (`401`, `404`, `409`, `422`, `429`) y los archivos estáticos de la PWA.

## Notas de Integración y Restricciones Verificadas
- Fuente de verdad de flags, opciones `{a,b}` y firmas: consultar el volcado íntegro en `docs/deps/raw/fastapi.txt` (prohibido editar ese archivo a mano).
- Símbolos inspeccionados en `0.165.2`: `FastAPI`, `APIRouter`, `Depends`, `Request`, `Response`, `HTTPException`.
- Flags o firmas descartadas tras pruebas reales en este proyecto: ninguna registrada.

## Requisito de Contract Test
- Concentrar el armado de flags/argumentos en una función pura constructora y verificar en `tests/` cada flag y valor emitido contra la salida real de `--help` o `inspect.signature` del entorno local (prohibido aprobar solo con mocks o con un `--help` vacío).
