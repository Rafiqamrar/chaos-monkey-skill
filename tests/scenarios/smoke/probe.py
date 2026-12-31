import os
import sys

sys.path.insert(0, os.environ["SCENARIOS"])
from shop import main, sql  # noqa: E402


def check(shop):
    sql("INSERT INTO events VALUES (1, 'Concert', 3)")
    book = lambda n: shop.call("/events/1/bookings", {"email": "ada@example.com", "quantity": n})[0]
    results = [book(2), book(4), book(0), shop.call("/events/1")[1],
               shop.call("/bookings?email=ada@example.com")[1],
               shop.call("/events/1/bookings.csv")[1], shop.call("/events/99/bookings.csv")[0]]
    print(results, flush=True)
    return results[:3] == [201, 409, 400] and '"remaining":1' in results[3] \
        and '"quantity":2' in results[4] and results[5].endswith("1,ada@example.com,2\n") and results[6] == 404


main(check)
