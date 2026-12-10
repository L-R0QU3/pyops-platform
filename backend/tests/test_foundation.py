import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.db.session import engine
from app.main import app

EXPECTED = {"roles", "users", "assets", "monitors", "check_results", "events", "alerts", "automation_tasks", "automation_runs", "audit_logs", "revoked_tokens", "demo_requests"}


def test_migrations_create_all_tables():
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert EXPECTED <= set(inspect(engine).get_table_names())


def test_health_ok():
    r = TestClient(app).get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"


def test_migration_seeds_default_automation_tasks_and_enforces_safety():
    with engine.connect() as conn:
        rows = {r[0]: r[1:] for r in conn.execute(text("SELECT task_type, is_enabled, frequency_seconds FROM automation_tasks"))}
    assert set(rows) == {"run_due_checks", "cleanup_old_results", "availability_summary"}
    assert rows["cleanup_old_results"][0] is False and rows["run_due_checks"] == (True, 10)  # la limpieza nace deshabilitada
    names = {i["name"] for i in inspect(engine).get_indexes("automation_tasks")}
    assert "uq_automation_tasks_run_due_checks" in names  # solo una tarea de monitoreo a nivel de BD
    with engine.begin() as conn, pytest.raises(Exception, match="duplicate key|unique"):
        conn.execute(text("INSERT INTO automation_tasks (name, task_type, frequency_seconds, is_enabled) VALUES ('otra', 'run_due_checks', 10, true)"))
    with engine.begin() as conn, pytest.raises(Exception, match="ck_automation_frequency|check"):
        conn.execute(text("INSERT INTO automation_tasks (name, task_type, frequency_seconds, is_enabled) VALUES ('rapida', 'cleanup_old_results', 1, true)"))
