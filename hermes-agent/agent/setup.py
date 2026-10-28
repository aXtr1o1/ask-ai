"""ASK-AI Hermes bootstrap. Run: uv run python -m agent.setup"""
from __future__ import annotations

    # Use python-dotenv to preserve other profile secrets.
from dotenv import set_key

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / '.runtime'


def run(command: list[str], *, env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess[str]:
    print('> ' + subprocess.list2cmdline(command), flush=True)
    result = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    if check and result.returncode:
        raise RuntimeError(f'Command failed with exit code {result.returncode}: {command[0]}')
    return result


def hermes_executable() -> str | None:
    found = shutil.which('hermes')
    if found:
        return found
    fallback = Path(os.environ.get('LOCALAPPDATA', '')) / 'hermes' / 'bin' / 'hermes.exe'
    return str(fallback) if fallback.is_file() else None


def validate() -> tuple[dict, dict, dict[str, str]]:
    load_dotenv(ROOT / '.env', override=False)
    agent_path = ROOT / 'config' / 'agent.yaml'
    tools_path = ROOT / 'config' / 'tools.yaml'
    for path in (ROOT / '.env', agent_path, tools_path):
        if not path.is_file():
            raise FileNotFoundError(f'Missing required file: {path}')
    agent = (yaml.safe_load(agent_path.read_text(encoding='utf-8')) or {}).get('agent', {})
    tools = yaml.safe_load(tools_path.read_text(encoding='utf-8')) or {}
    profile = agent.get('profile')
    if not profile or not isinstance(profile, str):
        raise ValueError('agent.profile must be set in config/agent.yaml')
    model = agent.get('model', {})
    for key in ('provider', 'name', 'api_key_env'):
        if not model.get(key):
            raise ValueError(f'agent.model.{key} must be configured')
    if not os.getenv(model['api_key_env']):
        raise RuntimeError(f'Missing model API key variable: {model["api_key_env"]}')
    if not os.getenv('DATABASE_URL'):
        raise RuntimeError('DATABASE_URL must be set in .env')
    prompt_raw = agent.get('behavior', {}).get('system_prompt_file', '')
    prompt = Path(os.path.expandvars(prompt_raw.replace('${PROJECT_HOME}', str(ROOT))))
    if not prompt.is_absolute():
        prompt = ROOT / prompt
    if not prompt.is_file():
        raise FileNotFoundError(f'Missing system prompt: {prompt}')
    for raw in agent.get('skills', {}).get('directories', []):
        path = Path(os.path.expandvars(str(raw).replace('${PROJECT_HOME}', str(ROOT))))
        if not path.is_absolute():
            path = ROOT / path
        if not path.is_dir():
            raise FileNotFoundError(f'Missing skill directory: {path}')
    matches = [item for item in tools.get('tools', []) if item.get('name') == 'postgres_query' and item.get('enabled') is True]
    if len(matches) != 1 or matches[0].get('module') != 'agent.postgre_mcp' or matches[0].get('type') != 'mcp':
        raise ValueError('Exactly one enabled MCP tool postgres_query with module agent.postgre_mcp is required')
    if matches[0].get('security', {}).get('read_only') is not True:
        raise ValueError('postgres_query must be configured read_only')
    if matches[0].get('security', {}).get('allowed_operations') != ['SELECT']:
        raise ValueError('postgres_query must allow SELECT only')
    env = os.environ.copy()
    env['DATABASE_URL'] = os.environ['DATABASE_URL']
    env['PROJECT_HOME'] = str(ROOT)
    env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(ROOT), env.get('PYTHONPATH')]))
    return agent, matches[0], env


def ensure_hermes(env: dict[str, str], install_command: str | None) -> str:
    executable = hermes_executable()
    if executable:
        return executable
    if not install_command:
        raise RuntimeError('Hermes not found. Install Hermes from its official instructions, or pass --install-command with a trusted installation command. Setup will not run an unverified installer automatically.')
    # Intentionally explicit opt-in: arbitrary install commands should never run silently.
    print('Running explicitly supplied Hermes installation command...')
    result = subprocess.run(install_command, shell=True, cwd=ROOT, env=env)
    if result.returncode:
        raise RuntimeError(f'Hermes installation failed: {result.returncode}')
    executable = hermes_executable()
    if not executable:
        raise RuntimeError('Installer completed but Hermes executable was not found. Check PATH or LOCALAPPDATA.')
    return executable


def ensure_profile(executable: str, profile: str, env: dict[str, str]) -> None:
    result = run([executable, 'profile', 'create', profile], env=env, check=False)
    if result.returncode and 'already exists' not in (result.stdout + result.stderr).lower():
        raise RuntimeError('Unable to create Hermes profile')

def register_mcp(executable: str, profile: str, env: dict[str, str]) -> None:
    python_executable = str(Path(sys.executable).resolve())

    env = env.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(ROOT), env.get("PYTHONPATH", "")])
    )

    # Confirm the MCP module imports successfully before registration.
    check = subprocess.run(
        [
            python_executable,
            "-c",
            "import agent.postgre_mcp; print('MCP import OK')",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )

    if check.returncode != 0:
        raise RuntimeError(
            f"MCP module import failed:\n{check.stderr}"
        )

    print(check.stdout.strip())
    for variable in ("DATABASE_URL", "ASKAI_USER_ID"):
        if not env.get(variable):
            raise RuntimeError(
                f"{variable} must be set before registering the tenant MCP server"
            )

    command = [
        executable,
        "-p",
        profile,
        "mcp",
        "add",
        "postgres-query",
        "--command",
        python_executable,
        "--env",
        f"PROJECT_HOME={ROOT}",
        f"PYTHONPATH={ROOT}",
        f"DATABASE_URL={env['DATABASE_URL']}",
        f"ASKAI_USER_ID={env['ASKAI_USER_ID']}",
        "--connect-timeout",
        "30",
        "--args",
        "-m",
        "agent.postgre_mcp",
    ]

    # Inherit the terminal so Hermes can display diagnostics and prompts.
    result = subprocess.run(
       command,
    cwd=ROOT,
    env=env,
    input="y\n",
    text=True,
    capture_output=True,
    check=False,
    timeout=120,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Hermes MCP registration failed: {result.returncode}"
        )

    test = subprocess.run(
        [
            executable,
            "-p",
            profile,
            "mcp",
            "test",
            "postgres-query",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )

    print(test.stdout)
    print(test.stderr, file=sys.stderr)

    if test.returncode != 0 or "postgres_query" not in (
        test.stdout + test.stderr
    ):
        raise RuntimeError(
            "MCP test did not discover postgres_query"
        )

    print("PostgreSQL MCP registered and verified.")
def start_server(
    executable: str,
    agent: dict,
    env: dict[str, str],
) -> None:
    """Start Hermes backend in the background and verify its TCP port."""

    import socket
    import time

    runtime = agent.get("runtime", {})
    host = str(runtime.get("host", "127.0.0.1"))
    port = int(runtime.get("port", 9120))

    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("Only loopback host is supported")

    if not 1 <= port <= 65535:
        raise ValueError("Invalid server port")

    def is_listening() -> bool:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            return False

    if is_listening():
        print(f"Hermes backend port {port} is already listening.")
        print("Verify that the listener belongs to Hermes.")
        return

    RUNTIME.mkdir(parents=True, exist_ok=True)

    log_path = RUNTIME / "hermes-server.log"
    pid_path = RUNTIME / "hermes-server.pid"

    command = [
        executable,
        "-p", agent["profile"],
        "serve",
        "--host", host,
        "--port", str(port),
    ]

    if runtime.get("isolated", True):
        command.append("--isolated")

    flags = 0

    if sys.platform == "win32":
        flags = (
            subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.CREATE_NO_WINDOW
        )

    print(f"Starting Hermes backend on {host}:{port}...")

    with log_path.open("a", encoding="utf-8") as log:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            start_new_session=(sys.platform != "win32"),
        )

    # Wait for the actual TCP listener, not just a live process.
    deadline = time.monotonic() + 30

    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Hermes exited with code {process.returncode}. "
                f"Check {log_path}"
            )

        if is_listening():
            pid_path.write_text(
                str(process.pid),
                encoding="utf-8",
            )

            print("\nHermes backend started successfully.")
            print(f"PID      : {process.pid}")
            print(f"Endpoint : {host}:{port}")
            print(f"Log      : {log_path}")
            return

        time.sleep(0.5)

    process.terminate()

    raise RuntimeError(
        f"Hermes did not open port {port} within 30 seconds. "
        f"Check {log_path}"
    )

def start_gateway(
    executable: str,
    agent: dict,
    env: dict[str, str],
) -> None:
    """
    Start the shared Hermes host gateway.

    The host gateway serves all Hermes profiles,
    including ask-ai-dev.
    """
    profile = agent["profile"]

    print(f"\nConfiguring shared Hermes gateway for {profile}...")

    # The gateway belongs to the host, not ask-ai-dev.
    status = run(
        [executable, "gateway", "status"],
        env=env,
        check=False,
    )

    # Already running: do not restart it.
    if status.returncode == 0 and "running" in (
        status.stdout + status.stderr
    ).lower() and "not running" not in (
        status.stdout + status.stderr
    ).lower():
        print("Hermes host gateway appears to be running.")
        return

    # Install the host gateway if necessary.
    installed = run(
        [executable, "gateway", "install"],
        env=env,
        check=False,
    )

    if installed.returncode != 0:
        print(
            "Gateway installation returned an error. "
            "Attempting to start the host gateway..."
        )

    started = run(
        [executable, "gateway", "start"],
        env=env,
        check=False,
    )

    if started.returncode != 0:
        raise RuntimeError(
            "Unable to start the Hermes host gateway. "
            "Run 'hermes gateway run' to inspect errors."
        )

    verified = run(
        [executable, "gateway", "status"],
        env=env,
        check=False,
    )

    if verified.returncode != 0:
        raise RuntimeError(
            "Gateway status check failed after startup."
        )

    print("\nHermes host gateway start completed.")
    print(f"Configured profile: {profile}")

def apply_mcp_tool_exclusions(executable: str, agent: dict, env: dict[str, str]) -> None:
    """Hide the PostgreSQL MCP server's utility tools this agent never uses.

    Must run AFTER register_mcp: Hermes can only disable a server's tools once the server is
    registered, so doing it in apply_hermes_configuration (which runs first) has no effect.
    """
    names = [str(n) for n in (agent.get("hermes_tools") or {}).get("disabled_mcp_tools") or []]
    if names:
        run([executable, "-p", agent["profile"], "tools", "disable", *names], env=env)


def apply_hermes_configuration(
    executable: str,
    agent: dict,
    env: dict[str, str],
) -> None:
    """Apply ASK-AI model, credentials, prompt, and skills."""

    import shutil

    profile = agent["profile"]

    # Hermes stores profile data under %LOCALAPPDATA%\hermes on Windows, and
    # under ~/.hermes on Linux/macOS — LOCALAPPDATA simply doesn't exist there.
    local_appdata = os.environ.get("LOCALAPPDATA")
    profile_home = (
        Path(local_appdata) / "hermes" / "profiles" / profile
        if local_appdata
        else Path.home() / ".hermes" / "profiles" / profile
    )

    if not profile_home.is_dir():
        raise RuntimeError(
            f"Hermes profile directory missing: {profile_home}"
        )

    # 1. Configure model and working directory
    model = agent["model"]
    model_name = model["name"]

    run(
        [
            executable, "-p", profile,
            "config", "set",
            "model.default", model_name,
        ],
        env=env,
    )
    # Without this, Hermes routes model.default through its hosted Nous Portal
    # catalog (paid, separate billing) instead of calling the provider directly
    # with the configured API key.
    model_provider = model["provider"]
    run(
        [
            executable, "-p", profile,
            "config", "set",
            "model.provider", model_provider,
        ],
        env=env,
    )
    working_directory = agent.get(
        "runtime", {}
    ).get("working_directory", str(ROOT))

    working_directory = str(
        Path(
            os.path.expandvars(
                str(working_directory).replace(
                    "${PROJECT_HOME}", str(ROOT)
                )
            )
        ).resolve()
    )

    run(
        [
            executable, "-p", profile,
            "config", "set",
            "terminal.cwd", working_directory,
        ],
        env=env,
    )

    # 1b. Tool surface: expose postgres_query directly and drop tools this agent never needs.
    # Runs on every apply, so re-provisioning an existing user re-applies it.
    hermes_tools = agent.get("hermes_tools") or {}
    if hermes_tools.get("tool_search"):
        run(
            [
                executable, "-p", profile,
                "config", "set",
                "tools.tool_search.enabled", str(hermes_tools["tool_search"]),
            ],
            env=env,
        )
    if hermes_tools.get("reasoning_effort"):
        run(
            [
                executable, "-p", profile,
                "config", "set",
                "agent.reasoning_effort", str(hermes_tools["reasoning_effort"]),
            ],
            env=env,
        )
    # (The MCP server's own tools are handled by apply_mcp_tool_exclusions, after the server exists.)
    names = [str(n) for n in hermes_tools.get("disabled_toolsets") or []]
    if names:
        run([executable, "-p", profile, "tools", "disable", *names], env=env)

    # 2. Save the Gemini key in the profile .env
    api_key_name = model["api_key_env"]
    api_key = os.getenv(api_key_name)

    if not api_key:
        raise RuntimeError(
            f"Missing API key: {api_key_name}"
        )

    profile_env = profile_home / ".env"
    profile_env.touch(exist_ok=True)

    set_key(
        str(profile_env),
        api_key_name,
        api_key,
    )

    # 3. Apply the custom system prompt
    prompt_raw = agent["behavior"]["system_prompt_file"]

    prompt_path = Path(
        os.path.expandvars(
            str(prompt_raw).replace(
                "${PROJECT_HOME}", str(ROOT)
            )
        )
    )

    if not prompt_path.is_absolute():
        prompt_path = ROOT / prompt_path

    soul_path = profile_home / "SOUL.md"

    shutil.copyfile(prompt_path, soul_path)

    print(f"System prompt applied: {soul_path}")

    # 4. Install custom skills
    target_skills = profile_home / "skills"
    target_skills.mkdir(parents=True, exist_ok=True)

    for raw_directory in agent.get(
        "skills", {}
    ).get("directories", []):

        source = Path(
            os.path.expandvars(
                str(raw_directory).replace(
                    "${PROJECT_HOME}", str(ROOT)
                )
            )
        )

        if not source.is_absolute():
            source = ROOT / source

        # Support directories containing SKILL.md
        # and directories containing skill subfolders.
        candidates = (
            [source]
            if (source / "SKILL.md").is_file()
            else [
                item for item in source.iterdir()
                if item.is_dir()
                and (item / "SKILL.md").is_file()
            ]
        )

        for skill in candidates:
            destination = target_skills / skill.name

            shutil.copytree(
                skill,
                destination,
                dirs_exist_ok=True,
            )

            print(f"Skill installed: {skill.name}")

    # 5. Verify Hermes configuration
    run(
        [executable, "-p", profile, "config", "check"],
        env=env,
    )

    print("\nASK-AI Hermes configuration applied.")

def main() -> int:
    parser = argparse.ArgumentParser(description='Bootstrap ASK-AI Hermes profile and PostgreSQL MCP')
    parser.add_argument('--install-command', help='Explicitly trusted Hermes installation command; run only if Hermes is missing')
    parser.add_argument('--no-start', action='store_true', help='Configure and test without starting Hermes server')
    args = parser.parse_args()
    agent, tool, env = validate()
    executable = ensure_hermes(env, args.install_command)
    print(f'Hermes executable: {executable}')
    ensure_profile(executable, agent['profile'], env)
    apply_hermes_configuration(executable,agent,env,)
    register_mcp(executable, agent['profile'], env)
    apply_mcp_tool_exclusions(executable, agent, env)
    if not args.no_start:
        start_gateway(executable, agent, env)
        start_server(executable, agent, env)
    RUNTIME.mkdir(exist_ok=True)
    status = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "profile": agent["profile"],
        "mcp_server": "postgres",
        "mcp_tool": "postgres_query",
        "mcp_verified": True,
       
        "gateway_start_requested": not args.no_start,
        "backend_port": int(agent.get("runtime", {}).get("port", 9120)),
        "backend_start_requested": not args.no_start,
        "model_prompt_skills_applied": True,
    }
    (RUNTIME / 'setup-status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    print('\nSetup completed. MCP registered and verified.')
    print('NOTE: model, prompt, and skill configuration are validated, not yet applied to Hermes.')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, FileNotFoundError, OSError) as exc:
        print(f'SETUP FAILED: {exc}', file=sys.stderr)
        raise SystemExit(1)
