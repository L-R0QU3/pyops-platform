import os

# Variables mínimas para que Settings cargue en pruebas (BD de pruebas separada).
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://pyops:pyops_dev_pw@localhost:5432/pyops_test"
)
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-test-secret"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["ENVIRONMENT"] = "test"

import threading  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402

PASSWORD = "ClaveSegura123"


@pytest.fixture(scope="session", autouse=True)
def _migrated_database():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def _clean_tables(_migrated_database):
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE users, audit_logs, assets, monitors, check_results, events, alerts, automation_runs, automation_tasks, revoked_tokens, demo_requests "
            "RESTART IDENTITY CASCADE"
        ))
    from app.services.automations import ensure_default_tasks_standalone

    ensure_default_tasks_standalone()  # las 3 tareas predefinidas, como tras la migración
    from app.api.v1.auth import reset_login_limits

    reset_login_limits()
    from app.api.v1.demo_requests import reset_demo_limits

    reset_demo_limits()  # los límites de login viven en memoria: cada prueba empieza de cero
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_user():
    def _make(email: str, role: str = "viewer", password: str = PASSWORD, is_active: bool = True) -> User:
        with SessionLocal() as db:
            role_row = db.scalar(select(Role).where(Role.name == role))
            user = User(
                email=email, full_name=f"Usuario {role}", hashed_password=hash_password(password),
                role_id=role_row.id, is_active=is_active,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user

    return _make


@pytest.fixture
def auth_headers(client, make_user):
    def _headers(role: str = "admin", email: str | None = None) -> dict:
        email = email or f"{role}@example.com"
        make_user(email, role)
        r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _headers


class FakeDNS:
    """Sustituye al resolvedor: pruebas deterministas y sin red."""

    def __init__(self):
        self.answers: dict[str, list] = {}
        self.calls: list[str] = []

    def set(self, host: str, *answers):
        """set("h", ["1.2.3.4"]) = respuesta fija; set("h", [a], [b]) = una respuesta distinta por consulta (la última se repite)."""
        self.answers[host] = list(answers)

    def _lookup(self, host: str) -> list[str]:
        from app.monitoring.resolver import ResolutionError

        self.calls.append(host)
        seq = self.answers.get(host)
        if not seq:
            raise ResolutionError(f"No se pudo resolver {host}")
        nth = sum(1 for h in self.calls if h == host) - 1
        return list(seq[min(nth, len(seq) - 1)])

    async def resolve(self, host, timeout=3.0):
        return self._lookup(host)

    def resolve_sync(self, host, timeout=3.0):
        return self._lookup(host)


@pytest.fixture
def fake_dns(monkeypatch):
    from app.monitoring import resolver

    dns = FakeDNS()
    monkeypatch.setattr(resolver, "resolve", dns.resolve)
    monkeypatch.setattr(resolver, "resolve_sync", dns.resolve_sync)
    return dns


# ---- servidor HTTP local para pruebas (rutas: /ok /missing /boom /slow /warm /redir /loop /to-metadata /to-ftp /big)
class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code, body=b"", headers=None):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.hits.append((self.path, self.headers.get("Host"), self.headers.get("User-Agent")))
        try:
            if self.path == "/ok":
                self._send(200, b"ok")
            elif self.path == "/missing":
                self._send(404, b"no")
            elif self.path == "/boom":
                self._send(500, b"error")
            elif self.path == "/slow":
                time.sleep(3)
                self._send(200, b"ok")
            elif self.path == "/warm":
                time.sleep(0.4)
                self._send(200, b"ok")
            elif self.path == "/redir":
                self._send(302, headers={"Location": "/ok"})
            elif self.path == "/loop":
                self._send(302, headers={"Location": "/loop"})
            elif self.path == "/to-metadata":
                self._send(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})
            elif self.path == "/to-ftp":
                self._send(302, headers={"Location": "ftp://example.com/x"})
            elif self.path == "/big":
                self.send_response(200)
                self.send_header("Content-Length", str(8_000_000))
                self.send_header("Connection", "close")
                self.end_headers()
                chunk = b"x" * 65536
                for _ in range(8_000_000 // 65536):
                    self.wfile.write(chunk)
            else:
                self._send(404)
        except (BrokenPipeError, ConnectionResetError):
            pass


@pytest.fixture
def http_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.hits = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()




@pytest.fixture
def add_monitor():
    """Inserta un monitor directamente en la BD (por defecto: habilitado y vencido). Devuelve su id."""
    from app.models import Monitor

    def _add(**kw) -> int:
        data = dict(
            name="Monitor", check_type="https", target="https://example.com/", interval_seconds=60, timeout_seconds=5,
            current_status="UNKNOWN", is_enabled=True, is_archived=False,
            next_check_at=datetime.now(timezone.utc) - timedelta(seconds=5),
        )
        data.update(kw)
        with SessionLocal() as db:
            m = Monitor(**data)
            db.add(m)
            db.commit()
            return m.id

    return _add
