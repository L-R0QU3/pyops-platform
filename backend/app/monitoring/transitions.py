"""Máquina de estados de un monitor: decide si un resultado produce un evento (y de qué severidad).

Regla de oro: SOLO se genera un evento cuando el estado CAMBIA. Diez fallos seguidos = un único evento.

Estados previos: ONLINE | OFFLINE | WARNING | UNKNOWN, más el pseudo-estado NEW ("nunca comprobado": monitor recién
creado o con el destino editado; se reconoce porque está UNKNOWN y sin comprobación previa).

| previo \\ nuevo | ONLINE                  | OFFLINE                   | WARNING                  | UNKNOWN (error de ejecución) |
|----------------|-------------------------|---------------------------|--------------------------|------------------------------|
| NEW            | (silencio: línea base)  | WENT_OFFLINE  / CRITICAL  | WARNING_DETECTED/WARNING | EXECUTION_ERROR / WARNING    |
| ONLINE         | —                       | WENT_OFFLINE  / CRITICAL  | WARNING_DETECTED/WARNING | EXECUTION_ERROR / WARNING    |
| OFFLINE        | WENT_ONLINE / INFO      | —                         | WARNING_DETECTED/WARNING | EXECUTION_ERROR / WARNING    |
| WARNING        | WENT_ONLINE / INFO      | WENT_OFFLINE  / CRITICAL  | —                        | EXECUTION_ERROR / WARNING    |
| UNKNOWN        | WENT_ONLINE / INFO      | WENT_OFFLINE  / CRITICAL  | WARNING_DETECTED/WARNING | —                            |
"""

from dataclasses import dataclass

from app.models.enums import EventType, Severity


@dataclass(frozen=True)
class Transition:
    event_type: str
    severity: str
    title: str
    message: str


def classify_transition(
    previous: str, new: str, had_previous_check: bool, name: str, error_message: str | None = None
) -> Transition | None:
    prior = "NEW" if previous == "UNKNOWN" and not had_previous_check else previous
    if prior == new:
        return None
    detail = f" ({error_message})" if error_message else ""
    came_from = "desde la primera comprobación" if prior == "NEW" else f"(antes: {prior})"

    if new == "OFFLINE":
        return Transition(
            EventType.WENT_OFFLINE.value, Severity.CRITICAL.value, f"{name}: fuera de servicio",
            f"{name} está fuera de servicio {came_from}{detail}",
        )
    if new == "WARNING":
        return Transition(
            EventType.WARNING_DETECTED.value, Severity.WARNING.value, f"{name}: advertencia",
            f"{name} responde con problemas {came_from}{detail}",
        )
    if new == "ONLINE":
        if prior == "NEW":
            return None  # primera comprobación correcta: se establece la línea base sin ruido
        return Transition(
            EventType.WENT_ONLINE.value, Severity.INFO.value, f"{name}: recuperado",
            f"{name} volvió a estar disponible {came_from}",
        )
    # new == "UNKNOWN": no se pudo ejecutar o la política bloqueó el destino
    return Transition(
        EventType.EXECUTION_ERROR.value, Severity.WARNING.value, f"{name}: error de ejecución",
        f"No se pudo comprobar {name} {came_from}{detail}",
    )
