import itertools

import pytest

from app.monitoring.transitions import classify_transition

STATES = ["ONLINE", "OFFLINE", "WARNING", "UNKNOWN"]
CRIT = ("WENT_OFFLINE", "CRITICAL")
WARN = ("WARNING_DETECTED", "WARNING")
INFO = ("WENT_ONLINE", "INFO")
ERR = ("EXECUTION_ERROR", "WARNING")

# (estado previo, ¿ya hubo una comprobación?, estado nuevo, (evento, severidad) esperado o None)
MATRIX = [
    # NEW = UNKNOWN sin comprobaciones previas (monitor recién creado o con el destino editado)
    ("UNKNOWN", False, "ONLINE", None), ("UNKNOWN", False, "OFFLINE", CRIT),
    ("UNKNOWN", False, "WARNING", WARN), ("UNKNOWN", False, "UNKNOWN", ERR),
    ("ONLINE", True, "ONLINE", None), ("ONLINE", True, "OFFLINE", CRIT), ("ONLINE", True, "WARNING", WARN), ("ONLINE", True, "UNKNOWN", ERR),
    ("OFFLINE", True, "OFFLINE", None), ("OFFLINE", True, "ONLINE", INFO), ("OFFLINE", True, "WARNING", WARN), ("OFFLINE", True, "UNKNOWN", ERR),
    ("WARNING", True, "WARNING", None), ("WARNING", True, "ONLINE", INFO), ("WARNING", True, "OFFLINE", CRIT), ("WARNING", True, "UNKNOWN", ERR),
    # UNKNOWN tras un error de ejecución real (ya hubo comprobaciones)
    ("UNKNOWN", True, "UNKNOWN", None), ("UNKNOWN", True, "ONLINE", INFO), ("UNKNOWN", True, "OFFLINE", CRIT), ("UNKNOWN", True, "WARNING", WARN),
]


@pytest.mark.parametrize("previous,had_check,new,expected", MATRIX)
def test_transition_matrix(previous, had_check, new, expected):
    t = classify_transition(previous, new, had_check, "Sitio web", "HTTP 500")
    if expected is None:
        assert t is None
    else:
        assert (t.event_type, t.severity) == expected
        assert "Sitio web" in t.title and "Sitio web" in t.message


def test_same_state_never_produces_an_event():
    for state, had in itertools.product(STATES, (True, False)):
        if state == "UNKNOWN" and not had:
            continue  # NEW -> UNKNOWN sí es un cambio (primer error)
        assert classify_transition(state, state, had, "m") is None


def test_repeated_failures_produce_exactly_one_event():
    status, had, events = "ONLINE", True, []
    for _ in range(50):
        t = classify_transition(status, "OFFLINE", had, "m", "Connection refused")
        if t:
            events.append(t)
        status = "OFFLINE"
    assert len(events) == 1 and events[0].event_type == "WENT_OFFLINE"


def test_flapping_produces_one_event_per_real_change():
    seq = ["ONLINE", "OFFLINE", "OFFLINE", "ONLINE", "ONLINE", "WARNING", "WARNING", "OFFLINE", "ONLINE"]
    status, had, kinds = "UNKNOWN", False, []
    for new in seq:
        t = classify_transition(status, new, had, "m")
        if t:
            kinds.append(t.event_type)
        status, had = new, True
    assert kinds == ["WENT_OFFLINE", "WENT_ONLINE", "WARNING_DETECTED", "WENT_OFFLINE", "WENT_ONLINE"]  # la 1.ª ONLINE es línea base


def test_error_detail_is_included_but_optional():
    assert "Connection refused" in classify_transition("ONLINE", "OFFLINE", True, "m", "Connection refused").message
    assert "()" not in classify_transition("ONLINE", "OFFLINE", True, "m").message
