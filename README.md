# fivesim-checker

A friendly command-line tool and Python library for [5sim.net](https://5sim.net):
**check accounts**, **browse prices**, **buy virtual numbers**, **receive SMS codes**,
and **manage orders** from your terminal.

It supports two ways to authenticate:

1. **5sim API key** (recommended) — no browser, no CAPTCHA, fastest.
2. **Email + password** — logs in through 5sim's web login, solving Cloudflare
   Turnstile with [cfsolve](https://github.com/fellio/cfsolve) (`bin/cf-solve.exe`),
   and caches the session for repeat checks.

> Looking for the deeper feature-by-feature comparison?
> See [docs/FEATURE_ANALYSIS.md](docs/FEATURE_ANALYSIS.md) and the full Python API
> reference in [docs/LIBRARY.md](docs/LIBRARY.md).

---

## Quick start

### 1. Install

Requirements: Python 3.9+ and `requests>=2.31.0`.

```powershell
pip install -e .
```

If you are using the email + password login, keep `bin/cf-solve.exe` in the project
(Windows executable; see [Turnstile / cfsolve](#turnstile--cfsolve)).
With an API key, `cf-solve.exe` is not used at all.

### 2. Configure (optional)

Copy `.env.example` to `.env` and edit it, or pass options on the command line.

```powershell
Copy-Item .env.example .env
```

The most important setting is your 5sim API key:

```ini
FIVESIM_API_KEY=your-5sim-api-key
```

Get one on 5sim: **Profile → Get API key → 5sim protocol**.

### 3. Browse without logging in

These commands are public and never spend balance:

```powershell
# Find a country id
python -u fivesim.py countries --search indonesia

# See products for a country/operator
python -u fivesim.py products --country indonesia --operator any --search telegram

# Compare offers for a service (sorted like Smart Buy: best rate first)
python -u fivesim.py prices google --limit 10
```

### 4. Check accounts

Create `accounts.txt` with one `email:password` per line:

```text
user1@example.com:password1
user2@example.com:password2
```

Then run:

```powershell
python -u fivesim.py check
```

Working accounts are saved to `live-accounts.txt` next to the input file.

### 5. Buy a number

Always test with `--dry-run` first:

```powershell
# Smart Buy: pick the best offer automatically
python -u fivesim.py buy --account 'user@example.com:password' `
  --service google --mode smart --dry-run

# Buy for real and wait up to 120 seconds for an SMS
python -u fivesim.py buy --account 'user@example.com:password' `
  --service google --mode smart --wait-sms 120
```

Or use an API key instead of `--account`:

```powershell
python -u fivesim.py buy --api-key your-key --service google --mode smart --wait-sms 120
```

### 6. Manage the order

```powershell
# List recent orders
python -u fivesim.py orders --account 'user@example.com:password' --limit 10

# Check one order
python -u fivesim.py order --account 'user@example.com:password' 1000000000

# Wait for an SMS on an existing order
python -u fivesim.py order --account 'user@example.com:password' 1000000000 --action wait

# Mark the order as finished / cancel it / report the number as broken
python -u fivesim.py order --account 'user@example.com:password' 1000000000 --action finish
python -u fivesim.py order --account 'user@example.com:password' 1000000000 --action cancel
python -u fivesim.py order --account 'user@example.com:password' 1000000000 --action ban
```

---

## Command overview

| Command | Needs login? | What it does |
|---|---|---|
| `check` | Yes (API key or email login) | Checks accounts from a file and writes working ones |
| `countries` | No | Lists 5sim countries, prefixes and operator counts |
| `products` | No | Lists products for a country/operator |
| `prices` | No | Compares offers for a service, sorted like Smart Buy |
| `buy` | Yes | Buys a number with Manual Buy or Smart Buy |
| `profile` | Yes | Shows account id, balance, rating and active orders |
| `orders` | Yes | Lists account order history |
| `order` | Yes | Checks, waits for SMS, finishes, cancels or bans one order |
| `reuse` | Yes | Re-purchases a previously used phone number |
| `max-prices` | Yes | Shows per-product maximum prices configured on 5sim |
| `proxy-test` | No | Tests proxy CONNECT tunnels and exit IPs |

All commands accept `--help`. `python -u fivesim.py --version` prints the version.
`python -u -m fivesim ...` is equivalent to `python -u fivesim.py ...`.

### Authentication options (all logged-in commands)

| Option | `.env` variable | Notes |
|---|---|---|
| `--api-key KEY` | `FIVESIM_API_KEY` | Recommended. Sends `Authorization: Bearer KEY`. Skips Turnstile. |
| `--account email:password` | — | Uses the cached session first, then web login + Turnstile. |
| `--email` / `--password` | — | Same as `--account`, split into two options. |
| `--no-cache` | `FIVESIM_USE_CACHE` | Ignore cached web sessions and log in again. |
| `--token-cache PATH` | `FIVESIM_TOKEN_CACHE` | Where web session tokens are stored. |

If `FIVESIM_API_KEY` is set, it is used automatically. Otherwise provide
`--account` or `--email`/`--password`.

---

## Commands in detail

### `countries` — browse country ids

```powershell
python -u fivesim.py countries
python -u fivesim.py countries --search japan
python -u fivesim.py countries --search japan --json
```

Options: `--search TEXT`, `--limit N`, `--json`, `--proxy URL`, `--timeout SECONDS`.

### `products` — browse services for a country/operator

```powershell
python -u fivesim.py products --country indonesia --operator any --limit 20
python -u fivesim.py products --country any --operator any --category hosting
python -u fivesim.py products --country any --operator any --search google --json
```

Options: `--country ID` (default `any`), `--operator ID` (default `any`),
`--category activation|hosting`, `--search TEXT`, `--min-qty N` (default `1`),
`--sort name|price|qty`, `--limit N`, `--json`, `--proxy`, `--timeout`.

### `prices` — compare offers before buying

```powershell
# Best offers for google across all countries
python -u fivesim.py prices google --limit 10

# Only Indonesia, only offers with at least 50% delivery rate and price <= 0.15
python -u fivesim.py prices google --country indonesia --min-rate 50 --max-price 0.15

# Machine-readable output
python -u fivesim.py prices google --json
```

Options: `SERVICE` (or `--service`/`--product`), `--country ID`, `--operator ID`,
`--min-rate PERCENT`, `--max-price PRICE`, `--limit N` (default `20`), `--json`,
`--proxy`, `--timeout`.

The sort order is the same as Smart Buy:
`highest delivery rate` descending → `price` ascending → `available count` descending.
Offers with `count == 0` are skipped.

### `check` — check a list of accounts

```powershell
# Uses FIVESIM_ACCOUNTS_FILE from .env
python -u fivesim.py check

# Explicit file, 2 workers, only first 5 valid accounts
python -u fivesim.py check accounts.txt --threads 2 --limit 5

# With an API key (no Turnstile; checks the account that owns the key)
python -u fivesim.py check --api-key your-key
```

| Option | Default / `.env` | Meaning |
|---|---|---|
| `credentials_file` | `FIVESIM_ACCOUNTS_FILE` | Text file with one `email:password` per line, or a JSON accounts file |
| `--threads` | `FIVESIM_THREADS` (2 in `.env.example`; CLI default 1) | Parallel checks (1–10) |
| `--proxy` | `FIVESIM_PROXY` | Single proxy URL |
| `--proxy-file` | `FIVESIM_PROXY_FILE` | One proxy URL per line |
| `--output` | `FIVESIM_CHECK_OUTPUT` (auto `live-<input>`) | Output file; empty = auto next to the input |
| `--api-key` | `FIVESIM_API_KEY` | Use API key auth for every account |
| `--cfsolve-path` | `FIVESIM_CFSOLVE_PATH` (`bin/cf-solve.exe`) | cfsolve binary |
| `--turnstile-wait` | `FIVESIM_TURNSTILE_WAIT` (40) | `--wait` seconds for cfsolve |
| `--cfsolve-timeout` | `FIVESIM_CFSOLVE_TIMEOUT` (120) | Hard timeout for one cfsolve run |
| `--timeout` | `FIVESIM_HTTP_TIMEOUT` (30) | HTTP timeout in seconds |
| `--delay` | `FIVESIM_DELAY` (3) | Jittered delay between accounts per thread |
| `--rate-limit-wait` | `FIVESIM_RATE_LIMIT_WAIT` (60) | Base backoff on HTTP 429 |
| `--max-retries` | `FIVESIM_MAX_RETRIES` (2) | Retries per account after rate limit |
| `--token-cache` | `FIVESIM_TOKEN_CACHE` | Session cache JSON |
| `--no-cache` | — | Ignore cached sessions and always log in |
| `--limit` | `FIVESIM_LIMIT` | Check only the first N valid accounts |
| `--cache-only` | `FIVESIM_CACHE_ONLY` (false) | Only check accounts with a cached session |

**Input formats**

- Text: one `email:password` per line.
- JSON: `{"accounts": [...]}` or a list of objects with `email`/`username` and
  `password`/`pass`.
- Python API: `"email:password"` strings, `(email, password)` tuples, or
  `{"email": ..., "password": ...}` dicts.

Blank lines, lines without a colon, invalid email shapes and duplicates
(case-insensitive email + password) are skipped with a log line.

**Output**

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

Failed accounts are logged with a status and reason:

```
[-] [1/2] bad@example.com : FAILED (invalid_credentials) in 5.7s | email or password wrong
[+] [2/2] user@example.com : WORKING (balance=0.0032, rating=95.894, orders=0, source=login) in 6.7s
```

Result `status` values: `working`, `invalid_credentials`, `rate_limited`,
`turnstile_failed`, `profile_failed`, `login_failed`, `invalid_api_key`, `error`.

Notes on profile fields:
- `Default Country` and `Default Operator` are whatever 5sim stores on the account.
  Most accounts return empty strings, so the checker prints `-` when blank.
- `Last Order` / `Last Top Orders` are included when 5sim returns them.

### `profile` — show one account

```powershell
python -u fivesim.py profile --account 'user@example.com:password'
python -u fivesim.py profile --api-key your-key --json
```

Shows id, email, balance, frozen balance, rating, active orders, 2FA flag and default
country/operator.

### `buy` — buy a number

Two modes:

- **Manual Buy** (`--mode manual`, default): buy the exact
  `category/country/operator/service` you ask for. `--country` and `--operator`
  default to `any`.
- **Smart Buy** (`--mode smart`): fetch live prices for the service, sort offers by
  delivery rate, then price, then stock; skip `count == 0`, offers above your balance
  and offers above `--max-price`; try the best offer first and fall back to the next
  on `"no free phones"`.

```powershell
# Smart Buy, dry run
python -u fivesim.py buy --api-key your-key --service google --mode smart --dry-run

# Smart Buy, real purchase, wait for SMS
python -u fivesim.py buy --api-key your-key --service google --mode smart --wait-sms 120

# Smart Buy with filters
python -u fivesim.py buy --api-key your-key --service google --mode smart `
  --country philippines --operator virtual66 --max-price 0.08

# Manual Buy
python -u fivesim.py buy --api-key your-key --service google `
  --mode manual --country philippines --operator virtual66

# Manual Buy with defaults country=any operator=any
python -u fivesim.py buy --api-key your-key --service google --mode manual

# Hosting number (manual only; Smart Buy is for activation products)
python -u fivesim.py buy --api-key your-key --service 1day `
  --mode manual --category hosting --country any --operator any
```

Options: `--service`/`--product` (required), `--category activation|hosting`
(default `activation`), `--mode manual|smart`, `--country`, `--operator`,
`--max-price`, `--forwarding`, `--voice`, `--reuse`, `--number`, `--ref`,
`--dry-run`, `--wait-sms N`, `--poll-interval SECONDS`, plus all
[authentication options](#authentication-options-all-logged-in-commands).

`--forwarding`, `--voice`, `--reuse` and `--number` only apply to activation
orders. Smart Buy only supports activation products.

**Example order response**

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

When an SMS arrives, `sms` is a list of
`{"created_at", "date", "sender", "text", "code"}` objects.
5sim has no push notification for SMS: poll `check_order` / `--wait-sms` before the
order expires. If an order times out, 5sim refunds the price and clears it from active
orders.

### `orders` — order history

```powershell
python -u fivesim.py orders --api-key your-key --limit 10
python -u fivesim.py orders --api-key your-key --category hosting --status FINISHED
python -u fivesim.py orders --api-key your-key --service google --json
```

Options: `--category activation|hosting` (default `activation`), `--limit N`
(default `10`), `--offset N`, `--order FIELD`, `--reverse`, `--status STATUS`,
`--service SERVICE`, `--json`, plus authentication options.

### `order` — inspect or act on one order

```powershell
python -u fivesim.py order --api-key your-key 1000000000
python -u fivesim.py order --api-key your-key 1000000000 --action wait --wait-timeout 120
python -u fivesim.py order --api-key your-key 1000000000 --action finish
python -u fivesim.py order --api-key your-key 1000000000 --action cancel
python -u fivesim.py order --api-key your-key 1000000000 --action ban
```

`--action` is `check` (default), `wait`, `finish`, `cancel` or `ban`.
`--action wait` stops when an SMS arrives, when the order reaches a terminal status
(`TIMEOUT`, `CANCELED`, `FINISHED`, `BANNED`), or when `--wait-timeout` expires
(default 120s, env `FIVESIM_WAIT_SMS_TIMEOUT`). Poll interval defaults to 3s
(`--poll-interval`, env `FIVESIM_SMS_POLL_INTERVAL`).

### `reuse` — re-purchase a previously used number

```powershell
python -u fivesim.py reuse --api-key your-key --service google --phone +10000000000
```

Uses `GET /v1/user/reuse/{product}/{number}`.

### `max-prices` — configured per-product maximum prices

```powershell
python -u fivesim.py max-prices --api-key your-key
python -u fivesim.py max-prices --api-key your-key --json
```

Uses `GET /v1/user/max-prices`.

### `proxy-test` — verify proxies

```powershell
python -u fivesim.py proxy-test proxies.txt
python -u fivesim.py proxy-test proxies.txt --threads 10 --timeout 20
```

Opens a real CONNECT tunnel through each proxy, reads the exit IP from
`https://api.ipify.org` by default, and prints working proxies, exit IPs, and how many
unique exit IPs were seen.

---

## Configuration (`.env`)

`.env` is searched in this order: `FIVESIM_ENV` environment variable → `.env` in the
current directory → `.env` in the project root. Real environment variables override
`.env` values.

| Variable | Default | Used by |
|---|---|---|
| `FIVESIM_API_KEY` | empty | API-key authentication for all logged-in commands |
| `FIVESIM_ACCOUNTS_FILE` | `accounts.txt` (see `.env.example`) | `check` when no positional argument |
| `FIVESIM_THREADS` | `2` | `check --threads` |
| `FIVESIM_DELAY` | `3` | Jittered delay between accounts per thread |
| `FIVESIM_CHECK_OUTPUT` | empty (auto `live-<input>`) | `check --output` |
| `FIVESIM_PROXY` | empty | `--proxy` default |
| `FIVESIM_PROXY_FILE` | empty | `check --proxy-file` |
| `FIVESIM_HTTP_TIMEOUT` | `30` | HTTP request timeout (seconds) |
| `FIVESIM_CFSOLVE_PATH` | `bin/cf-solve.exe` | cfsolve binary |
| `FIVESIM_TURNSTILE_WAIT` | `40` | cfsolve `--wait` seconds |
| `FIVESIM_CFSOLVE_TIMEOUT` | `120` | cfsolve hard timeout |
| `FIVESIM_RATE_LIMIT_WAIT` | `60` | Base backoff on HTTP 429 |
| `FIVESIM_MAX_RETRIES` | `2` | Retries per account after rate limit |
| `FIVESIM_TOKEN_CACHE` | `%APPDATA%\fivesim-checker\tokens.json` on Windows | Session cache |
| `FIVESIM_USE_CACHE` | `true` | Try cached session before login |
| `FIVESIM_LIMIT` | empty | Check only the first N valid accounts |
| `FIVESIM_CACHE_ONLY` | `false` | Only check accounts with a cached session |
| `FIVESIM_BUY_CATEGORY` | `activation` | Default `buy --category` |
| `FIVESIM_SMS_POLL_INTERVAL` | `3` | Seconds between SMS polls |
| `FIVESIM_WAIT_SMS_TIMEOUT` | `120` | Default `order --action wait` timeout |
| `FIVESIM_PROXY_TEST_THREADS` | `5` | Threads for `proxy-test` |

`.env` is ignored by git. Never commit real accounts, API keys or tokens.

---

## Session cache and rate limits

**Session cache:** with email/password login, a successful login saves the JWT and
cookies to the session cache (`%APPDATA%\fivesim-checker\tokens.json` on Windows by
default). The next run tries `GET /v1/user/profile` with that session first; if it
still works, Turnstile is skipped. Invalid entries are dropped automatically on
`401`. API-key mode does not use the session cache.

**Rate limits:** 5sim answers throttled requests with `HTTP 429` and body
`rate limit`. The checker uses a shared gate across threads: it backs off
`rateLimitWait × 2^(streak-1)` seconds (capped at 600s), retries the account up to
`--max-retries` times, and `--delay` spaces accounts out.

---

## Turnstile / cfsolve

`bin/cf-solve.exe` is the Rust `cf-solve` binary from
[fellio/cfsolve](https://github.com/fellio/cfsolve) (MIT). It executes the real
Turnstile challenge script in a V8 sandbox and prints JSON. For email/password login
the checker runs:

```
bin/cf-solve.exe https://5sim.net/login --turnstile --sitekey 0x4AAAAAAB2n7utOIss3aSAm --wait 40 --json
```

- Override the binary path with `FIVESIM_CFSOLVE_PATH` or `--cfsolve-path`.
- The Turnstile token is passed as `CaptchaCf` to the login endpoint.
- **API-key mode does not use cfsolve or Turnstile at all.**
- The included binary is a Windows executable. On Linux/macOS, build cfsolve from
  source and point `FIVESIM_CFSOLVE_PATH` at the resulting binary.

---

## Python library

```python
from fivesim import check_account, check_accounts

# Check one account
result = check_account("user@example.com", "password")
print(result["ok"], result["status"], result.get("balance"))

# Check with an API key (no Turnstile)
result = check_account("", "", api_key="your-key")

# Check a file (or list of accounts)
results = check_accounts(
    "accounts.txt",
    threads=2,
    output_file=False,          # False = no file written
)
for r in results:
    print(r["email"], r["ok"], r["status"], r.get("balance"))
```

Low-level client with an API key:

```python
from fivesim import FiveSimClient

client = FiveSimClient(api_key="your-key")
profile = client.profile()                     # /v1/user/profile
print(profile["balance"], profile["rating"])

# Public catalog (no key needed)
client = FiveSimClient()
countries = client.guest_countries()
prices = client.guest_prices(product="google", country="indonesia")
products = client.guest_products("indonesia", "any")

# Buy and manage an order
client = FiveSimClient(api_key="your-key")
order = client.buy_number("activation", "google",
                            country="indonesia", operator="virtual66")
current = client.check_order(order["id"])
client.finish_order(order["id"])
client.cancel_order(order["id"])
client.ban_order(order["id"])
client.reuse_number("google", order["phone"])
```

Web-session login (email/password) is still available:

```python
client = FiveSimClient()
client.csrf()
client.login("user@example.com", "password")   # Turnstile via cfsolve + CSRF
profile = client.profile()                     # /v1/user/profile
```

See [docs/LIBRARY.md](docs/LIBRARY.md) for the full API reference.

---

## Feature coverage at a glance

- **Catalog:** `countries`, `products`, `prices`, plus client
  `guest_countries()`, `guest_products()`, `guest_prices(product=None, country=None)`.
- **Activation:** Manual Buy, Smart Buy, forwarding, voice, reuse, number, ref,
  max price, dry run, SMS wait.
- **Hosting:** Manual Buy via `--category hosting` (`buy_number` / `buy_hosting`).
- **Order lifecycle:** `check_order`, `finish_order`, `cancel_order`, `ban_order`,
  `orders`, `reuse_number`, `max_prices`, plus CLI commands for each.
- **Account:** profile, balance, rating, active orders, 2FA flag, default
  country/operator, order history.
- **Auth:** 5sim API key or email/password with Turnstile (session cache).

For the detailed comparison of 5sim's features vs this project — what was missing and
what was added in version 1.1.0 — see
[docs/FEATURE_ANALYSIS.md](docs/FEATURE_ANALYSIS.md).

---

## Troubleshooting

| Problem | What to do |
|---|---|
| `cf-solve executable not found` | Set `FIVESIM_CFSOLVE_PATH` or keep `bin/cf-solve.exe` in the project. Or use `--api-key`. |
| `cf-solve failed (exit=...)` | Turnstile did not return a token. Retry, increase `--turnstile-wait`/`--cfsolve-timeout`, or use an API key. |
| `email or password wrong` | Check the account. This is 5sim's `403` response. |
| `invalid_api_key` | Check the API key (get a "5sim protocol" key from Profile → Get API key). |
| `rate limit` / `rate_limited` | Wait for the backoff; lower `--threads`, increase `--delay` or `--rate-limit-wait`. |
| `No affordable offer found` | Raise `--max-price`, lower filters, or check `prices <service>` and your balance. |
| `purchase failed: ... no free phones` | Try another country/operator or `--mode smart` to fall back automatically. |
| `Smart Buy supports activation products only` | Use `--mode manual --category hosting` for hosting products. |
| Output file is not written | Check `--output` / `FIVESIM_CHECK_OUTPUT` permissions and that at least one account is `working`. |

---

## Project layout

```
fivesim.py                 unified CLI shim
fivesim/
  __init__.py             public API (__version__ = "1.1.0")
  __main__.py             python -m fivesim
  cli.py                   subcommand dispatcher
  checker.py              FiveSimChecker, check_account, check_accounts
  buyer.py                Manual Buy, Smart Buy, login_with_cache
  client.py               FiveSimClient: auth, catalog, orders, purchases
  catalog.py              countries / products / prices commands
  orders.py               orders / order / reuse commands
  account.py              profile / max-prices commands
  order_utils.py          order printing and SMS polling
  auth_cli.py             shared authentication CLI arguments
  turnstile.py            cfsolve wrapper
  constants.py            endpoints, Turnstile sitekey, version
  errors.py               exception types
  env.py                   .env loader
  log_utils.py            timestamped thread-tagged logging
  proxy_utils.py          proxy URL normalization and labels
  proxy_test.py           proxy CONNECT / exit-IP probing
bin/cf-solve.exe          cfsolve Turnstile solver binary (Windows)
tests/test_fivesim.py     unit tests
.env.example               example configuration
docs/FEATURE_ANALYSIS.md   5sim feature comparison and gap analysis
docs/LIBRARY.md            Python library reference
pyproject.toml            package metadata
requirements.txt          dependencies
```

---

## Responsible use

Use this project only with accounts you own or are authorized to access, and in
accordance with 5sim's terms of service and applicable laws. You are responsible for
how you use it.

## Credits

- [cfsolve](https://github.com/fellio/cfsolve) by fellio (MIT) — Turnstile solver used
  for email/password login.
