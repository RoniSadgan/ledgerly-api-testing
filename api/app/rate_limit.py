"""Login rate limit: at most 5 login attempts per minute for one email.

Every attempt counts, the successful ones too. An attempt that is refused (429) is not
counted, so a client that keeps trying is let in again one minute after its first counted
attempt.

The attempt times are kept in memory, in the API process. This works because the API runs
as one process. They are lost when the API restarts.
"""

import math
import threading
import time

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 60

# email -> the times of its attempts in the last minute (from time.monotonic()).
_attempts = {}

# The API answers requests in several threads at once. The lock lets only one thread at a
# time read and change _attempts, so 20 attempts sent at the same moment cannot all see
# "fewer than 5 so far" and all go ahead.
_lock = threading.Lock()


def count_login_attempt(email, now=None):
    """Count one login attempt for this email.

    Returns 0 if the attempt may go ahead. If the email already has 5 attempts in the last
    minute, the attempt is not counted, and the return value is the number of seconds until
    the oldest of them is a minute old (for the Retry-After header).

    now: the current time. Leave it out; the unit tests pass it, so they do not have to wait.
    """
    if now is None:
        now = time.monotonic()
    with _lock:
        # Keep only the attempts from the last minute.
        recent = [moment for moment in _attempts.get(email, []) if moment > now - WINDOW_SECONDS]
        if len(recent) >= MAX_ATTEMPTS:
            _attempts[email] = recent
            # Rounded up, so a client that waits this long is always let in.
            return math.ceil(recent[0] + WINDOW_SECONDS - now)
        recent.append(now)
        _attempts[email] = recent
        return 0
