"""IP del cliente detrás de proxies, sin confiar en lo que el cliente pueda inventar."""

import ipaddress

from fastapi import Request

from app.core.config import get_settings


def client_ip(request: Request) -> str | None:
    """Con TRUSTED_PROXY_HOPS=N toma la N-ésima IP de X-Forwarded-For contando DESDE LA DERECHA.

    Cada proxy añade al final la IP de quien le habló, así que la entrada de la derecha la escribió nuestro proxy
    y no el cliente. La de la izquierda sí puede falsificarse (por eso no usamos `--forwarded-allow-ips='*'`,
    que toma la primera). Si la cabecera falta o es inválida, se usa la IP de la conexión.
    """
    peer = request.client.host if request.client else None
    hops = get_settings().trusted_proxy_hops
    if hops <= 0:
        return peer
    values = [v.strip() for h in request.headers.getlist("x-forwarded-for") for v in h.split(",") if v.strip()]
    if len(values) < hops:
        return peer
    candidate = values[-hops]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return peer
