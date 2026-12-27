import json
import unittest
from unittest import mock

from fivesim import FiveSimClient, FiveSimChecker
from fivesim.buyer import flatten_prices, login_with_cache
from fivesim.catalog import (
    filter_products, normalize_countries, normalize_products,
    select_price_offers,
)
from fivesim.errors import FiveSimError
from fivesim.order_utils import wait_for_order


class FakeResponse:
    def __init__(self, status_code=200, body=None, text=None, headers=None):
        self.status_code = status_code
        self._body = body
        self.text = text if text is not None else json.dumps(body)
        self.headers = headers or {}

    def json(self):
        if self._body is None:
            raise ValueError('no json')
        return self._body


class FakeSession:
    def __init__(self, response=None):
        self.response = response or FakeResponse(200, {})
        self.calls = []
        self.cookies = FakeCookies()
        self.headers = {}

    def get(self, url, **kwargs):
        self.calls.append(('GET', url, kwargs))
        return self.response

    def post(self, url, **kwargs):
        self.calls.append(('POST', url, kwargs))
        return self.response

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


class FakeCookies:
    def __init__(self):
        self._data = {}

    def get(self, key, default=None):
        return self._data.get(key, default)

    def clear(self):
        self._data.clear()

    def set(self, key, value):
        self._data[key] = value

    def get_dict(self):
        return dict(self._data)


class ClientApiKeyTests(unittest.TestCase):
    def test_profile_uses_bearer_api_key(self):
        session = FakeSession(FakeResponse(200, {'id': 1, 'balance': 2.5}))
        client = FiveSimClient(session=session, api_key='abc123')
        profile = client.profile()
        self.assertEqual(profile['id'], 1)
        method, url, kwargs = session.calls[0]
        self.assertEqual(url, 'https://5sim.net/v1/user/profile')
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer abc123')
        self.assertIsNone(kwargs.get('cookies'))

    def test_buy_number_hosting_path(self):
        session = FakeSession(FakeResponse(200, {'id': 42, 'phone': '+1'}))
        client = FiveSimClient(session=session, api_key='k')
        order = client.buy_number('hosting', 'google', 'england', 'any')
        self.assertEqual(order['id'], 42)
        _, url, kwargs = session.calls[0]
        self.assertTrue(url.endswith('/v1/user/buy/hosting/england/any/google'))
        self.assertIsNone(kwargs.get('params'))

    def test_buy_number_activation_keeps_query_params(self):
        session = FakeSession(FakeResponse(200, {'id': 1}))
        client = FiveSimClient(session=session, api_key='k')
        client.buy_number('activation', 'google', 'usa', 'virtual1',
                           forwarding=True, number='+100', reuse=True,
                           voice=True, max_price=0.2, ref='r')
        _, url, kwargs = session.calls[0]
        self.assertTrue(url.endswith('/v1/user/buy/activation/usa/virtual1/google'))
        self.assertEqual(kwargs['params'], {
            'forwarding': 1, 'number': '+100', 'reuse': 1, 'voice': 1,
            'maxPrice': 0.2, 'ref': 'r'})

    def test_guest_prices_optional_filters(self):
        session = FakeSession(FakeResponse(200, {'google': {}}))
        client = FiveSimClient(session=session)
        client.guest_prices()
        self.assertIsNone(session.calls[0][2].get('params'))
        client.guest_prices('google', 'england')
        self.assertEqual(session.calls[1][2]['params'],
                         {'product': 'google', 'country': 'england'})

    def test_guest_countries(self):
        session = FakeSession(FakeResponse(200, {'england': {}}))
        client = FiveSimClient(session=session)
        self.assertEqual(client.guest_countries(), {'england': {}})
        self.assertTrue(session.calls[0][1].endswith('/v1/guest/countries'))

    def test_missing_auth_raises(self):
        client = FiveSimClient(session=FakeSession())
        with self.assertRaises(FiveSimError):
            client.buy_activation('google')


class CheckerApiKeyTests(unittest.TestCase):
    def test_check_account_with_api_key_skips_login_and_cache(self):
        profile = {'id': 7, 'balance': 1.23, 'rating': 80,
                   'total_active_orders': 0}
        checker = FiveSimChecker(api_key='key')
        with mock.patch.object(FiveSimClient, 'profile', return_value=profile):
            result = checker.check_account('user@example.com', 'pw')
        self.assertTrue(result['ok'])
        self.assertEqual(result['status'], 'working')
        self.assertEqual(result['source'], 'api_key')
        self.assertEqual(result['user_id'], 7)
        self.assertIsNone(result['token'])

    def test_check_accounts_with_api_key_needs_no_credentials_file(self):
        profile = {'id': 8, 'email': 'owner@example.com', 'balance': 2.0,
                   'rating': 90, 'total_active_orders': 0}
        checker = FiveSimChecker(api_key='key', output_file=False)
        with mock.patch.object(FiveSimClient, 'profile', return_value=profile):
            results = checker.check_accounts()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['email'], 'owner@example.com')
        self.assertEqual(results[0]['source'], 'api_key')

    def test_check_account_invalid_api_key(self):
        from fivesim.errors import ProfileError
        checker = FiveSimChecker(api_key='bad')
        err = ProfileError('profile unauthorized (401)', status=401)
        with mock.patch.object(FiveSimClient, 'profile', side_effect=err):
            result = checker.check_account('user@example.com', 'pw')
        self.assertFalse(result['ok'])
        self.assertEqual(result['status'], 'invalid_api_key')

    def test_login_with_cache_api_key(self):
        profile = {'id': 9, 'balance': 5}
        with mock.patch.object(FiveSimClient, 'profile', return_value=profile):
            client, got, used_cache = login_with_cache(
                'user@example.com', 'pw', api_key='key')
        self.assertEqual(got['id'], 9)
        self.assertFalse(used_cache)
        self.assertEqual(client.api_key, 'key')


class CatalogTests(unittest.TestCase):
    def test_normalize_countries(self):
        raw = {
            'indonesia': {
                'iso': {'id': 1}, 'prefix': {'+62': 1},
                'text_en': 'Indonesia', 'virtual66': {'activation': 1},
            }
        }
        countries = normalize_countries(raw)
        self.assertEqual(countries[0], {
            'id': 'indonesia', 'name': 'Indonesia', 'iso': 'id',
            'prefix': '+62', 'operators': ['virtual66']})

    def test_normalize_and_filter_products(self):
        raw = {
            'google': {'Category': 'activation', 'Qty': 5, 'Price': 0.1},
            '1day': {'Category': 'hosting', 'Qty': 0, 'Price': 2},
        }
        products = normalize_products(raw)
        self.assertEqual(len(products), 2)
        self.assertEqual(len(filter_products(products, category='activation')), 1)
        self.assertEqual(len(filter_products(products, min_qty=1)), 1)
        self.assertEqual(filter_products(products, search='go')[0]['service'], 'google')

    def test_flatten_country_first_shape(self):
        prices = {
            'indonesia': {
                'google': {
                    'virtual1': {'cost': 0.1, 'count': 10, 'rate': 50},
                }
            }
        }
        offers = flatten_prices(prices, service='google')
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]['country'], 'indonesia')
        self.assertEqual(offers[0]['price'], 0.1)

    def test_select_price_offers_sorted_and_filtered(self):
        prices = {
            'google': {
                'indonesia': {
                    'b': {'cost': 0.1, 'count': 5, 'rate': 50},
                    'a': {'cost': 0.2, 'count': 5, 'rate': 70},
                },
                'italy': {
                    'c': {'cost': 0.1, 'count': 5, 'rate': 10},
                },
            }
        }
        offers = select_price_offers(prices, 'google', min_rate=20)
        self.assertEqual([(o['country'], o['operator']) for o in offers],
                         [('indonesia', 'a'), ('indonesia', 'b')])


class WaitForOrderTests(unittest.TestCase):
    def test_returns_immediately_when_sms_present(self):
        class Client:
            def check_order(self, order_id):
                return {'id': order_id, 'status': 'RECEIVED',
                        'sms': [{'code': '1234'}]}

        result = wait_for_order(Client(), 1, timeout=10)
        self.assertEqual(result['sms'][0]['code'], '1234')

    def test_stops_on_terminal_status(self):
        class Client:
            def check_order(self, order_id):
                return {'id': order_id, 'status': 'TIMEOUT', 'sms': []}

        result = wait_for_order(Client(), 1, timeout=10)
        self.assertEqual(result['status'], 'TIMEOUT')


if __name__ == '__main__':
    unittest.main()
