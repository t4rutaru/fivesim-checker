"""Probe proxy URLs: CONNECT tunnel check and real exit IP.

    python fivesim.py proxy-test proxies.txt

Confirms every proxy is alive, can open a CONNECT tunnel, and shows which
exit IP each one gives you (so you can see whether rotating/sticky sessions
really produce distinct IPs).
"""

import argparse
import base64
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urlparse

import requests

from .env import load_dotenv, env_int
from .log_utils import log, set_log_context
from .proxy_utils import normalize_proxy_url, proxy_label


def _label(proxy_url):
    return proxy_label(proxy_url)


def connect_probe(proxy_url, target='www.google.com:443', timeout=6):
    """Open a real CONNECT tunnel through the proxy.

    Returns (ok, status_line_or_error).
    """
    p = urlparse(proxy_url)
    if not p.hostname:
        return False, 'malformed proxy url'
    sock = None
    try:
        sock = socket.create_connection(
            (p.hostname, p.port or 80), timeout=timeout)
        sock.settimeout(timeout)
        auth = b''
        if p.username:
            cred = f'{unquote(p.username)}:{unquote(p.password or "")}'
            token = base64.b64encode(cred.encode()).decode()
            auth = f'Proxy-Authorization: Basic {token}\r\n'.encode()
        sock.sendall(
            f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n'.encode()
            + auth + b'\r\n')
        resp = b''
        while b'\r\n\r\n' not in resp and len(resp) < 1024:
            chunk = sock.recv(512)
            if not chunk:
                break
            resp += chunk
        line = resp.split(b'\r\n', 1)[0].decode('latin1', 'replace')
        if not line.startswith('HTTP/'):
            return False, 'no HTTP response from proxy'
        return (' 200 ' in line), line.strip()
    except Exception as e:
        return False, f'{type(e).__name__}: {e}'
    finally:
        try:
            if sock:
                sock.close()
        except Exception:
            pass


def probe_exit_ip(proxy_url, test_url='https://api.ipify.org', timeout=20):
    """Return a dict with tunnel status, exit IP and elapsed time."""
    t0 = time.time()
    result = {
        'proxy': proxy_url,
        'label': _label(proxy_url),
        'ok': False,
        'tunnel': None,
        'exit_ip': None,
        'status': None,
        'error': None,
        'elapsed': 0.0,
    }
    tunnel_ok, detail = connect_probe(proxy_url)
    result['tunnel'] = detail
    if not tunnel_ok:
        result['error'] = detail
        result['elapsed'] = round(time.time() - t0, 2)
        return result
    px = {'http': proxy_url, 'https': proxy_url}
    try:
        r = requests.get(test_url, proxies=px, timeout=timeout)
        result['status'] = r.status_code
        result['exit_ip'] = r.text.strip()[:120]
        result['ok'] = r.status_code == 200
    except Exception as e:
        result['error'] = f'{type(e).__name__}: {e}'
    result['elapsed'] = round(time.time() - t0, 2)
    return result


def test_proxies(proxies=None, proxy_file=None, threads=5,
                  test_url='https://api.ipify.org', timeout=20):
    """Probe a list (or proxy file) of URLs and return a list of results."""
    if proxy_file:
        with open(proxy_file, 'r', encoding='utf-8-sig',
                  errors='ignore') as f:
            proxies = [normalize_proxy_url(line.strip().lstrip('\ufeff'))
                       for line in f
                       if line.strip().lstrip('\ufeff')
                       and not line.strip().startswith('#')]
    proxies = [normalize_proxy_url(p) for p in (proxies or [])
               if str(p).strip() and normalize_proxy_url(p)]
    if not proxies:
        raise ValueError('No proxies supplied')
    workers = max(1, min(int(threads), len(proxies)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(
            lambda p: probe_exit_ip(p, test_url=test_url, timeout=timeout),
            proxies))


def main(argv=None):
    load_dotenv()
    set_log_context('proxy-test')
    parser = argparse.ArgumentParser(
        description='Check proxy URLs: open a CONNECT tunnel and report exit IP.')
    parser.add_argument('proxy_file',
                        help='text file with one proxy URL per line')
    parser.add_argument('--threads', type=int,
                        default=env_int('FIVESIM_PROXY_TEST_THREADS', 5),
                        help='parallel probes (default: 5)')
    parser.add_argument('--timeout', type=int, default=20,
                        help='HTTP request timeout in seconds (default: 20)')
    parser.add_argument('--url', default='https://api.ipify.org',
                        help='URL used to read the exit IP '
                             '(default: https://api.ipify.org)')
    args = parser.parse_args(argv)

    try:
        results = test_proxies(
            proxy_file=args.proxy_file, threads=args.threads,
            test_url=args.url, timeout=args.timeout)
    except (FileNotFoundError, ValueError) as e:
        log(f"[!] {e}")
        sys.exit(1)

    log('')
    for r in results:
        if r['ok']:
            log(f"[OK]   {r['label']:24} exit_ip={r['exit_ip']}"
                f"  ({r['elapsed']:.2f}s)")
        else:
            log(f"[FAIL] {r['label']:24} {r['error']}"
                f"  ({r['elapsed']:.2f}s)")

    by_ip = {}
    for r in results:
        if r['ok']:
            by_ip.setdefault(r['exit_ip'], []).append(r['label'])
    log('')
    log(f"Proxies tested: {len(results)}  working: "
        f"{sum(1 for r in results if r['ok'])}  unique exit IPs: {len(by_ip)}")
    for ip, labels in by_ip.items():
        log(f"  {ip} <- {len(labels)} proxy(ies): {', '.join(labels)}")
    sys.exit(0 if any(r['ok'] for r in results) else 1)
