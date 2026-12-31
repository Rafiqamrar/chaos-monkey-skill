import os
import statistics
import sys

sys.path.insert(0, os.environ["SCENARIOS"])
from shop import main, sql  # noqa: E402


def check(shop):
    sql("INSERT INTO events VALUES (1, 'Concert', 100)")
    sql("INSERT INTO bookings (event_id, email, quantity) "
        "SELECT 1, 'user' || n || '@example.com', 1 FROM generate_series(1, 500000) n")
    sql("ANALYZE bookings")
    shop.call("/bookings?email=warmup@example.com")
    replies = [shop.call(f"/bookings?email=user{n}@example.com") for n in range(1000, 1009)]
    if any(status != 200 or "user" not in body for status, body, _ in replies):
        raise RuntimeError("the search does not return the booking")
    median = statistics.median(seconds for _, _, seconds in replies)
    print(f"GET /bookings?email=: median {median * 1000:.1f} ms on 500,000 bookings", flush=True)
    return median < 0.030


main(check)
