import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from app.api.routes.app_endpoints import app_endpoints_router
from fastapi import FastAPI

# Setup a test FastAPI app
app = FastAPI()
app.include_router(app_endpoints_router)
client = TestClient(app)


def test_get_user_success():
    mock_users = [
        {"organization": "org1", "name": "user1", "credits_remaining": 10},
        {"organization": "org1", "name": "user2", "credits_remaining": 5}
    ]
    with patch("app.api.routes.app_endpoints.get_user_profile", return_value=mock_users):
        response = client.get("/user/org1")
    
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert len(data["users"]) == 2
    assert data["users"][0]["name"] == "user1"


def test_get_user_not_found():
    with patch("app.api.routes.app_endpoints.get_user_profile", return_value=[]):
        response = client.get("/user/unknown_org")
    
    assert response.status_code == 404
    data = response.json()
    assert data["detail"] == "User not found: unknown_org"


def test_update_user_limits_success():
    mock_updated_user = {
        "organization": "org1",
        "name": "user1",
        "credits_limit": 100.5,
        "request_limit": 50,
        "graph_limit": 10,
        "audio_limit": 5
    }
    with patch("app.api.routes.app_endpoints.update_user_limits", return_value=mock_updated_user):
        payload = {
            "credits_limit": 100.5,
            "request_limit": 50,
            "graph_limit": 10,
            "audio_limit": 5
        }
        response = client.patch("/user/org1/user1/limits", json=payload)
    
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["user"]["credits_limit"] == 100.5


def test_update_user_limits_not_found():
    with patch("app.api.routes.app_endpoints.update_user_limits", return_value=None):
        payload = {"credits_limit": 50}
        response = client.patch("/user/org1/unknown_user/limits", json=payload)
    
    assert response.status_code == 404
    data = response.json()
    assert data["detail"] == "User not found"
