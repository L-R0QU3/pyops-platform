import time

import jwt

from app.core.security import ALGORITHM, create_access_token, decode_access_token, hash_password, verify_password


def test_password_hash_roundtrip():
    h = hash_password("ClaveSegura123")
    assert h != "ClaveSegura123" and h.startswith("$argon2")
    assert verify_password("ClaveSegura123", h)
    assert not verify_password("otra", h)
    assert not verify_password("x", "no-es-un-hash")


def test_token_roundtrip():
    token, expires = create_access_token(42)
    assert expires > 0
    assert decode_access_token(token) == 42


def test_token_rejected_when_expired_tampered_or_wrong_key():
    expired, _ = create_access_token(1, expires_minutes=-1)
    assert decode_access_token(expired) is None
    good, _ = create_access_token(1)
    assert decode_access_token(good[:-2] + "xx") is None
    forged = jwt.encode({"sub": "1", "exp": int(time.time()) + 600}, "otra-clave-otra-clave-otra-clave-1234", algorithm=ALGORITHM)
    assert decode_access_token(forged) is None
    assert decode_access_token("basura") is None


def test_token_without_exp_is_rejected():
    from app.core.config import get_settings

    no_exp = jwt.encode({"sub": "1"}, get_settings().secret_key, algorithm=ALGORITHM)
    assert decode_access_token(no_exp) is None
