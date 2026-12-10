"""Script de datos de demostración: crea datos coherentes y NUNCA toca una base con datos."""

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Alert, Asset, AutomationRun, CheckResult, Event, Monitor, User
from app.scripts import seed_demo_data as seed

PW = "DemoPyOps2026"


def count(model) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


def test_seed_creates_complete_demo_and_users_can_log_in(client):
    assert seed.main(["--password", PW]) == 0
    assert count(User) == 6 and count(Asset) == 10 and count(Monitor) == 7
    assert count(CheckResult) == 7 * seed.STEPS
    assert count(AutomationRun) >= 3
    with SessionLocal() as db:
        severities = set(db.scalars(select(Alert.severity)))
        statuses = {m.name: m.current_status for m in db.scalars(select(Monitor))}
        events = db.scalar(select(func.count()).select_from(Event))
        run_types = set(db.scalars(select(AutomationRun.task_type)))
        blocked = db.scalar(select(Monitor).where(Monitor.target == "192.168.1.50"))
    assert severities == {"INFO", "WARNING", "CRITICAL"}
    assert set(statuses.values()) == {"ONLINE", "OFFLINE", "WARNING", "UNKNOWN"}
    assert events > 0 and run_types == {"run_due_checks", "availability_summary", "cleanup_old_results"}
    assert blocked.current_status == "UNKNOWN"  # la IP privada la bloquea la política SSRF
    for email in ("admin@pyops.dev", "maria.gonzalez@pyops.dev", "ana.rojas@pyops.dev"):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": PW})
        assert r.status_code == 200, email
    assert client.post("/api/v1/auth/login", json={"email": "pedro.lagos@pyops.dev", "password": PW}).status_code == 401
    h = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'admin@pyops.dev', 'password': PW}).json()['access_token']}"}
    totals = client.get("/api/v1/dashboard/summary", headers=h).json()["totals"]
    assert totals["monitors"] == 7 and totals["checks_24h"] > 0 and totals["alerts_unread"] > 0


def test_events_follow_state_machine_one_per_change():
    seed.main(["--password", PW])
    with SessionLocal() as db:
        for m in db.scalars(select(Monitor)):
            evs = list(db.scalars(select(Event).where(Event.monitor_id == m.id).order_by(Event.created_at)))
            for a, b in zip(evs, evs[1:]):
                assert a.new_status == b.previous_status and a.new_status != b.new_status
            if evs:
                assert evs[-1].new_status == m.current_status


def test_refuses_when_database_has_data(make_user, capsys):
    make_user("tecnico@example.com", "technician")
    assert seed.main(["--password", PW]) == 1
    assert "no está vacía" in capsys.readouterr().err
    assert count(Asset) == 0 and count(Monitor) == 0 and count(User) == 1


def test_second_run_changes_nothing():
    assert seed.main(["--password", PW]) == 0
    before = (count(User), count(Asset), count(CheckResult), count(Alert))
    assert seed.main(["--password", PW]) == 1
    assert (count(User), count(Asset), count(CheckResult), count(Alert)) == before


def test_existing_admin_is_reused_without_changing_password(client, make_user):
    make_user("admin@pyops.dev", "admin", password="MiClavePropia1")
    assert seed.main(["--password", PW]) == 0
    assert count(User) == 6
    assert client.post("/api/v1/auth/login", json={"email": "admin@pyops.dev", "password": "MiClavePropia1"}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "admin@pyops.dev", "password": PW}).status_code == 401


def test_weak_password_rejected(capsys):
    assert seed.main(["--password", "debil"]) == 1
    assert count(User) == 0


def test_generated_password_is_printed_once_and_valid(client, monkeypatch, capsys):
    monkeypatch.delenv("PYOPS_DEMO_PASSWORD", raising=False)
    assert seed.main([]) == 0
    out = capsys.readouterr().out
    pw = out.split("Contraseña generada: ")[1].split()[0]
    assert client.post("/api/v1/auth/login", json={"email": "ana.rojas@pyops.dev", "password": pw}).status_code == 200
