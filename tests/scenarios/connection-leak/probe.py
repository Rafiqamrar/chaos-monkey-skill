import os
import sys

sys.path.insert(0, os.environ["SCENARIOS"])
from shop import main, sql  # noqa: E402


def check(shop):
    sql("INSERT INTO events VALUES (1, 'Concert', 100)")
    for _ in range(12):  # more than the pool size
        shop.call("/events/1/bookings.csv")
    status, _, seconds = shop.call("/events/1")
    print(f"GET /events/1 after the exports: {status} in {seconds:.2f} s", flush=True)
    return status == 200


main(check)
