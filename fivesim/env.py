"""Minimal `.env` loader and environment helpers (no dependencies).

Used by the CLI entry points so configuration can live in a `.env` file next
to the project (or in the current directory) instead of being repeated on the
command line. Real environment variables always take precedence over `.env`.
"""

import os

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_dotenv(path=None):
    """Locate a .env file: explicit path, FIVESIM_ENV, cwd, then project root."""
    if path:
        return path if os.path.isfile(path) else None
    env_path = os.environ.get('FIVESIM_ENV')
    if env_path:
        return env_path if os.path.isfile(env_path) else None
    for candidate in (os.path.join(os.getcwd(), '.env'),
                       os.path.join(_ROOT, '.env')):
        if os.path.isfile(candidate):
            return candidate
    return None


def parse_dotenv(text):
    """Parse KEY=VALUE lines; supports comments, `export`, and quotes."""
    values = {}
    for raw in (text or '').splitlines():
        line = raw.strip().lstrip('\ufeff')
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[len('export '):].strip()
        if '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = (value.replace('\\n', '\n')
                         .replace('\\"', '"').replace('\\\\', '\\'))
        elif ' #' in value:
            value = value.split(' #', 1)[0].rstrip()
        values[key] = value
    return values


def load_dotenv(path=None, override=False):
    """Load a .env file into os.environ.

    Returns the parsed dict (empty if no file was found). Existing environment
    variables win unless override=True.
    """
    found = find_dotenv(path)
    if not found:
        return {}
    try:
        with open(found, 'r', encoding='utf-8-sig') as f:
            values = parse_dotenv(f.read())
    except OSError:
        return {}
    for key, value in values.items():
        if override or key not in os.environ:
            os.environ[key] = value
    return values


def env_str(name, default=None):
    value = os.environ.get(name)
    if value is None or value == '':
        return default
    return value


def env_int(name, default=None):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    try:
        return int(value)
    except ValueError:
        return default


def env_float(name, default=None):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    try:
        return float(value)
    except ValueError:
        return default


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')
