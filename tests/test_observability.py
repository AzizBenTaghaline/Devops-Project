import json
import logging

from fastapi.testclient import TestClient

from app.main import app
from app.observability import JsonFormatter, logger

client = TestClient(app)


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(json.loads(JsonFormatter().format(record)))


def request_with_logs(path):
    capture = Capture()
    logger.addHandler(capture)
    try:
        response = client.get(path)
    finally:
        logger.removeHandler(capture)
    return response, capture.lines


def test_metrics_use_route_template():
    client.get("/tasks/424242")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",path="/tasks/{task_id}",status="404"}' in body
    assert "http_request_duration_seconds_bucket" in body
    assert "424242" not in body


def test_log_matches_trace_header():
    response, lines = request_with_logs("/tasks")
    assert len(lines) == 1
    assert lines[0]["status"] == 200
    assert len(lines[0]["trace_id"]) == 32
    assert lines[0]["trace_id"] == response.headers["X-Trace-Id"]


def test_unhandled_error_is_logged():
    def boom():
        raise RuntimeError("test failure")

    app.add_api_route("/boom", boom)
    response, lines = request_with_logs("/boom")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert lines[0]["level"] == "ERROR"
    assert "test failure" in lines[0]["exception"]
