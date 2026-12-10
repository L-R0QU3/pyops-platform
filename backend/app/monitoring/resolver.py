"""Resolución DNS con tiempo límite. Se aísla aquí para poder sustituirla en las pruebas (sin red real)."""

import asyncio
import socket
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="pyops-dns")


class ResolutionError(Exception):
    """El nombre no se pudo resolver (NXDOMAIN, tiempo agotado, ...)."""


def _unique_ips(infos) -> list[str]:
    seen: list[str] = []
    for *_, sockaddr in infos:
        ip = sockaddr[0].split("%")[0]
        if ip not in seen:
            seen.append(ip)
    return seen


def resolve_sync(host: str, timeout: float = 3.0) -> list[str]:
    """Versión bloqueante (alta/edición de monitores). El hilo de DNS no es cancelable: se deja de esperar."""
    future = _executor.submit(socket.getaddrinfo, host, None, 0, socket.SOCK_STREAM)
    try:
        return _unique_ips(future.result(timeout=timeout))
    except (OSError, FutureTimeout) as exc:
        raise ResolutionError(f"No se pudo resolver {host}") from exc


async def resolve(host: str, timeout: float = 3.0) -> list[str]:
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(loop.getaddrinfo(host, None, type=socket.SOCK_STREAM), timeout)
    except (OSError, asyncio.TimeoutError) as exc:
        raise ResolutionError(f"No se pudo resolver {host}") from exc
    return _unique_ips(infos)
