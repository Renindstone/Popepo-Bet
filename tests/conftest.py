import pytest

from apuestas.config import get_settings
from apuestas.ingest import bsd, oddspapi


@pytest.fixture(autouse=True)
def no_oddspapi(monkeypatch):
    """Ninguna prueba llama a OddsPapi de verdad: cada llamada gasta cupo (250 al mes). Las que lo necesitan lo simulan."""

    def blocked(path, ttl, **params):
        raise RuntimeError(f"Una prueba intentó llamar a OddsPapi ({path}); simula `oddspapi._get`")

    monkeypatch.setattr(oddspapi, "_get", blocked)


@pytest.fixture(autouse=True)
def no_bsd(monkeypatch):
    """Ni a BSD, aunque la clave del dueño esté en `.env`."""

    def blocked(path, ttl, **params):
        raise RuntimeError(f"Una prueba intentó llamar a BSD ({path}); simula `bsd._get`")

    monkeypatch.setattr(get_settings(), "bsd_key", "")
    monkeypatch.setattr(bsd, "_get", blocked)
