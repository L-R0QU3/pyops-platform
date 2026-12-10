"""Preparación para producción: IP real tras proxies, endpoint para cron externo, CORS y documentación."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from starlette.requests import Request

from app.core.config import Settings, get_settings
from app.core.net import client_ip
from app.db.session import SessionLocal
from app.models import AuditLog

URL = "postgresql+psycopg://u:p@localhost/db"
KEY = "k" * 40
SECRET = "s" * 40


def _request(xff: list[str] | None, peer: str = "10.0.0.9") -> Request:
    headers = [(b"x-forwarded-for", v.encode()) for v in (xff or [])]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


@pytest.fixture
def settings(monkeypatch):
    def _set(**kw):
        s = get_settings()
        for k, v in kw.items():
            monkeypatch.setattr(s, k, v)
        return s
    return _set


# ----------------------------------------------------------------------------------------------- IP tras el proxy
def test_without_trusted_proxies_uses_connection_ip(settings):
    settings(trusted_proxy_hops=0)
    assert client_ip(_request(["1.2.3.4"])) == "10.0.0.9"


def test_one_hop_takes_rightmost_entry_not_the_spoofable_first(settings):
    settings(trusted_proxy_hops=1)
    assert client_ip(_request(["6.6.6.6, 203.0.113.7"])) == "203.0.113.7"  # 6.6.6.6 lo inventó el cliente
    assert client_ip(_request(["6.6.6.6", "203.0.113.7"])) == "203.0.113.7"  # varias cabeceras
    settings(trusted_proxy_hops=2)
    assert client_ip(_request(["6.6.6.6, 203.0.113.7, 172.16.0.1"])) == "203.0.113.7"


def test_missing_or_garbage_header_falls_back_to_peer(settings):
    settings(trusted_proxy_hops=1)
    assert client_ip(_request(None)) == "10.0.0.9"
    assert client_ip(_request(["no-es-una-ip"])) == "10.0.0.9"
    settings(trusted_proxy_hops=2)
    assert client_ip(_request(["203.0.113.7"])) == "10.0.0.9"


def test_login_audit_records_real_ip_behind_proxy(client, make_user, settings):
    settings(trusted_proxy_hops=1)
    make_user("a@example.com")
    client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "ClaveSegura123"},
                headers={"X-Forwarded-For": "6.6.6.6, 198.51.100.20"})
    with SessionLocal() as db:
        log = db.scalar(select(AuditLog).where(AuditLog.action == "login_success"))
    assert log.details["ip"] == "198.51.100.20"


def test_spoofed_xff_cannot_dodge_ip_limit(client, make_user, settings, monkeypatch):
    from app.api.v1 import auth as auth_module
    from app.core.ratelimit import RateLimiter

    settings(trusted_proxy_hops=1)
    monkeypatch.setattr(auth_module, "login_ip_attempts", RateLimiter(2, window_seconds=60))
    for i in range(2):
        client.post("/api/v1/auth/login", json={"email": f"x{i}@example.com", "password": "malamala1"},
                    headers={"X-Forwarded-For": f"9.9.9.{i}, 198.51.100.20"})
    r = client.post("/api/v1/auth/login", json={"email": "x9@example.com", "password": "malamala1"},
                    headers={"X-Forwarded-For": "1.1.1.1, 198.51.100.20"})
    assert r.status_code == 429


# --------------------------------------------------------------------------------------------- endpoint para cron
def test_run_due_disabled_without_secret(client, settings):
    settings(cron_secret="")
    assert client.post("/api/v1/internal/run-due", headers={"X-Cron-Secret": "x"}).status_code == 404


def test_run_due_requires_correct_secret(client, settings):
    settings(cron_secret=SECRET)
    assert client.post("/api/v1/internal/run-due").status_code == 401
    assert client.post("/api/v1/internal/run-due", headers={"X-Cron-Secret": "otro" * 10}).status_code == 401


def test_run_due_runs_due_tasks(client, settings):
    settings(cron_secret=SECRET)
    r = client.post("/api/v1/internal/run-due", headers={"X-Cron-Secret": SECRET})
    assert r.status_code == 200
    assert r.json()["claimed"] >= 1  # la tarea de monitoreo nace vencida
    again = client.post("/api/v1/internal/run-due", headers={"X-Cron-Secret": SECRET})
    assert again.json()["claimed"] == 0  # ya no está vencida: no se duplica


def test_run_due_not_in_openapi(client):
    assert "/api/v1/internal/run-due" not in client.get("/api/v1/openapi.json").json()["paths"]


# ------------------------------------------------------------------------------------------------- configuración
def test_short_cron_secret_rejected():
    with pytest.raises(ValidationError):
        Settings(database_url=URL, secret_key=KEY, cron_secret="corto")
    assert Settings(database_url=URL, secret_key=KEY, cron_secret="").cron_secret == ""


def test_wildcard_cors_rejected_in_production():
    with pytest.raises(ValidationError):
        Settings(database_url=URL, secret_key=KEY, environment="production", cors_origins="*")
    assert Settings(database_url=URL, secret_key=KEY, environment="production", cors_origins="https://pyops.vercel.app")


def test_proxy_hops_range():
    with pytest.raises(ValidationError):
        Settings(database_url=URL, secret_key=KEY, trusted_proxy_hops=9)


def test_cors_allows_configured_vercel_origin(client):
    origin = get_settings().cors_origins_list[0]
    r = client.options("/api/v1/auth/login", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == origin
    r = client.options("/api/v1/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_origin_regex_for_vercel_previews(monkeypatch):
    """La regex se lee al crear la app: se comprueba con una app nueva."""
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"https://pyops-[a-z0-9-]+\.vercel\.app")
    get_settings.cache_clear()
    try:
        import importlib

        import app.main as main_module

        fresh = importlib.reload(main_module).app
        c = TestClient(fresh)
        ok = c.options("/api/v1/health", headers={"Origin": "https://pyops-git-main-roque.vercel.app", "Access-Control-Request-Method": "GET"})
        bad = c.options("/api/v1/health", headers={"Origin": "https://pyops.vercel.app.evil.com", "Access-Control-Request-Method": "GET"})
        assert ok.headers.get("access-control-allow-origin") == "https://pyops-git-main-roque.vercel.app"
        assert "access-control-allow-origin" not in bad.headers
    finally:
        monkeypatch.delenv("CORS_ORIGIN_REGEX")
        get_settings.cache_clear()
        importlib.reload(main_module)
