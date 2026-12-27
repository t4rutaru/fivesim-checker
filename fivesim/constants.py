"""5sim endpoint and default constants."""

import os

VERSION = '1.1.0'

BASE_URL = 'https://5sim.net'
LOGIN_URL = 'https://5sim.net/login'

CSRF_URL = 'https://5sim.net/v1/guest/csrf'
LOGIN_API = 'https://5sim.net/v1/guest/auth/login'
SIGNUP_API = 'https://5sim.net/v1/guest/auth/signup'
PROFILE_API = 'https://5sim.net/v1/user/profile'
ORDERS_API = 'https://5sim.net/v1/user/orders'
LOGOUT_API = 'https://5sim.net/v1/user/logout'

# Cloudflare Turnstile sitekey rendered by the 5sim login/signup pages
TURNSTILE_SITEKEY = '0x4AAAAAAB2n7utOIss3aSAm'

# Session cache (email -> jwt + cookies)
TOKEN_CACHE = os.path.join(
    os.environ.get('APPDATA', ''), 'fivesim-checker', 'tokens.json')

DEFAULT_OUTPUT = 'live-5sim.txt'
