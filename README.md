# Task API

A small REST API for managing tasks, built with FastAPI. It includes automated
tests, metrics, structured logs, tracing, security scans, and a pipeline that
publishes a Docker image and deploys it to Kubernetes.

Tasks are kept in memory, so they are lost when the service restarts.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/tasks` | List tasks |
| POST | `/tasks` | Create a task |
| GET | `/tasks/{id}` | Get one task |
| PUT | `/tasks/{id}` | Replace a task |
| DELETE | `/tasks/{id}` | Delete a task |
| GET | `/healthz` | Health check |
| GET | `/metrics` | Prometheus metrics |

Interactive documentation is at `/docs`, where you can also try every request.

```bash
curl -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{"title": "Write report"}'
curl http://localhost:8000/tasks
curl -X PUT http://localhost:8000/tasks/1 -H "Content-Type: application/json" -d '{"title": "Write report", "done": true}'
curl -X DELETE http://localhost:8000/tasks/1
```

On Windows, run these in Git Bash, or use `/docs`.

## Run locally

Requires Git and Python 3.13.

```bash
git clone https://github.com/AzizBenTaghaline/Devops-Project.git
cd Devops-Project
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest
uvicorn app.main:app --reload --no-access-log
```

## Run with Docker

The published image, without building anything:

```bash
docker run --rm -p 8000:8000 ghcr.io/azizbentaghaline/task-api:latest
```

The API alone, built from source:

```bash
docker build -t task-api:local .
docker run --rm -p 8000:8000 task-api:local
```

The API with its monitoring tools:

```bash
docker compose up --build
```

| Service | Address |
|---|---|
| API | http://localhost:8000/docs |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 (Dashboards > Task API) |
| Jaeger | http://localhost:16686 (choose service `task-api`) |

## Deploy to Kubernetes

Requires Docker, [kind](https://kind.sigs.k8s.io/) and kubectl.

```bash
kind create cluster
docker build -t task-api:local .
kind load docker-image task-api:local
kubectl apply -f k8s/
kubectl rollout status deployment/task-api
kubectl port-forward service/task-api 18080:80
```

The API is then at http://localhost:18080/docs. Remove everything with
`kind delete cluster`.

## Observability

- **Metrics:** `http_requests_total` and `http_request_duration_seconds`, by method and route.
- **Logs:** one JSON line per request. Unhandled errors include the stack trace.
- **Traces:** OpenTelemetry spans, sent to Jaeger when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.
  Docker Compose sets it; the Kubernetes deployment does not.

Each traced response has an `X-Trace-Id` header. The same ID appears in the log
line and in Jaeger, so one request can be followed across all three. Health and
metrics requests are not traced.

## CI/CD

| Stage | Pull request | Push to `main` |
|---|---|---|
| Lint and unit tests | Yes | Yes |
| SAST with Bandit, DAST with OWASP ZAP | Yes | Yes |
| Publish image to GitHub Container Registry | No | Yes |
| Deploy to a kind cluster and smoke test | No | Yes |

The kind cluster is created inside the GitHub runner and disappears when the
job ends. It proves that the published image deploys correctly.

Scan reports are attached to each workflow run as artifacts. Any Bandit finding
fails the pipeline. ZAP warnings do not, so they need to be read in the report.

The image is published as
[`ghcr.io/azizbentaghaline/task-api`](https://github.com/AzizBenTaghaline/Devops-Project/pkgs/container/task-api),
tagged `latest` and with the commit ID. No extra secrets are needed: the pipeline
signs in with the token GitHub creates for each run.
