"""Small Notes API used for the ESOF401 deploy-and-observe project.

Endpoints:
    GET    /health        -> application status
    GET    /metrics       -> Prometheus metrics
    GET    /notes         -> list notes
    POST   /notes         -> create a note   {"text": "..."}
    GET    /notes/<id>    -> get one note
    DELETE /notes/<id>    -> delete a note
    GET    /slow          -> artificially slow request (for dashboards)
    GET    /error         -> always fails with 500 (for error logs)
"""
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

from flask import Flask, Response, g, jsonify, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

STUDENT_ID = os.getenv("STUDENT_ID", "20222022773")
STUDENT_NAME = os.getenv("STUDENT_NAME", "ziyad hezzam")
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")


# ---------------------------------------------------------------- logging
class JsonFormatter(logging.Formatter):
    """Format every log record as one JSON object per line."""

    def format(self, record):
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "student_id": STUDENT_ID,
        }
        extra = getattr(record, "extra_fields", None)
        if extra:
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def setup_logger():
    logger = logging.getLogger("notes-app")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False
    return logger


log = setup_logger()


def log_event(level, message, **fields):
    log.log(level, message, extra={"extra_fields": fields})


# --------------------------------------------------------------- metrics
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
NOTES_GAUGE = Gauge("notes_total", "Number of notes currently stored")


# ------------------------------------------------------------------- app
def create_app():
    app = Flask(__name__)
    notes = {}
    counter = {"next_id": 1}
    NOTES_GAUGE.set(0)

    @app.before_request
    def start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def record_metrics(response):
        endpoint = request.url_rule.rule if request.url_rule else "unmatched"
        elapsed = time.perf_counter() - g.get("start", time.perf_counter())
        if endpoint != "/metrics":
            REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
            REQUEST_LATENCY.labels(endpoint).observe(elapsed)
            level = logging.INFO if response.status_code < 400 else logging.WARNING
            if response.status_code >= 500:
                level = logging.ERROR
            log_event(
                level,
                "request handled",
                method=request.method,
                path=request.path,
                status=response.status_code,
                duration_ms=round(elapsed * 1000, 2),
            )
        return response

    @app.get("/health")
    def health():
        return jsonify(
            status="ok",
            version=APP_VERSION,
            student_id=STUDENT_ID,
            notes=len(notes),
        )

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    @app.get("/notes")
    def list_notes():
        return jsonify(list(notes.values()))

    @app.post("/notes")
    def create_note():
        data = request.get_json(silent=True) or {}
        text = (data.get("text") or "").strip()
        if not text:
            log_event(logging.WARNING, "rejected note: empty text")
            return jsonify(error="field 'text' is required"), 400
        note_id = counter["next_id"]
        counter["next_id"] += 1
        notes[note_id] = {
            "id": note_id,
            "text": text,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        NOTES_GAUGE.set(len(notes))
        log_event(logging.INFO, "note created", note_id=note_id)
        return jsonify(notes[note_id]), 201

    @app.get("/notes/<int:note_id>")
    def get_note(note_id):
        note = notes.get(note_id)
        if note is None:
            log_event(logging.WARNING, "note not found", note_id=note_id)
            return jsonify(error="note not found"), 404
        return jsonify(note)

    @app.delete("/notes/<int:note_id>")
    def delete_note(note_id):
        if notes.pop(note_id, None) is None:
            log_event(logging.WARNING, "delete: note not found", note_id=note_id)
            return jsonify(error="note not found"), 404
        NOTES_GAUGE.set(len(notes))
        log_event(logging.INFO, "note deleted", note_id=note_id)
        return "", 204

    @app.get("/slow")
    def slow():
        delay = float(request.args.get("seconds", "1.5"))
        time.sleep(min(delay, 5))
        return jsonify(status="ok", slept=delay)

    @app.get("/error")
    def error():
        try:
            raise RuntimeError("simulated failure for observability demo")
        except RuntimeError:
            log.error("unhandled failure in /error", exc_info=True,
                      extra={"extra_fields": {"path": "/error"}})
            return jsonify(error="internal server error"), 500

    log_event(logging.INFO, "application started",
              student_name=STUDENT_NAME, version=APP_VERSION)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
