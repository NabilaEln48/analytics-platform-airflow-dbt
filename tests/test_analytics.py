"""Analytics endpoints over the built marts (seed numbers are known)."""


def test_overview(seeded_client):
    body = seeded_client.get("/analytics/overview").json()
    assert body["built"] is True
    assert body["total_revenue_cents"] == 35500
    assert body["revenue_orders"] == 5
    assert body["customers"] == 6
    assert body["avg_order_value_cents"] == 7100


def test_overview_before_any_run(client):
    body = client.get("/analytics/overview").json()
    assert body["built"] is False
    assert body["total_revenue_cents"] == 0


def test_revenue_by_month(seeded_client):
    periods = seeded_client.get("/analytics/revenue?granularity=month").json()["periods"]
    assert [(p["period"], p["revenue_cents"]) for p in periods] == [
        ("2026-01", 18000), ("2026-02", 5000), ("2026-03", 12500),
    ]


def test_revenue_by_day(seeded_client):
    periods = seeded_client.get("/analytics/revenue").json()["periods"]
    assert len(periods) == 5
    assert periods[0]["period"] == "2026-01-05"
    assert periods[0]["revenue_cents"] == 12000


def test_revenue_bad_granularity_422(seeded_client):
    assert seeded_client.get("/analytics/revenue?granularity=year").status_code == 422


def test_top_products_order_and_limit(seeded_client):
    products = seeded_client.get("/analytics/top-products?limit=3").json()["products"]
    assert [p["product_id"] for p in products] == ["prod-001", "prod-003", "prod-002"]
    assert products[0]["revenue_cents"] == 14000


def test_customer_segments(seeded_client):
    body = seeded_client.get("/analytics/customer-segments").json()
    segments = {s["segment"]: s["customer_count"] for s in body["segments"]}
    assert segments == {"champion": 1, "loyal": 1, "new": 1, "no_purchase": 3}
    assert body["customers"][0]["customer_id"] == "cust-001"


def test_funnel_steps_and_conversion(seeded_client):
    steps = seeded_client.get("/analytics/funnel").json()["steps"]
    assert [s["sessions"] for s in steps] == [6, 5, 4, 3, 2]
    assert steps[0]["conversion_from_previous"] is None
    assert steps[-1]["conversion_from_start"] == round(2 / 6, 4)
    assert steps[1]["conversion_from_previous"] == round(5 / 6, 4)


def test_funnel_before_any_run(client):
    steps = client.get("/analytics/funnel").json()["steps"]
    assert [s["sessions"] for s in steps] == [0, 0, 0, 0, 0]


def test_cohort_retention(seeded_client):
    cohorts = seeded_client.get("/analytics/cohort-retention").json()["cohorts"]
    by_month = {c["cohort_month"]: c for c in cohorts}
    january = by_month["2026-01"]
    assert january["cohort_size"] == 2
    activity = {a["month_offset"]: a for a in january["activity"]}
    assert activity[0]["retention_rate"] == 1.0
    assert activity[1]["active_customers"] == 1
    assert activity[1]["retention_rate"] == 0.5
    assert activity[2]["retention_rate"] == 0.5
    assert by_month["2026-03"]["cohort_size"] == 1
