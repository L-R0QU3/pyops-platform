from datetime import datetime, timedelta, timezone

from app.db.session import SessionLocal
from app.models import Alert, Asset, CheckResult, Event, Monitor


def _now():
    return datetime.now(timezone.utc)


def seed():
    """2 activos (1 archivado), 4 monitores y comprobaciones/eventos conocidos."""
    now = _now()
    with SessionLocal() as db:
        db.add_all([
            Asset(name="PC-1", inventory_code="INV-1", asset_type="pc"),
            Asset(name="PC-viejo", inventory_code="INV-2", asset_type="pc", is_archived=True),
        ])
        m_on = Monitor(name="Web", check_type="https", target="https://example.com", current_status="ONLINE")
        m_off = Monitor(name="API", check_type="https", target="https://example.org", current_status="OFFLINE")
        m_dis = Monitor(name="Apagado", check_type="tcp", target="example.net", port=22, current_status="OFFLINE", is_enabled=False)
        m_arch = Monitor(name="Archivado", check_type="http", target="http://example.net", current_status="ONLINE", is_archived=True)
        db.add_all([m_on, m_off, m_dis, m_arch])
        db.flush()
        # 3 ONLINE, 1 WARNING, 1 OFFLINE, 1 UNKNOWN en la ventana  -> disponibilidad = 4/5 = 80 %
        for i, st in enumerate(["ONLINE", "ONLINE", "ONLINE", "WARNING", "OFFLINE", "UNKNOWN"]):
            db.add(CheckResult(monitor_id=m_on.id, status=st, checked_at=now - timedelta(minutes=i + 1), response_time_ms=100.0 + i))
        # Una comprobación antigua: cuenta en el total histórico pero no en la ventana de 24 h
        db.add(CheckResult(monitor_id=m_on.id, status="OFFLINE", checked_at=now - timedelta(days=3)))
        ev_new = Event(monitor_id=m_off.id, event_type="WENT_OFFLINE", previous_status="ONLINE", new_status="OFFLINE", message="API caída")
        ev_info = Event(monitor_id=m_on.id, event_type="WENT_ONLINE", previous_status="OFFLINE", new_status="ONLINE", message="Web recuperada")
        db.add_all([ev_new, ev_info])
        db.add_all([Alert(monitor_id=m_off.id, severity="CRITICAL", title="API caída"),
                    Alert(monitor_id=m_on.id, severity="INFO", title="Web recuperada", is_read=True)])
        db.commit()


def test_requires_authentication(client):
    assert client.get("/api/v1/dashboard/summary").status_code == 401


def test_empty_database_returns_zeros_and_no_invented_availability(client, auth_headers):
    r = client.get("/api/v1/dashboard/summary", headers=auth_headers("viewer"))
    assert r.status_code == 200
    body = r.json()
    assert all(v == 0 for v in body["totals"].values())
    assert body["availability_percent"] is None
    assert len(body["availability_series"]) == 24
    assert all(p["availability_percent"] is None and p["checks"] == 0 for p in body["availability_series"])
    assert body["recent_events"] == [] and body["latest_checks"] == [] and body["monitors"] == []


def test_totals_exclude_archived_and_disabled_correctly(client, auth_headers):
    seed()
    t = client.get("/api/v1/dashboard/summary", headers=auth_headers("technician")).json()["totals"]
    assert t["assets"] == 1                      # el archivado no cuenta
    assert t["monitors"] == 3                    # el archivado no cuenta
    assert t["monitors_disabled"] == 1
    assert (t["monitors_online"], t["monitors_offline"]) == (1, 1)  # el deshabilitado no infla OFFLINE
    assert t["checks_total"] == 7 and t["checks_24h"] == 6
    assert t["incidents_24h"] == 1               # WENT_ONLINE no es incidente
    assert t["alerts_unread"] == 1


def test_availability_is_calculated_from_real_checks(client, auth_headers):
    seed()
    body = client.get("/api/v1/dashboard/summary", headers=auth_headers("admin")).json()
    assert body["availability_percent"] == 80.0   # (3 ONLINE + 1 WARNING) / 5 conocidas; UNKNOWN y antigua excluidas
    assert sum(p["checks"] for p in body["availability_series"]) == 5


def test_lists_are_ordered_and_include_monitor_names(client, auth_headers):
    seed()
    body = client.get("/api/v1/dashboard/summary", headers=auth_headers("viewer")).json()
    assert [c["status"] for c in body["latest_checks"]][:2] == ["ONLINE", "ONLINE"]
    assert all(c["monitor_name"] == "Web" for c in body["latest_checks"])
    assert {e["monitor_name"] for e in body["recent_events"]} == {"API", "Web"}
    assert [m["name"] for m in body["monitors"]] == ["API", "Apagado", "Web"]  # sin el archivado
