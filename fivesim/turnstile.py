"""Cloudflare Turnstile solving via fellio/cfsolve (``cf-solve`` binary).

cfsolve (https://github.com/fellio/cfsolve) runs the real Turnstile challenge
script in a V8 sandbox and prints a token as JSON.
"""

import json
import os
import shutil
import subprocess
import time

from .constants import TURNSTILE_SITEKEY
from .errors import TurnstileError

_PACKAGE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_cfsolve_path():
    """Locate cf-solve: FIVESIM_CFSOLVE_PATH, CFSOLVE_PATH, bin/, PATH."""
    override = (os.environ.get('FIVESIM_CFSOLVE_PATH')
                or os.environ.get('CFSOLVE_PATH'))
    if override:
        return override
    for candidate in (
        os.path.join(_PACKAGE_ROOT, 'bin', 'cf-solve.exe'),
        os.path.join(_PACKAGE_ROOT, 'bin', 'cf-solve'),
        os.path.join(os.getcwd(), 'bin', 'cf-solve.exe'),
        os.path.join(os.getcwd(), 'bin', 'cf-solve'),
    ):
        if os.path.isfile(candidate):
            return candidate
    return shutil.which('cf-solve') or shutil.which('cf-solve.exe')


def cfsolve_available(cfsolve_path=None):
    path = cfsolve_path or default_cfsolve_path()
    return bool(path and os.path.isfile(path))


def solve_turnstile(url, sitekey=None, *, proxy=None, wait=40, timeout=120,
                     cfsolve_path=None, extra_args=None, country=None,
                     detect_country=False, seed=None, synthetic=False,
                     action=None, cdata=None):
    """Solve Turnstile for `url` and return ``(token, outcome_dict)``.

    Raises TurnstileError when cf-solve fails or returns no token.
    """
    exe = cfsolve_path or default_cfsolve_path()
    if not exe or not os.path.isfile(exe):
        raise TurnstileError(
            f"cf-solve executable not found (set FIVESIM_CFSOLVE_PATH or "
            f"place it at bin/cf-solve.exe). Looked for: {exe}")
    cmd = [
        exe, url,
        '--turnstile',
        '--sitekey', sitekey or TURNSTILE_SITEKEY,
        '--wait', str(wait),
        '--json',
    ]
    if proxy:
        cmd += ['--proxy', proxy]
    if action:
        cmd += ['--action', action]
    if cdata:
        cmd += ['--cdata', cdata]
    if country:
        cmd += ['--country', country]
    if detect_country:
        cmd += ['--detect-country']
    if seed is not None:
        cmd += ['--seed', str(seed)]
    if synthetic:
        cmd += ['--synthetic']
    if extra_args:
        cmd += [str(a) for a in extra_args]

    started = time.time()
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise TurnstileError(f"cf-solve timed out after {timeout}s") from e

    stdout = (proc.stdout or '').strip()
    stderr = (proc.stderr or '').strip()
    outcome = None
    if stdout:
        try:
            outcome = json.loads(stdout.splitlines()[-1])
        except ValueError:
            outcome = None
    token = outcome.get('turnstile') if isinstance(outcome, dict) else None
    if proc.returncode != 0 or not token:
        detail = ''
        if isinstance(outcome, dict):
            detail = (outcome.get('error') or outcome.get('verdict_text')
                      or outcome.get('verdict') or '')
        if not detail:
            detail = stderr[-400:] or stdout[-400:]
        raise TurnstileError(
            f"cf-solve failed (exit={proc.returncode}, "
            f"{time.time() - started:.1f}s): {detail}")
    return token, outcome
