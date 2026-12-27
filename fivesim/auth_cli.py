"""Shared command-line arguments for commands that authenticate to 5sim."""

from .constants import TOKEN_CACHE
from .env import env_bool, env_int, env_str


def add_auth_arguments(parser):
    """Add account / API key / session / proxy options to an argparse parser."""
    parser.add_argument(
        '--account', default=None,
        help='5sim account as email:password (not needed with --api-key)')
    parser.add_argument('--email', default=None, help='5sim account email')
    parser.add_argument('--password', default=None, help='5sim account password')
    parser.add_argument(
        '--api-key', default=env_str('FIVESIM_API_KEY'),
        help='5sim API key (skips email login and Turnstile; '
             'or set FIVESIM_API_KEY)')
    parser.add_argument(
        '--proxy', default=env_str('FIVESIM_PROXY'),
        help='optional proxy URL for 5sim requests')
    parser.add_argument(
        '--cfsolve-path', default=env_str('FIVESIM_CFSOLVE_PATH'),
        help='path to cf-solve.exe')
    parser.add_argument(
        '--turnstile-wait', type=int,
        default=env_int('FIVESIM_TURNSTILE_WAIT', 40),
        help='--wait seconds passed to cfsolve')
    parser.add_argument(
        '--cfsolve-timeout', type=int,
        default=env_int('FIVESIM_CFSOLVE_TIMEOUT', 120),
        help='hard timeout for one cfsolve run')
    parser.add_argument(
        '--timeout', type=int, default=env_int('FIVESIM_HTTP_TIMEOUT', 30),
        help='HTTP timeout in seconds')
    parser.add_argument(
        '--token-cache', default=env_str('FIVESIM_TOKEN_CACHE', TOKEN_CACHE),
        help='session cache JSON')
    parser.add_argument(
        '--no-cache', dest='use_cache', action='store_false',
        default=env_bool('FIVESIM_USE_CACHE', True),
        help='ignore cached session and log in again')
    return parser


def resolve_credentials(args):
    """Return ``(email, password)`` from CLI args; validates when needed."""
    email = getattr(args, 'email', None)
    password = getattr(args, 'password', None)
    account = getattr(args, 'account', None)
    if account:
        if ':' not in account:
            raise ValueError('--account must be email:password')
        email, password = account.split(':', 1)
    api_key = getattr(args, 'api_key', None)
    if not api_key and (not email or not password):
        raise ValueError(
            'provide --account email:password, --email and --password, '
            'or --api-key (or set FIVESIM_API_KEY)')
    return email, password


def login_from_args(args):
    """Log in using CLI args and return ``(client, profile, used_cache)``."""
    from .buyer import login_with_cache  # local import avoids a cycle

    email, password = resolve_credentials(args)
    return login_with_cache(
        email, password, api_key=getattr(args, 'api_key', None),
        proxy=args.proxy, cfsolve_path=args.cfsolve_path,
        timeout=args.timeout, turnstile_wait=args.turnstile_wait,
        cfsolve_timeout=args.cfsolve_timeout, token_cache=args.token_cache,
        use_cache=args.use_cache)
