"""Unified CLI for the fivesim library.

    python -u fivesim.py check accounts.txt --threads 2
    python -u fivesim.py proxy-test proxies.txt

or equivalently ``python -u -m fivesim <subcommand> ...``.
"""

import argparse
import importlib
import os
import sys

from .env import load_dotenv


def _delegate(module_name, command, argv):
    module = importlib.import_module(module_name)
    old_prog = sys.argv[0]
    base = os.path.basename(old_prog)
    if base in ('__main__.py', '-c', ''):
        base = 'fivesim'
    sys.argv[0] = f"{base} {command}"
    try:
        module.main(argv)
    finally:
        sys.argv[0] = old_prog


def build_parser():
    parser = argparse.ArgumentParser(
        prog='fivesim',
        description='5sim.net account checker and number buyer (Cloudflare '
                    'Turnstile solved with cfsolve).')
    subparsers = parser.add_subparsers(
        dest='command', metavar='{check,buy,proxy-test}')
    subparsers.add_parser(
        'check', add_help=False,
        help='check 5sim accounts from an email:pass file and read '
             'profile/balance')
    subparsers.add_parser(
        'buy', add_help=False,
        help='buy a number (Manual Buy or Smart Buy) and print the response')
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
        _delegate('fivesim.checker', 'check', rest)
    elif args.command == 'buy':
        _delegate('fivesim.buyer', 'buy', rest)
    elif args.command == 'proxy-test':
        _delegate('fivesim.proxy_test', 'proxy-test', rest)
    else:
        parser.print_help()
        return 1
    return 0
