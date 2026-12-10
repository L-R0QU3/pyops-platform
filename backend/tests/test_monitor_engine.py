import asyncio
import socket
import ssl
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer

import httpx
import pytest

from app.monitoring import engine
from app.monitoring.engine import EngineLimits, MonitorSpec, perform_check
from app.monitoring.policy import TargetPolicy
from tests.conftest import _Handler

STRICT = TargetPolicy()
LOCAL_OK = TargetPolicy(allow_private=True)  # permite loopback para probar contra servidores locales reales


def spec(check_type, target, port=None, timeout=5, warn=None):
    return MonitorSpec(check_type, target, port, timeout, warn)


def url(server, path):
    return f"http://127.0.0.1:{server.server_address[1]}{path}"


# ------------------------------------------------------------------ HTTP real
async def test_http_ok(http_server):
    out = await perform_check(spec("http", url(http_server, "/ok")), LOCAL_OK)
    assert out.status == "ONLINE" and out.http_status == 200 and out.error_message is None
    assert out.response_time_ms > 0 and out.duration_ms >= out.response_time_ms
    assert out.details["resolved_ip"] == "127.0.0.1" and out.details["redirects"] == 0 and out.details["bytes_read"] == 2
    assert http_server.hits[0][2].startswith("PyOps-Monitor")


async def test_status_mapping_4xx_warning_5xx_offline(http_server):
    w = await perform_check(spec("http", url(http_server, "/missing")), LOCAL_OK)
    assert (w.status, w.http_status) == ("WARNING", 404) and "404" in w.error_message
    o = await perform_check(spec("http", url(http_server, "/boom")), LOCAL_OK)
    assert (o.status, o.http_status) == ("OFFLINE", 500)


async def test_redirect_followed_and_counted(http_server):
    out = await perform_check(spec("http", url(http_server, "/redir")), LOCAL_OK)
    assert out.status == "ONLINE" and out.details["redirects"] == 1 and out.details["final_url"].endswith("/ok")


async def test_redirect_loop_is_capped(http_server):
    out = await perform_check(spec("http", url(http_server, "/loop")), LOCAL_OK, EngineLimits(max_redirects=3))
    assert out.status == "WARNING" and "redirecciones" in out.error_message
    assert len(http_server.hits) == 4  # 1 petición inicial + 3 redirecciones, ni una más


async def test_redirect_to_cloud_metadata_is_blocked_even_when_private_allowed(http_server):
    out = await perform_check(spec("http", url(http_server, "/to-metadata")), LOCAL_OK)
    assert out.status == "UNKNOWN" and out.details == {"blocked": True}
    assert "bloqueado" in out.error_message.lower() and len(http_server.hits) == 1


async def test_redirect_to_other_protocol_is_blocked(http_server):
    out = await perform_check(spec("http", url(http_server, "/to-ftp")), LOCAL_OK)
    assert out.status == "UNKNOWN" and "protocolo" in out.error_message


async def test_total_timeout_enforced(http_server):
    started = time.perf_counter()
    out = await perform_check(spec("http", url(http_server, "/slow"), timeout=1), LOCAL_OK)
    assert out.status == "OFFLINE" and "Tiempo de espera" in out.error_message
    assert time.perf_counter() - started < 2.5


async def test_slow_response_is_warning_with_threshold(http_server):
    out = await perform_check(spec("http", url(http_server, "/warm"), warn=100), LOCAL_OK)
    assert out.status == "WARNING" and "lenta" in out.error_message.lower() and out.http_status == 200
    fast = await perform_check(spec("http", url(http_server, "/ok"), warn=5000), LOCAL_OK)
    assert fast.status == "ONLINE"


async def test_response_body_size_is_capped(http_server):
    started = time.perf_counter()
    out = await perform_check(spec("http", url(http_server, "/big")), LOCAL_OK, EngineLimits(max_body_bytes=65536))
    assert out.status == "ONLINE" and out.details["bytes_read"] < 400_000  # nunca los 8 MB
    assert time.perf_counter() - started < 3


async def test_connection_refused_is_offline():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    out = await perform_check(spec("http", f"http://127.0.0.1:{port}/"), LOCAL_OK)
    assert out.status == "OFFLINE" and out.error_message


async def test_strict_policy_never_contacts_loopback(http_server):
    out = await perform_check(spec("http", url(http_server, "/ok")), STRICT)
    assert out.status == "UNKNOWN" and out.details == {"blocked": True} and http_server.hits == []


async def test_stored_dangerous_target_is_revalidated_and_not_contacted(fake_dns, http_server):
    fake_dns.set("rebind.example", ["127.0.0.1"])  # el nombre "cambió" y ahora apunta a loopback
    port = http_server.server_address[1]
    out = await perform_check(spec("http", f"http://rebind.example:{port}/ok"), STRICT)
    assert out.status == "UNKNOWN" and "no permitida" in out.error_message and http_server.hits == []
    fake_dns.set("mixed.example", ["93.184.216.34", "127.0.0.1"])  # respuesta mixta: se rechaza completa
    out = await perform_check(spec("http", f"http://mixed.example:{port}/ok"), STRICT)
    assert out.status == "UNKNOWN" and http_server.hits == []


async def test_dns_failure_is_offline(fake_dns):
    out = await perform_check(spec("http", "http://no-existe.example/"), STRICT)
    assert out.status == "OFFLINE" and "resolver" in out.error_message.lower()


async def test_connects_to_validated_ip_and_sends_original_host_header(fake_dns, http_server):
    fake_dns.set("app.test", ["127.0.0.1"])
    port = http_server.server_address[1]
    out = await perform_check(spec("http", f"http://app.test:{port}/ok"), LOCAL_OK)
    assert out.status == "ONLINE" and out.details["resolved_ip"] == "127.0.0.1"
    assert http_server.hits[0][1] == f"app.test:{port}"  # Host original; la conexión fue a la IP resuelta
    assert fake_dns.calls == ["app.test"]  # se resolvió una sola vez


# ------------------------------------------------------------------ transporte simulado (sin red)
def mock(handler):
    seen = []

    def wrapper(request: httpx.Request):
        seen.append(request)
        return handler(request)

    return httpx.MockTransport(wrapper), seen


async def test_pinned_ip_url_and_host_header(fake_dns):
    fake_dns.set("app.example", ["93.184.216.34"])
    transport, seen = mock(lambda r: httpx.Response(200, content=b"hola"))
    out = await perform_check(spec("http", "http://app.example/health?x=1"), STRICT, transport=transport)
    assert out.status == "ONLINE"
    assert (seen[0].url.host, seen[0].url.path, seen[0].url.query) == ("93.184.216.34", "/health", b"x=1")  # IP validada, no el nombre
    assert seen[0].headers["host"] == "app.example"
    assert seen[0].extensions.get("sni_hostname") is None  # solo https lo usa


async def test_https_sets_sni_to_original_hostname(fake_dns):
    fake_dns.set("secure.example", ["93.184.216.34"])
    transport, seen = mock(lambda r: httpx.Response(200))
    await perform_check(spec("https", "https://secure.example/"), STRICT, transport=transport)
    assert seen[0].url.scheme == "https" and seen[0].url.host == "93.184.216.34"
    assert seen[0].extensions["sni_hostname"] == "secure.example"


async def test_ipv6_literal_is_bracketed(fake_dns):
    transport, seen = mock(lambda r: httpx.Response(200))
    out = await perform_check(spec("http", "http://[2606:4700:4700::1111]:8080/x"), STRICT, transport=transport)
    assert out.status == "ONLINE" and str(seen[0].url) == "http://[2606:4700:4700::1111]:8080/x"


@pytest.mark.parametrize(
    "location",
    ["http://10.0.0.5/admin", "http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/latest", "http://localhost/",
     "http://intranet.example/", "//10.0.0.5/x", "http://2130706433/", "http://user:pw@example.com/", "gopher://x/", "file:///etc/passwd"],
)
async def test_every_redirect_hop_goes_through_the_policy(fake_dns, location):
    fake_dns.set("app.example", ["93.184.216.34"])
    fake_dns.set("intranet.example", ["10.0.0.5"])
    transport, seen = mock(lambda r: httpx.Response(302, headers={"location": location}))
    out = await perform_check(spec("http", "http://app.example/"), STRICT, transport=transport)
    assert out.status == "UNKNOWN" and out.details == {"blocked": True}
    assert len(seen) == 1  # la segunda petición nunca se envía


async def test_relative_redirect_stays_pinned(fake_dns):
    fake_dns.set("app.example", ["93.184.216.34"])
    transport, seen = mock(lambda r: httpx.Response(302, headers={"location": "/next"}) if r.url.path == "/" else httpx.Response(200))
    out = await perform_check(spec("http", "http://app.example/"), STRICT, transport=transport)
    assert out.status == "ONLINE" and out.details["redirects"] == 1
    assert [(r.url.host, r.url.path) for r in seen] == [("93.184.216.34", "/"), ("93.184.216.34", "/next")]


async def test_dns_rebinding_between_hops_is_caught(fake_dns):
    # 1.ª resolución: IP pública. 2.ª (tras la redirección al mismo nombre): IP interna.
    fake_dns.set("rebind.example", ["93.184.216.34"], ["10.0.0.5"])
    transport, seen = mock(lambda r: httpx.Response(302, headers={"location": "http://rebind.example/admin"}))
    out = await perform_check(spec("http", "http://rebind.example/"), STRICT, transport=transport)
    assert out.status == "UNKNOWN" and "no permitida" in out.error_message and len(seen) == 1


async def test_redirect_outside_allowlist_is_blocked(fake_dns):
    fake_dns.set("app.example", ["93.184.216.34"])
    fake_dns.set("other.example", ["93.184.216.35"])
    transport, seen = mock(lambda r: httpx.Response(302, headers={"location": "http://other.example/"}))
    pol = TargetPolicy(allowed_hosts=("app.example",))
    out = await perform_check(spec("http", "http://app.example/"), pol, transport=transport)
    assert out.status == "UNKNOWN" and "autorizados" in out.error_message and len(seen) == 1


async def test_falls_back_to_next_validated_ip_on_connect_error(fake_dns):
    fake_dns.set("multi.example", ["93.184.216.34", "93.184.216.35"])

    def handler(request):
        if request.url.host == "93.184.216.34":
            raise httpx.ConnectError("refused")
        return httpx.Response(200)

    transport, seen = mock(handler)
    out = await perform_check(spec("http", "http://multi.example/"), STRICT, transport=transport)
    assert out.status == "ONLINE" and out.details["resolved_ip"] == "93.184.216.35" and len(seen) == 2


async def test_engine_never_raises(monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("fallo inesperado con datos internos")

    monkeypatch.setattr(engine, "_check_http", boom)
    out = await perform_check(spec("http", "http://example.com/"), STRICT)
    assert out.status == "UNKNOWN" and out.error_message == "Error interno al ejecutar la comprobación"
    assert "datos internos" not in out.error_message  # no se filtran detalles internos
    assert (await perform_check(spec("ping", "8.8.8.8"), STRICT)).status == "UNKNOWN"


# ------------------------------------------------------------------ TCP
async def test_tcp_open_and_closed_ports():
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        ok = await perform_check(spec("tcp", "127.0.0.1", port), LOCAL_OK)
        assert ok.status == "ONLINE" and ok.response_time_ms >= 0 and ok.details == {"resolved_ip": "127.0.0.1", "port": port}
    finally:
        server.close()
        await server.wait_closed()
    closed = await perform_check(spec("tcp", "127.0.0.1", port), LOCAL_OK)
    assert closed.status == "OFFLINE" and "No se pudo conectar" in closed.error_message


async def test_tcp_blocked_targets_are_never_contacted(fake_dns):
    for target in ("127.0.0.1", "10.0.0.5", "169.254.169.254"):
        out = await perform_check(spec("tcp", target, 22), STRICT)
        assert out.status == "UNKNOWN" and out.details == {"blocked": True}
    fake_dns.set("db.example", ["10.1.1.1"])
    assert (await perform_check(spec("tcp", "db.example", 5432), STRICT)).status == "UNKNOWN"
    assert (await perform_check(spec("tcp", "169.254.169.254", 80), LOCAL_OK)).status == "UNKNOWN"


# ------------------------------------------------------------------ TLS real (certificado propio)
@pytest.fixture(scope="module")
def tls_material(tmp_path_factory):
    d = tmp_path_factory.mktemp("tls")
    key, crt = d / "k.pem", d / "c.pem"
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt), "-days", "2",
             "-subj", "/CN=pyops.test", "-addext", "subjectAltName=DNS:pyops.test"],
            check=True, capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("openssl no disponible")
    return key, crt


@pytest.fixture
def https_server(tls_material):
    key, crt = tls_material
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.hits = []
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


async def test_https_verifies_certificate_against_hostname_not_pinned_ip(fake_dns, https_server, tls_material):
    _, crt = tls_material
    trust = ssl.create_default_context(cafile=str(crt))
    port = https_server.server_address[1]
    fake_dns.set("pyops.test", ["127.0.0.1"])
    ok = await perform_check(spec("https", f"https://pyops.test:{port}/ok"), LOCAL_OK, ssl_context=trust)
    assert ok.status == "ONLINE" and ok.http_status == 200  # SNI/verificación con el nombre aunque se conecte a la IP

    fake_dns.set("otro.test", ["127.0.0.1"])  # el certificado NO es válido para este nombre
    bad = await perform_check(spec("https", f"https://otro.test:{port}/ok"), LOCAL_OK, ssl_context=trust)
    assert bad.status == "OFFLINE" and "TLS" in bad.error_message


async def test_https_self_signed_rejected_with_default_trust_store(fake_dns, https_server):
    port = https_server.server_address[1]
    fake_dns.set("pyops.test", ["127.0.0.1"])
    out = await perform_check(spec("https", f"https://pyops.test:{port}/ok"), LOCAL_OK)
    assert out.status == "OFFLINE" and "TLS" in out.error_message and https_server.hits == []
