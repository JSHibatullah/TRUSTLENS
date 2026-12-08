"""Exercise the deployed demo's API using a rollback-only PostgreSQL transaction."""
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import engine, get_db
from app.main import app
from app.models.user import User


@pytest.fixture
def client():
    with engine.connect() as connection:
        outer = connection.begin()
        db = Session(bind=connection, join_transaction_mode="create_savepoint")
        app.dependency_overrides[get_db] = lambda: db
        try:
            with TestClient(app) as client:
                yield client, db
        finally:
            app.dependency_overrides.clear()
            db.close()
            outer.rollback()


def signup(client):
    email = f"qa-{uuid.uuid4().hex}@example.com"
    payload = {"full_name": "Synthetic QA Analyst", "email": email,
               "password": "Synthetic-QA-4821", "role": "ANALYST"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 200
    login = client.post("/api/v1/auth/login", json={"email": email, "password": payload["password"]})
    assert login.status_code == 200
    client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    return email


def test_authentication_and_privilege_boundary(client):
    client, _ = client
    for route in ["/transactions", "/alerts", "/graph", "/labels", "/audit-logs", "/ml/status"]:
        assert client.get("/api/v1" + route).status_code in (401, 403)
    assert client.post("/api/v1/auth/register", json={"full_name": "Fake Admin",
        "email": "fake-admin@example.com", "password": "Synthetic-QA-4821", "role": "ADMIN"}).status_code == 400
    email = signup(client)
    assert client.get("/api/v1/auth/me").json()["email"] == email
    assert client.post("/api/v1/ml/train-baseline").status_code == 403
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "incorrect"}).status_code == 401


def test_transaction_alert_label_and_graph(client):
    client, _ = client
    email = signup(client)
    options = client.get("/api/v1/transactions/demo/options").json()
    accounts = options["accounts"]
    payload = {"sender_account_id": accounts[0]["id"], "receiver_account_id": accounts[1]["id"],
               "amount": 150_000_000, "currency": "IDR", "channel": "mobile_banking",
               "source_country": "ID", "destination_country": "SG"}
    created = client.post("/api/v1/transactions", json=payload)
    assert created.status_code == 200
    result = created.json()
    assert result["fraud_score"] >= 0.5
    assert result["alert_created"] is True
    assert result["ml_model_used"] is False
    transaction_id = result["transaction_id"]
    graph = client.get("/api/v1/graph?limit=200").json()
    assert graph["source"] == "postgres"
    assert any(node["id"] == "transaction-" + transaction_id for node in graph["nodes"])
    assert any(edge["target"] == "transaction-" + transaction_id for edge in graph["edges"])
    labeled = client.post("/api/v1/labels", json={"transaction_id": transaction_id,
        "label": "legitimate", "labelled_by": "forged admin", "notes": "Synthetic deployment check"})
    assert labeled.status_code == 200 and labeled.json()["alert_updated"] is True
    detail = client.get("/api/v1/transactions/" + transaction_id).json()
    assert detail["status"] == "approved"
    labels = client.get("/api/v1/labels?limit=100").json()["items"]
    assert next(row for row in labels if row["transaction_id"] == transaction_id)["labelled_by"] == email
    assert client.get("/api/v1/cross-border/summary").status_code == 200


def test_invalid_input_and_model_status(client):
    client, db = client
    email = signup(client)
    user = db.query(User).filter_by(email=email).one()
    user.role = "ADMIN"
    db.commit()
    assert client.post("/api/v1/ml/train-baseline").status_code == 503
    status = client.get("/api/v1/ml/status").json()
    assert status["scoring_mode"] == "rule_based" and status["training_enabled"] is False
    options = client.get("/api/v1/transactions/demo/options").json()["accounts"]
    payload = {"sender_account_id": options[0]["id"], "receiver_account_id": options[1]["id"],
        "amount": -1, "channel": "mobile_banking", "source_country": "ID", "destination_country": "ID"}
    assert client.post("/api/v1/transactions", json=payload).status_code == 422
    token = jwt.encode({"sub": "invalid-uuid"}, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    client.headers["Authorization"] = "Bearer " + token
    assert client.get("/api/v1/auth/me").status_code == 401


def test_database_tables_are_private(client):
    _, db = client
    for table in ["users", "accounts", "transactions", "alerts", "labels", "audit_logs"]:
        assert db.scalar(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass(:table)"), {"table": "public." + table})
        for role in ["anon", "authenticated"]:
            assert db.scalar(text("SELECT has_table_privilege(:role,:table,'SELECT')"), {"role": role, "table": "public." + table}) is False
