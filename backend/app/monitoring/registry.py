import threading


class RunningRegistry:
    """Monitores con una comprobación en curso EN ESTE proceso (evita solapar manual + programada).

    Entre procesos/workers la exclusión la da el "reclamo" en base de datos (ver services.monitors.claim_due).
    """

    def __init__(self) -> None:
        self._ids: set[int] = set()
        self._lock = threading.Lock()

    def begin(self, monitor_id: int) -> bool:
        with self._lock:
            if monitor_id in self._ids:
                return False
            self._ids.add(monitor_id)
            return True

    def end(self, monitor_id: int) -> None:
        with self._lock:
            self._ids.discard(monitor_id)

    def is_running(self, monitor_id: int) -> bool:
        with self._lock:
            return monitor_id in self._ids

    def clear(self) -> None:
        with self._lock:
            self._ids.clear()


running = RunningRegistry()
