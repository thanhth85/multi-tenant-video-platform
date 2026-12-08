from urllib.parse import urlsplit


def validate_rtsp_url(value):
    """Accept camera paths and query strings as supplied, including nested paths."""
    url = str(value or '').strip()
    if not url or any(character.isspace() or ord(character) < 32 or ord(character) == 127
                      for character in url):
        raise ValueError('Valid RTSP URL required')
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ('rtsp', 'rtsps') or not parsed.hostname
                or parsed.fragment or parsed.port == 0 or parsed.username or parsed.password):
            raise ValueError('Valid RTSP URL required')
    except ValueError as exc:
        raise ValueError('Valid RTSP URL required') from exc
    return url
