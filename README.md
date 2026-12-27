# 5sim Account Checker & Number Buyer

A Python CLI and library for [5sim.net](https://5sim.net): check accounts from an
`email:password` list, read profile balances, buy virtual numbers with Manual Buy or
Smart Buy, and verify proxies. Cloudflare Turnstile on the login page is solved with
[cfsolve](https://github.com/fellio/cfsolve) (`bin/cf-solve.exe`).

## Features

- **`check`** — logs each account into 5sim (CSRF → Turnstile → login → profile) and
  reports balance, rating, active orders, default country/operator and order history.
  Working accounts are saved to `live-<input>.txt`. Successful sessions are cached so
  repeat checks skip Turnstile.
- **`buy`** — purchases a number with:
  - **Manual Buy** — explicit `service`, `country`, `operator` (`country`/`operator`
    default to `any`).
  - **Smart Buy** — fetches `/v1/guest/prices?product=<service>`, skips offers with
    `count == 0`, sorts by `highestRate` desc → `price` asc → `count` desc, filters by
    optional `country` / `operator` / `max_price` and account balance, then buys the
    first successful offer.
  - `--dry-run` shows what would be purchased without spending anything, and
    `--wait-sms N` polls `/v1/user/check/{id}` for an SMS.
- **`proxy-test`** — opens a real CONNECT tunnel through each proxy and reports exit
  IPs plus the count of unique exit IPs.
- **Python library** — `import fivesim` exposes the client, checker, buyer helpers and
  proxies utilities (see [docs/LIBRARY.md](docs/LIBRARY.md)).

## How 5sim login works

- Login page: `https://5sim.net/login`
- Turnstile sitekey: `0x4AAAAAAB2n7utOIss3aSAm`
- CSRF: `GET https://5sim.net/v1/guest/csrf` (sets `token` and `XSRF-TOKEN` cookies)
- Login: `POST https://5sim.net/v1/guest/auth/login` with JSON body
  `{"CaptchaCf": "<turnstile token>", "email": "...", "password": "..."}` and header
  `X-XSRF-TOKEN`.
  - Success: `HTTP 200 {"token": "<JWT>"}` (the `token` cookie is rotated to the logged-in
    session).
  - Wrong credentials: `HTTP 403` plain text `email or password wrong`.
  - Rate limit: `HTTP 429` plain text `rate limit`.
- Profile: `GET https://5sim.net/v1/user/profile` with the session cookies, cookie
  `5sim-jwt=<login JWT>`, and header `X-XSRF-TOKEN`.

## Requirements

- Python 3.9+
- `requests>=2.31.0` (the only required third-party dependency)
- `bin/cf-solve.exe` (included) — built from
  [fellio/cfsolve](https://github.com/fellio/cfsolve) (MIT)

## Installation

```powershell
pip install -e .
```

The repository root must be on `sys.path` if you run without installing; running
commands from the project directory already does that.

## Configuration

Copy `.env.example` to `.env` and adjust the values. The `.env` file is loaded
automatically by `fivesim.py`, `python -m fivesim`, and the module entry points.
Real environment variables override `.env` values.

```ini
FIVESIM_ACCOUNTS_FILE=accounts.txt
FIVESIM_THREADS=2
FIVESIM_DELAY=3
FIVESIM_CHECK_OUTPUT=
FIVESIM_PROXY=
FIVESIM_PROXY_FILE=
FIVESIM_HTTP_TIMEOUT=30
FIVESIM_CFSOLVE_PATH=bin/cf-solve.exe
FIVESIM_TURNSTILE_WAIT=40
FIVESIM_CFSOLVE_TIMEOUT=120
FIVESIM_RATE_LIMIT_WAIT=60
FIVESIM_MAX_RETRIES=2
FIVESIM_TOKEN_CACHE=
FIVESIM_USE_CACHE=true
FIVESIM_LIMIT=
FIVESIM_CACHE_ONLY=false
```

`.env` is listed in `.gitignore`; never commit real credentials, tokens, or account
lists.

## Usage

```powershell
# Check accounts from the file configured in .env
python -u fivesim.py check

# Explicit file and options
python -u fivesim.py check accounts.txt --threads 2

# Quick test on the first N valid accounts
python -u fivesim.py check --limit 5 --output live-test.txt

# Smart Buy: only --service is required
python -u fivesim.py buy --account 'user@example.com:password' --service google --mode smart

# Manual Buy: explicit service, country, operator
python -u fivesim.py buy --account 'user@example.com:password' --service google `
  --mode manual --country philippines --operator virtual66

# Show what Smart Buy would pick without purchasing
python -u fivesim.py buy --account 'user@example.com:password' --service google --mode smart --dry-run

# Verify a proxy list (CONNECT tunnel + exit IP + unique IP summary)
python -u fivesim.py proxy-test proxies.txt

# Equivalent module invocation
python -u -m fivesim check --limit 5
python -u -m fivesim buy --account 'user@example.com:password' --service google --mode smart
```

After `pip install -e .`, the `fivesim` console command is also available.

### `check` options

| Option | Default / `.env` | Meaning |
|---|---|---|
| `credentials_file` | `FIVESIM_ACCOUNTS_FILE` | Text file with one `email:password` per line, or a JSON accounts file |
| `--threads` | `FIVESIM_THREADS` (2 in `.env.example`; CLI default 1) | Parallel checks (1–10) |
| `--proxy` | `FIVESIM_PROXY` | Single proxy URL |
| `--proxy-file` | `FIVESIM_PROXY_FILE` | One proxy URL per line |
| `--output` | `FIVESIM_CHECK_OUTPUT` (auto `live-<input>`) | Output file; empty = auto next to the input |
| `--cfsolve-path` | `FIVESIM_CFSOLVE_PATH` (`bin/cf-solve.exe`) | cfsolve binary |
| `--turnstile-wait` | `FIVESIM_TURNSTILE_WAIT` (40) | `--wait` seconds for cfsolve |
| `--cfsolve-timeout` | `FIVESIM_CFSOLVE_TIMEOUT` (120) | Hard timeout for one cfsolve run |
| `--timeout` | `FIVESIM_HTTP_TIMEOUT` (30) | HTTP timeout in seconds |
| `--delay` | `FIVESIM_DELAY` (3) | Jittered delay between accounts per thread |
| `--rate-limit-wait` | `FIVESIM_RATE_LIMIT_WAIT` (60) | Base backoff on HTTP 429 |
| `--max-retries` | `FIVESIM_MAX_RETRIES` (2) | Retries per account after rate limit |
| `--token-cache` | `FIVESIM_TOKEN_CACHE` (`%APPDATA%\fivesim-checker\tokens.json` on Windows) | Session cache JSON |
| `--no-cache` | — | Ignore cached sessions and always log in |
| `--limit` | `FIVESIM_LIMIT` | Check only the first N valid accounts |
| `--cache-only` | `FIVESIM_CACHE_ONLY` (false) | Only check accounts with a cached session (no Turnstile solves for uncached ones) |

### Input

Accepted formats:

- Text file: one `email:password` per line.
- JSON file: `{"accounts": [...]}` or a list of objects with `email`/`username` and
  `password`/`pass`.
- Python API: `"email:password"` strings, `(email, password)` tuples, or
  `{"email": ..., "password": ...}` dicts.

Lines without a colon, malformed lines and lines with an invalid email shape are
skipped with a log line. Duplicates (case-insensitive email + password) are removed
before checking.

### Output

By default `live-<input filename>` is written next to the input file. Each working
account is appended immediately:

```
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

Notes on profile fields:

- `Default Country` and `Default Operator` are whatever 5sim stores on the account.
  Most accounts return empty strings in `/v1/user/profile`, so the checker prints `-`
  when they are blank.
- `Last Order` / `Last Top Orders` are included when 5sim returns them.

Failed accounts are logged with status and reason:

```
[-] [1/2] bad@example.com : FAILED (invalid_credentials) in 5.7s | email or password wrong
[+] [2/2] user@example.com : WORKING (balance=0.0032, rating=95.894, orders=0, source=login) in 6.7s
```

Result `status` values: `working`, `invalid_credentials`, `rate_limited`,
`turnstile_failed`, `profile_failed`, `login_failed`, `error`.

### Session cache

On a successful login the JWT and session cookies are saved to the session cache
(`%APPDATA%\fivesim-checker\tokens.json` on Windows by default, or
`FIVESIM_TOKEN_CACHE` / `--token-cache`). On the next run the checker first tries
`GET /v1/user/profile` with the cached session; if it still works, no Turnstile solve
is needed. Cached entries are dropped automatically on `401` / invalid session.

### Rate limits

5sim returns `HTTP 429` with body `rate limit`. The checker tracks a shared gate
across threads: on 429 it backs off `rateLimitWait × 2^(streak-1)` seconds (capped at
600s), waits for the gate before the next request, and retries the account up to
`--max-retries` times. `--delay` also spaces accounts out.

## Buying numbers (`buy`)

### Manual Buy

```
GET https://5sim.net/v1/user/buy/activation/{country}/{operator}/{service}
```

- `country` and `operator` are ids from `/v1/guest/prices?product=<service>` or the
  5sim dashboard; `any` is accepted as a wildcard (default when omitted).
- Optional query parameters: `forwarding=1`, `number=...`, `reuse=1`, `voice=1`,
  `maxPrice=...`, `ref=...`.
- Requests use the logged-in session cookies + `5sim-jwt` cookie + `X-XSRF-TOKEN`
  header, the same as `/v1/user/profile`.

### Smart Buy

There is no separate API: the website picks an offer client-side. `fivesim/buyer.py`
mirrors it:

1. `GET https://5sim.net/v1/guest/prices?product={service}`
2. Flatten `prices[service][country][operator]`, skipping entries with `count == 0`.
3. Compute `highest_rate = max(rate, rate1, rate3, rate24, rate72, rate168, rate720)`
   (missing values are treated as `-1`).
4. Sort by `highest_rate` descending, `price` ascending, `count` descending.
5. Skip offers whose `price > balance` (and optional `price > max_price`).
6. Call the Manual Buy endpoint for each offer until one returns an order object;
   skip `"no free phones"` responses (sleep 1s) and give up after 4 failures.

Optional filters: `--country`, `--operator`, `--max-price`.

### CLI examples

```powershell
# Smart Buy: service only
python -u fivesim.py buy --account 'user@example.com:password' --service google --mode smart

# Smart Buy with filters and dry run
python -u fivesim.py buy --account 'user@example.com:password' --service google `
  --mode smart --country philippines --operator virtual66 --max-price 0.08 --dry-run

# Manual Buy
python -u fivesim.py buy --account 'user@example.com:password' --service google `
  --mode manual --country philippines --operator virtual66

# Manual Buy with defaults country=any operator=any
python -u fivesim.py buy --account 'user@example.com:password' --service google --mode manual

# Poll for an SMS for up to 60 seconds after purchase
python -u fivesim.py buy --account 'user@example.com:password' --service google `
  --mode smart --wait-sms 60
```

`buy` options: `--account` (or `--email`/`--password`), `--service`/`--product`,
`--mode {manual,smart}`, `--country`, `--operator`, `--max-price`, `--forwarding`,
`--voice`, `--reuse`, `--number`, `--ref`, `--dry-run`, `--wait-sms N`, `--proxy`,
`--cfsolve-path`, `--turnstile-wait`, `--cfsolve-timeout`, `--timeout`,
`--token-cache`, `--no-cache`.

Example order response:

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

When an SMS arrives, `sms` becomes a list of
`{"created_at", "date", "sender", "text", "code"}` objects. 5sim has no push
notification for SMS: poll `check_order(order_id)` (or use `--wait-sms N`) before the
order expires. If an order times out, 5sim refunds the order price and clears it from
active orders.

### Order-related client methods

- `buy_activation(service, country='any', operator='any', *, forwarding=None, number=None, reuse=None, voice=None, max_price=None, ref=None)`
- `check_order(order_id)` → `/v1/user/check/{id}`
- `finish_order(order_id)` → `/v1/user/finish/{id}`
- `cancel_order(order_id)` → `/v1/user/cancel/{id}`
- `ban_order(order_id)` → `/v1/user/ban/{id}`
- `reuse_number(product, number)` → `/v1/user/reuse/{product}/{number}`
- `orders(jwt=None, *, category='activation', limit=None, offset=None, order=None, reverse=None)` → `/v1/user/orders?category=...` (category is required; returns `{"Data": [...], "Total": ...}`)
- `guest_prices(product)` → `/v1/guest/prices?product=...`
- `guest_products(country='any', operator='any')` → `/v1/guest/products/{country}/{operator}`

## Python library

```python
from fivesim import check_account, check_accounts

# Check one account
result = check_account("user@example.com", "password")
print(result["ok"], result["status"], result.get("balance"))

# Check a file (or list of accounts)
results = check_accounts(
    "accounts.txt",
    threads=2,
    output_file=False,          # False = no file written
)
for r in results:
    print(r["email"], r["ok"], r["status"], r.get("balance"))
```

Low-level client:

```python
from fivesim import FiveSimClient

client = FiveSimClient()
client.csrf()
client.login("user@example.com", "password")   # Turnstile via cfsolve + CSRF
profile = client.profile()                     # /v1/user/profile
print(profile["balance"], profile["rating"])
```

See [docs/LIBRARY.md](docs/LIBRARY.md) for the full API reference.

## Turnstile / cfsolve

`bin/cf-solve.exe` is the Rust `cf-solve` binary from
[fellio/cfsolve](https://github.com/fellio/cfsolve) (MIT). It executes the real
Turnstile challenge script in a V8 sandbox and prints JSON. The checker runs:

```
bin/cf-solve.exe https://5sim.net/login --turnstile --sitekey 0x4AAAAAAB2n7utOIss3aSAm --wait 40 --json
```

- Override the binary path with `FIVESIM_CFSOLVE_PATH` or `--cfsolve-path`.
- The Turnstile token is passed as `CaptchaCf` to the login endpoint.

Platform note: the included `bin/cf-solve.exe` is a Windows executable. On other
platforms, build cfsolve from source and point `FIVESIM_CFSOLVE_PATH` at the binary.

## Proxy utilities

- `normalize_proxy_url(value)` accepts `http://user:pass@host:port`,
  `socks5://...`, `user:pass@host:port`, `host:port:user:pass`, and `host:port`.
- `proxy_label(proxy_url)` returns `host:port` only (credentials are never logged).
- `proxy-test` uses `connect_probe(proxy_url, target, timeout)`,
  `probe_exit_ip(proxy_url, test_url, timeout)` and
  `test_proxies(proxies=None, proxy_file=None, threads=5, test_url=..., timeout=20)`.

## Project layout

```
fivesim.py                 unified CLI shim (check | buy | proxy-test)
fivesim/
  __init__.py             public API (__version__ = "1.0.0")
  __main__.py             python -m fivesim
  cli.py                   subcommand dispatcher
  checker.py              FiveSimChecker, check_account, check_accounts
  buyer.py                Manual Buy, Smart Buy, login_with_cache
  client.py               FiveSimClient: csrf/turnstile/login/profile/orders/buy
  turnstile.py            cfsolve wrapper
  constants.py            endpoints + Turnstile sitekey
  errors.py               exception types
  env.py                   .env loader
  log_utils.py            timestamped thread-tagged logging
  proxy_utils.py          proxy URL normalization and labels
  proxy_test.py           proxy CONNECT / exit-IP probing
bin/cf-solve.exe          cfsolve Turnstile solver binary (Windows)
.env.example               example configuration
docs/LIBRARY.md            Python library reference
pyproject.toml            package metadata
requirements.txt          dependencies
```

## Responsible use

Use this project only with accounts you own or are authorized to access, and in
accordance with 5sim's terms of service and applicable laws. You are responsible for
how you use it.

## Credits

- [cfsolve](https://github.com/fellio/cfsolve) by fellio (MIT) — Turnstile solver used
  for login.
