from datetime import date

from src.models import Query
from src.queries import (overdue_query_deduction, should_withhold_payment,
                         unresolved_count)


def test_query_deduction():
    query = Query("Q-1", "SITE-A", date(2026, 1, 1))
    assert overdue_query_deduction([query], date(2026, 1, 17)) == 500
    assert unresolved_count([query]) == 1


def test_payment_hold_threshold():
    queries = [Query("Q-" + str(i), "SITE-A", date(2026, 1, 1))
               for i in range(20)]
    assert should_withhold_payment(queries) is True
    for query in queries[:11]:
        query.status = "RESOLVED"
    assert should_withhold_payment(queries) is False
    for query in queries[11:]:
        query.status = "RESOLVED"
    assert should_withhold_payment(queries) is False
