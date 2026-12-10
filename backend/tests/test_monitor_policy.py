import ipaddress

import pytest

from app.core.ratelimit import RateLimiter
from app.monitoring.policy import (
    TargetNotAllowed, TargetPolicy, ip_is_allowed, normalize_host, parse_http_target, parse_target, redact_url,
    validate_resolved,
)

STRICT = TargetPolicy()
PRIVATE_OK = TargetPolicy(allow_private=True)

ALWAYS_BLOCKED = [
    "169.254.169.254", "169.254.170.2", "169.254.1.1", "fe80::1", "fd00:ec2::254", "100.100.100.200", "168.63.129.16",
    "0.0.0.0", "0.1.2.3", "::", "224.0.0.1", "ff02::1", "255.255.255.255", "240.0.0.1",
    "::ffff:169.254.169.254", "64:ff9b::a9fe:a9fe",  # metadatos disfrazados de IPv6
]
PRIVATE_OR_LOOPBACK = [
    "127.0.0.1", "127.255.255.254", "10.0.0.1", "172.16.0.1", "172.31.255.255", "192.168.0.1", "100.64.0.1",
    "::1", "fd00::1", "::ffff:127.0.0.1", "::ffff:10.0.0.5", "64:ff9b::7f00:1", "::127.0.0.1", "2002:7f00:1::",
]
PUBLIC = ["8.8.8.8", "93.184.216.34", "1.1.1.1", "2606:4700:4700::1111", "::ffff:8.8.8.8", "64:ff9b::808:808"]


@pytest.mark.parametrize("ip", ALWAYS_BLOCKED)
def test_always_blocked_even_with_private_authorization(ip):
    addr = ipaddress.ip_address(ip)
    assert not ip_is_allowed(addr, STRICT)
    assert not ip_is_allowed(addr, PRIVATE_OK)


@pytest.mark.parametrize("ip", PRIVATE_OR_LOOPBACK)
def test_private_and_loopback_need_explicit_authorization(ip):
    addr = ipaddress.ip_address(ip)
    assert not ip_is_allowed(addr, STRICT)
    assert ip_is_allowed(addr, PRIVATE_OK)


@pytest.mark.parametrize("ip", PUBLIC)
def test_public_addresses_allowed(ip):
    assert ip_is_allowed(ipaddress.ip_address(ip), STRICT)


BAD_URLS = [
    "ftp://example.com/", "file:///etc/passwd", "gopher://example.com/", "javascript:alert(1)", "//example.com/",
    "example.com", "http:///path", "http://user:pass@example.com/", "http://evil.com@127.0.0.1/",
    "http://example.com\\@127.0.0.1/", "http://exa mple.com/", "http://example.com/a\nb", "http://exa\tmple.com/", "http://example.com:0/",
    "http://example.com:99999/", "http://example.com:abc/", "http://" + "a" * 600 + ".com/",
    "http://127.0.0.1/", "http://127.0.0.1:8080/admin", "http://localhost/", "http://LOCALHOST./", "http://api.localhost/",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/", "http://[fd00:ec2::254]/", "http://metadata.google.internal/",
    "http://metadata/", "http://foo.internal/", "http://nas.local/", "http://intranet/",
    "http://2130706433/", "http://0x7f.0.0.1/", "http://0177.0.0.1/", "http://127.1/", "http://0x7f000001/", "http://1.2.3/",
    "http://exa_mple.com/", "http://-bad.example.com/", "http://[fe80::1%25eth0]/",
]


@pytest.mark.parametrize("url", BAD_URLS)
def test_dangerous_or_malformed_http_targets_are_rejected(url):
    with pytest.raises(TargetNotAllowed):
        parse_http_target("http", url, STRICT)


def test_scheme_must_match_check_type():
    with pytest.raises(TargetNotAllowed):
        parse_http_target("https", "http://example.com/", STRICT)
    with pytest.raises(TargetNotAllowed):
        parse_http_target("http", "https://example.com/", STRICT)


def test_valid_http_targets_are_normalized():
    t = parse_http_target("https", " HTTPS://Example.COM:8443/Salud check?token=abc d#frag ".replace(" check", "%20check").replace(" d", "%20d").strip(), STRICT)
    assert t.host == "example.com" and t.port == 8443 and t.scheme == "https"
    assert t.normalized == "https://example.com:8443/Salud%20check?token=abc%20d"  # fragmento eliminado
    assert parse_http_target("http", "http://example.com", STRICT).normalized == "http://example.com/"
    assert parse_http_target("http", "http://[2606:4700:4700::1111]:8080/x", STRICT).normalized == "http://[2606:4700:4700::1111]:8080/x"
    assert parse_http_target("http", "http://8.8.8.8/", STRICT).ip == ipaddress.ip_address("8.8.8.8")
    assert parse_http_target("http", "http://bücher.example/", STRICT).host == "xn--bcher-kva.example"
    assert parse_http_target("http", "http://example.com./", STRICT).host == "example.com"


def test_private_targets_allowed_only_with_authorization_and_metadata_never():
    for url in ["http://127.0.0.1:8080/", "http://10.0.0.5/", "http://localhost/", "http://nas.local/", "http://intranet/", "http://[::1]/"]:
        assert parse_http_target("http", url, PRIVATE_OK)
    for url in ["http://169.254.169.254/", "http://metadata.google.internal/", "http://[fe80::1]/", "http://0.0.0.0/", "http://2130706433/"]:
        with pytest.raises(TargetNotAllowed):
            parse_http_target("http", url, PRIVATE_OK)


def test_http_does_not_accept_separate_port():
    with pytest.raises(TargetNotAllowed):
        parse_target("http", "http://example.com/", 80, STRICT)


def test_tcp_targets():
    t = parse_target("tcp", "Example.com", 443, STRICT)
    assert (t.host, t.port, t.normalized) == ("example.com", 443, "example.com")
    assert parse_target("tcp", "2606:4700:4700::1111", 53, STRICT).ip is not None
    for target, port in [("example.com", None), ("example.com", 0), ("example.com", 70000), ("example.com:22", 22),
                         ("http://example.com", 80), ("example.com/path", 80), ("127.0.0.1", 22), ("localhost", 22),
                         ("169.254.169.254", 80), ("10.0.0.1", 3306), ("2130706433", 22), ("", 22)]:
        with pytest.raises(TargetNotAllowed):
            parse_target("tcp", target, port, STRICT)
    assert parse_target("tcp", "10.0.0.1", 3306, PRIVATE_OK)


def test_unknown_check_type_rejected():
    with pytest.raises(TargetNotAllowed):
        parse_target("ping", "8.8.8.8", None, STRICT)


# ---- resolución DNS: se validan TODAS las respuestas ----
def test_resolved_addresses_must_all_be_allowed():
    assert [str(i) for i in validate_resolved("example.com", ["93.184.216.34", "2606:2800:220:1::1"], STRICT)]
    for answers in (["10.0.0.5"], ["127.0.0.1"], ["169.254.169.254"], ["93.184.216.34", "10.0.0.5"],  # respuesta mixta
                    ["::ffff:127.0.0.1"], ["fe80::1%eth0"], []):
        with pytest.raises(TargetNotAllowed):
            validate_resolved("evil.example", answers, STRICT)
    assert validate_resolved("nas.example", ["10.0.0.5"], PRIVATE_OK)
    with pytest.raises(TargetNotAllowed):
        validate_resolved("evil.example", ["93.184.216.34", "169.254.169.254"], PRIVATE_OK)  # metadatos nunca


# ---- lista de destinos autorizados ----
def test_allowlist_by_name_wildcard_and_cidr():
    pol = TargetPolicy(allowed_hosts=("api.example.com", "*.corp.example", "8.8.8.0/24"))
    assert parse_http_target("http", "http://api.example.com/", pol)
    assert parse_http_target("http", "http://www.corp.example/", pol)
    assert parse_http_target("http", "http://8.8.8.8/", pol)
    with pytest.raises(TargetNotAllowed):
        parse_http_target("http", "http://1.1.1.1/", pol)  # IP literal fuera del CIDR
    # Con un CIDR en la lista, un nombre desconocido se decide al resolverlo (todas las IPs deben caer en el CIDR):
    assert parse_http_target("http", "http://otro.example/", pol)
    assert validate_resolved("otro.example", ["8.8.8.4"], pol)
    for name in ("otro.example", "corp.example", "api.example.com.evil.com"):
        with pytest.raises(TargetNotAllowed):
            validate_resolved(name, ["1.1.1.1"], pol)
    with pytest.raises(TargetNotAllowed):
        validate_resolved("otro.example", ["8.8.8.4", "1.1.1.1"], pol)  # una sola IP fuera basta para rechazar


def test_allowlist_names_only_is_enforced_before_resolving():
    pol = TargetPolicy(allowed_hosts=("api.example.com", "*.corp.example"))
    assert parse_http_target("http", "http://api.example.com/", pol)
    assert parse_http_target("http", "http://www.corp.example/", pol)
    for url in ["http://corp.example/", "http://evil.com/", "http://api.example.com.evil.com/", "http://8.8.8.8/"]:
        with pytest.raises(TargetNotAllowed):
            parse_http_target("http", url, pol)


def test_normalize_host_variants():
    assert normalize_host("EXAMPLE.com.")[0] == "example.com"
    assert normalize_host("[2606:4700:4700::1111]")[1] is not None
    for bad in ["", "   ", "a..b", "-a.com", "a" * 64 + ".com", "fe80::1%eth0"]:
        with pytest.raises(TargetNotAllowed):
            normalize_host(bad)


def test_redact_url_hides_query_and_fragment():
    assert redact_url("https://api.example.com/health?token=SECRETO#x") == "https://api.example.com/health?…"
    assert redact_url("https://api.example.com/health") == "https://api.example.com/health"


# ---- limitador de frecuencia ----
def test_rate_limiter_sliding_window():
    now = [0.0]
    rl = RateLimiter(max_events=3, window_seconds=60, clock=lambda: now[0])
    assert [rl.allow("u1") for _ in range(4)] == [True, True, True, False]
    assert rl.allow("u2")  # otro usuario no se ve afectado
    now[0] = 61
    assert rl.allow("u1")  # la ventana expiró
