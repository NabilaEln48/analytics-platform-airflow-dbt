"""Pipeline run lifecycle through the API."""


def test_trigger_run_success_with_detail(client):
    response = client.post("/pipeline/runs", json={"seed": True})
    assert response.status_code == 201
    run = response.json()
    assert run["status"] == "success"
    assert run["records_ingested"] == 49
    assert run["records_rejected"] == 0
    assert run["models_succeeded"] == 11
    assert run["models_failed"] == 0
    assert run["checks_passed"] == 14
    assert run["checks_failed"] == 0
    assert len(run["models"]) == 11
    assert len(run["quality_checks"]) == 14
    assert run["finished_at"] >= run["started_at"]


def test_run_without_seed_on_empty_db(client):
    run = client.post("/pipeline/runs", json={"seed": False}).json()
    # Models build empty; freshness check fails because nothing was loaded.
    assert run["records_ingested"] == 0
    assert run["models_succeeded"] == 11
    assert run["status"] == "success_with_warnings"
    failed = [c["check_name"] for c in run["quality_checks"] if c["status"] == "fail"]
    assert "freshness_raw_orders" in failed


def test_list_and_get_runs(client):
    first = client.post("/pipeline/runs", json={"seed": True}).json()
    second = client.post("/pipeline/runs", json={"seed": True}).json()
    runs = client.get("/pipeline/runs").json()["runs"]
    assert [r["run_id"] for r in runs] == [second["run_id"], first["run_id"]]
    detail = client.get(f"/pipeline/runs/{first['run_id']}").json()
    assert detail["run_id"] == first["run_id"]
    assert len(detail["models"]) == 11


def test_get_missing_run_404(client):
    assert client.get("/pipeline/runs/9999").status_code == 404


def test_second_seeded_run_keeps_marts_stable(client):
    client.post("/pipeline/runs", json={"seed": True})
    client.post("/pipeline/runs", json={"seed": True})
    overview = client.get("/analytics/overview").json()
    assert overview["total_revenue_cents"] == 35500
    assert overview["customers"] == 6


def test_transform_endpoint(client):
    client.post("/ingest/seed")
    body = client.post("/pipeline/transform").json()
    assert body["succeeded"] == 11 and body["failed"] == 0
    assert client.get("/analytics/overview").json()["total_revenue_cents"] == 35500
