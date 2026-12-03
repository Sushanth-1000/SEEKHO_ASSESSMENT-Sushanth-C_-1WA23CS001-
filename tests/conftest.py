import pytest

from app import llm


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Tests check our own logic, so they never call the real model (fast, no key needed)."""
    monkeypatch.setattr(llm, "API_KEY", "")
