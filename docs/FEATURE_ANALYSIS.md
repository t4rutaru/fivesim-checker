# 5sim feature analysis and project coverage

This document compares the public 5sim.net API and platform capabilities with what
`fivesim-checker` provides, lists the gaps found, and explains what was added in
version 1.1.0.

Sources checked on 2026-12-27:

- 5sim public guidance: <https://5sim.net/llms.txt> and
  <https://5sim.net/llms-full.txt>
- 5sim API documentation: <https://5sim.net/docs>
- Live public endpoints (`/v1/guest/countries`, `/v1/guest/products/...`,
  `/v1/guest/prices?...`) exercised from this project
- The project's own code, tests and README

---

## 1. How 5sim works (summary)

5sim sells temporary virtual phone numbers for SMS verification.

- **Catalog** (`/v1/guest/...`, no login):
  - countries and operators (`/v1/guest/countries`)
  - products for a country/operator (`/v1/guest/products/{country}/{operator}`)
  - prices and delivery rates (`/v1/guest/prices`, optionally filtered by
    `product` and/or `country`)
- **Buying a number** (`/v1/user/buy/{category}/{country}/{operator}/{product}`):
  - category `activation` (the normal SMS-verification flow), with optional
    `forwarding`, `number`, `reuse`, `voice`, `maxPrice`, `ref`
  - category `hosting` (longer-lived number; no activation-only options)
- **Order lifecycle** (`/v1/user/...`):
  - `check/{id}` — status, phone number, SMS list (`code` is the extracted OTP)
  - `finish/{id}` — mark done
  - `cancel/{id}` — cancel and get refunded if no SMS arrived
  - `ban/{id}` — report the number as already used / non-working
  - `reuse/{product}/{number}` — buy the same number again
  - `orders?category=...` — history (`Data`, `ProductNames`, `Statuses`, `Total`)
- **Account**:
  - profile and balance (`/v1/user/profile`)
  - maximum prices per product (`/v1/user/max-prices`)
  - logout (`/v1/user/logout`)
- **Authentication**:
  - official 5sim API key (`Authorization: Bearer <key>`)
  - website login with email/password protected by Cloudflare Turnstile
- **Platform features outside the API**: registration, email verification, top-up /
  payments, withdrawal, 2FA settings, referral programme, web AI assistant,
  favourites, charts, CSV export, support tickets.

5sim's public numbers:

- 150+ countries, 1,200+ services, prices from about $0.008
- one number per order for a limited window (typically ~5–30 minutes)
- unused/timed-out orders are refunded automatically
- no push notification for SMS: clients poll `check/{id}`
- cancelling or banning too often can lower the account's adaptive rating
- documented API limits include per-IP and per-key request throttling; HTTP 429
  means rate limited

---

## 2. Coverage matrix

Legend: ✅ supported, ➕ added in 1.1.0, ⚠️ partial / with caveat,
❌ intentionally not implemented.

| Area | 5sim capability | In this project |
|---|---|---|
| Catalog | List countries + operators | ✅ `countries`, `FiveSimClient.guest_countries()` |
| Catalog | List products for country/operator | ✅ `products`, `FiveSimClient.guest_products()` |
| Catalog | Prices by product / country / both | ➕ `prices`, flexible `FiveSimClient.guest_prices(product=None, country=None)` |
| Catalog | Smart Buy ordering | ✅ ➕ shared helpers and `prices` CLI |
| Auth | API key (`Bearer`) | ➕ `--api-key`, `FIVESIM_API_KEY`, `FiveSimClient(api_key=...)` |
| Auth | Email/password + Turnstile | ✅ cfsolve + web session cache |
| Activation | Buy activation number | ✅ `buy --category activation`, `buy_activation()` |
| Activation | Smart Buy fallback | ✅ `buy --mode smart`, `smart_buy()` |
| Activation | `forwarding`, `number`, `reuse`, `voice`, `maxPrice`, `ref` | ✅ (activation only) |
| Activation | Dry run | ✅ `--dry-run` |
| Hosting | Buy hosting number | ➕ `buy --category hosting`, `buy_number()`, `buy_hosting()` |
| Order | Poll check + SMS | ✅ `--wait-sms`, ➕ `order --action wait`, `wait_for_order()` |
| Order | Finish / cancel / ban | ✅ client methods, ➕ `order --action finish/cancel/ban` |
| Order | Order history | ✅ client method, ➕ `orders` CLI |
| Order | Reuse number | ✅ client method, ➕ `reuse` CLI |
| Order | Wait stops on terminal status / SMS | ➕ `wait_for_order()` |
| Account | Profile / balance / rating / orders | ✅ `check`, ➕ `profile` |
| Account | Per-product max prices | ✅ client method, ➕ `max-prices` CLI |
| Account | Logout | ✅ client method |
| Checker | Batch email:password file check | ✅ `check` |
| Checker | JSON accounts input | ✅ |
| Checker | Dedup / validation / limits | ✅ |
| Checker | Parallel workers | ✅ `--threads` |
| Checker | Proxies | ✅ single + per-worker file |
| Checker | Session cache | ✅ (web login mode) |
| Checker | 429 shared backoff + retries | ✅ |
| Proxies | CONNECT + exit IP + unique IP summary | ✅ `proxy-test` |
| Platform | Registration / email verification | ❌ web-only, out of scope |
| Platform | Top-up / payments / withdrawal | ❌ web-only, out of scope |
| Platform | 2FA / account settings | ❌ web-only, out of scope |
| Platform | Referral programme | ❌ web-only, out of scope |
| Platform | Web AI assistant, favourites, charts, CSV | ❌ website features |
| Platform | Guest notifications | ❌ not part of the core workflow |

---

## 3. Gaps found before 1.1.0

1. **No API-key authentication.** The client only logged in with email/password and
   Turnstile. 5sim's official API key flow (`Authorization: Bearer ...`) is simpler,
   faster, does not need `cf-solve.exe`, and is the documented way to use the API.
2. **No public catalog commands or CLI.** The client could call `guest_prices()` and
   `guest_products()`, but there was no way from the CLI to discover country ids,
   service ids, operator ids, or compare offers before spending money.
   `guest_prices()` also required a product and could not query by country or without
   filters, unlike 5sim's API.
3. **Country-filtered price responses broke parsing.** When 5sim is queried with
   `?product=...&country=...`, the JSON shape is
   `{country: {product: {operator: {...}}}}` (country first), while
   `?product=...` returns `{product: {country: {operator: {...}}}}` (product first).
   `flatten_prices()` only understood product-first data, so country-filtered
   comparisons returned zero offers.
4. **No order-management CLI.** `finish`, `cancel`, `ban`, `orders` and `reuse`
   existed only as Python client methods.
5. **No hosting category in the buyer.** `buy_activation()` was hard-coded, although
   5sim's buy endpoint is generic over `activation` and `hosting`.
6. **No `profile` or `max-prices` command.** Checking an account required reading the
   full `check` output; per-product price limits had no client wrapper.
7. **SMS wait was rough.** `--wait-sms` always slept 3 seconds, did not stop on a
   terminal order status, and did not expose a reusable polling function.
8. **Documentation and ease of use.** The README was long and mixed installation,
    API discoveries, and examples; it did not clearly distinguish "what can I do
    without logging in?" from "what spends money?", and there were no tests.

---

## 4. What was added in 1.1.0

### 4.1 API-key authentication

- `FiveSimClient(api_key=...)` sends `Authorization: Bearer <key>` on authenticated
  requests and works without CSRF/Turnstile/login.
- `check`, `buy`, `profile`, `orders`, `order`, `reuse` and `max-prices` accept
  `--api-key` (or `FIVESIM_API_KEY` in `.env`).
- `check_account(..., api_key=...)` and `check_accounts(..., api_key=...)` work in API
  key mode; session cache is skipped and result `source` is `api_key`.
- An unauthorized API key produces status `invalid_api_key`.
- Email/password login remains available when no API key is provided.

### 4.2 Public catalog browsing

- New CLI commands, no login and no balance spent:
  - `countries [--search ...] [--limit N] [--json]`
  - `products [--country ...] [--operator ...] [--category ...] [--search ...]
    [--min-qty N] [--sort name|price|qty] [--limit N] [--json]`
  - `prices SERVICE [--country ...] [--operator ...] [--min-rate PCT]
    [--max-price PRICE] [--limit N] [--json]`
- `FiveSimClient.guest_prices(product=None, country=None)` now matches 5sim's optional
  filters, and `FiveSimClient.guest_countries()` was added.
- `flatten_prices()` normalizes both product-first and country-first responses.

### 4.3 Buying improvements

- `FiveSimClient.buy_number(category, ...)` supports `activation` and `hosting`;
  `buy_activation()` and `buy_hosting()` are convenience wrappers.
- `buy --category activation|hosting`; Smart Buy clearly rejects `hosting` and points
  to manual mode.
- Activation-only flags are rejected for hosting instead of being silently ignored.
- `--poll-interval` controls the SMS poll interval in `buy --wait-sms`.

### 4.4 Order-management CLI

- `profile` — show id, email, balance, frozen balance, rating, active orders, 2FA
  flag, default country/operator.
- `orders` — order history with category, pagination, status/service filters and
  `--json`.
- `order` — `check`, `wait`, `finish`, `cancel`, `ban` for one order id.
- `reuse` — re-purchase a previous number.
- `max-prices` — show configured per-product maximum prices.
- `wait_for_order()` stops on SMS, terminal status or timeout and handles rate limits.

### 4.5 Reliability and tests

- Added `tests/test_fivesim.py` with offline unit tests (mocked HTTP, no credentials,
  no network) covering:
  - API-key `Authorization` header and no cookie usage
  - activation and hosting buy paths and query parameters
  - optional guest price filters and countries endpoint
  - invalid API key status
  - API-key login bypassing cache
  - countries/products normalisation and filtering
  - country-first price flattening
  - Smart Buy sorting / rate filtering
  - SMS wait stopping on SMS or terminal status

Run them with:

```powershell
python -m unittest discover -s tests -v
```

### 4.6 Easier-to-use documentation

`README.md` was reorganised around a quick-start path:

1. Install
2. Configure (or use an API key)
3. Browse without logging in
4. Check accounts
5. Buy (dry run first)
6. Manage the order

It now includes a command overview table, a shared authentication table, per-command
option summaries, configuration reference, troubleshooting table and a feature
coverage summary. All examples use placeholder values.

---

## 5. Remaining limitations (intentional)

- **Website-only actions** are not automated: registration, email verification,
  top-ups/payments, withdrawals, 2FA settings, referral management, support tickets.
  These are not part of checking accounts or buying numbers and may involve payments
  or security settings.
- **Smart Buy is activation-only.** 5sim's guest price catalog describes activation
  offers; hosting must be bought with an explicit country/operator/service via
  `--mode manual --category hosting`.
- **SMS delivery is polled, not pushed.** 5sim has no webhook/push for SMS; use
  `--wait-sms`, `order --action wait`, or `wait_for_order()`.
- **Call verification / voice bot** is bought as a normal product using 5sim's
  documented products (for example the dropped-call product or USA/virtual28 voice
  bot); the project exposes the generic `--forwarding`/`--voice` flags and any
  product id, but does not parse calls specially.
- **The bundled cfsolve binary is Windows-only.** API-key mode does not need it; on
  other platforms build cfsolve and set `FIVESIM_CFSOLVE_PATH`.
- **`bin/cf-solve.exe` is large (~59 MB).** GitHub recommends repositories keep files
  under 50 MB; the push succeeds but a GitHub Release asset is a good option if that
  warning matters to you.
- **Live API-key purchase and live SMS delivery were not exercised in this
  environment** (no API key/paid order was used). Public catalog commands were tested
  live, and all authenticated behavior is covered by mocked unit tests.
