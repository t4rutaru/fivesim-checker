"""CLI commands for 5sim order history and order actions."""

import argparse
import json
import sys

from .auth_cli import add_auth_arguments, login_from_args
from .env import env_int, load_dotenv
from .errors import FiveSimError, LoginError, RateLimitError, TurnstileError
from .log_utils import log, set_log_context
from .order_utils import print_order, wait_for_order


def _login_or_exit(args):
    try:
        return login_from_args(args)
    except ValueError as e:
        log(f"[!] {e}")
        sys.exit(1)
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        sys.exit(1)
    except (LoginError, TurnstileError, FiveSimError) as e:
        log(f"[!] login failed: {e}")
        sys.exit(1)


def _print_order_summary(index, order):
    sms = order.get('sms') or []
    code = ''
    if sms and isinstance(sms[0], dict) and sms[0].get('code'):
        code = f" sms_code={sms[0].get('code')}"
    log(f"[{index}] id={order.get('id')} status={order.get('status')} "
        f"product={order.get('product')} country={order.get('country')} "
        f"operator={order.get('operator')} price={order.get('price')} "
        f"phone={order.get('phone')} created_at={order.get('created_at')}"
        f"{code}")


def orders_main(argv=None):
    load_dotenv()
    set_log_context('orders')
    parser = argparse.ArgumentParser(
        description='List 5sim order history for an account.')
    add_auth_arguments(parser)
    parser.add_argument('--category', choices=('activation', 'hosting'),
                         default='activation',
                         help='order category (default: activation)')
    parser.add_argument('--limit', type=int, default=10,
                         help='number of orders to fetch (default: 10)')
    parser.add_argument('--offset', type=int, default=None,
                         help='pagination offset')
    parser.add_argument('--order', default=None,
                         help='sort field, e.g. id')
    parser.add_argument('--reverse', action='store_true',
                         help='reverse the order of results')
    parser.add_argument('--status', default=None,
                         help='filter printed orders by status')
    parser.add_argument('--service', default=None,
                         help='filter printed orders by product/service')
    parser.add_argument('--json', action='store_true',
                         help='print raw JSON')
    args = parser.parse_args(argv)

    client, profile, used_cache = _login_or_exit(args)
    log(f"[*] Account: {args.account or profile.get('email') or 'API key'}"
        f" | user id: {profile.get('id')} | balance: "
        f"{profile.get('balance')} | "
        f"session: {'api-key' if args.api_key else ('cache' if used_cache else 'login')}")

    try:
        data = client.orders(
            category=args.category, limit=args.limit, offset=args.offset,
            order=args.order, reverse='true' if args.reverse else None)
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        return 1
    except FiveSimError as e:
        log(f"[!] {e}")
        return 1

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    orders = data.get('Data') if isinstance(data, dict) else None
    if not isinstance(orders, list):
        log(f"[!] Unexpected orders response: {str(data)[:200]}")
        return 1
    if args.status:
        wanted = args.status.lower()
        orders = [o for o in orders
                  if str(o.get('status') or '').lower() == wanted]
    if args.service:
        wanted = args.service.lower()
        orders = [o for o in orders
                  if str(o.get('product') or '').lower() == wanted]
    if not orders:
        log("[!] No orders found")
        return 1
    log(f"[*] {len(orders)} order(s):")
    for index, order in enumerate(orders, 1):
        _print_order_summary(index, order)
    return 0


def reuse_main(argv=None):
    load_dotenv()
    set_log_context('reuse')
    parser = argparse.ArgumentParser(
        description='Re-purchase a previously used 5sim number.')
    add_auth_arguments(parser)
    parser.add_argument('--service', '--product', dest='service',
                         required=True, help='service/product id, e.g. google')
    parser.add_argument('--phone', '--number', dest='phone', required=True,
                         help='previously used phone number, e.g. +628...')
    parser.add_argument('--json', action='store_true',
                         help='print raw JSON')
    args = parser.parse_args(argv)

    client, profile, used_cache = _login_or_exit(args)
    log(f"[*] Account: {args.account or profile.get('email') or 'API key'}"
        f" | user id: {profile.get('id')} | balance: "
        f"{profile.get('balance')} | "
        f"session: {'api-key' if args.api_key else ('cache' if used_cache else 'login')}")
    try:
        result = client.reuse_number(args.service, args.phone)
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        return 1
    except FiveSimError as e:
        log(f"[!] {e}")
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_order(result)
    return 0


def order_main(argv=None):
    load_dotenv()
    set_log_context('order')
    parser = argparse.ArgumentParser(
        description='Check, wait for SMS, finish, cancel or ban a 5sim order.')
    add_auth_arguments(parser)
    parser.add_argument('order_id', help='5sim order id')
    parser.add_argument(
        '--action', choices=('check', 'wait', 'finish', 'cancel', 'ban'),
        default='check', help='action to perform (default: check)')
    parser.add_argument(
        '--wait-timeout', type=float,
        default=env_int('FIVESIM_WAIT_SMS_TIMEOUT', 120),
        help='seconds to wait for an SMS with --action wait (default: 120)')
    parser.add_argument(
        '--poll-interval', type=float,
        default=env_int('FIVESIM_SMS_POLL_INTERVAL', 3),
        help='seconds between polls with --action wait (default: 3)')
    parser.add_argument('--json', action='store_true',
                         help='print raw JSON')
    args = parser.parse_args(argv)

    client, profile, used_cache = _login_or_exit(args)
    log(f"[*] Account: {args.account or profile.get('email') or 'API key'}"
        f" | user id: {profile.get('id')} | balance: "
        f"{profile.get('balance')} | "
        f"session: {'api-key' if args.api_key else ('cache' if used_cache else 'login')}")

    try:
        if args.action == 'wait':
            log(f"[*] Waiting up to {args.wait_timeout:g}s for SMS on order "
                f"{args.order_id}...")
            result = wait_for_order(
                client, args.order_id, timeout=args.wait_timeout,
                interval=args.poll_interval)
            if result is None:
                log("[!] Could not check order")
                return 1
        else:
            action = {
                'check': client.check_order,
                'finish': client.finish_order,
                'cancel': client.cancel_order,
                'ban': client.ban_order,
            }[args.action]
            result = action(args.order_id)
    except RateLimitError as e:
        log(f"[!] rate limited: {e}")
        return 1
    except FiveSimError as e:
        log(f"[!] {e}")
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_order(result)
    return 0
