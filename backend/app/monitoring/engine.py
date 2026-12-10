"""Motor de comprobaciones (solo red, sin base de datos).

Protecciones (ver docs/SECURITY.md):
- Re-validación del destino guardado antes de cada comprobación (la política pudo cambiar).
- El DNS se resuelve UNA vez, se validan TODAS las direcciones y la conexión se hace a esa IP concreta
  (el nombre solo viaja en la cabecera Host/SNI): no hay ventana para DNS rebinding.
- Redirecciones seguidas a mano: cada salto vuelve a pasar por la política (esquema, host, DNS, IP). Máximo configurable.
- Sin proxies del entorno (trust_env=False), sin cookies, solo GET, verificación TLS activa.
- Tope de tiempo TOTAL (DNS + conexión + respuesta + redirecciones) y tope de bytes leídos (sin descomprimir).
- Nunca se ejecutan comandos del sistema ni se pasan datos del usuario a una shell.
"""

import asyncio
import contextlib
import logging
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from ipaddress import IPv6Address
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.config import Settings, get_settings
from app.monitoring import resolver
from app.monitoring.policy import (
    IPAddress, NormalizedTarget, TargetNotAllowed, TargetPolicy, parse_http_target, parse_tcp_target, redact_url,
    validate_resolved,
)

logger = logging.getLogger("pyops.monitoring")

REDIRECT_STATUSES = {301, 302, 303, 307, 308}
USER_AGENT = "PyOps-Monitor/1.0 (+uptime check)"


@dataclass(frozen=True)
class MonitorSpec:
    """Copia inmutable de lo necesario para comprobar (no se comparte la sesión de BD con el motor)."""

    check_type: str
    target: str
    port: int | None
    timeout_seconds: int
    warning_threshold_ms: int | None = None


@dataclass(frozen=True)
class EngineLimits:
    max_redirects: int = 3
    max_body_bytes: int = 65536


@dataclass
class CheckOutcome:
    status: str  # ONLINE | OFFLINE | WARNING | UNKNOWN
    http_status: int | None = None
    response_time_ms: float | None = None
    duration_ms: float | None = None
    error_message: str | None = None
    details: dict | None = None
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def policy_from_settings(settings: Settings | None = None) -> TargetPolicy:
    s = settings or get_settings()
    return TargetPolicy(allow_private=s.allow_private_targets, allowed_hosts=tuple(s.monitor_allowed_hosts_list))


def limits_from_settings(settings: Settings | None = None) -> EngineLimits:
    s = settings or get_settings()
    return EngineLimits(max_redirects=s.monitor_max_redirects, max_body_bytes=s.monitor_max_body_bytes)


def _clip(text: str, n: int = 500) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _is_slow(rt_ms: float, spec: MonitorSpec) -> bool:
    return spec.warning_threshold_ms is not None and rt_ms > spec.warning_threshold_ms


async def _resolve_and_validate(host: str, literal: IPAddress | None, policy: TargetPolicy) -> list[IPAddress]:
    if literal is not None:
        return validate_resolved(host, [str(literal)], policy)
    return validate_resolved(host, await resolver.resolve(host), policy)


def _url_host(ip: IPAddress) -> str:
    return f"[{ip}]" if isinstance(ip, IPv6Address) else str(ip)


def _host_header(t: NormalizedTarget) -> str:
    host = f"[{t.host}]" if ":" in t.host else t.host
    default = 443 if t.scheme == "https" else 80
    return host if t.port in (None, default) else f"{host}:{t.port}"


async def _fetch_pinned(client: httpx.AsyncClient, t: NormalizedTarget, ips: list[IPAddress], limits: EngineLimits):
    """GET a la IP ya validada. Devuelve (status, cabecera Location, ttfb_ms, bytes_leídos, ip_usada)."""
    last_error: Exception | None = None
    for ip in ips:
        url = f"{t.scheme}://{_url_host(ip)}:{t.effective_port}{t.path_query}"
        extensions = {"sni_hostname": t.host} if t.scheme == "https" and t.ip is None else {}
        started = time.perf_counter()
        try:
            async with client.stream(
                "GET", url, headers={"Host": _host_header(t)}, extensions=extensions
            ) as response:
                ttfb = (time.perf_counter() - started) * 1000
                read = 0
                if response.is_stream_consumed:  # contenido ya cargado (p. ej. transportes simulados)
                    read = len(response.content)
                else:
                    async for chunk in response.aiter_raw():  # raw: no se descomprime (evita bombas de compresión)
                        read += len(chunk)
                        if read >= limits.max_body_bytes:
                            break
                return response.status_code, response.headers.get("location"), ttfb, read, ip
        except httpx.ConnectError as exc:  # probar la siguiente IP validada
            last_error = exc
    assert last_error is not None
    raise last_error


async def _check_http(spec, policy, limits, transport, ssl_context) -> CheckOutcome:
    current = parse_http_target(spec.check_type, spec.target, policy)
    redirects = 0
    async with httpx.AsyncClient(
        transport=transport,
        verify=ssl_context if ssl_context is not None else True,
        trust_env=False,
        follow_redirects=False,
        timeout=spec.timeout_seconds,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*", "Accept-Encoding": "identity"},
    ) as client:
        while True:
            ips = await _resolve_and_validate(current.host, current.ip, policy)
            status, location, ttfb, read, used_ip = await _fetch_pinned(client, current, ips, limits)
            if status in REDIRECT_STATUSES and location:
                if redirects >= limits.max_redirects:
                    return CheckOutcome(
                        "WARNING", http_status=status, response_time_ms=ttfb,
                        error_message=f"Demasiadas redirecciones (máximo {limits.max_redirects})",
                        details={"redirects": redirects, "last_url": redact_url(f"{current.scheme}://{current.host}{current.path_query}")},
                    )
                next_url = urljoin(f"{current.scheme}://{_host_header(current)}{current.path_query}", location)
                scheme = urlsplit(next_url).scheme.lower()
                if scheme not in ("http", "https"):
                    raise TargetNotAllowed("La redirección apunta a un protocolo no permitido")
                current = parse_http_target(scheme, next_url, policy)  # cada salto pasa por la política completa
                redirects += 1
                continue
            break

    details = {
        "final_url": redact_url(f"{current.scheme}://{_host_header(current)}{current.path_query}"),
        "redirects": redirects, "resolved_ip": str(used_ip), "bytes_read": read,
    }
    if 200 <= status < 400:
        if _is_slow(ttfb, spec):
            return CheckOutcome("WARNING", status, ttfb, error_message=f"Respuesta lenta: {ttfb:.0f} ms (umbral {spec.warning_threshold_ms} ms)", details=details)
        return CheckOutcome("ONLINE", status, ttfb, details=details)
    if 400 <= status < 500:
        return CheckOutcome("WARNING", status, ttfb, error_message=f"El servidor respondió HTTP {status}", details=details)
    return CheckOutcome("OFFLINE", status, ttfb, error_message=f"El servidor respondió HTTP {status}", details=details)


async def _check_tcp(spec, policy) -> CheckOutcome:
    t = parse_tcp_target(spec.target, spec.port, policy)
    ips = await _resolve_and_validate(t.host, t.ip, policy)
    last_error: OSError | None = None
    for ip in ips:
        started = time.perf_counter()
        try:
            _, writer = await asyncio.open_connection(str(ip), t.port)  # directo a la IP validada
        except OSError as exc:
            last_error = exc
            continue
        rt = (time.perf_counter() - started) * 1000
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
        details = {"resolved_ip": str(ip), "port": t.port}
        if _is_slow(rt, spec):
            return CheckOutcome("WARNING", response_time_ms=rt, error_message=f"Conexión lenta: {rt:.0f} ms (umbral {spec.warning_threshold_ms} ms)", details=details)
        return CheckOutcome("ONLINE", response_time_ms=rt, details=details)
    reason = (last_error.strerror if last_error and last_error.strerror else "conexión rechazada")
    return CheckOutcome("OFFLINE", error_message=_clip(f"No se pudo conectar al puerto {t.port}: {reason}"))


def _network_error(exc: Exception) -> CheckOutcome:
    text = str(exc)
    if isinstance(exc, httpx.TimeoutException):
        return CheckOutcome("OFFLINE", error_message="Tiempo de espera agotado")
    if "CERTIFICATE_VERIFY_FAILED" in text or isinstance(getattr(exc, "__cause__", None), ssl.SSLError):
        return CheckOutcome("OFFLINE", error_message=_clip(f"Error TLS: certificado no válido o no confiable ({text})"))
    if isinstance(exc, httpx.ConnectError):
        return CheckOutcome("OFFLINE", error_message=_clip(f"No se pudo conectar: {text or 'conexión rechazada'}"))
    return CheckOutcome("OFFLINE", error_message=_clip(f"Error de red ({type(exc).__name__}): {text}"))


async def perform_check(
    spec: MonitorSpec,
    policy: TargetPolicy | None = None,
    limits: EngineLimits | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,  # solo pruebas
    ssl_context: ssl.SSLContext | None = None,  # solo pruebas
) -> CheckOutcome:
    """Ejecuta UNA comprobación. Nunca lanza excepciones: siempre devuelve un resultado."""
    policy = policy or policy_from_settings()
    limits = limits or limits_from_settings()
    started = time.perf_counter()
    try:
        async with asyncio.timeout(spec.timeout_seconds):
            if spec.check_type in ("http", "https"):
                outcome = await _check_http(spec, policy, limits, transport, ssl_context)
            elif spec.check_type == "tcp":
                outcome = await _check_tcp(spec, policy)
            else:
                raise TargetNotAllowed("Tipo de comprobación no soportado")
    except TargetNotAllowed as exc:
        # El destino ya no cumple la política (p. ej. el DNS ahora apunta a una IP interna): no se contacta.
        outcome = CheckOutcome("UNKNOWN", error_message=_clip(f"Destino bloqueado por la política de seguridad: {exc}"), details={"blocked": True})
    except resolver.ResolutionError:
        outcome = CheckOutcome("OFFLINE", error_message="No se pudo resolver el nombre DNS")
    except TimeoutError:
        outcome = CheckOutcome("OFFLINE", error_message=f"Tiempo de espera agotado ({spec.timeout_seconds} s)")
    except httpx.HTTPError as exc:
        outcome = _network_error(exc)
    except Exception:  # noqa: BLE001 - un fallo inesperado no debe tumbar al planificador
        logger.exception("Error inesperado al comprobar un monitor")
        outcome = CheckOutcome("UNKNOWN", error_message="Error interno al ejecutar la comprobación")
    outcome.duration_ms = (time.perf_counter() - started) * 1000
    return outcome
