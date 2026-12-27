#!/usr/bin/env python3
"""Buy 5sim numbers: Manual Buy or Smart Buy.

Manual Buy:
    GET https://5sim.net/v1/user/buy/activation/{country}/{operator}/{service}

Smart Buy (mirrors the 5sim web UI):
    1. GET https://5sim.net/v1/guest/prices?product={service}
    2. flatten prices[service][country][operator], skipping count == 0
    3. sort by highestRate desc, price asc, count desc
    4. try each offer whose price <= balance with the same buy/activation call

CLI examples:
    python fivesim.py buy --account user@example.com:pass --service google \
        --mode smart

    python fivesim.py buy --account user@example.com:pass --service google \
        --mode manual --country philippines --operator virtual66
"""

import argparse
import json
import sys
import time

import requests

from .checker import load_session_cache, write_session_cache
from .client import FiveSimClient
from .constants import TOKEN_CACHE
from .env import load_dotenv, env_str, env_int, env_bool
from .errors import (
    BuyError,
    FiveSimError,
    LoginError,
    RateLimitError,
    TurnstileError,
)
from .log_utils import log, set_log_context

RATE_FIELDS = ('rate', 'rate1', 'rate3', 'rate24', 'rate72', 'rate168',
                'rate720')


def highest_rate(info):
    """Same as the 5sim UI: max of all rate fields, undefined -> -1."""
    values = []
    for key in RATE_FIELDS:
        value = info.get(key)
        values.append(-1 if value is None else value)
    return max(values) if values else -1


def flatten_prices(prices, service=None, *, country=None, operator=None,
                    skip_zero=True, require_rate=False):
    """Flatten ``/v1/guest/prices?product=<service>`` JSON into offers.

    Returns a list of dicts with keys: service, country, operator, price,
    count, highest_rate, rate, rate1, rate3, rate24, rate72, rate168, rate720.
    """
    offers = []
    if not isinstance(prices, dict):
        return offers
    if service and service in prices and isinstance(prices[service], dict):
        products = {service: prices[service]}
    else:
        products = prices
    for product, countries in products.items():
        if not isinstance(countries, dict):
            continue
        if service and product != service:
            continue
        for country_name, operators in countries.items():
            if not isinstance(operators, dict):
                continue
            if country and str(country).lower() != country_name.lower():
                continue
            for operator_name, info in operators.items():
                if not isinstance(info, dict):
                    continue
                if operator and str(operator).lower() != operator_name.lower():
                    continue
                count = info.get('count') or 0
                if skip_zero and not count:
                    continue
                if require_rate and all(info.get(k) is None
                                          for k in RATE_FIELDS):
                    continue
                price = info.get('cost')
                offer = {
                    'service': product,
                    'country': country_name,
                    'operator': operator_name,
                    'price': price,
                    'count': count,
                    'highest_rate': highest_rate(info),
                }
                for key in RATE_FIELDS:
                    value = info.get(key)
                    offer[key] = None if value is None else value
                offers.append(offer)
    return offers


def smart_sort_key(offer):
    """highestRate desc, price asc, count desc (same as 5sim's UI)."""
    rate = offer.get('highest_rate')
    price = offer.get('price')
    return (
        -(rate if rate is not None else -1),
        price if price is not None else float('inf'),
        -(offer.get('count') or 0),
    )


def choose_smart_offers(prices, service, *, country=None, operator=None,
                         max_price=None, balance=None, skip_zero=True,
                         require_rate=False):
    """Filter and sort offers the way 5sim's Smart Buy does."""
    offers = flatten_prices(
        prices, service=service, country=country, operator=operator,
        skip_zero=skip_zero, require_rate=require_rate)
    selected = []
    for offer in offers:
        price = offer.get('price')
        if price is None:
            continue
        if max_price is not None and price > max_price:
            continue
        if balance is not None and price > balance:
            continue
        selected.append(offer)
    selected.sort(key=smart_sort_key)
    return selected


def smart_buy(client, service, *, country=None, operator=None, max_price=None,
               balance=None, max_failures=4, retry_delay=1.0, dry_run=False,
               buy_kwargs=None):
    """Pick the best offer and buy it, retrying the next offer if needed.

    Returns a dict: ``{service, balance, offers, offer, order, purchased,
    attempts}``. With ``dry_run=True`` it only computes the candidate list
    and the chosen offer (no purchase).
    """
    if not service:
        raise ValueError('service is required')
    if balance is None:
        profile = client.profile()
        balance = profile.get('balance') or 0
    prices = client.guest_prices(service)
    offers = choose_smart_offers(
        prices, service, country=country, operator=operator,
        max_price=max_price, balance=balance)
    result = {
        'service': service,
        'balance': balance,
        'offers': offers,
        'offer': offers[0] if offers else None,
        'order': None,
        'purchased': False,
        'attempts': 0,
    }
    if dry_run or not offers:
        return result

    failures = 0
    for index, offer in enumerate(offers, 1):
        result['attempts'] = index
        log(f"  [SMART] try {index}/{len(offers)}: "
            f"service={offer['service']} country={offer['country']} "
            f"operator={offer['operator']} price={offer['price']} "
            f"rate={offer['highest_rate']} count={offer['count']}")
        try:
            order = client.buy_activation(
                offer['service'], offer['country'], offer['operator'],
                **(buy_kwargs or {}))
        except RateLimitError:
            raise
        except BuyError as e:
            failures += 1
            log(f"  [SMART] buy error: {e}")
            if failures > max_failures:
                raise
            continue
        if isinstance(order, dict) and order.get('id') is not None:
            result['offer'] = offer
            result['order'] = order
            result['purchased'] = True
            return result
        if isinstance(order, str) and 'no free phones' in order.lower():
            log("  [SMART] no free phones, trying next offer")
            time.sleep(retry_delay)
            continue
        failures += 1
        log(f"  [SMART] unexpected buy response: {str(order)[:200]}")
        if failures > max_failures:
            raise BuyError(
                f"smart buy failed after {failures} attempts: {order}")
    return result


# ------------------------------------------------------- authenticated client

def login_with_cache(email, password, *, proxy=None, cfsolve_path=None,
                      timeout=30, turnstile_wait=40, cfsolve_timeout=120,
                      token_cache=None, use_cache=True):
    """Return (client, profile, used_cache).

    Tries the cached session in the token cache first (profile only, no
    Turnstile); falls back to a full login.
    """
    cache_path = token_cache or TOKEN_CACHE
    if use_cache:
        cache = load_session_cache(cache_path)
        entry = cache.get(email.lower())
        if entry and entry.get('token') and entry.get('cookies'):
            client = FiveSimClient(
                proxy=proxy, cfsolve_path=cfsolve_path, timeout=timeout,
                turnstile_wait=turnstile_wait,
                cfsolve_timeout=cfsolve_timeout,
                session=requests.Session())
            client.restore_session(entry.get('token'),
                                    entry.get('cookies') or {})
            try:
                profile = client.profile()
                log(f"  [CACHE] {email}: reused cached session")
                return client, profile, True
            except RateLimitError:
                raise
            except Exception as e:
                log(f"  [CACHE] {email}: cached session expired "
                    f"({type(e).__name__}), logging in again")

    client = FiveSimClient(
        proxy=proxy, cfsolve_path=cfsolve_path, timeout=timeout,
        turnstile_wait=turnstile_wait, cfsolve_timeout=cfsolve_timeout)
    client.login(email, password)
    profile = client.profile()
    if use_cache:
        cache = load_session_cache(cache_path)
        cache[email.lower()] = {
            'token': client.jwt,
            'cookies': client.session.cookies.get_dict(),
            'updated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        }
        write_session_cache(cache, cache_path)
    return client, profile, False


# ---------------------------------------------------------------- CLI

def print_order(order):
    if not isinstance(order, dict):
        log(f"RESPONSE (text): {order}")
        return
    log("ORDER:")
    for key in ('id', 'phone', 'product', 'country', 'operator', 'price',
                'status', 'expires', 'created_at', 'forwarding',
                'forwarding_number'):
        if key in order:
            log(f"  {key}: {order.get(key)}")
    if order.get('sms'):
        log(f"  sms: {json.dumps(order.get('sms'), ensure_ascii=False)}")
    log("RAW RESPONSE: " + json.dumps(order, ensure_ascii=False))


def _build_manual_query(args):
    params = {}
    if args.forwarding:
        params['forwarding'] = 1
    if args.number:
        params['number'] = args.number
    if args.reuse:
        params['reuse'] = 1
    if args.voice:
        params['voice'] = 1
    if args.max_price is not None:
        params['maxPrice'] = args.max_price
    if args.ref:
        params['ref'] = args.ref
    return params


def main(argv=None):
    load_dotenv()
    set_log_context('buy')
    parser = argparse.ArgumentParser(
        description='Buy a 5sim number (Manual Buy or Smart Buy).')
    parser.add_argument('--account', default=None,
                        help='email:password of the 5sim account')
    parser.add_argument('--email', default=None, help='5sim account email')
    parser.add_argument('--password', default=None,
                        help='5sim account password')
    parser.add_argument('--service', '--product', dest='service', required=True,
                        help='service/product id, e.g. google')
    parser.add_argument('--mode', choices=('manual', 'smart'), default='manual',
                        help='manual = buy exact country/operator/service; '
                             'smart = fetch guest prices and pick the best '
                             'offer (default: manual)')
    parser.add_argument('--country', default=None,
                        help='manual: country id (default any); smart: '
                             'optional country filter')
    parser.add_argument('--operator', default=None,
                        help='manual: operator id (default any); smart: '
                             'optional operator filter')
    parser.add_argument('--max-price', type=float, default=None,
                        help='maximum price to pay (both modes)')
    parser.add_argument('--forwarding', action='store_true',
                        help='request call forwarding (manual buy)')
    parser.add_argument('--voice', action='store_true',
                        help='request voice call purchase (manual buy)')
    parser.add_argument('--reuse', action='store_true',
                        help='request a reuse-capable number (manual buy)')
    parser.add_argument('--number', default=None,
                        help='forwarding number (manual buy)')
    parser.add_argument('--ref', default=None,
                        help='optional referral parameter')
    parser.add_argument('--dry-run', action='store_true',
                        help='show request URL / Smart Buy selection without '
                             'purchasing')
    parser.add_argument('--wait-sms', type=int, default=0,
                        help='after buying, poll /v1/user/check/{id} for N '
                             'seconds waiting for SMS (default: 0)')
    parser.add_argument('--proxy', default=env_str('FIVESIM_PROXY'),
                        help='optional proxy URL for 5sim requests')
    parser.add_argument('--cfsolve-path',
                        default=env_str('FIVESIM_CFSOLVE_PATH'),
                        help='path to cf-solve.exe')
    parser.add_argument('--turnstile-wait', type=int,
                        default=env_int('FIVESIM_TURNSTILE_WAIT', 40),
                        help='--wait seconds passed to cfsolve')
    parser.add_argument('--cfsolve-timeout', type=int,
                        default=env_int('FIVESIM_CFSOLVE_TIMEOUT', 120),
                        help='hard timeout for one cfsolve run')
    parser.add_argument('--timeout', type=int,
                        default=env_int('FIVESIM_HTTP_TIMEOUT', 30),
                        help='HTTP timeout in seconds')
    parser.add_argument('--token-cache',
                        default=env_str('FIVESIM_TOKEN_CACHE', TOKEN_CACHE),
                        help='session cache JSON')
    parser.add_argument('--no-cache', dest='use_cache',
                        action='store_false',
                        default=env_bool('FIVESIM_USE_CACHE', True),
                        help='ignore cached session and log in again')
    args = parser.parse_args(argv)

    email = args.email
    password = args.password
    if args.account:
        if ':' not in args.account:
            log("[!] --account must be email:password")
            sys.exit(1)
        email, password = args.account.split(':', 1)
    if not email or not password:
        log("[!] provide --account email:password or --email and --password")
        sys.exit(1)

    try:
        client, profile, used_cache = login_with_cache(
            email, password, proxy=args.proxy,
            cfsolve_path=args.cfsolve_path, timeout=args.timeout,
            turnstile_wait=args.turnstile_wait,
            cfsolve_timeout=args.cfsolve_timeout,
            token_cache=args.token_cache, use_cache=args.use_cache)
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        sys.exit(1)
    except (LoginError, TurnstileError, FiveSimError) as e:
        log(f"[!] login failed: {e}")
        sys.exit(1)

    log(f"[*] Account: {email} | user id: {profile.get('id')} | "
        f"balance: {profile.get('balance')} | "
        f"session: {'cache' if used_cache else 'login'}")

    buy_kwargs = {
        'forwarding': True if args.forwarding else None,
        'voice': True if args.voice else None,
        'reuse': True if args.reuse else None,
        'number': args.number,
        'max_price': args.max_price,
        'ref': args.ref,
    }
    buy_kwargs = {k: v for k, v in buy_kwargs.items() if v is not None}

    try:
        if args.mode == 'smart':
            log(f"[*] Smart Buy: service={args.service} "
                f"country={args.country or '(any)'} "
                f"operator={args.operator or '(any)'} "
                f"max_price={args.max_price}")
            outcome = smart_buy(
                client, args.service, country=args.country,
                operator=args.operator, max_price=args.max_price,
                balance=profile.get('balance'), dry_run=args.dry_run,
                buy_kwargs=buy_kwargs)
            offers = outcome.get('offers') or []
            log(f"[*] Smart Buy found {len(offers)} affordable offer(s); "
                f"showing top 10:")
            for idx, offer in enumerate(offers[:10], 1):
                log(f"  {idx}. service={offer['service']} "
                    f"country={offer['country']} "
                    f"operator={offer['operator']} "
                    f"price={offer['price']} rate={offer['highest_rate']} "
                    f"count={offer['count']}")
            if not offers:
                log("[!] No affordable offer found")
                sys.exit(1)
            if args.dry_run:
                best = offers[0]
                log(f"[*] DRY RUN: would buy service={best['service']} "
                    f"country={best['country']} operator={best['operator']} "
                    f"price={best['price']} (balance={profile.get('balance')})")
                sys.exit(0)
            order = outcome.get('order')
        else:
            country = args.country or 'any'
            operator = args.operator or 'any'
            query = _build_manual_query(args)
            qs = ('?' + '&'.join(f'{k}={v}' for k, v in query.items())
                  if query else '')
            url = (f'{client.base_url}/v1/user/buy/activation/'
                   f'{country}/{operator}/{args.service}{qs}')
            log(f"[*] Manual Buy request: GET {url}")
            if args.dry_run:
                log(f"[*] DRY RUN: account balance={profile.get('balance')}")
                sys.exit(0)
            order = client.buy_activation(
                args.service, country, operator, **buy_kwargs)
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        sys.exit(1)
    except (BuyError, FiveSimError, ValueError) as e:
        log(f"[!] purchase failed: {e}")
        sys.exit(1)

    print_order(order)
    if not isinstance(order, dict) or order.get('id') is None:
        log("[!] purchase did not create an order")
        sys.exit(1)

    if args.wait_sms and args.wait_sms > 0:
        deadline = time.time() + args.wait_sms
        current = order
        while time.time() < deadline:
            if isinstance(current, dict) and current.get('sms'):
                break
            time.sleep(3)
            try:
                current = client.check_order(order['id'])
            except RateLimitError as e:
                log(f"  [GATE] rate limited while checking order: {e}")
                time.sleep(10)
                continue
            except FiveSimError as e:
                log(f"  [!] check_order failed: {e}")
                break
            if isinstance(current, dict) and current.get('sms'):
                break
        log("[*] Final order status:")
        print_order(current)


if __name__ == '__main__':
    main()
