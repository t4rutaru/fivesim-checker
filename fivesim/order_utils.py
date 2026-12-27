"""Formatting and polling helpers for 5sim orders."""

import json
import time

from .errors import FiveSimError, RateLimitError
from .log_utils import log

ORDER_FIELDS = (
    'id', 'phone', 'product', 'country', 'operator', 'category', 'price',
    'status', 'expires', 'created_at', 'forwarding', 'forwarding_number',
)

TERMINAL_STATUSES = frozenset({
    'TIMEOUT', 'CANCELED', 'CANCELLED', 'FINISHED', 'BANNED', 'ERROR',
})


def print_order(order):
    """Log an order or a plain-text 5sim response."""
    if not isinstance(order, dict):
        log(f"RESPONSE (text): {order}")
        return
    log("ORDER:")
    for key in ORDER_FIELDS:
        if key in order:
            log(f"  {key}: {order.get(key)}")
    if order.get('sms'):
        log(f"  sms: {json.dumps(order.get('sms'), ensure_ascii=False)}")
    log("RAW RESPONSE: " + json.dumps(order, ensure_ascii=False))


def wait_for_order(client, order_id, timeout=60, interval=3.0,
                    on_update=None):
    """Poll an order until an SMS arrives, the order is terminal, or timeout.

    Returns the latest order dict/string. Rate limits trigger a 10s pause;
    other API errors are logged and stop the wait.
    """
    timeout = max(0, float(timeout or 0))
    interval = max(0.5, float(interval or 3))
    deadline = time.time() + timeout
    current = None
    last_signature = None
    try:
        current = client.check_order(order_id)
    except RateLimitError as e:
        log(f"  [GATE] rate limited while checking order: {e}")
        current = None
    except FiveSimError as e:
        log(f"  [!] check_order failed: {e}")
        return None

    def signature(value):
        if not isinstance(value, dict):
            return value
        return (value.get('status'), len(value.get('sms') or []))

    if isinstance(current, dict):
        last_signature = signature(current)
        if on_update:
            on_update(current)

    while time.time() < deadline:
        if isinstance(current, dict):
            if current.get('sms'):
                break
            if str(current.get('status') or '').upper() in TERMINAL_STATUSES:
                break
        time.sleep(interval)
        try:
            current = client.check_order(order_id)
        except RateLimitError as e:
            log(f"  [GATE] rate limited while checking order: {e}")
            time.sleep(10)
            continue
        except FiveSimError as e:
            log(f"  [!] check_order failed: {e}")
            break
        if not isinstance(current, dict):
            break
        sig = signature(current)
        if sig != last_signature:
            last_signature = sig
            if on_update:
                on_update(current)
    return current
