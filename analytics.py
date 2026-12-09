import calendar
import random
from collections import Counter, defaultdict
from datetime import date

import pandas as pd


SERVICES = (
    ("Cuci", 7_000),
    ("Cuci Setrika", 10_000),
    ("Cuci Setrika Kilat", 15_000),
)
WEEKDAYS_ID = (
    "Senin",
    "Selasa",
    "Rabu",
    "Kamis",
    "Jumat",
    "Sabtu",
    "Minggu",
)


def previous_months(count, today=None):
    today = today or date.today()
    year, month = today.year, today.month
    result = []
    for _ in range(count):
        result.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    return list(reversed(result))


def build_monthly_analytics(months, orders, costs, targets):
    revenue = defaultdict(int)
    order_counts = Counter()
    for order in orders:
        month = str(order["month"])[:7]
        if month not in months:
            continue
        if not order["cancelled"]:
            order_counts[month] += 1
        if order["paid"] and not order["cancelled"]:
            revenue[month] += int(order["total"])

    cost_totals = defaultdict(int)
    months_with_costs = set()
    for cost in costs:
        month = str(cost["period"])[:7]
        if month in months:
            cost_totals[month] += int(cost["amount"])
            months_with_costs.add(month)

    target_lookup = {
        str(target["period"])[:7]: target for target in targets
    }
    rows = []
    for month in months:
        target = target_lookup.get(month)
        actual_revenue = revenue[month]
        costs_entered = month in months_with_costs
        rows.append(
            {
                "Bulan": month,
                "Jumlah pesanan": order_counts[month],
                "Omzet lunas": actual_revenue,
                "Biaya tercatat": cost_totals[month] if costs_entered else None,
                "Laba setelah biaya tercatat": (
                    actual_revenue - cost_totals[month]
                    if costs_entered
                    else None
                ),
                "Target omzet": (
                    int(target["revenue_target"]) if target else None
                ),
                "Target laba": (
                    int(target["profit_target"]) if target else None
                ),
            }
        )
    return pd.DataFrame(rows)


def rank_services(orders, limit=5):
    counts = Counter()
    revenues = defaultdict(int)
    for order in orders:
        if order.get("cancelled"):
            continue
        service = order["service"]
        counts[service] += 1
        if order.get("paid"):
            revenues[service] += int(order["total"])
    ranked = sorted(
        counts,
        key=lambda service: (-counts[service], service.casefold()),
    )[:limit]
    return [
        {
            "Layanan": service,
            "Jumlah pesanan": counts[service],
            "Omzet lunas": revenues[service],
        }
        for service in ranked
    ]


def customer_and_workload_insights(orders):
    customer_orders = Counter(
        order["customer_id"]
        for order in orders
        if not order.get("cancelled") and order.get("customer_id") is not None
    )
    total_customers = len(customer_orders)
    returning_customers = sum(
        count > 1 for count in customer_orders.values()
    )
    weekdays = Counter(
        int(order["weekday"])
        for order in orders
        if not order.get("cancelled") and order.get("weekday") is not None
    )
    busiest_day = (
        WEEKDAYS_ID[min(weekdays, key=lambda day: (-weekdays[day], day))]
        if weekdays
        else None
    )
    return {
        "unique_customers": total_customers,
        "returning_customers": returning_customers,
        "repeat_rate": (
            returning_customers / total_customers if total_customers else 0
        ),
        "busiest_weekday": busiest_day,
        "busiest_weekday_orders": weekdays.get(
            min(weekdays, key=lambda day: (-weekdays[day], day)), 0
        )
        if weekdays
        else 0,
    }


def make_demo_data(today=None):
    today = today or date.today()
    rng = random.Random(20261209)
    orders = []
    costs = []
    targets = []
    service_mix = (
        ("Cuci", 45),
        ("Cuci Setrika", 40),
        ("Cuci Setrika Kilat", 15),
    )
    for month_index, month in enumerate(previous_months(12, today)):
        year, month_number = map(int, month.split("-"))
        days_in_month = calendar.monthrange(year, month_number)[1]
        seasonal_factor = 1 + month_index * 0.018
        monthly_order_count = 45 + month_index * 2
        for order_index in range(monthly_order_count):
            service = rng.choices(
                [item[0] for item in service_mix],
                weights=[item[1] for item in service_mix],
                k=1,
            )[0]
            rate = dict(SERVICES)[service]
            weight = rng.choice((1, 1.5, 2, 2.5, 3, 4))
            delivered = rng.random() < 0.28
            delivery_fee = (
                rng.randint(1, 7) * 7_000 if delivered else 0
            )
            total = round(rate * weight) + delivery_fee
            paid = rng.random() < 0.84
            cancelled = rng.random() < 0.025
            day = rng.randint(1, days_in_month)
            orders.append(
                {
                    "month": month,
                    "order_id": f"{month}-{order_index}",
                    "total": total,
                    "service_revenue": round(rate * weight),
                    "paid": paid,
                    "cancelled": cancelled,
                    "service": service,
                    "customer_id": f"demo-customer-{rng.randint(1, 46):02d}",
                    "weekday": date(year, month_number, day).weekday(),
                }
            )

        costs.extend(
            [
                {
                    "period": month,
                    "amount": int(185_000 * seasonal_factor),
                    "category": "Bahan pencuci",
                },
                {
                    "period": month,
                    "amount": int(265_000 * seasonal_factor),
                    "category": "Listrik dan air",
                },
                {
                    "period": month,
                    "amount": int(425_000 * seasonal_factor),
                    "category": "Tenaga kerja",
                },
                {
                    "period": month,
                    "amount": int(95_000 * seasonal_factor),
                    "category": "Operasional lain",
                },
            ]
        )
        month_revenue = sum(
            order["total"]
            for order in orders
            if order["month"] == month and order["paid"] and not order["cancelled"]
        )
        targets.append(
            {
                "period": month,
                "revenue_target": int(month_revenue * 0.92),
                "profit_target": max(
                    0, int((month_revenue - sum(
                        cost["amount"]
                        for cost in costs
                        if cost["period"] == month
                    )) * 0.9)
                ),
            }
        )
    return orders, costs, targets
