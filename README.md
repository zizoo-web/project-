# ESOF401 – Deploy and Observe a Small Application

**Student:** ziyad hezzam – 20222022773

A small **Notes API** (Python / Flask) that is packaged, tested and deployed automatically, and made observable.

| Phase | Tool |
|-------|------|
| Packaging | Docker + Docker Compose |
| Deployment (CI/CD) | GitHub Actions |
| Monitoring | Prometheus + Grafana |
| Logging (bonus 4th tool) | Grafana Loki + Promtail |

## Architecture

```
            push / PR
  Developer ─────────► GitHub ──► GitHub Actions: build ► test ► package (Docker image) ► push to GHCR

  ┌────────────── docker compose ──────────────┐
  │                                            │
  │  notes-app :8000 ──/metrics──► Prometheus :9090 ──┐
  │      │                                            ├──► Grafana :3000
  │      └─ JSON logs (stdout) ► Promtail ► Loki :3100 ┘
  └────────────────────────────────────────────┘
```

## Application endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Application status |
| GET | `/metrics` | Prometheus metrics |
| GET/POST | `/notes` | List / create notes (`{"text": "..."}`) |
| GET/DELETE | `/notes/<id>` | Read / delete one note |
| GET | `/slow?seconds=2` | Slow request (to show latency on the dashboard) |
| GET | `/error` | Always returns 500 (to show error logs and alerts) |

Logs are written to stdout as one JSON object per line (`INFO`, `WARNING`, `ERROR`) and include your student ID.

## Run everything

Requirements: Docker with Compose.

```bash
cp .env.example .env        # optional: defaults already contain the student ID and name
docker compose up --build -d
```

| Service | URL |
|---------|-----|
| App | http://localhost:8000/health |
| Prometheus | http://localhost:9090 (Status → Targets) |
| Grafana | http://localhost:3000 (admin / admin) → Dashboards → ESOF401 |

## Generate traffic

```bash
for i in $(seq 1 20); do curl -s -X POST localhost:8000/notes -H 'Content-Type: application/json' -d "{\"text\":\"note $i\"}" > /dev/null; done
curl -s localhost:8000/notes/999          # 404 -> WARNING log
curl -s localhost:8000/slow?seconds=2     # slow request
for i in $(seq 1 10); do curl -s localhost:8000/error > /dev/null; done   # 500 -> ERROR logs + alert
```

Then in Grafana:

- **Dashboard** – request rate, p95 latency, 5xx count, notes stored.
- **Explore → Loki** – search `{container="notes-app"}`; filter by level with `{container="notes-app", level="ERROR"}`.
- **Prometheus → Alerts** – `HighErrorRate` fires after the `/error` calls.

## Run tests locally

```bash
pip install -r requirements.txt
python -m pytest -v
```

## CI/CD pipeline (`.github/workflows/ci.yml`)

1. **build-test** – install dependencies, run pytest.
2. **package** – build the Docker image, smoke-test `/health` in the container, and (on `main`) push it to GitHub Container Registry using the built-in `GITHUB_TOKEN`.

## Repository layout

```
app/main.py                      Flask app (health, metrics, JSON logs)
tests/test_app.py                pytest tests
Dockerfile, docker-compose.yml   packaging
.github/workflows/ci.yml         CI/CD pipeline
monitoring/                      prometheus.yml, alert_rules.yml, Grafana provisioning + dashboard
logging/                         loki-config.yml, promtail-config.yml
```

No secrets are stored in the repository; values come from `.env` (git-ignored) or GitHub secrets.
