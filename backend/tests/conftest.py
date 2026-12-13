import os

# Configure before the app (and its cached settings) are imported.
os.environ.update({
    "ENVIRONMENT": "test",
    "MONGODB_URL": "memory://",
    "MONGODB_DATABASE": "test_retention",
    "SEED_DEMO_ON_START": "true",
    "BOOTSTRAP_ADMIN_EMAIL": "admin@test.example.edu",
    "BOOTSTRAP_ADMIN_PASSWORD": "Adm1n-test-password",
    "CORS_ORIGINS": "http://localhost:5173",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PASSWORD = "Str0ng-test-password"


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


def login(client, email, password=PASSWORD) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin@test.example.edu", "Adm1n-test-password")


@pytest.fixture(scope="session")
def role_headers(client, admin):
    headers = {}
    for role in ("counsellor", "faculty", "viewer"):
        email = f"{role}@test.example.edu"
        r = client.post("/api/users", headers=admin,
                        json={"email": email, "full_name": f"Test {role}", "role": role, "password": PASSWORD})
        assert r.status_code == 201, r.text
        headers[role] = login(client, email)
    headers["admin"] = admin
    return headers
