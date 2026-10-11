
import os
import shutil
import subprocess
import sys
from pathlib import Path

from config.settings import (
    load_agent_config,
    get_project_home,
    resolve_path,
)


def run_hermes(*args, env=None):
    """Run a Hermes command and capture its output."""
    command = ["hermes", *args]

    print(f"Running: {' '.join(command)}", flush=True)

    return subprocess.run(
        command,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def ensure_profile(profile_name: str, env: dict) -> bool:
    """
    Create a Hermes profile if it does not exist.

    Returns True if created, False if already present.
    """
    result = run_hermes(
        "profile",
        "create",
        profile_name,
        env=env,
    )

    if result.returncode == 0:
        print(f"Created Hermes profile: {profile_name}")
        return True

    output = f"{result.stdout}\n{result.stderr}"

    if "already exists" in output.lower():
        print(f"Using existing Hermes profile: {profile_name}")
        return False

    raise RuntimeError(
        f"Unable to create Hermes profile '{profile_name}':\n{output}"
    )


def validate_agent_config(config: dict) -> dict:
    """Validate the configuration in agent.yaml."""
    profile_name = config["profile"]
    model = config["model"]

    api_key_name = model["api_key_env"]

    if not os.getenv(api_key_name):
        raise RuntimeError(
            f"Missing environment variable: {api_key_name}. "
            "Check your project .env file."
        )

    system_prompt = resolve_path(
        config["behavior"]["system_prompt_file"]
    )

    if not system_prompt.is_file():
        raise FileNotFoundError(
            f"System prompt not found: {system_prompt}"
        )

    skill_paths = []

    for directory in config.get("skills", {}).get("directories", []):
        skill_path = resolve_path(directory)

        if not skill_path.is_dir():
            raise FileNotFoundError(
                f"Skill directory not found: {skill_path}"
            )

        skill_paths.append(skill_path)

    tools_config = config.get("tools", {})
    tools_path = None

    if tools_config.get("directory"):
        tools_path = resolve_path(tools_config["directory"])

        if not tools_path.is_dir():
            raise FileNotFoundError(
                f"Tools directory not found: {tools_path}"
            )

    runtime = config.get("runtime", {})

    host = str(runtime.get("host", "127.0.0.1"))
    port = int(runtime.get("port", 9120))
    isolated = bool(runtime.get("isolated", True))

    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid server port: {port}")

    working_directory = resolve_path(
        runtime.get("working_directory", ".")
    )

    if not working_directory.is_dir():
        raise FileNotFoundError(
            f"Working directory not found: {working_directory}"
        )

    return {
        "profile": profile_name,
        "provider": model["provider"],
        "model": model["name"],
        "api_key_env": api_key_name,
        "system_prompt": system_prompt,
        "skills": skill_paths,
        "tools": tools_path,
        "host": host,
        "port": port,
        "isolated": isolated,
        "working_directory": working_directory,
    }


def start_hermes_server(config: dict, env: dict):
    """Start Hermes as a detached background process on Windows."""

    import time

    project_home = get_project_home()
    runtime_dir = project_home / ".runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    log_path = runtime_dir / "hermes-server.log"
    pid_path = runtime_dir / "hermes-server.pid"

    command = [
        "hermes",
        "-p",
        config["profile"],
        "serve",
        "--host",
        config["host"],
        "--port",
        str(config["port"]),
    ]

    if config["isolated"]:
        command.append("--isolated")

    # Avoid starting another process if the saved PID is still alive.
    if pid_path.exists():
        try:
            existing_pid = int(pid_path.read_text().strip())

            result = subprocess.run(
                [
                    "tasklist",
                    "/FI",
                    f"PID eq {existing_pid}",
                    "/FO",
                    "CSV",
                    "/NH",
                ],
                capture_output=True,
                text=True,
            )

            if f'"{existing_pid}"' in result.stdout:
                print(
                    f"Hermes background process already exists "
                    f"(PID: {existing_pid})."
                )
                return

        except (ValueError, OSError):
            pass

        pid_path.unlink(missing_ok=True)

    creation_flags = (
        subprocess.DETACHED_PROCESS
        | subprocess.CREATE_NEW_PROCESS_GROUP
        | subprocess.CREATE_NO_WINDOW
    )

    print(f"Starting Hermes in background on port {config['port']}...")

    with log_path.open("a", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            env=env,
            cwd=config["working_directory"],
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=creation_flags,
            close_fds=True,
        )

    time.sleep(2)

    if process.poll() is not None:
        raise RuntimeError(
            f"Hermes exited with code {process.returncode}. "
            f"Check logs: {log_path}"
        )

    pid_path.write_text(str(process.pid), encoding="utf-8")

    print("\nHermes background process started.")
    print(f"PID     : {process.pid}")
    print(f"Host    : {config['host']}")
    print(f"Port    : {config['port']}")
    print(f"Log file: {log_path}")
    print(f"PID file: {pid_path}")


def create_profile():
    """Create/reuse the profile and start its server."""
    if shutil.which("hermes") is None:
        raise RuntimeError(
            "Hermes executable not found in PATH. "
            "Check your Hermes installation."
        )

    project_home = get_project_home()
    agent_config = load_agent_config()["agent"]
    validated = validate_agent_config(agent_config)

    env = os.environ.copy()

    print("\n========== ASK-AI HERMES AGENT ==========")
    print(f"Project Home : {project_home}")
    print(f"Profile      : {validated['profile']}")
    print(f"Provider     : {validated['provider']}")
    print(f"Model        : {validated['model']}")
    print(f"API Key Env  : {validated['api_key_env']}")
    print(f"System Prompt: {validated['system_prompt']}")
    print(f"Skills       : {len(validated['skills'])}")
    print(f"Tools        : {validated['tools']}")
    print(f"Host         : {validated['host']}")
    print(f"Port         : {validated['port']}")
    print("=========================================\n")

    created = ensure_profile(validated["profile"], env)

    if created:
        print("\nProfile successfully created.")
    else:
        print("\nExisting profile reused.")

    print(
        "\nNote: The Gemini model, system instructions, "
        "skills, and tools have been validated but "
        "not registered with Hermes."
    )

    start_hermes_server(validated, env)


if __name__ == "__main__":
    try:
        create_profile()
    except (RuntimeError, ValueError, FileNotFoundError) as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        sys.exit(1)
