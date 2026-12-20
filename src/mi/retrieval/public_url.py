"""Validate remote public HTTP targets before fetching unregistered citations."""

from ipaddress import ip_address
import socket
from urllib.parse import urlsplit


def check_public_url(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.port not in (None, 443)):
        raise ValueError("public HTTPS URL required")
    addresses = socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("non_public_address")
    return url
