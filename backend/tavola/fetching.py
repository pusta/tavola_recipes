"""Downloads a web page on a person's behalf, without letting that reach private addresses."""

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx2

from tavola import __version__

MAX_REDIRECTS = 5
MAX_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
TIMEOUT_SECONDS = 15
# Says plainly what is asking. In testing against popular recipe sites this was let through
# more often than a browser's name, which bot filters reject when the rest doesn't match.
_HEADERS = {
    "User-Agent": f"Tavola/{__version__} (personal recipe archiver)",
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


def _download(
    url: str,
    *,
    accept: str,
    allowed: Callable[[str], bool],
    max_bytes: int,
    transport: httpx2.BaseTransport | None,
) -> tuple[str, bytes, str | None]:
    """Returns the final address after redirects, the body, and its declared text encoding."""
    try:
        with httpx2.Client(
            headers={**_HEADERS, "Accept": accept},
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,
            transport=transport,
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
                    if not allowed(media_type.lower()):
                        raise FetchError(f"Unexpected content: {media_type or 'unknown'}")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) > max_bytes:
                            raise FetchError("The download is too large")
                    return url, bytes(body), response.charset_encoding
            raise FetchError("Too many redirects")
    except httpx2.HTTPError as error:
        raise FetchError(str(error) or type(error).__name__) from error


def fetch_html(url: str, *, transport: httpx2.BaseTransport | None = None) -> tuple[str, str]:
    """Returns the final address after redirects, and the page's HTML."""
    final_url, body, encoding = _download(
        url,
        accept="text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        allowed=lambda media_type: media_type in ("text/html", "application/xhtml+xml", ""),
        max_bytes=MAX_BYTES,
        transport=transport,
    )
    try:
        return final_url, body.decode(encoding or "utf-8", errors="replace")
    except LookupError:
        return final_url, body.decode("utf-8", errors="replace")


def fetch_image(url: str, *, transport: httpx2.BaseTransport | None = None) -> bytes:
    """Downloads a picture. Whether it really is one is for the caller to check."""
    _, body, _ = _download(
        url,
        accept="image/*",
        # Some image hosts send a generic type, so only clearly wrong answers are refused here.
        allowed=lambda media_type: not media_type.startswith(("text/", "application/json")),
        max_bytes=MAX_IMAGE_BYTES,
        transport=transport,
    )
    return body
