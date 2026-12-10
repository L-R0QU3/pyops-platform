"""Limitador de frecuencia en memoria (ventana deslizante). Por proceso: suficiente para el MVP.

Con varios workers cada uno lleva su propia cuenta; para un límite global haría falta un almacén compartido.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_events: int, window_seconds: float = 60.0, clock=time.monotonic):
        self.max_events = max_events
        self.window = window_seconds
        self._clock = clock
        self._events: dict[object, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: object) -> bool:
        """Registra el evento y devuelve True si está dentro del límite."""
        now = self._clock()
        with self._lock:
            q = self._events[key]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.max_events:
                return False
            q.append(now)
            return True

    def _prune(self, q: deque[float], now: float) -> None:
        while q and now - q[0] >= self.window:
            q.popleft()

    def is_limited(self, key: object) -> bool:
        """True si la clave ya alcanzó el límite. No registra ningún evento."""
        now = self._clock()
        with self._lock:
            q = self._events.get(key)
            if not q:
                return False
            self._prune(q, now)
            return len(q) >= self.max_events

    def hit(self, key: object) -> int:
        """Registra un evento (sin comprobar el límite) y devuelve cuántos hay en la ventana."""
        now = self._clock()
        with self._lock:
            q = self._events[key]
            self._prune(q, now)
            q.append(now)
            return len(q)

    def retry_after(self, key: object) -> int:
        """Segundos (redondeados hacia arriba, mínimo 1) hasta que se libere un hueco para la clave."""
        now = self._clock()
        with self._lock:
            q = self._events.get(key)
            if not q:
                return 1
            self._prune(q, now)
            if len(q) < self.max_events:
                return 1
            return max(1, int(self.window - (now - q[0]) + 0.999))

    def clear(self, key: object) -> None:
        with self._lock:
            self._events.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
