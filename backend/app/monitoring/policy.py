"""Política de destinos (anti-SSRF). Funciones puras, sin red: se prueban de forma exhaustiva.

Reglas (ver docs/SECURITY.md):
- Por defecto solo se permiten destinos con direcciones IP **públicas**.
- Siempre bloqueadas, incluso con ALLOW_PRIVATE_TARGETS: link-local (169.254/16, fe80::/10), endpoints de metadatos cloud,
  0.0.0.0/8, no especificadas, multicast y rangos reservados.
- Loopback y redes privadas (RFC 1918, ULA, CGNAT) solo con ALLOW_PRIVATE_TARGETS=true (autorización explícita por entorno).
- Se evalúan también las IPv4 embebidas en IPv6 (::ffff:a.b.c.d, 6to4, Teredo, NAT64).
- Los nombres se validan antes de resolver y TODAS las IPs resueltas se validan después (y en cada redirección).
"""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


class TargetNotAllowed(Exception):
    """El destino no cumple la política. El mensaje es apto para mostrarse al usuario."""


@dataclass(frozen=True)
class TargetPolicy:
    allow_private: bool = False
    allowed_hosts: tuple[str, ...] = ()  # host exacto, *.dominio, IP o CIDR; vacío = sin restricción adicional


# --- direcciones -------------------------------------------------------------------------------------------------
_METADATA_IPS = {
    ipaddress.ip_address(a)
    for a in (
        "169.254.169.254",  # AWS / Azure / GCP / OpenStack...
        "169.254.170.2",  # AWS ECS
        "169.254.169.123",
        "100.100.100.200",  # Alibaba Cloud
        "192.0.0.192",  # Oracle Cloud (antiguo)
        "168.63.129.16",  # Azure WireServer
        "fd00:ec2::254",  # AWS IPv6
    )
}
_THIS_NETWORK = ipaddress.ip_network("0.0.0.0/8")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _effective_addresses(ip: IPAddress) -> list[IPAddress]:
    """Direcciones que hay que evaluar: la IPv4 embebida (si la hay) en lugar del envoltorio IPv6."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:  # ::ffff:a.b.c.d
            return [ip.ipv4_mapped]
        if ip in _NAT64:  # 64:ff9b::/96
            return [ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)]
        if 1 < int(ip) < 2**32:  # ::a.b.c.d (compatible con IPv4, obsoleto); :: y ::1 se tratan aparte
            return [ipaddress.IPv4Address(int(ip))]
        extra: list[IPAddress] = []
        if ip.sixtofour:
            extra.append(ip.sixtofour)
        if ip.teredo:
            extra.extend(ip.teredo)
        return [ip, *extra]
    return [ip]


def classify_ip(ip: IPAddress) -> str:
    """'public' | 'private' | 'loopback' | 'blocked' (esta última nunca se permite)."""
    if ip in _METADATA_IPS:
        return "blocked"
    if ip.is_unspecified:
        return "blocked"
    if ip.is_loopback:  # antes de "reservada": ::1 también cae en el bloque reservado ::/8
        return "loopback"
    if ip.is_multicast or ip.is_link_local or ip.is_reserved:
        return "blocked"
    if isinstance(ip, ipaddress.IPv4Address) and ip in _THIS_NETWORK:
        return "blocked"
    if ip.is_global:
        return "public"
    if ip.is_private or (isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT):
        return "private"
    return "blocked"


def ip_is_allowed(ip: IPAddress, policy: TargetPolicy) -> bool:
    for candidate in _effective_addresses(ip):
        category = classify_ip(candidate)
        if category == "public":
            continue
        if category in ("private", "loopback") and policy.allow_private:
            continue
        return False
    return True


# --- nombres ------------------------------------------------------------------------------------------------------
_ALWAYS_BLOCKED_NAMES = {"metadata.google.internal", "metadata", "instance-data", "instance-data.ec2.internal"}
_LOCAL_NAMES = {"localhost"}
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain", ".home.arpa", ".lan", ".intranet")
_LABEL_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_NUMERIC_LABEL_RE = re.compile(r"^(0x[0-9a-f]*|[0-9]+)$")


def normalize_host(raw: str) -> tuple[str, IPAddress | None]:
    """Devuelve (host normalizado, IP si es literal). Lanza TargetNotAllowed si el formato no es aceptable."""
    host = raw.strip().lower()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    host = host.rstrip(".")  # "localhost." es localhost
    if not host:
        raise TargetNotAllowed("El destino no tiene un host válido")
    if "%" in host:
        raise TargetNotAllowed("No se admiten identificadores de zona en direcciones IPv6")
    try:
        ip = ipaddress.ip_address(host)
        return str(ip), ip
    except ValueError:
        pass
    labels = host.split(".")
    if all(_NUMERIC_LABEL_RE.match(label) for label in labels):
        # 2130706433, 0x7f.1, 0177.0.0.1, 127.1 ... formas que algunos resolvedores convierten en IP.
        raise TargetNotAllowed("Formato de dirección numérica no soportado: usa la notación estándar (a.b.c.d)")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        raise TargetNotAllowed("El nombre de host no es válido") from None
    if len(host) > 253 or not all(_LABEL_RE.match(label) for label in host.split(".")):
        raise TargetNotAllowed("El nombre de host no es válido")
    return host, None


def _is_local_name(host: str) -> bool:
    return host in _LOCAL_NAMES or host.endswith(_LOCAL_SUFFIXES) or "." not in host


def _allow_pattern_matches(host: str, pattern: str) -> bool:
    if pattern.startswith("*."):
        return host.endswith(pattern[1:]) and host != pattern[2:]
    return host == pattern


def _split_allowlist(patterns: tuple[str, ...]) -> tuple[list[str], list]:
    names, networks = [], []
    for p in patterns:
        try:
            networks.append(ipaddress.ip_network(p, strict=False))
        except ValueError:
            names.append(p.lower())
    return names, networks


def check_host_static(host: str, ip: IPAddress | None, policy: TargetPolicy) -> None:
    """Comprobaciones previas a resolver DNS."""
    if ip is not None:
        if not ip_is_allowed(ip, policy):
            raise TargetNotAllowed(
                "La dirección IP no está permitida (privada, loopback, link-local, metadatos u otra red interna)"
            )
    else:
        if host in _ALWAYS_BLOCKED_NAMES:
            raise TargetNotAllowed("El destino apunta a un servicio de metadatos y está bloqueado")
        if not policy.allow_private and _is_local_name(host):
            raise TargetNotAllowed("Los nombres locales o internos no están permitidos")
    if policy.allowed_hosts:
        names, networks = _split_allowlist(policy.allowed_hosts)
        by_name = any(_allow_pattern_matches(host, n) for n in names)
        by_ip = ip is not None and any(ip in net for net in networks)
        # Con redes (CIDR) en la lista, un nombre puede quedar autorizado al resolverse: se decide después.
        if not by_name and not by_ip and (ip is not None or not networks):
            raise TargetNotAllowed("El destino no está en la lista de destinos autorizados")


def validate_resolved(host: str, ips: list[str], policy: TargetPolicy) -> list[IPAddress]:
    """Valida TODAS las direcciones resueltas. Un solo resultado no permitido rechaza el destino."""
    if not ips:
        raise TargetNotAllowed("El nombre no resolvió a ninguna dirección")
    parsed: list[IPAddress] = []
    for raw in ips:
        ip = ipaddress.ip_address(raw.split("%")[0])
        if not ip_is_allowed(ip, policy):
            raise TargetNotAllowed(f"El destino resuelve a una dirección no permitida ({ip})")
        parsed.append(ip)
    if policy.allowed_hosts:
        names, networks = _split_allowlist(policy.allowed_hosts)
        by_name = any(_allow_pattern_matches(host, n) for n in names)
        by_ips = bool(networks) and all(any(ip in net for net in networks) for ip in parsed)
        if not by_name and not by_ips:
            raise TargetNotAllowed("El destino no está en la lista de destinos autorizados")
    return parsed


# --- objetivos (URL / host:puerto) -----------------------------------------------------------------------------------
@dataclass(frozen=True)
class NormalizedTarget:
    check_type: str
    host: str
    ip: IPAddress | None
    port: int | None  # puerto explícito (TCP: obligatorio)
    scheme: str | None
    path_query: str  # solo HTTP(S), ya codificado
    normalized: str  # texto que se guarda en la BD

    @property
    def effective_port(self) -> int:
        if self.port is not None:
            return self.port
        return 443 if self.scheme == "https" else 80


def _host_for_url(host: str, ip: IPAddress | None) -> str:
    return f"[{host}]" if isinstance(ip, ipaddress.IPv6Address) else host


def _reject_bad_chars(text: str) -> None:
    if len(text) > 500:
        raise TargetNotAllowed("El destino es demasiado largo (máximo 500 caracteres)")
    if "\\" in text or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in text):
        raise TargetNotAllowed("El destino contiene caracteres no permitidos")


def parse_http_target(check_type: str, target: str, policy: TargetPolicy) -> NormalizedTarget:
    text = target.strip()
    _reject_bad_chars(text)
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise TargetNotAllowed("La URL no es válida") from None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise TargetNotAllowed("Solo se permiten URLs http:// o https://")
    if scheme != check_type:
        raise TargetNotAllowed(f"La URL debe empezar con {check_type}:// para este tipo de comprobación")
    if not parts.netloc or "@" in parts.netloc:
        raise TargetNotAllowed("La URL debe tener host y no puede incluir usuario ni contraseña")
    if port is not None and not (1 <= port <= 65535):
        raise TargetNotAllowed("El puerto debe estar entre 1 y 65535")
    host, ip = normalize_host(parts.hostname or "")
    check_host_static(host, ip, policy)

    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(parts.query, safe="=&%:@!$'()*+,;/?-._~")
    path_query = path + (f"?{query}" if query else "")
    normalized = f"{scheme}://{_host_for_url(host, ip)}{f':{port}' if port else ''}{path_query}"
    if len(normalized) > 500:
        raise TargetNotAllowed("El destino es demasiado largo (máximo 500 caracteres)")
    return NormalizedTarget(check_type, host, ip, port, scheme, path_query, normalized)


def parse_tcp_target(target: str, port: int | None, policy: TargetPolicy) -> NormalizedTarget:
    text = target.strip()
    _reject_bad_chars(text)
    if "://" in text or "/" in text:
        raise TargetNotAllowed("Para TCP indica solo el host o la IP (sin http:// ni rutas)")
    if port is None or not (1 <= port <= 65535):
        raise TargetNotAllowed("Indica un puerto TCP entre 1 y 65535")
    if text.count(":") == 1:  # host:puerto
        raise TargetNotAllowed("Indica el puerto en su propio campo, no dentro del host")
    host, ip = normalize_host(text)
    check_host_static(host, ip, policy)
    return NormalizedTarget("tcp", host, ip, port, None, "", host)


def parse_target(check_type: str, target: str, port: int | None, policy: TargetPolicy) -> NormalizedTarget:
    if check_type in ("http", "https"):
        if port is not None:
            raise TargetNotAllowed("En HTTP/HTTPS el puerto se indica dentro de la URL")
        return parse_http_target(check_type, target, policy)
    if check_type == "tcp":
        return parse_tcp_target(target, port, policy)
    raise TargetNotAllowed("Tipo de comprobación no soportado")


def redact_url(url: str) -> str:
    """Quita query y fragmento (pueden contener tokens) para mostrarlo en auditoría o a usuarios de solo lectura."""
    base = url.split("#", 1)[0]
    return base.split("?", 1)[0] + "?…" if "?" in base else base
