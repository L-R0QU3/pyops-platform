import inspect
import pathlib

import pytest

from app.automation import handlers
from app.automation.registry import DEFAULT_TASKS, TASK_TYPES, default_config, validate_config, validate_frequency
from app.core.errors import UnprocessableError

CLEANUP = TASK_TYPES["cleanup_old_results"]
SUMMARY = TASK_TYPES["availability_summary"]
CHECKS = TASK_TYPES["run_due_checks"]


def test_catalog_is_closed_and_handlers_are_our_own_code():
    assert sorted(TASK_TYPES) == ["availability_summary", "cleanup_old_results", "run_due_checks"]
    for spec in TASK_TYPES.values():
        assert inspect.iscoroutinefunction(spec.handler) and spec.handler.__module__ == "app.automation.handlers"


def test_no_option_can_carry_a_command_path_or_sql():
    keys = {f.key for s in TASK_TYPES.values() for f in s.fields}
    assert keys == {"check_results_days", "events_days", "runs_days", "window_hours", "create_alert"}
    assert all(f.kind in ("int", "bool") for s in TASK_TYPES.values() for f in s.fields)  # nunca texto libre


def test_automation_code_never_spawns_processes_or_evaluates_code():
    forbidden = ["subprocess", "os.system", "os.popen", "eval(", "exec(", "shlex", "__import__", "importlib", "pickle", "compile("]
    root = pathlib.Path(handlers.__file__).parent
    for path in root.glob("*.py"):
        source = path.read_text()
        for word in forbidden:
            assert word not in source, f"{path.name} contiene {word!r}"


def test_defaults_fill_in_and_valid_values_pass():
    assert validate_config(CLEANUP, None) == {"check_results_days": 90, "events_days": 365, "runs_days": 90}
    assert validate_config(CLEANUP, {"events_days": 400}) == {"check_results_days": 90, "events_days": 400, "runs_days": 90}
    assert validate_config(SUMMARY, {"window_hours": 48, "create_alert": False}) == {"window_hours": 48, "create_alert": False}
    assert validate_config(CHECKS, {}) == {}
    assert validate_config(CLEANUP, {"check_results_days": 7}) and validate_config(CLEANUP, {"check_results_days": 3650})


@pytest.mark.parametrize("key", ["command", "cmd", "shell", "script", "sql", "query", "path", "file", "url", "code", "__class__", "check_results_days "])
def test_unknown_keys_are_rejected(key):
    with pytest.raises(UnprocessableError, match="no permitidas"):
        validate_config(CLEANUP, {key: "rm -rf /"})


@pytest.mark.parametrize(
    "raw",
    [
        {"check_results_days": "90"}, {"check_results_days": "90; DROP TABLE users"}, {"check_results_days": 90.0},
        {"check_results_days": True}, {"check_results_days": None}, {"check_results_days": [90]}, {"check_results_days": {"$gt": 1}},
        {"check_results_days": 6}, {"check_results_days": 3651}, {"check_results_days": -1}, {"events_days": 29}, {"runs_days": 0},
    ],
)
def test_int_fields_are_strict(raw):
    with pytest.raises(UnprocessableError):
        validate_config(CLEANUP, raw)


@pytest.mark.parametrize("raw", [{"create_alert": 1}, {"create_alert": "true"}, {"create_alert": None}, {"window_hours": 0}, {"window_hours": 721}, {"window_hours": False}])
def test_bool_and_bounds_for_summary(raw):
    with pytest.raises(UnprocessableError):
        validate_config(SUMMARY, raw)


@pytest.mark.parametrize("raw", [[], "texto", 5, ["a"], True])
def test_config_must_be_an_object(raw):
    with pytest.raises(UnprocessableError, match="objeto"):
        validate_config(CLEANUP, raw)


def test_frequency_bounds_per_type():
    assert validate_frequency(CHECKS, 5) == 5 and validate_frequency(CHECKS, 3600) == 3600
    assert validate_frequency(CLEANUP, 3600) and validate_frequency(SUMMARY, 2_592_000)
    for spec, bad in [(CHECKS, 4), (CHECKS, 3601), (CLEANUP, 3599), (SUMMARY, 2_592_001), (CLEANUP, 0), (CLEANUP, -10)]:
        with pytest.raises(UnprocessableError, match="frecuencia"):
            validate_frequency(spec, bad)


def test_default_tasks_are_consistent_and_destructive_one_starts_disabled():
    by_type = {d["task_type"]: d for d in DEFAULT_TASKS}
    assert set(by_type) == set(TASK_TYPES) and len(DEFAULT_TASKS) == 3
    assert by_type["cleanup_old_results"]["is_enabled"] is False  # nada se borra sin una decisión explícita
    assert by_type["run_due_checks"]["is_enabled"] is True and by_type["run_due_checks"]["first_run_delay"] is False
    for spec in TASK_TYPES.values():
        assert validate_config(spec, default_config(spec)) == default_config(spec)
        assert spec.min_frequency <= spec.default_frequency <= spec.max_frequency
    assert [s.key for s in TASK_TYPES.values() if s.singleton] == ["run_due_checks"]
