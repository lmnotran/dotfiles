import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

REAL_RUN: Final = subprocess.run
REAL_POPEN: Final = subprocess.Popen
SCRIPT: Final = Path(__file__).resolve().parents[2] / "chezmoi/dot_local/bin/executable_claude-picture-cleanup"
Run = Callable[..., subprocess.CompletedProcess[str]]

SESSION: Final = ".claude/projects/-home-me-repo/0b1c"
OLD_PICTURES: Final = {
    f"{SESSION}/tool-results/{name}" for name in ("a.png", "b.jpg", "c.JPEG", "d.gif", "with space.webp")
}
KEPT: Final = {
    f"{SESSION}.jsonl",
    f"{SESSION}/tool-results/log.jsonl",
    f"{SESSION}/tool-results/output.txt",
    f"{SESSION}/tool-results/page.pdf",
    f"{SESSION}/tool-results/png",
    f"{SESSION}/tool-results/notes.png.txt",
    f"{SESSION}/tool-results/deeper/e.png",
    f"{SESSION}/subagents/f.png",
    f"{SESSION}/g.png",
    ".claude/projects/tool-results/0b1c/other/h.png",
    ".claude/image-cache/0b1c/tool-results/i.png",
    "Pictures/p/s/tool-results/j.png",
}
HOUR: Final = 3600


def add(home: Path, name: str, hours_old: int) -> None:
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * 100_000)
    when = time.time() - hours_old * HOUR
    os.utime(path, (when, when))


def files(home: Path) -> set[str]:
    return {str(path.relative_to(home)) for path in home.rglob("*") if path.is_file() or path.is_symlink()}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Old pictures, old files that must stay, a picture from 47 hours ago, and links to a picture and a folder."""
    root = tmp_path / "me"
    for name in OLD_PICTURES | KEPT:
        add(root, name, 49)
    add(root, f"{SESSION}/tool-results/recent.png", 47)
    (root / f"{SESSION}/tool-results/link.png").symlink_to(root / "Pictures/p/s/tool-results/j.png")
    (root / ".claude/projects/linked").symlink_to(root / "Pictures/p")
    return root


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, home: Path) -> Run:
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)

    def invoke(*arguments: str) -> subprocess.CompletedProcess[str]:
        return REAL_RUN(["bash", str(SCRIPT), *arguments], env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
                        capture_output=True, text=True, timeout=10, check=False)

    return invoke


def test_deletes_only_old_pictures_in_tool_results(run: Run, home: Path) -> None:
    before = files(home)
    result = run()
    assert result.returncode == 0
    assert result.stdout.splitlines()[-1] == "Deleted 5 pictures, 0.5 MB"
    assert before - files(home) == OLD_PICTURES


def test_dry_run_lists_them_and_deletes_nothing(run: Run, home: Path) -> None:
    before = files(home)
    result = run("--dry-run")
    *listed, total = result.stdout.splitlines()
    assert {str(Path(path).relative_to(home)) for path in listed} == OLD_PICTURES
    assert total == "Would delete 5 pictures, 0.5 MB"
    assert files(home) == before


@pytest.mark.parametrize(("arguments", "status"), [(["--help"], 0), (["--dryrun"], 2), (["", "--dry-run"], 2)])
def test_other_arguments_delete_nothing(run: Run, home: Path, arguments: list[str], status: int) -> None:
    before = files(home)
    result = run(*arguments)
    assert result.returncode == status
    assert "Usage:" in result.stdout + result.stderr
    assert files(home) == before
