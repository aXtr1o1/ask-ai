import os
import re
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / '.env', override=False)


def get_project_home() -> Path:
    return Path(os.getenv('PROJECT_HOME', str(PROJECT_ROOT))).expanduser().resolve()


def resolve_path(path_value: str) -> Path:
    home = get_project_home()
    def replace(match):
        name = match.group(1)
        if name == 'PROJECT_HOME':
            return str(home)
        value = os.getenv(name)
        if value is None:
            raise ValueError(f'Environment variable {name} is not defined')
        return value
    expanded = re.sub(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}', replace, path_value)
    path = Path(expanded).expanduser()
    return (path if path.is_absolute() else home / path).resolve()


def load_agent_config() -> dict:
    with (get_project_home() / 'config' / 'agent.yaml').open(encoding='utf-8') as f:
        return yaml.safe_load(f) or {}


def load_system_prompt() -> str:
    path = resolve_path(load_agent_config()['agent']['behavior']['system_prompt_file'])
    return path.read_text(encoding='utf-8')

DATABASE_IPADDRESS = os.getenv('DATABASE_IPADDRESS', 'localhost')
PORT = int(os.getenv('PORT', '5432'))
DATABASE = os.getenv('DATABASE', 'nanosoft_ask')
DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
ADMIN_DATABASE_URL = os.getenv('ADMIN_DATABASE_URL', '')
HERMES_EXECUTABLE = os.getenv('HERMES_EXECUTABLE', 'hermes')
HERMES_PROFILE = os.getenv('HERMES_PROFILE', 'ask-ai-dev')
HERMES_RESUME_FLAG = os.getenv('HERMES_RESUME_FLAG', '--resume')
# Single source of truth for the Hermes run limit, used by app/main.py.
# RUN_TIMEOUT_SECONDS is the documented name; HERMES_TIMEOUT_SECONDS is accepted as an alias.
RUN_TIMEOUT_SECONDS = int(os.getenv('RUN_TIMEOUT_SECONDS') or os.getenv('HERMES_TIMEOUT_SECONDS') or '180')
# A retry restarts the whole run, so it is off by default (see the retry rule in app/main.py).
HERMES_RETRY_COUNT = int(os.getenv('HERMES_RETRY_COUNT', '0'))
HERMES_API_KEY = os.getenv('HERMES_API_KEY', '')
if RUN_TIMEOUT_SECONDS <= 0:
    raise ValueError('RUN_TIMEOUT_SECONDS must be positive')
if HERMES_RETRY_COUNT < 0:
    raise ValueError('HERMES_RETRY_COUNT must not be negative')
