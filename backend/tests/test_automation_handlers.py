from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.automation.handlers import availability_summary, cleanup_old_results, run_checks
from app.automation.registry import TASK_TYPES, default_config
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Alert, Asset, AuditLog, AutomationRun, CheckResult, Event, Monitor

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731
ago = lambda **kw: NOW() - timedelta(**kw)  # noqa: E731
CLEAN_CFG = default_config(TASK_TYPES["cleanup_old_results"])  # 90 / 365 / 90 días
SUM_CFG = default_config(TASK_TYPES["availability_summary"])


def count(model):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


def seed_history(mid):
    with SessionLocal() as db:
        db.add_all([
            CheckResult(monitor_id=mid, status="ONLINE", checked_at=ago(days=1)),
            CheckResult(monitor_id=mid, status="ONLINE", checked_at=ago(days=100)),
            CheckResult(monitor_id=mid, status="OFFLINE", checked_at=ago(days=400)),
            Event(monitor_id=mid, event_type="WENT_OFFLINE", message="reciente", created_at=ago(days=1)),
            Event(monitor_id=mid, event_type="WENT_OFFLINE", message="viejo", created_at=ago(days=400)),
            Alert(monitor_id=mid, severity="INFO", title="leída vieja", is_read=True, created_at=ago(days=400)),
            Alert(monitor_id=mid, severity="CRITICAL", title="SIN LEER vieja", is_read=False, created_at=ago(days=400)),
            Alert(monitor_id=mid, severity="INFO", title="leída reciente", is_read=True, created_at=ago(days=2)),
            AutomationRun(task_name="t", task_type="cleanup_old_results", trigger="schedule", status="OK", started_at=ago(days=100), finished_at=ago(days=100)),
            AutomationRun(task_name="t", task_type="cleanup_old_results", trigger="schedule", status="OK", started_at=ago(days=1), finished_at=ago(days=1)),
            AuditLog(action="login_success", created_at=ago(days=1000)),  # la auditoría NUNCA se limpia
        ])
        db.commit()


# ------------------------------------------------------------------------------------------------------------- limpieza
async def test_cleanup_deletes_only_what_is_older_than_the_retention(add_monitor):
    mid = add_monitor()
    seed_history(mid)
    result = await cleanup_old_results(CLEAN_CFG)
    assert result.status == "OK" and result.details["check_results"] == 2 and result.details["events"] == 1
    assert (result.details["read_alerts"], result.details["runs"], result.details["more_pending"]) == (1, 1, False)
    assert "2 resultados de comprobación" in result.message and "1 eventos" in result.message
    with SessionLocal() as db:
        assert [r.status for r in db.scalars(select(CheckResult))] == ["ONLINE"]  # quedó el de hace 1 día
        assert [e.message for e in db.scalars(select(Event))] == ["reciente"]
        assert {a.title for a in db.scalars(select(Alert))} == {"SIN LEER vieja", "leída reciente"}  # sin leer: JAMÁS se borra
        assert db.scalar(select(func.count()).select_from(AutomationRun)) == 1
    assert count(AuditLog) == 1  # auditoría intacta
    assert count(Monitor) == 1 and count(Asset) == 0  # no toca monitores ni activos


async def test_cleanup_respects_configured_retention(add_monitor):
    mid = add_monitor()
    seed_history(mid)
    result = await cleanup_old_results({"check_results_days": 500, "events_days": 500, "runs_days": 500})
    assert (result.details["check_results"], result.details["events"], result.details["read_alerts"], result.details["runs"]) == (0, 0, 0, 0)
    assert count(CheckResult) == 3


async def test_cleanup_is_bounded_per_run_and_continues_next_time(add_monitor, monkeypatch):
    mid = add_monitor()
    with SessionLocal() as db:
        db.add_all([CheckResult(monitor_id=mid, status="ONLINE", checked_at=ago(days=200 + i)) for i in range(5)])
        db.commit()
    monkeypatch.setattr(get_settings(), "cleanup_batch_size", 2)
    first = await cleanup_old_results(CLEAN_CFG)
    assert first.details["check_results"] == 2 and first.details["more_pending"] is True and "límite por ejecución" in first.message
    assert count(CheckResult) == 3
    await cleanup_old_results(CLEAN_CFG)
    last = await cleanup_old_results(CLEAN_CFG)
    assert count(CheckResult) == 0 and last.details["more_pending"] is False


async def test_cleanup_with_nothing_to_do():
    result = await cleanup_old_results(CLEAN_CFG)
    assert result.status == "OK" and result.details["check_results"] == 0 and "Eliminados: 0" in result.message


# -------------------------------------------------------------------------------------------------------------- resumen
def add_results(mid, statuses, hours_ago=1):
    with SessionLocal() as db:
        for i, st in enumerate(statuses):
            db.add(CheckResult(monitor_id=mid, status=st, checked_at=ago(hours=hours_ago, minutes=i)))
        db.commit()


async def test_summary_computes_availability_and_publishes_an_info_alert(add_monitor):
    a, b = add_monitor(name="A"), add_monitor(name="B")
    archived, _nodata = add_monitor(name="Archivado", is_archived=True, is_enabled=False), add_monitor(name="Sin datos")
    add_results(a, ["ONLINE", "ONLINE", "ONLINE", "OFFLINE", "UNKNOWN"])  # 3/4 = 75 % (UNKNOWN no cuenta)
    add_results(b, ["ONLINE", "WARNING", "ONLINE", "ONLINE"])  # WARNING = responde -> 100 %
    add_results(archived, ["OFFLINE"] * 5)  # monitores archivados no entran
    result = await availability_summary(SUM_CFG)
    d = result.details
    assert result.status == "OK" and d["overall_percent"] == 87.5 and d["monitors_with_data"] == 2 and d["below_99"] == 1
    assert {m["name"]: m["availability_percent"] for m in d["monitors"]} == {"A": 75.0, "B": 100.0, "Sin datos": None}
    assert "87.5 %" in result.message
    with SessionLocal() as db:
        alert = db.scalars(select(Alert)).one()
    assert (alert.severity, alert.title, alert.monitor_id, alert.event_id, alert.is_read) == ("INFO", "Resumen de disponibilidad (24 h)", None, None, False)
    assert "· A: 75 %" in alert.description and "B:" not in alert.description and d["alert_id"] == alert.id


async def test_summary_can_skip_the_alert_and_respects_the_window(add_monitor):
    mid = add_monitor(name="A")
    add_results(mid, ["OFFLINE", "OFFLINE"], hours_ago=30)
    add_results(mid, ["ONLINE"], hours_ago=1)
    in_24h = await availability_summary({"window_hours": 24, "create_alert": False})
    assert in_24h.details["overall_percent"] == 100.0 and in_24h.details["alert_id"] is None and count(Alert) == 0
    in_48h = await availability_summary({"window_hours": 48, "create_alert": False})
    assert round(in_48h.details["overall_percent"], 2) == 33.33


async def test_summary_edge_cases(add_monitor):
    none = await availability_summary(SUM_CFG)
    assert none.message == "No hay monitores para resumir" and count(Alert) == 0
    add_monitor(name="Solo")
    empty = await availability_summary(SUM_CFG)
    assert empty.message == "Sin comprobaciones en las últimas 24 h" and count(Alert) == 0  # sin datos no se inventa nada


async def test_summary_alert_lists_at_most_five_worst_monitors(add_monitor):
    for i in range(8):
        mid = add_monitor(name=f"M{i}")
        add_results(mid, ["ONLINE"] * (8 - i) + ["OFFLINE"] * (i + 1))
    await availability_summary(SUM_CFG)
    with SessionLocal() as db:
        text = db.scalars(select(Alert)).one().description
    assert text.count("· M") == 5 and "… y 3 más" in text and text.index("M7") < text.index("M3")  # peores primero


# --------------------------------------------------------------------------------------------- comprobación de monitores
async def test_run_checks_reports_idle_or_work(monkeypatch):
    async def none():
        return 0

    async def three():
        return 3

    monkeypatch.setattr("app.monitoring.runner.run_due_checks", none)
    idle = await run_checks({})
    assert idle.idle is True and idle.details == {"executed": 0}
    monkeypatch.setattr("app.monitoring.runner.run_due_checks", three)
    busy = await run_checks({})
    assert busy.idle is False and busy.message == "Ejecutó 3 comprobación(es) de monitores"
