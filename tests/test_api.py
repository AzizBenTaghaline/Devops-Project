import pytest
from fastapi.testclient import TestClient

from app.main import app, tasks

client = TestClient(app)


@pytest.fixture(autouse=True)
def empty_store():
    tasks.clear()


def create(title="Write report"):
    return client.post("/tasks", json={"title": title}).json()


def test_health():
    assert client.get("/healthz").json() == {"status": "ok"}


def test_create_and_get():
    response = client.post("/tasks", json={"title": "Write report"})
    assert response.status_code == 201
    task = response.json()
    assert task["title"] == "Write report"
    assert task["done"] is False
    assert client.get(f"/tasks/{task['id']}").json() == task


def test_list():
    first, second = create("one"), create("two")
    assert client.get("/tasks").json() == [first, second]


def test_update():
    task = create()
    response = client.put(f"/tasks/{task['id']}", json={"title": "Done", "done": True})
    assert response.status_code == 200
    assert response.json() == {"id": task["id"], "title": "Done", "done": True}


def test_delete():
    task = create()
    assert client.delete(f"/tasks/{task['id']}").status_code == 204
    assert client.get(f"/tasks/{task['id']}").status_code == 404


@pytest.mark.parametrize("method", ["get", "delete"])
def test_missing_task(method):
    assert getattr(client, method)("/tasks/999999").status_code == 404


def test_update_missing_task():
    assert client.put("/tasks/999999", json={"title": "Done"}).status_code == 404


def test_rejects_empty_title():
    assert client.post("/tasks", json={"title": ""}).status_code == 422
