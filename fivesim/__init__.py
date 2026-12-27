"""5sim.net account checker with Cloudflare Turnstile via cfsolve.

Public API::

    from fivesim import check_account, check_accounts, FiveSimClient
"""

from .log_utils import log, set_log_context, get_log_context
from .env import (load_dotenv, parse_dotenv, find_dotenv,
                   env_str, env_int, env_float, env_bool)
from .proxy_utils import normalize_proxy_url, proxy_label
from .proxy_test import test_proxies, probe_exit_ip, connect_probe
from .constants import (
    VERSION, BASE_URL, LOGIN_URL, CSRF_URL, LOGIN_API, SIGNUP_API,
    PROFILE_API, ORDERS_API, LOGOUT_API, TURNSTILE_SITEKEY, TOKEN_CACHE,
    DEFAULT_OUTPUT,
)
from .errors import (
    FiveSimError, TurnstileError, RateLimitError, LoginError, ProfileError,
    BuyError,
)
from .turnstile import (
    default_cfsolve_path, cfsolve_available, solve_turnstile,
)
from .client import FiveSimClient, requests_proxies
from .checker import (
    FiveSimChecker, check_account, check_accounts,
    load_session_cache, write_session_cache,
)
from .buyer import (
    highest_rate, flatten_prices, smart_sort_key, choose_smart_offers,
    smart_buy, login_with_cache, print_order,
)
from .order_utils import wait_for_order
from .catalog import (
    normalize_countries, normalize_products, filter_products,
    select_price_offers,
)
from .cli import main

__version__ = VERSION

__all__ = [
    # logging / env
    'log', 'set_log_context', 'get_log_context',
    'load_dotenv', 'parse_dotenv', 'find_dotenv',
    'env_str', 'env_int', 'env_float', 'env_bool',
    # proxy helpers
    'normalize_proxy_url', 'proxy_label',
    'test_proxies', 'probe_exit_ip', 'connect_probe',
    # constants
    'BASE_URL', 'LOGIN_URL', 'CSRF_URL', 'LOGIN_API', 'SIGNUP_API',
    'PROFILE_API', 'ORDERS_API', 'LOGOUT_API', 'TURNSTILE_SITEKEY',
    'TOKEN_CACHE', 'DEFAULT_OUTPUT',
    # errors
    'FiveSimError', 'TurnstileError', 'RateLimitError', 'LoginError',
    'ProfileError', 'BuyError',
    # turnstile / client
    'default_cfsolve_path', 'cfsolve_available', 'solve_turnstile',
    'FiveSimClient', 'requests_proxies',
    # checker
    'FiveSimChecker', 'check_account', 'check_accounts',
    'load_session_cache', 'write_session_cache',
    # buyer / orders
    'highest_rate', 'flatten_prices', 'smart_sort_key',
    'choose_smart_offers', 'smart_buy', 'login_with_cache', 'print_order',
    'wait_for_order',
    # catalog helpers
    'normalize_countries', 'normalize_products', 'filter_products',
    'select_price_offers',
    # cli
    'main', '__version__',
]
