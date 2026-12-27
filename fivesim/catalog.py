"""Public 5sim catalog commands: countries, products and prices.

These commands need no 5sim account and never spend balance.
"""

import argparse
import json

from .buyer import choose_smart_offers
from .client import FiveSimClient
from .env import env_int, env_str
from .errors import FiveSimError, RateLimitError
from .log_utils import log, set_log_context


def normalize_countries(raw):
    """Convert ``/v1/guest/countries`` JSON to a list of country dicts."""
    result = []
    if not isinstance(raw, dict):
        return result
    for country_id, data in raw.items():
        if not isinstance(data, dict):
            continue
        iso_raw = data.get('iso')
        iso = next(iter(iso_raw), '') if isinstance(iso_raw, dict) else (iso_raw or '')
        prefix_raw = data.get('prefix')
        prefix = (next(iter(prefix_raw), '')
                  if isinstance(prefix_raw, dict) else (prefix_raw or ''))
        operators = sorted(
            key for key, value in data.items()
            if isinstance(value, dict) and ('activation' in value or 'hosting' in value))
        result.append({
            'id': country_id,
            'name': data.get('text_en') or country_id,
            'iso': iso,
            'prefix': prefix,
            'operators': operators,
        })
    result.sort(key=lambda item: item['name'].lower())
    return result


def normalize_products(raw):
    """Convert ``/v1/guest/products/{country}/{operator}`` JSON to a list."""
    result = []
    if not isinstance(raw, dict):
        return result
    for service, info in raw.items():
        if not isinstance(info, dict):
            continue
        result.append({
            'service': service,
            'category': info.get('Category') or '',
            'qty': info.get('Qty') or 0,
            'price': info.get('Price'),
        })
    return result


def filter_products(products, *, category=None, search=None, min_qty=0):
    selected = []
    needle = (search or '').strip().lower()
    category = (category or '').strip().lower()
    for item in products:
        if category and str(item.get('category') or '').lower() != category:
            continue
        if min_qty is not None and (item.get('qty') or 0) < min_qty:
            continue
        if needle and needle not in str(item.get('service') or '').lower():
            continue
        selected.append(item)
    return selected


def select_price_offers(prices, service, *, country=None, operator=None,
                         max_price=None, min_rate=0.0):
    """Return Smart-Buy-sorted offers for ``service`` filtered by rate."""
    offers = choose_smart_offers(
        prices, service, country=country, operator=operator,
        max_price=max_price)
    if min_rate is not None and min_rate > 0:
        offers = [offer for offer in offers
                  if (offer.get('highest_rate') or -1) >= min_rate]
    return offers


def _print_table(headers, rows):
    if not rows:
        return
    widths = [len(str(header)) for header in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(str(cell)))
    fmt = '  '.join('{' + str(i) + ':<' + str(width) + '}' for i, width in enumerate(widths))
    print(fmt.format(*headers))
    print(fmt.format(*['-' * width for width in widths]))
    for row in rows:
        print(fmt.format(*[str(cell) for cell in row]))


def _add_public_arguments(parser):
    parser.add_argument(
        '--proxy', default=env_str('FIVESIM_PROXY'),
        help='optional proxy URL (or FIVESIM_PROXY)')
    parser.add_argument(
        '--timeout', type=int, default=env_int('FIVESIM_HTTP_TIMEOUT', 30),
        help='HTTP timeout in seconds (default: 30)')
    parser.add_argument('--json', action='store_true',
                        help='print raw JSON instead of a table')
    return parser


def _make_public_client(args):
    return FiveSimClient(proxy=args.proxy, timeout=args.timeout)


def countries_main(argv=None):
    load_parser = argparse.ArgumentParser(
        description='List countries available on 5sim (public, no login).')
    _add_public_arguments(load_parser)
    load_parser.add_argument('--search', default=None,
                              help='filter by country id, name, ISO or prefix')
    load_parser.add_argument('--limit', type=int, default=None,
                              help='show only the first N countries')
    args = load_parser.parse_args(argv)
    set_log_context('countries')
    try:
        raw = _make_public_client(args).guest_countries()
    except (FiveSimError, RateLimitError) as e:
        log(f"[!] {e}")
        return 1
    countries = normalize_countries(raw)
    if args.search:
        needle = args.search.strip().lower()
        countries = [
            c for c in countries
            if needle in c['id'].lower() or needle in c['name'].lower()
            or needle in c['iso'].lower() or needle in c['prefix'].lower()
        ]
    if args.limit is not None:
        countries = countries[:max(0, args.limit)]
    if args.json:
        print(json.dumps(countries, ensure_ascii=False, indent=2))
        return 0
    if not countries:
        log("[!] No countries matched")
        return 1
    rows = [[c['id'], c['name'], c['iso'], c['prefix'],
             len(c['operators'])] for c in countries]
    _print_table(['COUNTRY ID', 'NAME', 'ISO', 'PREFIX', 'OPERATORS'], rows)
    return 0


def products_main(argv=None):
    parser = argparse.ArgumentParser(
        description='List products available for a country/operator '
                    '(public, no login).')
    _add_public_arguments(parser)
    parser.add_argument('--country', default='any',
                         help='country id or any (default: any)')
    parser.add_argument('--operator', default='any',
                         help='operator id or any (default: any)')
    parser.add_argument('--category', default=None,
                         help='filter by category, e.g. activation or hosting')
    parser.add_argument('--search', default=None,
                         help='filter by product id substring')
    parser.add_argument('--min-qty', type=int, default=1,
                         help='minimum available quantity (default: 1)')
    parser.add_argument('--sort', choices=('name', 'price', 'qty'),
                         default='name', help='sort order (default: name)')
    parser.add_argument('--limit', type=int, default=None,
                         help='show only the first N products')
    args = parser.parse_args(argv)
    set_log_context('products')
    try:
        raw = _make_public_client(args).guest_products(
            args.country or 'any', args.operator or 'any')
    except (FiveSimError, RateLimitError) as e:
        log(f"[!] {e}")
        return 1
    products = filter_products(
        normalize_products(raw), category=args.category,
        search=args.search, min_qty=args.min_qty)
    if args.sort == 'price':
        products.sort(key=lambda p: (p['price'] if p['price'] is not None
                                      else float('inf'), p['service']))
    elif args.sort == 'qty':
        products.sort(key=lambda p: (-(p['qty'] or 0), p['service']))
    else:
        products.sort(key=lambda p: p['service'])
    if args.limit is not None:
        products = products[:max(0, args.limit)]
    if args.json:
        print(json.dumps(products, ensure_ascii=False, indent=2))
        return 0
    if not products:
        log("[!] No products matched")
        return 1
    rows = [[p['service'], p['category'], p['qty'], p['price']]
            for p in products]
    _print_table(['SERVICE', 'CATEGORY', 'QTY', 'PRICE'], rows)
    return 0


def prices_main(argv=None):
    parser = argparse.ArgumentParser(
        description='Compare 5sim offers for a service, sorted like Smart Buy '
                    '(public, no login, does not buy).')
    _add_public_arguments(parser)
    parser.add_argument('service_pos', nargs='?', metavar='SERVICE',
                         help='service id, e.g. google')
    parser.add_argument('--service', '--product', dest='service',
                         default=None, help='service id, e.g. google')
    parser.add_argument('--country', default=None,
                         help='optional country id filter')
    parser.add_argument('--operator', default=None,
                         help='optional operator id filter')
    parser.add_argument('--min-rate', type=float, default=0.0,
                         help='minimum delivery rate %% (default: 0)')
    parser.add_argument('--max-price', type=float, default=None,
                         help='maximum price')
    parser.add_argument('--limit', type=int, default=20,
                         help='show only the first N offers (default: 20)')
    args = parser.parse_args(argv)
    set_log_context('prices')
    service = args.service or args.service_pos
    if not service:
        parser.error('service is required, e.g. "fivesim prices google"')
    try:
        raw = _make_public_client(args).guest_prices(
            product=service, country=args.country)
    except (FiveSimError, RateLimitError) as e:
        log(f"[!] {e}")
        return 1
    offers = select_price_offers(
        raw, service, country=args.country, operator=args.operator,
        max_price=args.max_price, min_rate=args.min_rate)
    if args.limit is not None:
        offers = offers[:max(0, args.limit)]
    if args.json:
        print(json.dumps(offers, ensure_ascii=False, indent=2))
        return 0
    if not offers:
        log("[!] No matching offers found")
        return 1
    rows = [[idx, offer['country'], offer['operator'], offer['price'],
             offer['highest_rate'], offer['count']]
            for idx, offer in enumerate(offers, 1)]
    _print_table(['#', 'COUNTRY', 'OPERATOR', 'PRICE', 'RATE', 'COUNT'],
                  rows)
    return 0
