"""Proxy URL helpers: normalization and credential-safe labels."""

from urllib.parse import quote, urlparse


def normalize_proxy_url(value):
    """Normalize common proxy line formats to ``scheme://user:pass@host:port``.

    Accepted forms:
      http://user:pass@host:port   (any scheme - returned unchanged)
      socks5://user:pass@host:port (returned unchanged)
      user:pass@host:port
      host:port:user:pass
      host:port
    """
    text = str(value or '').strip().lstrip('\ufeff')
    if not text:
        return ''
    if '://' in text:
        return text
    if '@' in text:
        return 'http://' + text
    parts = text.split(':')
    if len(parts) == 2:
        host, port = parts
        if host and port:
            return f'http://{host}:{port}'
    if len(parts) >= 4:
        host, port, user = parts[0], parts[1], parts[2]
        password = ':'.join(parts[3:])
        if host and port and user:
            return (f'http://{quote(user, safe="")}:'
                    f'{quote(password, safe="")}@{host}:{port}')
    return text


def proxy_label(proxy_url):
    """host:port only - logs must never carry proxy credentials."""
    p = urlparse(str(proxy_url or ''))
    return f'{p.hostname}:{p.port}' if p.hostname else str(proxy_url)
