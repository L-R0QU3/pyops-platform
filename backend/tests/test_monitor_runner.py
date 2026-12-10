import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.main import app
from app.models import CheckResult, Monitor
from app.monitoring.engine import CheckOutcome
from app.monitoring.registry import running
from app.monitoring.runner import run_due_checks
from app.monitoring.scheduler import create_scheduler
from app.services import monitors as service
from tests.conftest import _Handler

FUTURE = lambda: datetime.now(timezone.utc) + timedelta(hours=1)  # noqa: E731


@pytest.fixture(autouse=True)
def _clean_registry():
    running.clear()
    yield
    running.clear()


def mon(mid):
    with SessionLocal() as db:
        return db.get(Monitor, mid)


def n_results(mid=None):
    with SessionLocal() as db:
        q = select(func.count()).select_from(CheckResult)
        return db.scalar(q.where(CheckResult.monitor_id == mid) if mid else q)


async def online(spec):
    return CheckOutcome("ONLINE", http_status=200, response_time_ms=10.0, duration_ms=12.0)


async def test_runs_only_due_enabled_and_unarchived_monitors(add_monitor):
    due = add_monitor(name="vencido")
    never = add_monitor(name="sin-programar", next_check_at=None)
    later = add_monitor(name="futuro", next_check_at=FUTURE())
    paused = add_monitor(name="pausado", is_enabled=False)
    archived = add_monitor(name="archivado", is_archived=True, is_enabled=False)
    assert await run_due_checks(checker=online) == 2
    for mid in (due, never):
        assert n_results(mid) == 1 and mon(mid).current_status == "ONLINE"
    for mid in (later, paused, archived):
        assert n_results(mid) == 0 and mon(mid).current_status == "UNKNOWN"


async def test_results_are_saved_and_monitor_rescheduled(add_monitor):
    mid = add_monitor(interval_seconds=120)
    await run_due_checks(checker=online)
    m = mon(mid)
    assert m.last_checked_at is not None and m.current_status == "ONLINE"
    delta = m.next_check_at - datetime.now(timezone.utc)
    assert timedelta(seconds=100) < delta <= timedelta(seconds=121)
    with SessionLocal() as db:
        r = db.scalars(select(CheckResult).where(CheckResult.monitor_id == mid)).one()
    assert (r.status, r.http_status, r.response_time_ms, r.duration_ms) == ("ONLINE", 200, 10.0, 12.0)
    assert await run_due_checks(checker=online) == 0  # ya no está vencido


async def test_one_failing_check_does_not_affect_the_others(add_monitor):
    bad = add_monitor(target="https://boom.example/")
    good = add_monitor(target="https://good.example/")

    async def checker(spec):
        if "boom" in spec.target:
            raise RuntimeError("detalle interno")
        return await online(spec)

    assert await run_due_checks(checker=checker) == 2
    assert mon(good).current_status == "ONLINE"
    with SessionLocal() as db:
        r = db.scalars(select(CheckResult).where(CheckResult.monitor_id == bad)).one()
    assert r.status == "UNKNOWN" and "detalle interno" not in r.error_message


async def test_concurrency_is_bounded(add_monitor):
    for i in range(8):
        add_monitor(name=f"m{i}")
    active, peak = 0, 0

    async def checker(spec):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.05)
        active -= 1
        return await online(spec)

    assert await run_due_checks(checker=checker, concurrency=3) == 8
    assert 1 < peak <= 3


async def test_batch_size_limits_each_tick(add_monitor):
    for i in range(5):
        add_monitor(name=f"m{i}")
    assert [await run_due_checks(checker=online, batch=2) for _ in range(4)] == [2, 2, 1, 0]


def test_claim_leases_monitor_so_it_is_not_taken_twice(add_monitor):
    mid = add_monitor(timeout_seconds=5)
    first = service.claim_due(10)
    assert [i for i, _ in first] == [mid] and first[0][1].timeout_seconds == 5
    assert service.claim_due(10) == []  # arrendado: nadie más lo toma
    lease = mon(mid).next_check_at - datetime.now(timezone.utc)
    assert timedelta(seconds=30) < lease <= timedelta(seconds=36)  # timeout + 30 s
    with SessionLocal() as db:  # si el proceso muere sin registrar resultado, el arrendamiento vence y se reintenta
        db.get(Monitor, mid).next_check_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert [i for i, _ in service.claim_due(10)] == [mid]


def test_concurrent_workers_never_claim_the_same_monitor(add_monitor):
    ids = {add_monitor(name=f"m{i}") for i in range(12)}
    with ThreadPoolExecutor(4) as pool:
        batches = list(pool.map(lambda _: [i for i, _s in service.claim_due(4)], range(4)))
    claimed = [i for b in batches for i in b]
    assert len(claimed) == len(set(claimed))  # ninguno duplicado
    while rest := service.claim_due(4):  # el resto se reclama después, también sin duplicar
        claimed += [i for i, _ in rest]
    assert set(claimed) == ids and len(claimed) == 12


async def test_monitor_with_manual_check_in_progress_is_skipped(add_monitor):
    mid, other = add_monitor(name="manual"), add_monitor(name="otro")
    running.begin(mid)
    assert await run_due_checks(checker=online) == 2  # ambos reclamados...
    assert n_results(mid) == 0 and n_results(other) == 1  # ...pero el que tiene comprobación manual no se ejecuta dos veces


async def test_monitor_deleted_or_paused_while_checking(add_monitor):
    gone, paused = add_monitor(name="borrado"), add_monitor(name="pausado-durante")

    async def checker(spec):
        with SessionLocal() as db:
            db.delete(db.get(Monitor, gone))
            db.get(Monitor, paused).is_enabled = False
            db.commit()
        return await online(spec)

    await run_due_checks(checker=checker, concurrency=1)
    assert mon(gone) is None
    m = mon(paused)
    assert n_results(paused) == 1 and m.next_check_at is None  # se guarda el resultado pero no se reprograma


def test_record_result_reports_state_transition(add_monitor):
    mid = add_monitor(current_status="ONLINE")
    rec = service.record_result(mid, CheckOutcome("OFFLINE", error_message="caído"))
    assert (rec.previous_status, rec.new_status) == ("ONLINE", "OFFLINE")  # base para eventos/alertas de la FASE 5
    assert service.record_result(999999, CheckOutcome("ONLINE")) is None


def test_scheduler_is_configured_safely(monkeypatch):
    monkeypatch.setattr(get_settings(), "automation_tick_seconds", 7)
    job = create_scheduler(get_settings()).get_job("run_automations")
    assert job.trigger.interval == timedelta(seconds=7)
    assert job.max_instances == 1 and job.coalesce is True  # nunca ciclos solapados ni acumulados


@pytest.fixture
def local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads, server.hits = True, []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


async def test_real_scheduler_runs_checks_in_background(add_monitor, local_server, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "allow_private_targets", True)
    monkeypatch.setattr(settings, "automation_tick_seconds", 1)
    port = local_server.server_address[1]
    up = add_monitor(name="arriba", check_type="http", target=f"http://127.0.0.1:{port}/ok")
    err = add_monitor(name="error", check_type="http", target=f"http://127.0.0.1:{port}/boom")
    scheduler = create_scheduler(settings)
    scheduler.start()
    try:
        for _ in range(80):
            await asyncio.sleep(0.1)
            if n_results(up) and n_results(err):
                break
    finally:
        scheduler.shutdown(wait=False)
    assert (mon(up).current_status, mon(err).current_status) == ("ONLINE", "OFFLINE")
    assert mon(up).next_check_at > datetime.now(timezone.utc) + timedelta(seconds=30)  # reprogramado en BD
    assert len(local_server.hits) == 2  # una sola vez cada uno


def test_lifespan_starts_and_stops_the_scheduler_only_when_enabled(monkeypatch):
    events = []

    class Fake:
        def start(self):
            events.append("start")

        def shutdown(self, wait=True):
            events.append("shutdown")

    monkeypatch.setattr("app.monitoring.scheduler.create_scheduler", lambda s: Fake())
    monkeypatch.setattr(get_settings(), "scheduler_enabled", False)
    with TestClient(app):
        pass
    assert events == []
    monkeypatch.setattr(get_settings(), "scheduler_enabled", True)
    with TestClient(app):
        assert events == ["start"]
    assert events == ["start", "shutdown"]
