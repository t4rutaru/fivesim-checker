"""Unified CLI for the fivesim library.

    python -u fivesim.py check accounts.txt --threads 2
    python -u fivesim.py proxy-test proxies.txt

or equivalently ``python -u -m fivesim <subcommand> ...``.
"""

import argparse
import importlib
import os
import sys

from .constants import VERSION
from .env import load_dotenv


def _delegate(module_name, command, argv, func='main'):
    module = importlib.import_module(module_name)
    old_prog = sys.argv[0]
    base = os.path.basename(old_prog)
    if base in ('__main__.py', '-c', ''):
        base = 'fivesim'
    sys.argv[0] = f"{base} {command}"
    try:
        return getattr(module, func)(argv)
    finally:
        sys.argv[0] = old_prog


def build_parser():
    parser = argparse.ArgumentParser(
        prog='fivesim',
        description='5sim.net account checker and number buyer (Cloudflare '
                    'Turnstile solved with cfsolve, or 5sim API key).')
    parser.add_argument(
        '--version', action='version', version=f'%(prog)s {VERSION}')
    subparsers = parser.add_subparsers(
        dest='command',
        metavar='{check,buy,countries,products,prices,profile,orders,order,'
                'reuse,max-prices,proxy-test}')
    subparsers.add_parser(
        'check', add_help=False,
        help='check 5sim accounts from an email:pass file and read '
             'profile/balance')
    subparsers.add_parser(
        'buy', add_help=False,
        help='buy a number (Manual Buy or Smart Buy) and print the response')
    subparsers.add_parser(
        'countries', add_help=False,
        help='list 5sim countries (public, no login)')
    subparsers.add_parser(
        'products', add_help=False,
        help='list 5sim products for a country/operator (public, no login)')
    subparsers.add_parser(
        'prices', add_help=False,
        help='compare 5sim offers for a service (public, no login)')
    subparsers.add_parser(
        'profile', add_help=False,
        help='show account profile, balance and active orders')
    subparsers.add_parser(
        'orders', add_help=False,
        help='list the account order history')
    subparsers.add_parser(
        'order', add_help=False,
        help='check, wait for SMS, finish, cancel or ban an order')
    subparsers.add_parser(
        'reuse', add_help=False,
        help='re-purchase a previously used phone number')
    subparsers.add_parser(
        'max-prices', add_help=False,
        help='show per-product maximum prices configured on 5sim')
    subparsers.add_parser(
        'proxy-test', add_help=False,
        help='probe proxy URLs: CONNECT tunnel + exit IP + unique IP count')
    return parser


def main(argv=None):
    load_dotenv()
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args, rest = parser.parse_known_args(argv)
    if args.command == 'check':
        return _delegate('fivesim.checker', 'check', rest)
    if args.command == 'buy':
        return _delegate('fivesim.buyer', 'buy', rest)
    if args.command == 'countries':
        return _delegate('fivesim.catalog', 'countries', rest, 'countries_main')
    if args.command == 'products':
        return _delegate('fivesim.catalog', 'products', rest, 'products_main')
    if args.command == 'prices':
        return _delegate('fivesim.catalog', 'prices', rest, 'prices_main')
    if args.command == 'profile':
        return _delegate('fivesim.account', 'profile', rest, 'profile_main')
    if args.command == 'orders':
        return _delegate('fivesim.orders', 'orders', rest, 'orders_main')
    if args.command == 'order':
        return _delegate('fivesim.orders', 'order', rest, 'order_main')
    if args.command == 'reuse':
        return _delegate('fivesim.orders', 'reuse', rest, 'reuse_main')
    if args.command == 'max-prices':
        return _delegate('fivesim.account', 'max-prices', rest,
                          'max_prices_main')
    if args.command == 'proxy-test':
        return _delegate('fivesim.proxy_test', 'proxy-test', rest)
    parser.print_help()
    return 1
