"""
test_postgres_service.py — Tests for chat session persistence.
Database is mocked by conftest.py.
"""
import pytest
from unittest.mock import MagicMock, patch
from contextlib import contextmanager


def _make_get_db_cursor_mock(mock_cursor, mock_conn):
    """Build a get_db_cursor() stand-in that behaves like the real
    contextmanager: yields mock_cursor, with mock_cursor.connection == mock_conn
    so `cur.connection.commit()` / `cur.connection.rollback()` route to mock_conn."""
    mock_cursor.connection = mock_conn

    @contextmanager
    def _fake_get_db_cursor(commit: bool = False):
        yield mock_cursor
        if commit:
            mock_conn.commit()

    return _fake_get_db_cursor


@pytest.mark.asyncio
async def test_save_session_success():
    """Test successful session save"""
    from app.services.postgres_service import save_session_to_postgres_service

    history = [
        {"query": "show me assets", "assistant": "Found 1 asset.", "is_audio": False}
    ]

    mock_cursor = MagicMock()
    mock_conn = MagicMock()

    with patch("app.services.postgres_service.get_db_cursor", _make_get_db_cursor_mock(mock_cursor, mock_conn)), \
         patch("app.services.postgres_service.generate_session_title", return_value="Asset Query Session"):

        await save_session_to_postgres_service(
            session_id="sess-001",
            user_name="testuser",
            history=history
        )

    mock_conn.commit.assert_called_once()


@pytest.mark.asyncio
async def test_save_session_empty_history():
    """Test that empty history skips database save"""
    from app.services.postgres_service import save_session_to_postgres_service

    mock_get_db_cursor = MagicMock()

    with patch("app.services.postgres_service.get_db_cursor", mock_get_db_cursor):
        await save_session_to_postgres_service(
            session_id="sess-001",
            user_name="testuser",
            history=[]
        )

    mock_get_db_cursor.assert_not_called()


@pytest.mark.asyncio
async def test_save_session_db_error():
    """Test graceful handling of database errors"""
    from app.services.postgres_service import save_session_to_postgres_service

    history = [
        {"query": "show me assets", "assistant": "Found 1 asset.", "is_audio": False}
    ]

    with patch("app.services.postgres_service.get_db_cursor") as mock_get_db_cursor, \
         patch("app.services.postgres_service.generate_session_title", return_value="Test"):

        mock_get_db_cursor.side_effect = Exception("DB connection failed")

        # Should not raise — errors are logged internally
        await save_session_to_postgres_service(
            session_id="sess-001",
            user_name="testuser",
            history=history
        )
