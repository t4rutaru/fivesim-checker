"""5sim API client: authentication, catalog, orders and purchases."""

import requests
from urllib.parse import quote

from .constants import (
    BASE_URL,
    CSRF_URL,
    LOGIN_API,
    LOGIN_URL,
    LOGOUT_API,
    ORDERS_API,
    PROFILE_API,
)
from .errors import (
    BuyError,
    FiveSimError,
    LoginError,
    ProfileError,
    RateLimitError,
)
from .proxy_utils import normalize_proxy_url
from .turnstile import solve_turnstile


def requests_proxies(proxy):
    return {'http': proxy, 'https': proxy} if proxy else None


class FiveSimClient:
    """HTTP client for the 5sim.net API.

    Two authentication modes are supported:

    **API key** (recommended): pass ``api_key=...``; authenticated requests
    send ``Authorization: Bearer <api_key>``. No Turnstile solve is needed.

    **Web session** (email + password):
      1. ``GET /v1/guest/csrf`` -> sets ``token`` and ``XSRF-TOKEN`` cookies
      2. solve Cloudflare Turnstile (cfsolve) for the login page
      3. ``POST /v1/guest/auth/login`` with
         ``{"CaptchaCf": token, "email": email, "password": password}`` and
         header ``X-XSRF-TOKEN: <XSRF-TOKEN cookie>``
      4. ``GET /v1/user/profile`` with the session cookies plus a
         ``5sim-jwt: <JWT returned by login>`` cookie and the XSRF header.
    """

    DEFAULT_USER_AGENT = (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36')

    def __init__(self, proxy=None, *, cfsolve_path=None, timeout=30,
                 turnstile_wait=40, cfsolve_timeout=120, session=None,
                 user_agent=None, base_url=None, api_key=None):
        self.base_url = (base_url or BASE_URL).rstrip('/')
        self.proxy = normalize_proxy_url(proxy) if proxy else None
        self.proxies = requests_proxies(self.proxy)
        self.cfsolve_path = cfsolve_path
        self.timeout = timeout
        self.turnstile_wait = turnstile_wait
        self.cfsolve_timeout = cfsolve_timeout
        self.session = session or requests.Session()
        self.session.headers.setdefault(
            'User-Agent', user_agent or self.DEFAULT_USER_AGENT)
        self.api_key = (str(api_key).strip() if api_key else '') or None
        self.csrf_token = None
        self.jwt = None
        self.last_turnstile = None

    # ------------------------------------------------------------- helpers

    def _headers(self, extra=None, referer=None):
        headers = {
            'Accept': 'application/json',
            'Origin': self.base_url,
            'Referer': referer or (self.base_url + '/login'),
        }
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def _short(text, limit=200):
        return (text or '').strip()[:limit]

    # --------------------------------------------------------------- csrf

    def csrf(self):
        """Fetch a fresh guest CSRF token (sets token + XSRF-TOKEN cookies)."""
        r = self.session.get(
            self.base_url + '/v1/guest/csrf',
            headers=self._headers(referer=self.base_url + '/login'),
            proxies=self.proxies, timeout=self.timeout)
        if r.status_code == 429:
            raise RateLimitError(
                f'rate limited on csrf: {self._short(r.text)}',
                retry_after=r.headers.get('Retry-After'), body=r.text)
        if r.status_code != 200:
            raise FiveSimError(
                f'csrf request failed: HTTP {r.status_code} '
                f'{self._short(r.text)}')
        self.csrf_token = self.session.cookies.get('XSRF-TOKEN')
        return self.csrf_token

    # ---------------------------------------------------------- turnstile

    def turnstile_token(self, page_url=None):
        url = page_url or (self.base_url + '/login')
        token, outcome = solve_turnstile(
            url, proxy=self.proxy, wait=self.turnstile_wait,
            timeout=self.cfsolve_timeout, cfsolve_path=self.cfsolve_path)
        self.last_turnstile = {'token': token, 'outcome': outcome}
        return token

    # ------------------------------------------------------------ actions

    def login(self, email, password):
        """Log in and return the response dict (contains ``token``)."""
        email = (email or '').strip()
        if not email or not password:
            raise ValueError('email and password are required')
        if not self.csrf_token:
            self.csrf()
        turnstile = self.turnstile_token(self.base_url + '/login')
        xsrf = self.csrf_token or self.session.cookies.get('XSRF-TOKEN') or ''
        r = self.session.post(
            self.base_url + '/v1/guest/auth/login',
            json={'CaptchaCf': turnstile, 'email': email,
                  'password': password},
            headers=self._headers({
                'Content-Type': 'application/json',
                'X-XSRF-TOKEN': xsrf,
            }, referer=self.base_url + '/login'),
            proxies=self.proxies, timeout=self.timeout)
        text = r.text or ''
        body = None
        try:
            body = r.json()
        except ValueError:
            body = None

        if (r.status_code == 200 and isinstance(body, dict)
                and body.get('token')):
            self.jwt = body['token']
            # login may rotate the XSRF-TOKEN cookie
            self.csrf_token = (self.session.cookies.get('XSRF-TOKEN')
                                 or self.csrf_token)
            return body

        low = text.lower()
        if r.status_code == 429 or 'rate limit' in low:
            raise RateLimitError(
                f'rate limited: {self._short(text)}', status=r.status_code,
                retry_after=r.headers.get('Retry-After'), body=text)
        if 'captcha' in low:
            raise LoginError(
                f'captcha rejected: {self._short(text)}',
                status=r.status_code, code='captcha_error', body=text,
                turnstile_failed=True)
        if r.status_code == 403 or 'email or password wrong' in low:
            raise LoginError(
                'email or password wrong', status=r.status_code,
                code='invalid_credentials', body=text,
                invalid_credentials=True)
        raise LoginError(
            f'login failed: HTTP {r.status_code} {self._short(text)}',
            status=r.status_code, code='login_failed', body=text)

    def profile(self, jwt=None):
        """Fetch the logged-in account profile from /v1/user/profile."""
        token = jwt or self.jwt
        if not token and not self.api_key:
            raise ProfileError('not logged in (no JWT or API key)')
        xsrf = (self.session.cookies.get('XSRF-TOKEN')
                or self.csrf_token or '')
        headers = self._headers({'X-XSRF-TOKEN': xsrf},
                                 referer=self.base_url + '/')
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        r = self.session.get(
            self.base_url + '/v1/user/profile',
            headers=headers,
            cookies={'5sim-jwt': token} if token else None,
            proxies=self.proxies, timeout=self.timeout)
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                raise ProfileError(
                    f'unexpected profile response: {self._short(r.text)}',
                    status=r.status_code, body=r.text)
        if r.status_code == 429:
            raise RateLimitError(
                f'rate limited: {self._short(r.text)}', status=429,
                retry_after=r.headers.get('Retry-After'), body=r.text)
        if r.status_code == 401:
            raise ProfileError('profile unauthorized (401)', status=401,
                                body=r.text)
        raise ProfileError(
            f'profile failed: HTTP {r.status_code} {self._short(r.text)}',
            status=r.status_code, body=r.text)

    def orders(self, jwt=None, *, category='activation', limit=None,
               offset=None, order=None, reverse=None):
        """Fetch order history from /v1/user/orders.

        `category` is required by 5sim ("activation" or "hosting").
        Returns parsed JSON (a dict with a "Data" list and "Total").
        """
        token = jwt or self.jwt
        if not token and not self.api_key:
            raise ProfileError('not logged in (no JWT or API key)')
        xsrf = (self.session.cookies.get('XSRF-TOKEN')
                or self.csrf_token or '')
        params = {'category': category or 'activation'}
        if limit is not None:
            params['limit'] = limit
        if offset is not None:
            params['offset'] = offset
        if order is not None:
            params['order'] = order
        if reverse is not None:
            params['reverse'] = reverse
        headers = self._headers({'X-XSRF-TOKEN': xsrf},
                                 referer=self.base_url + '/')
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        r = self.session.get(
            self.base_url + '/v1/user/orders',
            headers=headers,
            cookies={'5sim-jwt': token} if token else None,
            params=params, proxies=self.proxies, timeout=self.timeout)
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                return r.text
        if r.status_code == 429:
            raise RateLimitError(
                f'rate limited: {self._short(r.text)}', status=429,
                retry_after=r.headers.get('Retry-After'), body=r.text)
        raise ProfileError(
            f'orders failed: HTTP {r.status_code} {self._short(r.text)}',
            status=r.status_code, body=r.text)

    def logout(self, jwt=None):
        """Log out the current session (best effort)."""
        token = jwt or self.jwt
        xsrf = (self.session.cookies.get('XSRF-TOKEN')
                or self.csrf_token or '')
        headers = self._headers({'X-XSRF-TOKEN': xsrf},
                                 referer=self.base_url + '/')
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        r = self.session.get(
            self.base_url + '/v1/user/logout',
            headers=headers,
            cookies={'5sim-jwt': token} if token else None,
            proxies=self.proxies, timeout=self.timeout)
        return r.status_code

    # ---------------------------------------------------- purchase / orders

    def _auth_headers(self, extra=None):
        xsrf = (self.session.cookies.get('XSRF-TOKEN')
                or self.csrf_token or '')
        headers = {'X-XSRF-TOKEN': xsrf}
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        if extra:
            headers.update(extra)
        return self._headers(headers, referer=self.base_url + '/')

    def _user_request(self, method, path, **kwargs):
        """Authenticated request: API key or session cookies + JWT + XSRF."""
        if not self.jwt and not self.api_key:
            raise FiveSimError('not logged in (no JWT or API key)')
        extra_headers = kwargs.pop('headers', None)
        extra_cookies = kwargs.pop('cookies', None) or {}
        headers = self._auth_headers(extra_headers)
        cookies = {}
        if self.jwt:
            cookies['5sim-jwt'] = self.jwt
        cookies.update(extra_cookies)
        r = self.session.request(
            method, self.base_url + path, headers=headers, cookies=cookies,
            proxies=self.proxies, timeout=self.timeout, **kwargs)
        if r.status_code == 429:
            raise RateLimitError(
                f'rate limited: {self._short(r.text)}', status=429,
                retry_after=r.headers.get('Retry-After'), body=r.text)
        return r

    def _guest_get(self, path, *, what, params=None, allow_text=False):
        r = self.session.get(
            self.base_url + path, params=params or None,
            headers=self._headers(referer=self.base_url + '/'),
            proxies=self.proxies, timeout=self.timeout)
        if r.status_code == 429:
            raise RateLimitError(
                f'rate limited: {self._short(r.text)}', status=429,
                retry_after=r.headers.get('Retry-After'), body=r.text)
        if r.status_code != 200:
            raise FiveSimError(
                f'{what} failed: HTTP {r.status_code} '
                f'{self._short(r.text)}')
        try:
            return r.json()
        except ValueError:
            if allow_text:
                return r.text
            raise FiveSimError(
                f'unexpected {what} response: {self._short(r.text)}')

    def guest_prices(self, product=None, country=None):
        """GET /v1/guest/prices (public).

        Both filters are optional, matching 5sim's API:
        ``?product=google``, ``?country=england``, both, or neither.
        """
        params = {}
        if product:
            params['product'] = product
        if country:
            params['country'] = country
        return self._guest_get('/v1/guest/prices', what='guest prices',
                                params=params)

    def guest_products(self, country='any', operator='any'):
        """GET /v1/guest/products/<country>/<operator> (public)."""
        path = (f'/v1/guest/products/{quote(str(country), safe="")}/'
                f'{quote(str(operator), safe="")}')
        return self._guest_get(path, what='guest products',
                                allow_text=True)

    def guest_countries(self):
        """GET /v1/guest/countries (public): countries + operators."""
        return self._guest_get('/v1/guest/countries', what='guest countries')

    def max_prices(self):
        """GET /v1/user/max-prices: per-product maximum prices."""
        r = self._user_request('GET', '/v1/user/max-prices')
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                return (r.text or '').strip()
        raise FiveSimError(
            f'max-prices failed: HTTP {r.status_code} {self._short(r.text)}')

    def buy_number(self, category, service, country='any', operator='any', *,
                    forwarding=None, number=None, reuse=None, voice=None,
                    max_price=None, ref=None):
        """Buy a number of any category.

        Calls ``GET /v1/user/buy/<category>/<country>/<operator>/<service>``.
        ``category`` is ``"activation"`` or ``"hosting"``. Returns the order
        dict on success, or a plain string such as ``"no free phones"``.
        Raises BuyError on HTTP errors.
        """
        if not service:
            raise ValueError('service (product) is required')
        category = (category or 'activation').strip().lower()
        if category not in ('activation', 'hosting'):
            raise ValueError("category must be 'activation' or 'hosting'")
        country = (country or 'any').strip() or 'any'
        operator = (operator or 'any').strip() or 'any'
        params = {}
        if category == 'activation':
            if forwarding is not None:
                params['forwarding'] = 1 if forwarding else 0
            if number:
                params['number'] = str(number)
            if reuse is not None:
                params['reuse'] = 1 if reuse else 0
            if voice is not None:
                params['voice'] = 1 if voice else 0
            if max_price is not None:
                params['maxPrice'] = max_price
        if ref:
            params['ref'] = ref
        path = (f'/v1/user/buy/{quote(category, safe="")}/'
                f'{quote(country, safe="")}/{quote(operator, safe="")}/'
                f'{quote(service, safe="")}')
        r = self._user_request('GET', path, params=params or None)
        if r.status_code == 200:
            text = (r.text or '').strip()
            try:
                return r.json()
            except ValueError:
                return text
        raise BuyError(
            f'buy failed: HTTP {r.status_code} {self._short(r.text)}',
            status=r.status_code, body=r.text)

    def buy_activation(self, service, country='any', operator='any', *,
                        forwarding=None, number=None, reuse=None,
                        voice=None, max_price=None, ref=None):
        """Buy an activation number (see :meth:`buy_number`)."""
        return self.buy_number(
            'activation', service, country, operator,
            forwarding=forwarding, number=number, reuse=reuse, voice=voice,
            max_price=max_price, ref=ref)

    def buy_hosting(self, service, country='any', operator='any', *,
                     ref=None):
        """Buy a hosting number (see :meth:`buy_number`)."""
        return self.buy_number('hosting', service, country, operator, ref=ref)

    def _order_action(self, action, order_id, allow_text=True):
        if order_id in (None, ''):
            raise ValueError('order_id is required')
        path = f'/v1/user/{action}/{quote(str(order_id), safe="")}'
        r = self._user_request('GET', path)
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                if allow_text:
                    return (r.text or '').strip()
                raise FiveSimError(
                    f'unexpected response: {self._short(r.text)}')
        raise BuyError(
            f'{action} failed: HTTP {r.status_code} {self._short(r.text)}',
            status=r.status_code, body=r.text)

    def check_order(self, order_id):
        """GET /v1/user/check/<order_id> — order status + sms list."""
        return self._order_action('check', order_id)

    def finish_order(self, order_id):
        """GET /v1/user/finish/<order_id>."""
        return self._order_action('finish', order_id)

    def cancel_order(self, order_id):
        """GET /v1/user/cancel/<order_id>."""
        return self._order_action('cancel', order_id)

    def ban_order(self, order_id):
        """GET /v1/user/ban/<order_id>."""
        return self._order_action('ban', order_id)

    def reuse_number(self, product, number):
        """GET /v1/user/reuse/<product>/<number>."""
        if not product or not number:
            raise ValueError('product and number are required')
        path = (f'/v1/user/reuse/{quote(str(product), safe="")}/'
                f'{quote(str(number), safe="")}')
        r = self._user_request('GET', path)
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                return (r.text or '').strip()
        raise BuyError(
            f'reuse failed: HTTP {r.status_code} {self._short(r.text)}',
            status=r.status_code, body=r.text)

    # ----------------------------------------------------- session helpers

    def restore_session(self, jwt, cookies):
        """Load a previously saved JWT + browser cookies into this client."""
        self.jwt = jwt
        self.session.cookies.clear()
        for name, value in (cookies or {}).items():
            try:
                self.session.cookies.set(name, value)
            except Exception:
                pass
        self.csrf_token = (self.session.cookies.get('XSRF-TOKEN')
                             or (cookies or {}).get('XSRF-TOKEN'))
        return self

    def export_session(self):
        return {'token': self.jwt,
                'cookies': self.session.cookies.get_dict()}
