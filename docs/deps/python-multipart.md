# Contrato de Dependencia: python-multipart

- **Paquete:** `python-multipart`
- **Versión fijada:** `0.0.34`
- **Ecosistema:** `python`
- **Manifiesto:** `pyproject.toml`
- **Entorno:** `.venv`
- **Modo de verificación:** `python-metadata`
- **Binario CLI:** `<<NO_APLICA>>`
- **Archivo de captura íntegra:** `docs/deps/raw/python-multipart.txt`
- **SHA256 de captura:** `23573c21af21f3dbe9ea4be180706538f609043978b2ac556130bde9e6ed9cfa`
- **Capturado:** `2026-12-06`

## Propósito y Módulos Autorizados
- **Módulos autorizados (`docs/architecture.md`):** `src/finanzas_pwa/presentation/` (soporte interno requerido por FastAPI para formularios `multipart/form-data` y `application/x-www-form-urlencoded`). Prohibido importarlo en `domain/`, `application/` o `infrastructure/`.
- **Propósito:** dependencia de soporte de FastAPI para parseo de formularios HTTP.

## Notas de Integración y Restricciones Verificadas
- Fuente de verdad de flags, opciones `{a,b}` y firmas: consultar el volcado íntegro en `docs/deps/raw/python-multipart.txt` (prohibido editar ese archivo a mano).
- Metadatos verificados en `0.0.34` desde `.venv`.
- Flags o firmas descartadas tras pruebas reales en este proyecto: ninguna registrada.

## Requisito de Contract Test
- Concentrar el armado de flags/argumentos en una función pura constructora y verificar en `tests/` cada flag y valor emitido contra la salida real de `--help` o `inspect.signature` del entorno local (prohibido aprobar solo con mocks o con un `--help` vacío).
