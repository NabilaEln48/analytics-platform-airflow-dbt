"""Ingestion: batch validation, lineage, error reporting."""
from app.services.ingestion import ingest_batch
from app.services.seed import load_seed


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ingest_customers_accepted(client):
    response = client.post("/ingest/customers", json={
        "source": "crm-export",
        "records": [{"customer_id": "c1", "email": "A@Example.com",
                     "full_name": "A Person", "country": "ca",
                     "signup_date": "2026-01-01"}],
    })
    body = response.json()
    assert response.status_code == 200
    assert body["accepted"] == 1 and body["rejected"] == 0


def test_bad_record_rejected_batch_survives(client):
    response = client.post("/ingest/customers", json={"records": [
        {"customer_id": "c1", "email": "ok@example.com", "full_name": "Ok",
         "country": "CA", "signup_date": "2026-01-01"},
        {"customer_id": "c2", "email": "not-an-email", "full_name": "Bad",
         "country": "CA", "signup_date": "2026-01-01"},
        {"customer_id": "c3", "email": "also@example.com", "full_name": "Also Ok",
         "country": "US", "signup_date": "2026-01-02"},
    ]})
    body = response.json()
    assert body["accepted"] == 2
    assert body["rejected"] == 1
    assert body["errors"][0]["index"] == 1
    assert body["errors"][0]["errors"][0]["field"] == "email"


def test_unknown_entity_404(client):
    response = client.post("/ingest/widgets", json={"records": [{"x": 1}]})
    assert response.status_code == 404


def test_empty_batch_rejected_by_schema(client):
    assert client.post("/ingest/orders", json={"records": []}).status_code == 422


def test_invalid_order_status_rejected(client):
    body = client.post("/ingest/orders", json={"records": [
        {"order_id": "o1", "customer_id": "c1", "ordered_at": "2026-01-01T10:00:00",
         "status": "teleported", "currency": "CAD"},
    ]}).json()
    assert body["accepted"] == 0 and body["rejected"] == 1


def test_negative_quantity_and_overdiscount_rejected(client):
    body = client.post("/ingest/order-items", json={"records": [
        {"order_item_id": "i1", "order_id": "o1", "product_id": "p1",
         "quantity": 0, "unit_price_cents": 100},
        {"order_item_id": "i2", "order_id": "o1", "product_id": "p1",
         "quantity": 1, "unit_price_cents": 100, "discount_cents": 101},
        {"order_item_id": "i3", "order_id": "o1", "product_id": "p1",
         "quantity": 2, "unit_price_cents": 100, "discount_cents": 50},
    ]}).json()
    assert body["accepted"] == 1 and body["rejected"] == 2


def test_lineage_columns_recorded(conn):
    ingest_batch(conn, "products", [
        {"product_id": "p1", "sku": "S1", "name": "Thing",
         "category": "misc", "price_cents": 100},
    ], source="supplier-feed")
    row = conn.execute("SELECT source, loaded_at FROM raw_products").fetchone()
    assert row["source"] == "supplier-feed"
    assert row["loaded_at"]  # timestamp present


def test_ingest_stats_counts_raw_rows(client):
    client.post("/ingest/seed")
    stats = client.get("/ingest/stats").json()
    assert stats["raw_tables"]["raw_customers"] == 6
    assert stats["raw_tables"]["raw_orders"] == 8
    assert stats["raw_tables"]["raw_events"] == 20
    assert stats["total_raw_rows"] == 49


def test_seed_is_labelled_and_complete(conn):
    result = load_seed(conn)
    assert result["accepted"] == 49 and result["rejected"] == 0
    sources = {row[0] for row in conn.execute("SELECT DISTINCT source FROM raw_orders")}
    assert sources == {"seed-sample-data"}
