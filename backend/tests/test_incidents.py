import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.ratelimit import RateLimiter
from app.db.session import SessionLocal
from app.models import Alert, AuditLog, CheckResult, Event
from app.monitoring.engine import CheckOutcome
from app.monitoring.registry import running
from app.monitoring.runner import run_due_checks
from app.services import monitors as service


def out(status, **kw):
    return CheckOutcome(status, error_message=kw.pop("error_message", None), **kw)


def counts():
    with SessionLocal() as db:
        return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Event, Alert, CheckResult))


def events():
    with SessionLocal() as db:
        return [(e.event_type, e.previous_status, e.new_status) for e in db.scalars(select(Event).order_by(Event.id))]


def alerts():
    with SessionLocal() as db:
        return [(a.severity, a.is_read) for a in db.scalars(select(Alert).order_by(Alert.id))]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    running.clear()
    monkeypatch.setattr(get_settings(), "manual_check_cooldown_seconds", 0)
    monkeypatch.setattr(service, "manual_check_limiter", RateLimiter(1000, 60))


# --------------------------------------------------------------------------- transiciones con la base de datos
def test_full_lifecycle_creates_one_event_and_alert_per_state_change(add_monitor):
    mid = add_monitor(name="API")
    sequence = ["ONLINE", "ONLINE", "OFFLINE", "OFFLINE", "OFFLINE", "OFFLINE", "ONLINE", "ONLINE",
                "WARNING", "WARNING", "ONLINE", "UNKNOWN", "UNKNOWN", "ONLINE"]
    for status in sequence:
        service.record_result(mid, out(status, error_message="falla" if status != "ONLINE" else None))
    assert events() == [
        ("WENT_OFFLINE", "ONLINE", "OFFLINE"), ("WENT_ONLINE", "OFFLINE", "ONLINE"),
        ("WARNING_DETECTED", "ONLINE", "WARNING"), ("WENT_ONLINE", "WARNING", "ONLINE"),
        ("EXECUTION_ERROR", "ONLINE", "UNKNOWN"), ("WENT_ONLINE", "UNKNOWN", "ONLINE"),
    ]
    assert [s for s, _ in alerts()] == ["CRITICAL", "INFO", "WARNING", "INFO", "WARNING", "INFO"]
    assert counts()[2] == len(sequence)  # TODAS las comprobaciones se guardan; solo los cambios generan eventos


def test_first_ever_online_check_is_silent_baseline(add_monitor):
    mid = add_monitor()
    rec = service.record_result(mid, out("ONLINE"))
    assert (rec.event_id, rec.alert_id) == (None, None) and counts() == (0, 0, 1)


@pytest.mark.parametrize("first,expected", [("OFFLINE", "WENT_OFFLINE"), ("WARNING", "WARNING_DETECTED"), ("UNKNOWN", "EXECUTION_ERROR")])
def test_first_check_with_a_problem_is_reported(add_monitor, first, expected):
    mid = add_monitor()
    rec = service.record_result(mid, out(first, error_message="problema"))
    assert rec.event_id and rec.alert_id and events()[0][0] == expected
    service.record_result(mid, out(first))  # repetirlo no genera nada nuevo
    assert counts()[:2] == (1, 1)


def test_recorded_check_exposes_event_and_alert_ids_only_on_transition(add_monitor):
    mid = add_monitor(current_status="ONLINE", last_checked_at=datetime.now(timezone.utc) - timedelta(minutes=1))
    down = service.record_result(mid, out("OFFLINE"))
    assert (down.previous_status, down.new_status) == ("ONLINE", "OFFLINE") and down.event_id and down.alert_id
    again = service.record_result(mid, out("OFFLINE"))
    assert again.event_id is None and again.alert_id is None


def test_alert_is_linked_to_its_event_and_starts_unread(add_monitor):
    mid = add_monitor(name="Base de datos", current_status="ONLINE", last_checked_at=datetime.now(timezone.utc))
    service.record_result(mid, out("OFFLINE", error_message="Connection refused"))
    with SessionLocal() as db:
        ev, al = db.scalars(select(Event)).one(), db.scalars(select(Alert)).one()
    assert al.event_id == ev.id and al.monitor_id == mid and al.is_read is False and al.severity == "CRITICAL"
    assert "Base de datos" in al.title and "Connection refused" in al.description
    assert ev.message == al.description


def test_status_change_is_audited_with_system_actor_only_on_transitions(add_monitor):
    mid = add_monitor(current_status="ONLINE", last_checked_at=datetime.now(timezone.utc))
    service.record_result(mid, out("ONLINE"))
    service.record_result(mid, out("OFFLINE"))
    service.record_result(mid, out("OFFLINE"))
    with SessionLocal() as db:
        logs = db.scalars(select(AuditLog).where(AuditLog.action == "monitor_status_changed")).all()
    assert len(logs) == 1 and logs[0].user_id is None and logs[0].entity_id == str(mid)
    assert (logs[0].details["from"], logs[0].details["to"]) == ("ONLINE", "OFFLINE")


def test_concurrent_checks_of_the_same_monitor_never_duplicate_the_event(add_monitor):
    mid = add_monitor(current_status="ONLINE", last_checked_at=datetime.now(timezone.utc))
    barrier = threading.Barrier(4)

    def work(_):
        barrier.wait()
        return service.record_result(mid, out("OFFLINE", error_message="caído"))

    with ThreadPoolExecutor(4) as pool:
        recs = list(pool.map(work, range(4)))
    assert counts() == (1, 1, 4)  # 4 resultados, 1 solo evento y 1 sola alerta
    assert sum(1 for r in recs if r.event_id) == 1


def test_editing_the_target_resets_the_baseline(client, auth_headers, fake_dns, add_monitor):
    h = auth_headers("technician")
    fake_dns.set("example.com", ["93.184.216.34"])
    fake_dns.set("api.example.org", ["93.184.216.35"])
    mid = client.post("/api/v1/monitors", json={"name": "Web", "check_type": "https", "target": "https://example.com/"}, headers=h).json()["id"]
    service.record_result(mid, out("OFFLINE"))
    assert counts()[:2] == (1, 1)
    client.patch(f"/api/v1/monitors/{mid}", json={"target": "https://api.example.org/"}, headers=h)  # estado -> UNKNOWN sin historial
    rec = service.record_result(mid, out("ONLINE"))
    assert rec.event_id is None and counts()[:2] == (1, 1)  # el estado viejo ya no aplica: línea base silenciosa


async def test_background_scheduler_generates_one_event_for_repeated_failures(add_monitor):
    mid = add_monitor(current_status="ONLINE", last_checked_at=datetime.now(timezone.utc) - timedelta(minutes=5))

    async def failing(spec):
        return out("OFFLINE", error_message="Tiempo de espera agotado")

    for _ in range(3):
        assert await run_due_checks(checker=failing) == 1
        with SessionLocal() as db:  # volver a dejarlo vencido para simular el siguiente ciclo
            from app.models import Monitor

            db.get(Monitor, mid).next_check_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
    assert counts() == (1, 1, 3)


def test_manual_check_endpoint_creates_event_on_first_change_only(client, auth_headers, fake_dns, monkeypatch):
    h = auth_headers("technician")
    fake_dns.set("example.com", ["93.184.216.34"])
    mid = client.post("/api/v1/monitors", json={"name": "Web", "check_type": "https", "target": "https://example.com/"}, headers=h).json()["id"]

    async def fake(spec, *a, **k):
        return out("OFFLINE", http_status=500, error_message="El servidor respondió HTTP 500")

    monkeypatch.setattr("app.api.v1.monitors.perform_check", fake)
    for _ in range(3):
        assert client.post(f"/api/v1/monitors/{mid}/check", headers=h).status_code == 200
    assert counts() == (1, 1, 3)


# --------------------------------------------------------------------------------------------------- API de eventos
def seed_incidents(add_monitor):
    """2 monitores con una caída + recuperación (a) y una advertencia (b)."""
    a = add_monitor(name="Alfa", current_status="ONLINE", last_checked_at=datetime.now(timezone.utc))
    b = add_monitor(name="Beta", current_status="ONLINE", last_checked_at=datetime.now(timezone.utc))
    service.record_result(a, out("OFFLINE", error_message="caído"))
    service.record_result(b, out("WARNING", error_message="lento"))
    service.record_result(a, out("ONLINE"))
    return a, b


def test_incident_endpoints_require_authentication(client):
    for path in ("/events", "/alerts", "/alerts/unread-count", "/history"):
        assert client.get(f"/api/v1{path}").status_code == 401
    assert client.patch("/api/v1/alerts/1", json={"is_read": True}).status_code == 401
    assert client.post("/api/v1/alerts/mark-all-read").status_code == 401


def test_events_list_order_names_and_filters(client, auth_headers, add_monitor):
    a, b = seed_incidents(add_monitor)
    h = auth_headers("viewer")
    page = client.get("/api/v1/events", headers=h).json()
    assert [(e["monitor_name"], e["event_type"]) for e in page["items"]] == [("Alfa", "WENT_ONLINE"), ("Beta", "WARNING_DETECTED"), ("Alfa", "WENT_OFFLINE")]  # recientes primero
    assert page["total"] == 3 and page["pages"] == 1
    assert page["items"][0]["previous_status"] == "OFFLINE" and page["items"][0]["new_status"] == "ONLINE"
    types = lambda **p: [e["event_type"] for e in client.get("/api/v1/events", params=p, headers=h).json()["items"]]
    assert types(monitor_id=a) == ["WENT_ONLINE", "WENT_OFFLINE"]
    assert types(event_type="WARNING_DETECTED") == ["WARNING_DETECTED"]
    assert types(monitor_id=b, event_type="WENT_OFFLINE") == []
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert types(since=future) == [] and len(types(since=past)) == 3 and types(until=past) == []
    assert client.get("/api/v1/events?event_type=raro", headers=h).status_code == 422
    assert client.get("/api/v1/events?page_size=101", headers=h).status_code == 422
    assert client.get("/api/v1/events?page=0", headers=h).status_code == 422
    assert client.get("/api/v1/events?page_size=2&page=2", headers=h).json()["items"][0]["event_type"] == "WENT_OFFLINE"


def test_naive_datetime_filters_are_treated_as_utc(client, auth_headers, add_monitor):
    seed_incidents(add_monitor)
    h = auth_headers("viewer")
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).replace(tzinfo=None).isoformat()
    assert client.get("/api/v1/events", params={"since": tomorrow}, headers=h).json()["total"] == 0


# --------------------------------------------------------------------------------------------------- API de alertas
def test_alerts_list_filters_and_unread_count(client, auth_headers, add_monitor):
    a, _ = seed_incidents(add_monitor)
    h = auth_headers("viewer")
    page = client.get("/api/v1/alerts", headers=h).json()
    assert [(x["severity"], x["monitor_name"], x["is_read"]) for x in page["items"]] == [("INFO", "Alfa", False), ("WARNING", "Beta", False), ("CRITICAL", "Alfa", False)]
    assert page["items"][0]["event_id"] and "Alfa" in page["items"][0]["title"]
    sev = lambda **p: [x["severity"] for x in client.get("/api/v1/alerts", params=p, headers=h).json()["items"]]
    assert sev(severity="CRITICAL") == ["CRITICAL"] and sev(monitor_id=a) == ["INFO", "CRITICAL"]
    assert sev(unread="true") == ["INFO", "WARNING", "CRITICAL"] and sev(unread="false") == []
    assert client.get("/api/v1/alerts?severity=ALTA", headers=h).status_code == 422
    assert client.get("/api/v1/alerts/unread-count", headers=h).json() == {"unread": 3}


def test_only_technician_or_admin_can_change_read_state(client, auth_headers, add_monitor):
    seed_incidents(add_monitor)
    view, tech = auth_headers("viewer"), auth_headers("technician")
    alert_id = client.get("/api/v1/alerts", headers=view).json()["items"][0]["id"]
    assert client.patch(f"/api/v1/alerts/{alert_id}", json={"is_read": True}, headers=view).status_code == 403
    assert client.post("/api/v1/alerts/mark-all-read", headers=view).status_code == 403
    assert client.get("/api/v1/alerts/unread-count", headers=view).json()["unread"] == 3  # no cambió
    r = client.patch(f"/api/v1/alerts/{alert_id}", json={"is_read": True}, headers=tech)
    assert r.status_code == 200 and r.json()["is_read"] is True and r.json()["monitor_name"] == "Alfa"
    assert client.get("/api/v1/alerts/unread-count", headers=tech).json()["unread"] == 2
    back = client.patch(f"/api/v1/alerts/{alert_id}", json={"is_read": False}, headers=tech)
    assert back.json()["is_read"] is False and client.get("/api/v1/alerts/unread-count", headers=tech).json()["unread"] == 3


def test_alert_update_validation_and_404(client, auth_headers, add_monitor):
    seed_incidents(add_monitor)
    h = auth_headers("technician")
    assert client.patch("/api/v1/alerts/99999", json={"is_read": True}, headers=h).status_code == 404
    assert client.patch("/api/v1/alerts/1", json={}, headers=h).status_code == 422
    assert client.patch("/api/v1/alerts/1", json={"is_read": "quizás"}, headers=h).status_code == 422
    assert client.patch("/api/v1/alerts/1", json={"is_read": True, "severity": "INFO"}, headers=h).status_code == 422  # campos extra rechazados


def test_mark_all_read_with_optional_scope(client, auth_headers, add_monitor):
    a, b = seed_incidents(add_monitor)
    h = auth_headers("technician")
    assert client.post("/api/v1/alerts/mark-all-read?severity=CRITICAL", headers=h).json() == {"updated": 1}
    assert client.post(f"/api/v1/alerts/mark-all-read?monitor_id={b}", headers=h).json() == {"updated": 1}
    assert client.get("/api/v1/alerts/unread-count", headers=h).json()["unread"] == 1
    assert client.post("/api/v1/alerts/mark-all-read", headers=h).json() == {"updated": 1}
    assert client.post("/api/v1/alerts/mark-all-read", headers=h).json() == {"updated": 0}  # idempotente
    assert client.get("/api/v1/alerts/unread-count", headers=h).json()["unread"] == 0


def test_events_and_alerts_survive_monitor_archiving(client, auth_headers, add_monitor):
    a, _ = seed_incidents(add_monitor)
    h = auth_headers("technician")
    client.delete(f"/api/v1/monitors/{a}", headers=h)
    items = client.get("/api/v1/events", params={"monitor_id": a}, headers=h).json()["items"]
    assert len(items) == 2 and items[0]["monitor_name"] == "Alfa"


def test_dashboard_reflects_incidents_and_unread_alerts(client, auth_headers, add_monitor):
    seed_incidents(add_monitor)
    h = auth_headers("technician")
    d = client.get("/api/v1/dashboard/summary", headers=h).json()
    assert d["totals"]["incidents_24h"] == 2 and d["totals"]["alerts_unread"] == 3  # caída + advertencia; la recuperación no es incidente
    assert [e["event_type"] for e in d["recent_events"]][:1] == ["WENT_ONLINE"]
    client.post("/api/v1/alerts/mark-all-read", headers=h)
    assert client.get("/api/v1/dashboard/summary", headers=h).json()["totals"]["alerts_unread"] == 0


# ---------------------------------------------------------------------------------------------- historial global
def test_global_history_filters_order_and_names(client, auth_headers, add_monitor):
    a, b = add_monitor(name="Alfa"), add_monitor(name="Beta")
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for mid, status, mins in [(a, "ONLINE", 1), (a, "OFFLINE", 2), (b, "ONLINE", 3), (b, "WARNING", 90), (a, "ONLINE", 60 * 24 * 5)]:
            db.add(CheckResult(monitor_id=mid, status=status, response_time_ms=10.0, checked_at=now - timedelta(minutes=mins)))
        db.commit()
    h = auth_headers("viewer")
    page = client.get("/api/v1/history", headers=h).json()
    assert page["total"] == 5 and [(i["monitor_name"], i["status"]) for i in page["items"]][:3] == [("Alfa", "ONLINE"), ("Alfa", "OFFLINE"), ("Beta", "ONLINE")]
    got = lambda **p: client.get("/api/v1/history", params=p, headers=h).json()
    assert got(monitor_id=b)["total"] == 2 and got(status="OFFLINE")["total"] == 1
    assert got(since=(now - timedelta(hours=2)).isoformat())["total"] == 4
    window = got(since=(now - timedelta(days=1)).isoformat(), until=(now - timedelta(minutes=30)).isoformat())
    assert [(i["monitor_name"], i["status"]) for i in window["items"]] == [("Beta", "WARNING")]  # solo la de hace 90 min cae en la ventana
    assert got(page_size=2, page=3)["items"][0]["status"] == "ONLINE" and got(page_size=2)["pages"] == 3
    assert client.get("/api/v1/history?status=raro", headers=h).status_code == 422
    assert client.get("/api/v1/history", headers=auth_headers("technician")).status_code == 200


def test_global_history_empty_shape(client, auth_headers):
    assert client.get("/api/v1/history", headers=auth_headers("viewer")).json() == {"items": [], "total": 0, "page": 1, "page_size": 20, "pages": 0}
