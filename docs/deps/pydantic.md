# Contrato de Dependencia: pydantic

- **Paquete:** `pydantic`
- **Versión fijada:** `2.14.4`
- **Ecosistema:** `python`
- **Manifiesto:** `pyproject.toml`
- **Entorno:** `.venv`
- **Modo de verificación:** `python-metadata`
- **Binario CLI:** `<<NO_APLICA>>`
- **Archivo de captura íntegra:** `docs/deps/raw/pydantic.txt`
- **SHA256 de captura:** `166860fdf11215bc5c4faf1288ce01dc6d89fc2133726d483b0de21ed8a39073`
- **Capturado:** `2026-12-06`

## Propósito y Módulos Autorizados
- **Módulos autorizados (`docs/architecture.md`):** exclusivamente `src/finanzas_pwa/presentation/` (esquemas HTTP de entrada/salida). **Terminantemente prohibido** importarlo en `domain/`, `application/` o `infrastructure/`.
- **Propósito:** validación y serialización de payloads HTTP en la capa de presentación antes de delegar en los casos de uso y entidades puras del dominio.

## Notas de Integración y Restricciones Verificadas
- Fuente de verdad de flags, opciones `{a,b}` y firmas: consultar el volcado íntegro en `docs/deps/raw/pydantic.txt` (prohibido editar ese archivo a mano).
- Símbolos inspeccionados en `2.14.4`: `BaseModel`, `Field`, `ConfigDict`, `field_validator`.
- Flags o firmas descartadas tras pruebas reales en este proyecto: ninguna registrada.

## Requisito de Contract Test
- Concentrar el armado de flags/argumentos en una función pura constructora y verificar en `tests/` cada flag y valor emitido contra la salida real de `--help` o `inspect.signature` del entorno local (prohibido aprobar solo con mocks o con un `--help` vacío).
