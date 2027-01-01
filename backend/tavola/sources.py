from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Query parameters that track where a visitor came from rather than choosing the page.
_TRACKING_PREFIXES = ("utm_",)
_TRACKING_NAMES = {"fbclid", "gclid", "msclkid", "mc_cid", "mc_eid", "igshid", "ref", "ref_src"}


def source_key(url: str | None) -> str | None:
    """Reduces a link to a form where two links to the same page compare equal.

    Ignores http versus https, "www.", capitalization of the host, a trailing slash,
    the fragment and tracking parameters. Used only for matching; the link is stored as given.
    """
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:  # not a well-formed address
        return None
    host = (parts.hostname or "").lower().removeprefix("www.")
    if not host:
        return None
    if port and port not in (80, 443):
        host = f"{host}:{port}"
    query = urlencode(
        sorted(
            (name, value)
            for name, value in parse_qsl(parts.query, keep_blank_values=True)
            if name.lower() not in _TRACKING_NAMES
            and not name.lower().startswith(_TRACKING_PREFIXES)
        )
    )
    return urlunsplit(("", host, parts.path.rstrip("/"), query, "")).removeprefix("//")
