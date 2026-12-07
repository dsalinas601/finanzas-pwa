"""Pruebas de smoke estructurales del bootstrap inicial (#0)."""

from finanzas_pwa import __version__, application, domain, infrastructure, presentation


def test_bootstrap_estructura_paquetes_importable() -> None:
    """Verifica que los paquetes de capas hexagonales se importan sin errores (#0)."""
    assert __version__ == "0.1.0"
    assert isinstance(domain.__all__, tuple)
    assert isinstance(application.__all__, tuple)
    assert isinstance(infrastructure.__all__, tuple)
    assert isinstance(presentation.__all__, tuple)
