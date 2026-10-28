"""Advance model/thinking settings: the Hermes gateway and the database are faked, no model is called."""
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import hermes_advance_compat as compat
from app.services import user_profile_service
from app.services.hermes_client import HermesClientError

app = FastAPI()
app.include_router(compat.router, prefix="/api")
http = TestClient(app)

CATALOG = {"default_model": "google/gemini-3.1-pro-preview", "models": []}


class FakeHermes:
    """Records what the compat route sends to the gateway and replays a short answer."""

    def __init__(self, check_error=None):
        self.stream_calls = []
        self.check_error = check_error

    async def stream(self, **kwargs):
        self.stream_calls.append(kwargs)
        yield {"type": "message.completed", "content": "There are 3 assets."}

    async def models(self):
        return CATALOG

    async def check_settings(self, model, reasoning_budget=None, reasoning_level=None):
        if self.check_error:
            raise self.check_error
        return {"model": model, "reasoning_budget": reasoning_budget, "reasoning_level": reasoning_level}


def ask(body):
    return http.post("/api/advance/ask-ai", json={"query": "How many assets?", "session_id": "s", "user_id": "590", **body})


def test_request_choice_and_saved_defaults_are_forwarded_to_the_gateway():
    fake = FakeHermes()
    saved = {"model": "google/gemini-2.5-flash", "reasoning_budget": 1028, "reasoning_level": None}
    with patch.object(compat, "client", fake), patch.object(compat, "get_model_settings", return_value=saved):
        response = ask({"model": "google/gemini-3.1-pro-preview", "reasoning_level": "high"})
    assert response.status_code == 200
    call = fake.stream_calls[0]
    assert (call["model"], call["reasoning_level"], call["reasoning_budget"]) == ("google/gemini-3.1-pro-preview", "high", None)
    assert call["saved_defaults"] == saved


def test_request_without_a_choice_sends_no_model():
    fake = FakeHermes()
    with patch.object(compat, "client", fake), patch.object(compat, "get_model_settings", return_value=None):
        ask({})
    call = fake.stream_calls[0]
    assert call["model"] is None and call["saved_defaults"] is None


def test_asking_never_writes_the_saved_defaults():
    fake = FakeHermes()
    with patch.object(compat, "client", fake), patch.object(compat, "get_model_settings", return_value=None), \
         patch.object(compat, "save_model_settings") as save:
        ask({"model": "google/gemini-2.5-flash", "reasoning_budget": 256})
    save.assert_not_called()


def test_concurrent_users_are_forwarded_independently():
    fake = FakeHermes()
    with patch.object(compat, "client", fake), patch.object(compat, "get_model_settings", return_value=None):
        ask({"user_id": "1", "model": "google/gemini-2.5-flash", "reasoning_budget": 256})
        ask({"user_id": "2", "model": "google/gemini-3.1-pro-preview", "reasoning_level": "low"})
    first, second = fake.stream_calls
    assert (first["model"], first["reasoning_budget"], first["reasoning_level"]) == ("google/gemini-2.5-flash", 256, None)
    assert (second["model"], second["reasoning_budget"], second["reasoning_level"]) == ("google/gemini-3.1-pro-preview", None, "low")


def test_gateway_rejection_reaches_the_user_as_a_clear_error():
    class Rejecting(FakeHermes):
        async def stream(self, **kwargs):
            raise HermesClientError("Unsupported reasoning budget 300 for Gemini 2.5 Flash. Allowed values: 256, 512, 1028.", 400)
            yield  # pragma: no cover

    with patch.object(compat, "client", Rejecting()), patch.object(compat, "get_model_settings", return_value=None):
        response = ask({"model": "google/gemini-2.5-flash", "reasoning_budget": 300})
    assert "Unsupported reasoning budget 300" in response.text


def test_settings_get_returns_catalog_and_saved():
    saved = {"model": "google/gemini-2.5-flash", "reasoning_budget": 256, "reasoning_level": None}
    with patch.object(compat, "client", FakeHermes()), patch.object(compat, "get_model_settings", return_value=saved):
        data = http.get("/api/advance/settings", params={"user_id": "590"}).json()
    assert data == {"catalog": CATALOG, "saved": saved}


def test_settings_put_validates_then_saves():
    with patch.object(compat, "client", FakeHermes()), \
         patch.object(compat, "save_model_settings", return_value=True) as save:
        response = http.put("/api/advance/settings", json={
            "user_id": "590", "model": "google/gemini-2.5-flash", "reasoning_budget": 512})
    assert response.status_code == 200
    save.assert_called_once_with(590, "google/gemini-2.5-flash", 512, None)


def test_settings_put_with_invalid_value_saves_nothing():
    error = HermesClientError("Unsupported reasoning budget 300 for Gemini 2.5 Flash.", 400)
    with patch.object(compat, "client", FakeHermes(check_error=error)), \
         patch.object(compat, "save_model_settings") as save:
        response = http.put("/api/advance/settings", json={
            "user_id": "590", "model": "google/gemini-2.5-flash", "reasoning_budget": 300})
    assert response.status_code == 400 and "Unsupported reasoning budget" in response.json()["detail"]
    save.assert_not_called()


def test_settings_put_for_unknown_user_is_404():
    with patch.object(compat, "client", FakeHermes()), patch.object(compat, "save_model_settings", return_value=False):
        response = http.put("/api/advance/settings", json={
            "user_id": "9", "model": "google/gemini-2.5-flash", "reasoning_budget": 512})
    assert response.status_code == 404


def test_settings_put_reports_missing_columns_with_the_sql():
    with patch.object(compat, "client", FakeHermes()), \
         patch.object(compat, "save_model_settings", side_effect=RuntimeError("Run ALTER TABLE ...")):
        response = http.put("/api/advance/settings", json={
            "user_id": "590", "model": "google/gemini-2.5-flash", "reasoning_budget": 512})
    assert response.status_code == 500 and "ALTER TABLE" in response.json()["detail"]


def test_get_model_settings_returns_none_when_columns_are_missing():
    @contextmanager
    def failing_cursor():
        cursor = MagicMock()
        cursor.execute.side_effect = user_profile_service.errors.UndefinedColumn("no column")
        yield cursor

    with patch.object(user_profile_service, "get_db_cursor", failing_cursor):
        assert user_profile_service.get_model_settings(590) is None


def test_get_model_settings_returns_saved_row():
    @contextmanager
    def cursor_with_row():
        cursor = MagicMock()
        cursor.fetchone.return_value = ("google/gemini-2.5-flash", 256, None)
        yield cursor

    with patch.object(user_profile_service, "get_db_cursor", cursor_with_row):
        assert user_profile_service.get_model_settings(590) == {
            "model": "google/gemini-2.5-flash", "reasoning_budget": 256, "reasoning_level": None}
