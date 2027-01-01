"""Downloads a web page on a person's behalf, without letting that reach private addresses."""

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx2

from tavola import __version__

MAX_REDIRECTS = 5
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT_SECONDS = 15
# Says plainly what is asking. In testing against popular recipe sites this was let through
# more often than a browser's name, which bot filters reject when the rest doesn't match.
_HEADERS = {
    "User-Agent": f"Tavola/{__version__} (personal recipe archiver)",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class FetchError(Exception):
    """The page couldn't be downloaded."""


def check_public(url: str) -> None:
    """Refuses links that point at this server, the home network or other internal addresses.

    Without this, the import box could be used to read things only the server can reach.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Not a web address")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
        found = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as error:
        raise FetchError("Address not found") from error
    for *_, sockaddr in found:
        if not ipaddress.ip_address(sockaddr[0].split("%")[0]).is_global:
            raise FetchError("Address is not on the public internet")


def fetch_html(url: str, *, transport: httpx2.BaseTransport | None = None) -> tuple[str, str]:
    """Returns the final address after redirects, and the page's HTML."""
    try:
        with httpx2.Client(
            headers=_HEADERS, timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=transport
        ) as client:
            # Redirects are followed by hand so that every hop is checked, not just the first.
            for _ in range(MAX_REDIRECTS + 1):
                check_public(url)
                with client.stream("GET", url) as response:
                    if response.is_redirect and "location" in response.headers:
                        url = urljoin(url, response.headers["location"])
                        continue
                    if response.status_code != 200:
                        raise FetchError(f"The site answered {response.status_code}")
                    media_type = response.headers.get("content-type", "").split(";")[0].strip()
                    if media_type not in ("text/html", "application/xhtml+xml", ""):
                        raise FetchError("Not a web page")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise FetchError("The page is too large")
                    encoding = response.charset_encoding or "utf-8"
                    try:
                        return url, body.decode(encoding, errors="replace")
                    except LookupError:
                        return url, body.decode("utf-8", errors="replace")
            raise FetchError("Too many redirects")
    except httpx2.HTTPError as error:
        raise FetchError(str(error) or type(error).__name__) from error
