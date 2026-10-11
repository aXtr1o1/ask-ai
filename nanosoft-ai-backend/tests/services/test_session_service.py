"""
test_session_service.py — Tests for session fetch service.
These tests check fetching sessions, fetching chat history, and empty results.
All DB calls are mocked.
"""
import pytest
import json
from unittest.mock import MagicMock, patch
from contextlib import contextmanager
from app.services.session_service import get_sessions_for_user, get_chat_history_for_session
from datetime import datetime


# session_service now uses asyncio.to_thread() for its DB calls, which requires
# a running asyncio loop — pin this module to asyncio (the app's real runtime,
# via FastAPI/uvicorn) instead of letting anyio also parametrize over trio.
@pytest.fixture
def anyio_backend():
    return "asyncio"


def _fake_get_db_cursor_for(mock_cursor):
    @contextmanager
    def _fake(commit: bool = False):
        yield mock_cursor
    return _fake


# Test 1: Check get_sessions_for_user returns list of sessions for a user
@pytest.mark.anyio
async def test_get_sessions_for_user():
    # Fake DB returns 2 sessions
    now = datetime.now()
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        ("sess-001", "Asset Query", now, now, False, False, None, False,False),
        ("sess-002", "PPM Check",   now, now, True,  False, "Work", False, False),
    ]
    mock_cursor.description = [
        ("session_id",), ("title",), ("created_at",), ("updated_at",),
        ("is_pinned",), ("is_archived",), ("group_name",), ("is_space_booking",), ("is_advance",)
    ]

    with patch("app.services.session_service.get_db_cursor", _fake_get_db_cursor_for(mock_cursor)):
        result = await get_sessions_for_user("testuser")

    # Should return 2 sessions with correct fields
    assert len(result) == 2
    assert result[0]["session_id"] == "sess-001"
    assert result[0]["title"] == "Asset Query"
    assert result[0]["is_pinned"] is False
    assert result[0]["is_archived"] is False
    assert result[0]["group_name"] is None
    assert result[1]["is_pinned"] is True
    assert result[1]["group_name"] == "Work"


# Test 2: Check get_chat_history_for_session returns correct chat history
@pytest.mark.anyio
async def test_get_chat_history_for_session():
    # Fake DB returns chat history JSON
    history = [
        {"query": "show me assets", "assistant": "Found 1 asset.", "is_audio": False, "context": "summary"}
    ]
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (json.dumps(history),)

    with patch("app.services.session_service.get_db_cursor", _fake_get_db_cursor_for(mock_cursor)):
        result = await get_chat_history_for_session("testuser", "sess-001")

    # Should return history without the "context" field (stripped for frontend)
    assert len(result) == 1
    assert result[0]["query"] == "show me assets"
    assert result[0]["assistant"] == "Found 1 asset."
    assert result[0]["context"] == "summary"



# Test 3: Check empty result is returned when session is not found in DB
@pytest.mark.anyio
async def test_get_chat_history_session_not_found():
    # Fake DB returns no row for this session
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None

    with patch("app.services.session_service.get_db_cursor", _fake_get_db_cursor_for(mock_cursor)):
        result = await get_chat_history_for_session("testuser", "nonexistent-session")

    # Should return empty list when session not found
    assert result == []
