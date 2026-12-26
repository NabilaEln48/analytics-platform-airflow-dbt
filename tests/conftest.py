import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import connect, init_db
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def seeded_client(client):
    response = client.post("/pipeline/runs", json={"seed": True})
    assert response.status_code == 201
    assert response.json()["status"] == "success"
    return client


@pytest.fixture()
def conn(tmp_path):
    connection = connect(tmp_path / "unit.db")
    init_db(connection)
    yield connection
    connection.close()


@pytest.fixture()
def settings(tmp_path):
    return Settings(db_path=tmp_path / "unit.db")
