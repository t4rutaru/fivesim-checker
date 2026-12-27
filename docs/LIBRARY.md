# `fivesim` Python Library Reference

Library and CLI for checking 5sim.net accounts. Login uses 5sim's web API
with Cloudflare Turnstile solved by [cfsolve](https://github.com/fellio/cfsolve)
(`bin/cf-solve.exe`).

- Version: `fivesim.__version__ == "1.0.0"`
- Required dependency: `requests>=2.31.0`

---

## Installation

```powershell
pip install -e .
```

The repo root must be on `sys.path` if you don't install (running scripts from
the project directory does that automatically).

## `.env` configuration

Loaded automatically by the CLI entry points via `load_dotenv()` from
`fivesim.env`. Search order: `FIVESIM_ENV` env var path → `.env` in cwd →
`.env` in project root. Real environment variables override `.env` values.

| Variable | Default / `.env` | Used by |
|---|---|---|
| `FIVESIM_ACCOUNTS_FILE` | `accounts.txt` (see `.env.example`) | `check` when no positional argument |
| `FIVESIM_THREADS` | `2` | `check --threads` |
| `FIVESIM_DELAY` | `3` | jittered delay between accounts per thread |
| `FIVESIM_CHECK_OUTPUT` | empty (auto `live-<input>`) | `check --output` |
| `FIVESIM_PROXY` | empty | `--proxy` |
| `FIVESIM_PROXY_FILE` | empty | `--proxy-file` |
| `FIVESIM_HTTP_TIMEOUT` | `30` | HTTP request timeout (seconds) |
| `FIVESIM_CFSOLVE_PATH` | `bin/cf-solve.exe` | cfsolve binary |
| `FIVESIM_TURNSTILE_WAIT` | `40` | cfsolve `--wait` seconds |
| `FIVESIM_CFSOLVE_TIMEOUT` | `120` | cfsolve hard timeout |
| `FIVESIM_RATE_LIMIT_WAIT` | `60` | base backoff on HTTP 429 |
| `FIVESIM_MAX_RETRIES` | `2` | retries per account after rate limit |
| `FIVESIM_TOKEN_CACHE` | `%APPDATA%\fivesim-checker\tokens.json` | session cache |
| `FIVESIM_USE_CACHE` | `true` | try cached session before login |
| `FIVESIM_LIMIT` | empty | check only first N valid accounts |
| `FIVESIM_CACHE_ONLY` | `false` | check only accounts that have a cached session |
| `FIVESIM_PROXY_TEST_THREADS` | `5` | threads for `proxy-test` |

Helpers exported: `load_dotenv`, `parse_dotenv`, `find_dotenv`, `env_str`,
`env_int`, `env_float`, `env_bool`.

---

## Quick start

```python
from fivesim import check_account, check_accounts

# one account
r = check_account("user@example.com", "password")
print(r["ok"], r["status"], r.get("balance"), r.get("rating"))

# a file (uses session cache by default)
results = check_accounts(
    "accounts.txt",
    threads=2,
    output_file=False,
)
```

```powershell
python -u fivesim.py check --limit 5
python -u fivesim.py check --threads 2
python -u fivesim.py proxy-test proxies.txt
```

---

## Top-level exports (`from fivesim import ...`)

| Category | Names |
|---|---|
| logging / env | `log`, `set_log_context`, `get_log_context`, `load_dotenv`, `parse_dotenv`, `find_dotenv`, `env_str`, `env_int`, `env_float`, `env_bool` |
| proxy helpers | `normalize_proxy_url`, `proxy_label`, `test_proxies`, `probe_exit_ip`, `connect_probe` |
| constants | `BASE_URL`, `LOGIN_URL`, `CSRF_URL`, `LOGIN_API`, `SIGNUP_API`, `PROFILE_API`, `ORDERS_API`, `LOGOUT_API`, `TURNSTILE_SITEKEY`, `TOKEN_CACHE`, `DEFAULT_OUTPUT` |
| errors | `FiveSimError`, `TurnstileError`, `RateLimitError`, `LoginError`, `ProfileError`, `BuyError` |
| turnstile | `default_cfsolve_path`, `cfsolve_available`, `solve_turnstile` |
| client | `FiveSimClient`, `requests_proxies` |
| checker | `FiveSimChecker`, `check_account`, `check_accounts`, `load_session_cache`, `write_session_cache` |
| buyer | `highest_rate`, `flatten_prices`, `smart_sort_key`, `choose_smart_offers`, `smart_buy`, `login_with_cache`, `print_order` |
| CLI / metadata | `main`, `__version__` |

---

## `fivesim.client` — `FiveSimClient`

```python
FiveSimClient(
    proxy=None, *, cfsolve_path=None, timeout=30,
    turnstile_wait=40, cfsolve_timeout=120,
    session=None, user_agent=None, base_url=None,
)
```

Methods:

| Method | Returns | Description |
|---|---|---|
| `csrf()` | `str` | `GET /v1/guest/csrf`; stores `XSRF-TOKEN` cookie value in `client.csrf_token` |
| `turnstile_token(page_url=None)` | `str` | solves Turnstile with cfsolve for `page_url` (default `https://5sim.net/login`) |
| `login(email, password)` | `dict` | CSRF (if needed) → Turnstile → `POST /v1/guest/auth/login` with `{"CaptchaCf", "email", "password"}`; returns `{"token": "<jwt>"}` on success; sets `client.jwt`. Raises `LoginError` (invalid credentials, captcha) or `RateLimitError` (429) |
| `profile(jwt=None)` | `dict` | `GET /v1/user/profile` with session cookies + `5sim-jwt` cookie + `X-XSRF-TOKEN`; raises `ProfileError` or `RateLimitError` |
| `orders(jwt=None, *, category='activation', limit=None, offset=None, order=None, reverse=None)` | `dict` | `GET /v1/user/orders?category=...`; **`category` is required** (`activation` or `hosting`). Returns `{"Data": [...], "ProductNames": ..., "Statuses": ..., "Total": ...}` |
| `logout(jwt=None)` | `int` | `GET /v1/user/logout`, returns HTTP status |
| `guest_prices(product)` | `dict` | `GET /v1/guest/prices?product=<product>` — nested `{product: {country: {operator: {cost, count, rate...}}}}` |
| `guest_products(country='any', operator='any')` | `dict` | `GET /v1/guest/products/<country>/<operator>` |
| `buy_activation(service, country='any', operator='any', *, forwarding=None, number=None, reuse=None, voice=None, max_price=None, ref=None)` | `dict \| str` | `GET /v1/user/buy/activation/<country>/<operator>/<service>`; returns order dict, or plain text such as `"no free phones"`; raises `BuyError` on HTTP error |
| `check_order(order_id)` | `dict \| str` | `GET /v1/user/check/<id>` |
| `finish_order(order_id)` | `dict \| str` | `GET /v1/user/finish/<id>` |
| `cancel_order(order_id)` | `dict \| str` | `GET /v1/user/cancel/<id>` |
| `ban_order(order_id)` | `dict \| str` | `GET /v1/user/ban/<id>` |
| `reuse_number(product, number)` | `dict \| str` | `GET /v1/user/reuse/<product>/<number>` |
| `restore_session(jwt, cookies)` | `self` | load a saved session into a fresh client/session |
| `export_session()` | `dict` | `{"token": jwt, "cookies": {...}}` |

Example:

```python
from fivesim import FiveSimClient

client = FiveSimClient(proxy=None)
client.login("user@example.com", "password")
profile = client.profile()
print(profile["id"], profile["balance"], profile["rating"])
```

5sim login behavior observed live:
- `200` with JSON `{"token": "eyJ..."}` (427 chars) on success;
  the server also rotates the `token` cookie (`sub` becomes the user id).
- `403 text/plain` body `email or password wrong` for bad credentials.
- `429 text/plain` body `rate limit` for throttling.
- `/v1/user/profile` returns `401` (empty body) unless all of these are sent:
  session cookies (`token`, `XSRF-TOKEN`), cookie `5sim-jwt=<jwt>`, and header
  `X-XSRF-TOKEN: <XSRF-TOKEN cookie>`.

Profile fields returned by 5sim:

```json
{
  "id": 123456,
  "email": "user@example.com",
  "balance": 0.0032,
  "rating": 95.894,
  "default_country": {"name": "usa", "iso": "us", "prefix": "+1"},
  "default_operator": {"name": ""},
  "frozen_balance": 0,
  "total_active_orders": 0,
  "did_order": true,
  "is_totp": false
}
```

---

## `fivesim.turnstile` — cfsolve wrapper

| Function | Description |
|---|---|
| `default_cfsolve_path()` | `FIVESIM_CFSOLVE_PATH` → `CFSOLVE_PATH` → `<project>/bin/cf-solve.exe` → `<project>/bin/cf-solve` → PATH |
| `cfsolve_available(cfsolve_path=None)` | True if the binary exists |
| `solve_turnstile(url, sitekey=None, *, proxy=None, wait=40, timeout=120, cfsolve_path=None, extra_args=None, country=None, detect_country=False, seed=None, synthetic=False, action=None, cdata=None)` | returns `(token, outcome_dict)`; raises `TurnstileError` |

Command used:

```
cf-solve.exe https://5sim.net/login --turnstile --sitekey 0x4AAAAAAB2n7utOIss3aSAm --wait 40 --json
```

`outcome_dict` is cfsolve's JSON output; `outcome_dict["turnstile"]` is an
~858-character token that starts with `1.`.

cfsolve source: https://github.com/fellio/cfsolve (MIT). The included
`bin/cf-solve.exe` was built with Rust 1.96, VS 2022, CMake, NASM 2.16.03
and libclang 18.1.1.

---

## `fivesim.checker` — account checking

### `check_account(email, password, *, proxy=None, cfsolve_path=None, turnstile_wait=40, cfsolve_timeout=120, timeout=30, on_result=None, token_cache=None, use_cache=True) -> dict`

Result dict:

```python
{
    "email": "user@example.com",
    "password": "...",
    "ok": True,
    "status": "working",
    "user_id": 123456,
    "balance": 0.0032,
    "frozen_balance": 0,
    "rating": 95.894,
    "total_active_orders": 0,
    "did_order": True,
    "is_totp": False,
    "default_country": {"name": "usa", "iso": "us", "prefix": "+1"},
    "default_operator": {"name": ""},
    "last_order": None,
    "last_top_orders": None,
    "last_top_idx": None,
    "account": { ...raw profile JSON... },
    "token": "<jwt>",
    "source": "login",       # or "cache"
    "error": None,
    "http_status": None,
    "code": None,
    "elapsed": 6.7,
}
```

Failure statuses: `invalid_credentials`, `rate_limited`, `turnstile_failed`,
`profile_failed`, `login_failed`, `error`.

### `check_accounts(accounts, *, threads=1, proxy=None, proxy_file=None, output_file=False, on_result=None, cfsolve_path=None, turnstile_wait=40, cfsolve_timeout=120, timeout=30, delay=0.0, rate_limit_wait=60, max_retries=2, token_cache=None, use_cache=True, limit=None, cache_only=False) -> list[dict]`

`accounts` accepts:

- a path to an `email:password` text file,
- a path to a JSON accounts file (`{"accounts": [...]}` or a list),
- an iterable of `"email:password"` strings, `(email, password)` tuples, or
  `{"email": ..., "password": ...}` dicts.

`output_file`: `False` = no file; a string = exact path; `None` = auto
`live-<input filename>` next to a file input.
Deduplication is by `(lowercase email, password)`; lines without a colon or with
an invalid email shape are skipped with counts logged.

### `class FiveSimChecker(...)`

Same options as `check_accounts`, plus `load_credentials()`, `load_proxies()`,
`check_account(email, password, proxy=None)`, `check_accounts()`, `close()`,
and `save_account_immediately(result)`.
Usable as a context manager.

### Rate limiting

- Shared gate across threads.
  On HTTP 429, `_record_rate_limit` sets a gate for
  `rate_limit_wait × 2^(streak-1)` seconds (max 600) and resets the streak on the next successful login.
- A rate-limited account is retried up to `max_retries` times after the gate clears.
- `delay` adds a jittered sleep before each account after the first.

---

## `fivesim.buyer` — buying numbers

### Low-level selection helpers

| Function | Returns | Description |
|---|---|---|
| `highest_rate(info)` | `float` | max of `rate`, `rate1`, `rate3`, `rate24`, `rate72`, `rate168`, `rate720` (missing → -1), same as the 5sim UI |
| `flatten_prices(prices, service=None, *, country=None, operator=None, skip_zero=True, require_rate=False)` | `list[dict]` | flattens `/v1/guest/prices?product=...` into `{service, country, operator, price, count, highest_rate, rate, rate1, rate3, rate24, rate72, rate168, rate720}` |
| `smart_sort_key(offer)` | `tuple` | sort key: `highest_rate` desc, `price` asc, `count` desc |
| `choose_smart_offers(prices, service, *, country=None, operator=None, max_price=None, balance=None, skip_zero=True, require_rate=False)` | `list[dict]` | filters offers by optional `country` / `operator`, `max_price`, `balance` and returns them in Smart Buy order |
| `smart_buy(client, service, *, country=None, operator=None, max_price=None, balance=None, max_failures=4, retry_delay=1.0, dry_run=False, buy_kwargs=None)` | `dict` | runs Smart Buy: fetches prices, picks offers, buys the first successful one. Result: `{service, balance, offers, offer, order, purchased, attempts}` |
| `login_with_cache(email, password, *, proxy=None, cfsolve_path=None, timeout=30, turnstile_wait=40, cfsolve_timeout=120, token_cache=None, use_cache=True)` | `(client, profile, used_cache)` | reuses the cached session if `/v1/user/profile` works, else logs in and updates cache |
| `print_order(order)` | `None` | prints order fields + raw response |

### Smart Buy algorithm (matches 5sim's own UI)

1. `GET https://5sim.net/v1/guest/prices?product={service}`
2. Flatten `prices[service][country][operator]`, skip entries with `count == 0`
3. `highest_rate = max(rate, rate1, rate3, rate24, rate72, rate168, rate720)`
4. Sort by `highest_rate` desc, `price` asc, `count` desc
5. Skip offers with `price > balance` (and optional `price > max_price`)
6. Call `GET /v1/user/buy/activation/{country}/{operator}/{service}` for each
   offer in order until one returns an order object; on `"no free phones"` skip
   after 1s; after 4 failures give up

### Python examples

```python
from fivesim import FiveSimClient, choose_smart_offers, smart_buy, login_with_cache

# Manual Buy
client, profile, used_cache = login_with_cache("user@example.com", "password")
order = client.buy_activation("google", country="philippines", operator="virtual66")
print(order["id"], order["phone"])

# Smart Buy
client, profile, used_cache = login_with_cache("user@example.com", "password")
result = smart_buy(client, "google", max_price=0.08)
print(result["offer"], result["order"])

# Dry run / inspect candidates
client = FiveSimClient()
prices = client.guest_prices("google")
offers = choose_smart_offers(prices, "google", country="canada", max_price=0.2)
print(offers[:3])
```

### Manual Buy request / response

```
GET https://5sim.net/v1/user/buy/activation/{country}/{operator}/{service}
Cookie: token=...; XSRF-TOKEN=...; 5sim-jwt=<login JWT>
X-XSRF-TOKEN: <XSRF-TOKEN cookie value>
```

Optional query params: `forwarding=1`, `number=<phone>`, `reuse=1`, `voice=1`,
`maxPrice=<float>`, `ref=<string>`.

Example success response (`200 OK`):

```json
{
  "id": 1000000000,
  "phone": "+10000000000",
  "operator": "virtual66",
  "product": "google",
  "price": 0.1,
  "status": "RECEIVED",
  "expires": "2026-01-01T00:20:00.000000000Z",
  "sms": null,
  "created_at": "2026-01-01T00:00:00.000000000Z",
  "country": "indonesia"
}
```

After calling `/v1/user/check/1000000000`:
```json
{"id": 1000000000, "phone": "+10000000000", "operator": "virtual66",
 "product": "google", "price": 0.1, "status": "RECEIVED",
 "expires": "2026-01-01T00:20:00.000000Z", "sms": [],
 "created_at": "2026-01-01T00:00:00.000000Z", "country": "indonesia"}
```

Errors observed:
- `HTTP 400` with plain text `not enough user balance` when balance is below price.
- `200` with plain text `no free phones` is handled by Smart Buy by trying the
  next offer.

### CLI `buy`

```powershell
python fivesim.py buy --account 'email:password' --service google --mode smart
python fivesim.py buy --account 'email:password' --service google --mode manual --country philippines --operator virtual66
python fivesim.py buy --account 'email:password' --service google --mode smart --max-price 0.08 --dry-run
python fivesim.py buy --account 'email:password' --service google --mode smart --wait-sms 60
```

Options: `--account` (or `--email` + `--password`), `--service`/`--product`
(required), `--mode {manual,smart}` (default manual), `--country`,
`--operator`, `--max-price`, `--forwarding`, `--voice`, `--reuse`, `--number`,
`--ref`, `--dry-run`, `--wait-sms SECONDS`, plus the same `--proxy`,
`--cfsolve-path`, `--turnstile-wait`, `--cfsolve-timeout`, `--timeout`,
`--token-cache`, `--no-cache` options as `check`.

### Example Smart Buy output

```
[*] Smart Buy: service=google country=(any) operator=(any) max_price=None
  [SMART] try 1/3: service=google country=indonesia operator=virtual66 price=0.1 rate=54.17 count=1092
[*] Smart Buy found 3 affordable offer(s); showing top 10:
  1. service=google country=indonesia operator=virtual66 price=0.1 rate=54.17 count=1092
  2. service=google country=philippines operator=virtual66 price=0.0708 rate=47.83 count=315
  3. service=google country=canada operator=virtual51 price=0.1165 rate=44.44 count=344050
ORDER:
  id: 1000000000
  phone: +10000000000
  product: google
  country: indonesia
  operator: virtual66
  price: 0.1
  status: RECEIVED
  expires: 2026-01-01T00:20:00.000000000Z
  created_at: 2026-01-01T00:00:00.000000000Z
RAW RESPONSE: {"id": 1000000000, "phone": "+10000000000", "operator": "virtual66", "product": "google", "price": 0.1, "status": "RECEIVED", "expires": "2026-01-01T00:20:00.000000000Z", "sms": null, "created_at": "2026-01-01T00:00:00.000000000Z", "country": "indonesia"}
```

Manual Buy dry-run:
```
[*] Manual Buy request: GET https://5sim.net/v1/user/buy/activation/philippines/virtual66/google
[*] DRY RUN: account balance=0.0185
```

Manual Buy with insufficient balance:
```
[!] purchase failed: buy failed: HTTP 400 not enough user balance
```

### SMS reception

5sim has no push/webhook for SMS; you must poll
`GET /v1/user/check/{order_id}` (or `--wait-sms N`) before the order expires.
When an SMS arrives, `sms` becomes a list of objects like
`{"created_at", "date", "sender", "text", "code"}`.

Order lifecycle observed from the API:
- at purchase: `status: "RECEIVED"`, `sms: null`
- during the order window: `status: "RECEIVED"`, `sms: []`
- at expiry: `status: "TIMEOUT"`, `sms: []`

After a `TIMEOUT`, 5sim refunds the order price and clears the order from
active orders. `GET /v1/user/orders?category=activation` also returns expired
orders with `"status": "TIMEOUT", "sms": []`.

---

## `fivesim.proxy_test` — proxy verification

- `connect_probe(proxy_url, target='www.google.com:443', timeout=6)` →
  `(ok, detail)`
- `probe_exit_ip(proxy_url, test_url='https://api.ipify.org', timeout=20)` →
  dict
- `test_proxies(proxies=None, proxy_file=None, threads=5, test_url=..., timeout=20)`

CLI: `python -u fivesim.py proxy-test proxies.txt`.

## `fivesim.proxy_utils` / `fivesim.log_utils` / `fivesim.env`

- `normalize_proxy_url(value)`: accepts
  `http://user:pass@host:port`, `socks5://...`, `user:pass@host:port`,
  `host:port:user:pass`, `host:port`.
- `proxy_label(proxy_url)`: `host:port` only (never logs credentials).
- `log(message='')`, `set_log_context(label)`, `get_log_context()`: thread-safe
  timestamped/tagged output `HH:MM:SS [context] message`.
- `.env` helpers as listed above.

---

## Data formats

### Session cache (`%APPDATA%\fivesim-checker\tokens.json`)

```json
{
  "user@example.com": {
    "token": "<login JWT>",
    "cookies": {
      "token": "<session cookie JWT>",
      "XSRF-TOKEN": "<xsrf uuid>",
      "__cf_bm": "..."
    },
    "updated_at": "2026-12-27T01:26:30Z"
  }
}
```

### Output text file (`live-5sim.txt`)

```
5sim Working Accounts - live-5sim.txt
============================================================

Email: user@example.com
Password: <password>
User ID: 123456
Balance: 0.0032
Frozen Balance: 0
Rating: 95.894
Active Orders: 0
Did Order: True
2FA (TOTP): False
Default Country: usa (us, +1)
Default Operator: -
Last Order: -
Session Source: login
Checked At: 2026-12-27T01:26:30Z
------------------------------------------------------------
```

`Default Country` / `Default Operator` come straight from 5sim's profile; most
accounts return empty strings (`{"name":"","iso":"","prefix":""}`), in which
case the checker prints `-`. When 5sim returns order history fields
(`last_order`, `last_top_orders`, `last_top_idx`) they are included too.

---

## Error handling

- `TurnstileError` — cfsolve missing/failed/no token.
- `RateLimitError` — 5sim returned 429; has `.status`, `.retry_after`, `.body`.
- `LoginError` — login rejected; attributes `.status`, `.code`,
  `.invalid_credentials`, `.rate_limited`, `.turnstile_failed`.
- `ProfileError` — `/v1/user/profile` failed (e.g. 401 expired session).
- `BuyError` — purchase or order action rejected (e.g. HTTP 400
  `not enough user balance`); has `.status`, `.code`, `.body`.
- `check_account`/`check_accounts` return failure dicts rather than raising
  for login/turnstile/profile failures; `FiveSimChecker.load_credentials`
  raises `FileNotFoundError` / `ValueError`.

---
