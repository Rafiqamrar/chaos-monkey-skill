import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.environ["SCENARIOS"])
from shop import main, sql  # noqa: E402


def check(shop):
    sold = []
    for event in range(1, 11):
        sql(f"INSERT INTO events VALUES ({event}, 'Concert', 5)")
        with ThreadPoolExecutor(20) as pool:
            list(pool.map(lambda _: shop.call(
                f"/events/{event}/bookings", {"email": "a@example.com", "quantity": 1}), range(20)))
        sold.append(int(sql(f"SELECT coalesce(sum(quantity), 0) FROM bookings WHERE event_id = {event}")))
    print(f"event 1-10: 5 tickets each, sold {sold}", flush=True)
    return all(count == 5 for count in sold)


main(check)
