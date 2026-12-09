import json
import os
import subprocess
from pathlib import Path
from typing import Final

import pytest

SCRIPT: Final = Path(__file__).resolve().parents[2] / "script/openchamber-tailscale"
TAILSCALE_IP: Final = "100.101.102.103"
REAL_RUN: Final = subprocess.run
REAL_POPEN: Final = subprocess.Popen


@pytest.fixture
def fake_commands(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[dict[str, str], Path, Path]:
    monkeypatch.setattr(subprocess, "run", REAL_RUN)
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    active_file = tmp_path / "active"
    calls_file = tmp_path / "openchamber-args"
    password_file = tmp_path / "openchamber-password"

    commands = {
        "tailscale": f"""#!/bin/bash
case "$1" in
  ip) printf '%s\\n' '{TAILSCALE_IP}' ;;
  serve)
    if [[ "$2" == status ]]; then
      cat '{tmp_path}/serve-status.json' 2>/dev/null || printf '{{}}\\n'
      exit 0
    fi
    [[ -f '{tmp_path}/serve-denied' ]] && exit 1
    printf '%s\\n' "$@" > '{tmp_path}/serve-args'
    ;;
  *) exit 2 ;;
esac
""",
        "sudo": f"""#!/bin/bash
printf 'sudo\\n' >> '{tmp_path}/sudo-calls'
exit 1
""",
        "systemctl": f"""#!/bin/bash
[[ "$1" == --user ]] || exit 2
shift
case "$1" in
  show-environment) exit 0 ;;
  is-active) [[ -f '{active_file}' ]] ;;
  stop)
    printf 'stopped\\n' >> '{tmp_path}/systemctl-calls'
    rm -f '{active_file}'
    ;;
  *) exit 2 ;;
esac
""",
        "openchamber": f"""#!/bin/bash
printf '%s\\n' "$@" > '{calls_file}'
printf '%s' "$OPENCHAMBER_UI_PASSWORD" > '{password_file}'
touch '{active_file}'
""",
        "ss": f"""#!/bin/bash
if [[ -f '{active_file}' ]]; then
  printf 'LISTEN 0 128 {TAILSCALE_IP}:3000 0.0.0.0:0\\n'
fi
""",
    }
    for name, contents in commands.items():
        path = bin_dir / name
        path.write_text(contents, encoding="utf-8")
        path.chmod(0o755)

    environment = os.environ.copy()
    environment.update(
        {
            "HOME": str(tmp_path),
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "OPENCHAMBER_UI_PASSWORD": "test-password",
        }
    )
    return environment, active_file, calls_file


def test_enables_native_service_on_tailscale_ip(
    tmp_path: Path, fake_commands: tuple[dict[str, str], Path, Path]
) -> None:
    environment, _active_file, calls_file = fake_commands

    result = REAL_RUN(
        ["/bin/bash", str(SCRIPT)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode == 0
    assert calls_file.read_text(encoding="utf-8").splitlines() == [
        "startup",
        "enable",
        "--no-env-snapshot",
        "--port",
        "3000",
        "--host",
        TAILSCALE_IP,
    ]
    assert (tmp_path / "openchamber-password").read_text(encoding="utf-8") == "test-password"
    assert f"listening only on {TAILSCALE_IP}:3000" in result.stdout
    assert (tmp_path / "serve-args").read_text(encoding="utf-8").splitlines() == [
        "serve",
        "--bg",
        "--https=443",
        f"http://{TAILSCALE_IP}:3000",
    ]
    assert not (tmp_path / "sudo-calls").exists()


def test_prints_sudo_command_when_serve_is_denied_without_terminal(
    tmp_path: Path, fake_commands: tuple[dict[str, str], Path, Path]
) -> None:
    environment, active_file, _calls_file = fake_commands
    (tmp_path / "serve-denied").touch()

    result = REAL_RUN(
        ["/bin/bash", str(SCRIPT)],
        cwd=tmp_path,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode != 0
    assert f"listening only on {TAILSCALE_IP}:3000" in result.stdout
    assert (
        f"run: sudo tailscale serve --bg --https=443 http://{TAILSCALE_IP}:3000"
        in result.stderr
    )
    assert active_file.exists()
    assert not (tmp_path / "sudo-calls").exists()



def test_skips_serve_when_it_already_points_at_tailscale_ip(
    tmp_path: Path, fake_commands: tuple[dict[str, str], Path, Path]
) -> None:
    environment, _active_file, _calls_file = fake_commands
    (tmp_path / "serve-denied").touch()
    (tmp_path / "serve-status.json").write_text(
        json.dumps(
            {
                "Web": {
                    "host.example.ts.net:8443": {
                        "Handlers": {"/": {"Proxy": "http://127.0.0.1:18000"}}
                    },
                    "host.example.ts.net:443": {
                        "Handlers": {"/": {"Proxy": f"http://{TAILSCALE_IP}:3000"}}
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    result = REAL_RUN(
        ["/bin/bash", str(SCRIPT)],
        cwd=tmp_path,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert f"proxies HTTPS port 443 to http://{TAILSCALE_IP}:3000/" in result.stdout
    assert not (tmp_path / "serve-args").exists()
    assert not (tmp_path / "sudo-calls").exists()


def test_does_not_stop_active_service_without_confirmation(
    tmp_path: Path, fake_commands: tuple[dict[str, str], Path, Path]
) -> None:
    environment, active_file, calls_file = fake_commands
    active_file.touch()

    result = REAL_RUN(
        ["/bin/bash", str(SCRIPT)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode != 0
    assert "run this in a terminal to confirm the restart" in result.stderr
    assert active_file.exists()
    assert not calls_file.exists()
    assert not (tmp_path / "systemctl-calls").exists()
