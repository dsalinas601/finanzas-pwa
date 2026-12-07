# Contrato de Dependencia: argon2-cffi

- **Paquete:** `argon2-cffi`
- **Versión fijada:** `25.1.0`
- **Ecosistema:** `python`
- **Manifiesto:** `pyproject.toml`
- **Entorno:** `.venv`
- **Modo de verificación:** `python-metadata`
- **Binario CLI:** `<<NO_APLICA>>`
- **Archivo de captura íntegra:** `docs/deps/raw/argon2-cffi.txt`
- **SHA256 de captura:** `64a606efc5141976e527f23e24b543bdbe053ab6d28254394d50c552c901a088`
- **Capturado:** `2026-12-06`

## Propósito y Módulos Autorizados
- **Módulos autorizados (`docs/architecture.md`):** exclusivamente `src/finanzas_pwa/infrastructure/` (`Argon2PasswordHasher`, implementando el puerto `PasswordHasherPort`). Prohibido importarlo en `domain/`, `application/` o `presentation/`.
- **Propósito:** hashing y verificación segura de contraseñas de usuarios locales mediante Argon2id.

## Notas de Integración y Restricciones Verificadas
- Fuente de verdad de flags, opciones `{a,b}` y firmas: consultar el volcado íntegro en `docs/deps/raw/argon2-cffi.txt` (prohibido editar ese archivo a mano).
- Símbolos inspeccionados en `25.1.0`: `argon2.PasswordHasher`, `argon2.exceptions.VerifyMismatchError`.
- Flags o firmas descartadas tras pruebas reales en este proyecto: ninguna registrada.

## Requisito de Contract Test
- Concentrar el armado de flags/argumentos en una función pura constructora y verificar en `tests/` cada flag y valor emitido contra la salida real de `--help` o `inspect.signature` del entorno local (prohibido aprobar solo con mocks o con un `--help` vacío).
