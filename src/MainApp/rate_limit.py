"""Online quota refusals (HTTP 429): wait instead of retrying every few seconds.

A free model (OpenRouter :free…) counts every retry in its small daily quota, so a 429 waits the
server's Retry-After, otherwise 60 s doubling per attempt, 15 min at most. Other errors keep their
usual retry settings.
"""
CAP_SECONDS = 900
FIRST_SECONDS = 60


def response_of(error):
    """HTTP response carried by a requests / urllib error, or None."""
    response = getattr(error, 'response', None)
    if response is not None:
        return response
    return error if getattr(error, 'code', None) is not None else None


def is_rate_limited(error):
    response = response_of(error)
    code = getattr(response, 'status_code', None) or getattr(response, 'code', None)
    return code == 429 or '429' in str(error)[:40]


def wait_seconds(error, attempt=0):
    """Seconds to wait after a 429: Retry-After when given, else 60 s × 2^attempt, capped at 15 min."""
    response = response_of(error)
    headers = getattr(response, 'headers', None) or {}
    try:
        asked = float(headers.get('Retry-After') or headers.get('retry-after') or 0)
    except (TypeError, ValueError):
        asked = 0
    if asked > 0:
        return min(CAP_SECONDS, max(1.0, asked))
    return min(CAP_SECONDS, FIRST_SECONDS * 2 ** max(0, min(attempt, 10)))
