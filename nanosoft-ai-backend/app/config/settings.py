from pathlib import Path
from dotenv import load_dotenv
import os

# .env is inside the app folder
BASE_DIR = Path(__file__).resolve().parent.parent 
load_dotenv(dotenv_path=BASE_DIR / ".env", override=False)

# PostgreSQL (for chat_sessions)
PG_HOST = os.getenv("PG_HOST", "localhost")
PG_PORT = int(os.getenv("PG_PORT", "5432"))
PG_DATABASE = os.getenv("PG_DATABASE", "postgres")
PG_USER = os.getenv("PG_USER", "postgres")
PG_PASSWORD = os.getenv("PG_PASSWORD", "testpass") 
PG_POOL_MIN = int(os.getenv("PG_POOL_MIN", "5"))
PG_POOL_MAX = int(os.getenv("PG_POOL_MAX", "30"))

# Google AI
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "fake-api-key-for-testing")  
GOOGLE_AI_MODEL = os.getenv("GOOGLE_AI_MODEL", "gemini-2.5-flash").strip()
GOOGLE_SPACE_BOOKING_MODEL = os.getenv("GOOGLE_SPACE_BOOKING_MODEL", "gemini-2.5-flash").strip()

# App Config
MAX_HISTORY = int(os.getenv("MAX_HISTORY", "5"))
DATABASE_API_URL = os.getenv("DATABASE_API_URL", "http://localhost:8000")
L1_TTL_SECONDS = int(os.getenv("L1_TTL_SECONDS", "120"))
L2_TTL_SECONDS = int(os.getenv("L2_TTL_SECONDS", "120"))
L1_SIZE_THRESHOLD = int(os.getenv("L1_SIZE_THRESHOLD", "5"))
WS_SESSION_TIMEOUT = int(os.getenv("WS_SESSION_TIMEOUT", "120"))   
WS_PING_INTERVAL = int(os.getenv("WS_PING_INTERVAL", "30"))

# Sync Config
SYNC_INTERVAL_MINUTES = int(os.getenv("SYNC_INTERVAL_MINUTES", "20"))
SYNC_PAGE_SIZE = int(os.getenv("SYNC_PAGE_SIZE", "1000"))
LOGIN_USERNAME = os.getenv("SYNC_LOGIN_USERNAME", "test_user")  
LOGIN_PASSWORD = os.getenv("SYNC_LOGIN_PASSWORD", "test_pass")

# Admin API key — used to authenticate /user/* endpoints
APP_API_KEY = os.getenv("APP_API_KEY", "")
HERMES_API_URL = os.getenv("HERMES_API_URL", "").rstrip("/")
HERMES_API_KEY = os.getenv("HERMES_API_KEY", "")
HERMES_TIMEOUT_SECONDS = int(os.getenv("HERMES_TIMEOUT_SECONDS", "600"))
HERMES_ENABLED = os.getenv("HERMES_ENABLED", "true").strip().lower() in {
    "1", "true", "yes", "on",
}
HERMES_BYPASS_QUOTA = os.getenv("HERMES_BYPASS_QUOTA", "true").strip().lower() in {
    "1", "true", "yes", "on",
}
# Show the model's thought summaries in the live terminal while Hermes works (like the old pipeline).
HERMES_SHOW_THOUGHTS = os.getenv("HERMES_SHOW_THOUGHTS", "true").strip().lower() in {
    "1", "true", "yes", "on",
}
HERMES_USER_ID_MAP: dict[int, int] = {}
for _mapping in os.getenv("HERMES_USER_ID_MAP", "").split(","):
    if _mapping.strip():
        _source, _target = _mapping.split(":", 1)
        HERMES_USER_ID_MAP[int(_source.strip())] = int(_target.strip())
