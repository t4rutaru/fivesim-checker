"""CLI command for showing a 5sim account profile."""

import argparse
import json
import sys

from .auth_cli import add_auth_arguments, login_from_args
from .env import load_dotenv
from .errors import FiveSimError, LoginError, RateLimitError, TurnstileError
from .log_utils import log, set_log_context


def profile_main(argv=None):
    load_dotenv()
    set_log_context('profile')
    parser = argparse.ArgumentParser(
        description='Show 5sim account profile, balance and active orders.')
    add_auth_arguments(parser)
    parser.add_argument('--json', action='store_true',
                         help='print raw profile JSON')
    args = parser.parse_args(argv)

    try:
        client, profile, used_cache = login_from_args(args)
    except ValueError as e:
        log(f"[!] {e}")
        return 1
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        return 1
    except (LoginError, TurnstileError, FiveSimError) as e:
        log(f"[!] login failed: {e}")
        return 1

    if args.json:
        print(json.dumps(profile, ensure_ascii=False, indent=2))
        return 0
    country = profile.get('default_country') or {}
    operator = profile.get('default_operator') or {}
    log("PROFILE:")
    log(f"  id: {profile.get('id')}")
    log(f"  email: {profile.get('email')}")
    log(f"  balance: {profile.get('balance')}")
    log(f"  frozen_balance: {profile.get('frozen_balance')}")
    log(f"  rating: {profile.get('rating')}")
    log(f"  total_active_orders: {profile.get('total_active_orders')}")
    log(f"  did_order: {profile.get('did_order')}")
    log(f"  is_totp: {profile.get('is_totp')}")
    log(f"  default_country: {country.get('name') or '-'} "
        f"({country.get('iso') or '-'}, {country.get('prefix') or '-'})")
    log(f"  default_operator: {operator.get('name') or '-'}")
    log(f"  session: {'api-key' if args.api_key else ('cache' if used_cache else 'login')}")
    return 0


def max_prices_main(argv=None):
    load_dotenv()
    set_log_context('max-prices')
    parser = argparse.ArgumentParser(
        description='Show per-product maximum prices configured on 5sim.')
    add_auth_arguments(parser)
    parser.add_argument('--json', action='store_true',
                         help='print raw JSON')
    args = parser.parse_args(argv)

    try:
        client, profile, used_cache = login_from_args(args)
    except ValueError as e:
        log(f"[!] {e}")
        return 1
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        return 1
    except (LoginError, TurnstileError, FiveSimError) as e:
        log(f"[!] login failed: {e}")
        return 1

    try:
        result = client.max_prices()
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        return 1
    except FiveSimError as e:
        log(f"[!] {e}")
        return 1

    if args.json or not isinstance(result, list):
        print(json.dumps(result, ensure_ascii=False, indent=2)
              if not isinstance(result, str) else result)
        return 0
    if not result:
        log("[!] No max prices configured")
        return 1
    first = result[0] if isinstance(result[0], dict) else {}
    keys = list(first.keys())
    widths = {key: len(str(key)) for key in keys}
    for item in result:
        if isinstance(item, dict):
            for key in keys:
                widths[key] = max(widths[key], len(str(item.get(key, ''))))
    fmt = '  '.join(f'{{{key}:<{widths[key]}}}' for key in keys)
    print(fmt.format(*keys))
    print(fmt.format(*['-' * widths[key] for key in keys]))
    for item in result:
        if isinstance(item, dict):
            print(fmt.format(*[str(item.get(key, '')) for key in keys]))
        else:
            print(item)
    return 0
